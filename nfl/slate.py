"""nfl.slate — build the NFL weather slate for a date window.

NWS-primary, WeatherAPI-fallback (reuses cfb/nws_client for pacing +
circuit breaker). Dome venues are skipped entirely — no weather lookup
since the game is indoors. Retractable venues fetch outdoor conditions
(template handles the Closed/Open toggle).

Game shape extends schedule.py output with:
  - "forecast":         kickoff snapshot dict (None for domes)
  - "hourly":           list of period dicts around kickoff
  - "weather_source":   "nws" | "weatherapi-fallback" | "indoor-skip" | "all-failed"
  - "weather_error":    None | str
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Optional

from .schedule import get_nfl_week_games
from .venues import resolve_neutral_site
from . import odds as nfl_odds_client
from . import odds_storage as nfl_odds_storage

from cfb.nws_client import fetch_cfb_hourly
from mlb.weatherapi import fetch_weatherapi_hourly, find_weatherapi_period
from mlb.nws import find_period_for_time
from hrrr import get_hrrr_periods


# NFL game window: 1h before through 4h after kickoff.
# Football is ~3.5 hours; 4h buffer covers halftime + late TV slate overrun.
from zoneinfo import ZoneInfo as _ZI_LABEL
from game_precip import apply_game_window_precip
from wind_gusts import annotate_card_gust, blank_unresolved_calm_direction
from mlb.nws import attach_nws_gusts
_ET_LABEL = _ZI_LABEL("America/New_York")   # hour_eastern labels only

# ── Week cutoff (2026-09-13) ──────────────────────────────────────────
# The slate fetches an 8-day rolling window. On a Sunday that reaches into
# the FOLLOWING week, so /nfl showed this week's Sunday and Monday games
# alongside next Thursday's and next Sunday's. Kevin: "we have next week's
# NFL games showing, and I think it's confusing."
#
# NFL weeks run Thursday through Monday, so the clean boundary is the end
# of the upcoming Monday in Eastern time. Sunday and Monday both cut at
# that Monday; from Tuesday the cutoff becomes the NEXT Monday and the new
# week appears. That is exactly "hold week N+1 until after Monday Night
# Football".
#
# Set to False to go back to the plain rolling window.
# Written 2026-09-13; if this line is missing on Windows, OneDrive has not
# synced this file and GitHub Desktop is showing a stale copy.
CAP_SLATE_AT_WEEK_END = True


def _current_week_cutoff_utc() -> datetime:
    """End of the upcoming Monday, Eastern, as UTC.

    Monday=0 in weekday(), so (0 - weekday) % 7 gives days until the next
    Monday and 0 when today already is Monday, which keeps that night's
    game on the slate rather than hiding it."""
    now_et = datetime.now(_ET_LABEL)
    days_to_monday = (0 - now_et.weekday()) % 7
    monday = (now_et + timedelta(days=days_to_monday)).replace(
        hour=23, minute=59, second=59, microsecond=0)
    return monday.astimezone(timezone.utc)


# ── "Next week" preview (2026-11-23) ─────────────────────────────────
# Kevin: a terrible Thursday forecast in Buffalo was moving the total on
# Monday, but /nfl only showed MNF because of the week cap above. So from
# Saturday through Monday (Eastern), the games the cap holds back are
# built anyway and handed back through `next_week_out`. They never go into
# the main list, so the cache's "games", /api/v1 (OVERcast), the partner
# API, the embed picker, the Big Board and the spotlight all see exactly
# what they saw before. Only /nfl?week=next and the game pages use them.
#
# Forecast reach: NWS hourly runs about 156 hours (6.5 days). From Saturday,
# next Thursday is in range; next Sunday/Monday fill in early in the week.
# Games past that show "Forecast posts about a week before kickoff".
NEXT_WEEK_PREVIEW_WEEKDAYS = (5, 6, 0)   # Sat, Sun, Mon (Python: Mon=0)
NEXT_WEEK_FORECAST_NOTE = "Forecast posts about a week before kickoff"


def show_next_week_now() -> bool:
    return datetime.now(_ET_LABEL).weekday() in NEXT_WEEK_PREVIEW_WEEKDAYS


def _hourly_covers(hourly, kickoff_utc) -> bool:
    """True when some hourly row's hour contains kickoff.

    Rounds kickoff the SAME way find_period_for_time (mlb/nws.py) does:
    :30 and later rounds up to the next hour. Without this, a 4:30 PM
    kickoff passed the check on the 4 PM row while find_period_for_time
    looked for 5 PM, found nothing and fell back to the current hour.
    Bengals-Colts (Sat 12/26, 4:30 PM) showed Indy's current 32 degrees
    at kickoff next to an hourly table reading 44-45 (2026-12-20)."""
    if not hourly or kickoff_utc is None:
        return False
    kickoff_utc = kickoff_utc.replace(second=0, microsecond=0)
    if kickoff_utc.minute >= 30:
        kickoff_utc = kickoff_utc.replace(minute=0) + timedelta(hours=1)
    else:
        kickoff_utc = kickoff_utc.replace(minute=0)
    for h in hourly:
        try:
            st = datetime.fromisoformat(str(h.get("start_time")).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if st <= kickoff_utc < st + timedelta(hours=1):
            return True
    return False


def _drop_forecast_past_range(g: dict) -> None:
    """Blank a forecast whose kickoff is past the end of the forecast.

    find_period_for_time (mlb/nws.py) falls back to the FIRST period, i.e.
    right now, when kickoff is beyond the data. On Tuesday 2026-11-24 that
    put Tampa's current 62°F on the following Monday night's game, next to
    an hourly table holding a single 7 PM row (Kevin caught it). NWS hourly
    reaches ~6.5 days, so late-week games hit this every week.

    Only for kickoffs more than an hour away: games underway have a kickoff
    hour that's already in the past, and their forecast must stay put."""
    ko = g.get("kickoff_utc")
    if ko is None or g.get("weather_source") == "indoor-skip":
        return
    if ko <= datetime.now(timezone.utc) + timedelta(hours=1):
        return
    if g.get("forecast") is None and not g.get("hourly"):
        return
    if not _hourly_covers(g.get("hourly"), ko):
        g["forecast"] = None
        g["hourly"] = []
        g["hrrr_hourly"] = []
        g["forecast_note"] = NEXT_WEEK_FORECAST_NOTE


def _attach_early_forecast(g: dict, cache: dict) -> bool:
    """NBM "early forecast" for a game NWS hourly doesn't reach yet (2026-12-20).

    Runs only after _drop_forecast_past_range has blanked the game (NWS's
    hourly ends before kickoff). Uses NOAA's National Blend of Models via
    Open-Meteo (hrrr.get_nbm_extended_periods). The next rebuild tries NWS
    first again, so NWS takes over automatically once it covers kickoff.
    Returns True if an early forecast was attached. Never raises. Logs one
    line per game saying what happened, so a skip is never silent."""
    slug = g.get("slug")
    def skip(reason):
        print(f"[nfl.slate] early forecast skipped for {slug}: {reason}", flush=True)
        return False
    try:
        venue = g.get("venue") or {}
        if (venue.get("roof_type") or "").lower() == "fixed_dome":
            return False
        if venue.get("nws_unsupported"):
            return skip("international venue")
        lat, lon, ko = venue.get("lat"), venue.get("lon"), g.get("kickoff_utc")
        if lat is None or lon is None or ko is None:
            return skip(f"missing lat/lon/kickoff ({lat}, {lon}, {ko})")
        key = (round(lat, 4), round(lon, 4))
        if key not in cache:
            from hrrr import get_nbm_extended_periods
            cache[key] = get_nbm_extended_periods(lat, lon) or []
        periods = cache[key]
        if not periods:
            return skip("no NBM periods")
        hourly = _hourly_window(periods, ko)
        if not _hourly_covers(hourly, ko):
            return skip(f"NBM rows {periods[0].get('start_time')} to "
                        f"{periods[-1].get('start_time')}, window rows {len(hourly)}, "
                        f"kickoff {ko.isoformat()}")
        snapshot = find_weatherapi_period(periods, ko)   # same rounding as NWS
        if not snapshot:
            return skip("no kickoff period")
        g["hourly"] = hourly
        g["hrrr_hourly"] = []
        g["forecast"] = annotate_card_gust(apply_game_window_precip(dict(snapshot), hourly))
        g["weather_source"] = "nbm-early"
        g["weather_error"] = None
        g["early_forecast"] = True
        g.pop("forecast_note", None)
        print(f"[nfl.slate] early forecast attached for {slug}: "
              f"{g['forecast'].get('temp')}F, {g['forecast'].get('wind_speed')} mph, "
              f"{g['forecast'].get('precip_pct')}%", flush=True)
        return True
    except Exception as e:
        print(f"[nfl.slate] early forecast failed for {slug}: {type(e).__name__}: {e}",
              flush=True)
        return False


HOURS_BEFORE_KICKOFF = 1
HOURS_GAME_WINDOW    = 4   # how many hours after kickoff the hourly window extends
HOURS_HIGHLIGHTED    = 3   # how many of those hours get the game-hour shaded highlight
                            # (typical NFL game runs ~3 hours: kickoff → kickoff+3)
HOURS_GAME_HIGHLIGHT = 3   # only 3 in-game hours get highlighted, per Kevin


def build_nfl_slate(start_date: Optional[datetime] = None,
                    days_ahead: int = 8,
                    next_week_out: Optional[list] = None) -> list[dict]:
    """Build full weather-attached NFL slate.

    Default 8-day window covers Thu→Mon spread + buffer.

    next_week_out: optional list. Saturday-Monday, the games the week cap
    holds back get weather attached and are appended to it (see the
    "Next week" preview note above). The returned list is unchanged."""
    if start_date is None:
        # Back the window start up 24h so today's already-kicked-off
        # games stay on the slate all day. Same fix Kevin flagged for
        # CFB on 2026-08-29: filter_to_window drops games with
        # kickoff_utc < start_utc, and if start_utc is now() then a
        # noon-ET Sunday game disappears at 12:01. Now the window
        # includes today's earlier kickoffs; _is_game_stale below drops
        # them the next morning by venue-local calendar day.
        start_date = datetime.now(timezone.utc) - timedelta(hours=24)

    games = get_nfl_week_games(start_date, days_ahead=days_ahead)
    if not games:
        return []

    # Neutral-site / international venue overrides. Applied HERE, after the
    # schedule is assembled, because get_nfl_week_games can return games from
    # either The Odds API or the ESPN fallback. An override that lives inside
    # only one of those parsers does nothing on the day the other one wins.
    _apply_neutral_site_overrides(games)

    # Drop stale games — kickoff already in the past by venue-local date.
    # Kept in-window by the 24h backup above; dropped here once the
    # venue's local calendar has rolled over.
    games = [g for g in games if not _is_game_stale(g)]

    venue_weather: dict[tuple[float, float], tuple[list[dict], str, Optional[str]]] = {}

    # Fetch odds ONCE per build (2 API credits — one per NFL slug). Empty
    # list on any failure; the slate still builds, just without totals.
    odds_list = nfl_odds_client.fetch_nfl_totals()

    now_utc = datetime.now(timezone.utc)

    # Odds FIRST, for every game in the fetched window including ones the
    # week cap is about to hide. _build_odds_for_game calls
    # record_opening_if_new, and an opening line is immutable — miss the
    # first sighting and that game's CLV is gone for good. This costs no
    # extra API credits because odds_list was already fetched once above,
    # so running it over the full window is pure CPU plus a storage write.
    for g in games:
        g["odds"] = _build_odds_for_game(g, odds_list, now_utc)

    # Now hide next week's games. Weather is the expensive part (a network
    # call per unique venue) and NWS barely forecasts eight days out
    # anyway, so capping before the weather pass saves the calls too.
    if CAP_SLATE_AT_WEEK_END:
        cutoff = _current_week_cutoff_utc()
        before = len(games)
        held = [g for g in games
                if g.get("kickoff_utc") is not None and g["kickoff_utc"] > cutoff]
        games = [g for g in games
                 if g.get("kickoff_utc") is None or g["kickoff_utc"] <= cutoff]
        if next_week_out is not None and show_next_week_now() and not held:
            print("[nfl.slate] next-week preview: schedule returned no games "
                  "past this week's cutoff", flush=True)
        if next_week_out is not None and held and show_next_week_now():
            try:
                nxt_cutoff = cutoff + timedelta(days=7)
                nxt_cache: dict = {}
                early_cache: dict = {}
                bad = 0
                for g in held:
                    if g["kickoff_utc"] > nxt_cutoff:
                        continue
                    # Per-game safety net (2026-12-20). The whole preview
                    # used to sit inside one try, so a single game's bad
                    # weather response threw away all of next week and the
                    # tab vanished until a later refresh (Kevin saw it
                    # missing Sunday afternoon). Now that game just shows
                    # "forecast pending" and the rest still appear.
                    try:
                        _attach_weather_to_game(g, nxt_cache, skip_hrrr=True)
                        # find_period_for_time falls back to the FIRST period
                        # (i.e. right now) when kickoff is past the end of the
                        # forecast, which would pass today's weather off as
                        # next week's. Only keep a forecast whose hourly rows
                        # actually cover the kickoff hour.
                        _drop_forecast_past_range(g)
                        if not g.get("forecast"):
                            _attach_early_forecast(g, early_cache)
                    except Exception as ge:
                        bad += 1
                        print(f"[nfl.slate] next-week preview: weather failed for "
                              f"{g.get('slug')}: {type(ge).__name__}: {ge}", flush=True)
                        g["forecast"] = None
                        g["hourly"] = []
                        g["hrrr_hourly"] = []
                    if not g.get("forecast") and g.get("weather_source") != "indoor-skip":
                        g["forecast_note"] = NEXT_WEEK_FORECAST_NOTE
                    g["next_week"] = True
                    next_week_out.append(g)
                print(f"[nfl.slate] next-week preview: {len(next_week_out)} game(s)"
                      f"{f', {bad} without weather after an error' if bad else ''}: "
                      f"{', '.join(g.get('slug', '?') for g in next_week_out)}",
                      flush=True)
            except Exception as e:
                # Never let the preview cost the main slate.
                print(f"[nfl.slate] next-week preview failed: {type(e).__name__}: {e}",
                      flush=True)
                del next_week_out[:]
        if len(games) != before:
            print(f"[nfl.slate] week cap: {before - len(games)} game(s) after "
                  f"{cutoff.astimezone(_ET_LABEL):%a %b %-d} held for next week "
                  f"(their opening lines were still recorded)", flush=True)
        if not games:
            return []

    early_main: dict = {}
    for g in games:
        _attach_weather_to_game(g, venue_weather)
        _drop_forecast_past_range(g)
        if not g.get("forecast") and g.get("forecast_note"):
            _attach_early_forecast(g, early_main)   # e.g. Monday night, seen on a Tuesday

    odds_ct = sum(1 for g in games if g.get("odds"))
    print(
        f"[nfl.slate] built slate: {len(games)} games, "
        f"{len(venue_weather)} unique outdoor venues fetched, "
        f"{odds_ct} odds attached",
        flush=True,
    )
    return games


def _build_odds_for_game(game: dict, odds_list: list[dict],
                         now_utc: datetime) -> Optional[dict]:
    """Match a game to its odds entry and return the template-shaped dict.

    Mirrors cfb/slate.py._build_odds_for_game, including the kickoff
    freeze: once a game starts, The Odds API returns LIVE in-game totals,
    and since we only poll every 25 minutes that number is stale garbage
    between cycles. So we snapshot the last pre-kickoff total and serve
    that for the rest of the game instead.

    Returns None when no odds match — books don't post every game.
    """
    if not odds_list:
        return None
    event_id = game.get("event_id") or game.get("id")
    away = (game.get("away") or {}).get("name") or ""
    home = (game.get("home") or {}).get("name") or ""
    kickoff_utc = game.get("kickoff_utc")
    if not (event_id and away and home and kickoff_utc):
        return None

    match = nfl_odds_client.match_odds_to_game(odds_list, away, home, kickoff_utc)
    if not match:
        return None

    live_total   = match["total"]
    book_display = match["book_display"]
    game_started = kickoff_utc <= now_utc

    if not game_started:
        # Opening is immutable — first total we ever saw for this game.
        # kickoff_utc sets how long the entry is kept (2026-09-30 fix).
        nfl_odds_storage.record_opening_if_new(event_id, live_total, book_display,
                                               kickoff_utc)
        # Kickoff line is last-write-wins; the final pre-kickoff write is
        # what we freeze and display once the game is underway.
        nfl_odds_storage.record_kickoff_line(event_id, live_total, book_display,
                                             kickoff_utc)

    opening_rec   = nfl_odds_storage.get_opening(event_id)
    opening_total = opening_rec["total"] if opening_rec else None

    if game_started:
        frozen = nfl_odds_storage.get_kickoff_line(event_id)
        if frozen is not None:
            current_total = frozen["total"]
            if frozen.get("book_display"):
                book_display = frozen["book_display"]
        else:
            # Game started before we ever tracked it — no snapshot exists.
            # Live total is imperfect but better than showing nothing.
            current_total = live_total
    else:
        current_total = live_total

    if opening_total is not None:
        delta = round(current_total - opening_total, 2)
    else:
        delta = None

    if delta is None:
        delta_str = None
    elif delta > 0:
        delta_str = f"+{delta}"
    elif delta < 0:
        delta_str = f"{delta}"      # already carries the minus sign
    else:
        delta_str = "0"

    return {
        "current":      current_total,
        "opening":      opening_total,
        "delta":        delta,
        "delta_str":    delta_str,
        "book_display": book_display,
        "book_key":     match.get("book_key", ""),
        "frozen":       game_started,
    }


def _apply_neutral_site_overrides(games: list[dict]) -> None:
    """Swap in the real venue for games not played at the home team's stadium.

    Mutates in place. Never raises: a failure here must degrade to the home
    stadium, not blank the slate."""
    for g in games:
        try:
            date_ymd = g.get("kickoff_date_eastern")
            if not date_ymd:
                ke = g.get("kickoff_eastern")
                date_ymd = ke.strftime("%Y-%m-%d") if ke else ""
            home_ab = ((g.get("home") or {}).get("abbrev")) or ""
            away_ab = ((g.get("away") or {}).get("abbrev")) or ""
            venue = resolve_neutral_site(date_ymd, home_ab, away_ab)
            if not venue:
                continue
            old = (g.get("venue") or {}).get("name") or "?"
            if old == venue.get("name"):
                continue
            g["venue"] = venue
            g["is_neutral_site"] = True

            # kickoff_local / date_local were computed against the home
            # stadium's timezone. Recompute them or the game reads as
            # 5:35 AM Los Angeles time on a Melbourne field.
            ko_utc = g.get("kickoff_utc")
            tz_name = venue.get("timezone")
            if ko_utc and tz_name:
                from zoneinfo import ZoneInfo as _ZI
                ko_local = ko_utc.astimezone(_ZI(tz_name))
                g["kickoff_local"] = ko_local
                g["date_local"] = ko_local.strftime("%Y-%m-%d")
            print(f"[nfl.slate] NEUTRAL SITE: {away_ab} at {home_ab} {date_ymd} "
                  f"-> {venue.get('name')}, {venue.get('city')} "
                  f"(was {old})", flush=True)
        except Exception as e:
            print(f"[nfl.slate] neutral-site override failed for "
                  f"{g.get('id')}: {type(e).__name__}: {e}", flush=True)


def _is_game_stale(game: dict) -> bool:
    """A game is stale when today's local calendar date at the venue is
    already past the game's local calendar date. Mirrors cfb/slate.py's
    _is_game_stale. Keeps today's in-progress games visible; drops
    yesterday's the next morning per venue-local time."""
    venue = game.get("venue") or {}
    kickoff_utc = game.get("kickoff_utc")
    tz_name = venue.get("timezone") or venue.get("tz")
    if not kickoff_utc or not tz_name:
        return False
    try:
        from zoneinfo import ZoneInfo as _ZI
        tz = _ZI(tz_name)
        kickoff_local_date = kickoff_utc.astimezone(tz).date()
        today_local_date = datetime.now(tz).date()
        return kickoff_local_date < today_local_date
    except Exception:
        return False


def _attach_weather_to_game(game: dict, venue_cache: dict, skip_hrrr: bool = False) -> None:
    venue = game.get("venue") or {}
    roof = (venue.get("roof_type") or "").lower()
    lat = venue.get("lat")
    lon = venue.get("lon")
    kickoff_utc = game.get("kickoff_utc")

    # Dome venues — skip weather entirely. Game is indoors, no impact.
    if roof == "fixed_dome":
        game["forecast"] = None
        game["hourly"] = []
        game["weather_source"] = "indoor-skip"
        game["weather_error"] = None
        return

    if lat is None or lon is None or kickoff_utc is None:
        game["forecast"] = None
        game["hourly"] = []
        game["weather_source"] = "no-venue-data"
        game["weather_error"] = "Stadium lat/lon not available for this game"
        return

    key = (round(lat, 4), round(lon, 4))
    if key in venue_cache:
        periods, source, err = venue_cache[key]
    else:
        # International venues (nws_unsupported) skip the NWS attempt —
        # NWS only covers US territory, calling it for London / Mexico
        # City / Munich just wastes a request and trips the circuit
        # breaker over time.
        if venue.get("nws_unsupported"):
            periods, source, err = _fetch_weatherapi_only(lat, lon)
        else:
            periods, source, err = _fetch_with_nws_fallback(lat, lon)
        venue_cache[key] = (periods, source, err)

    if not periods:
        game["forecast"] = None
        game["hourly"] = []
        game["weather_source"] = source or "all-failed"
        game["weather_error"] = err
        return

    if source == "nws":
        snapshot = find_period_for_time(periods, kickoff_utc)
    else:
        snapshot = find_weatherapi_period(periods, kickoff_utc)

    hourly = _hourly_window(periods, kickoff_utc)

    # Wind gusts. NWS leaves them off the hourly forecast endpoint, so they
    # need a second gridpoint call. Safe to use mlb.nws's fetcher here:
    # it caches per location and the NFL slate is ~16 stadiums, nowhere near
    # the burst volume that made CFB build its own paced client. Only the
    # NWS path needs it; WeatherAPI periods already carry a gust.
    # Applied to the windowed copies so shared venues (MetLife: NYG+NYJ,
    # SoFi: LAR+LAC) can't contaminate each other through venue_cache.
    if source == "nws":
        try:
            attach_nws_gusts(hourly, lat, lon)
            if snapshot:
                attach_nws_gusts([snapshot], lat, lon)
        except Exception as e:
            print(f"[nfl.slate] gust attach failed for {lat},{lon}: {e}", flush=True)
        # attach_nws_gusts also fills hours the hourly feed rounded to
        # "0 mph" (2026-09-28). Hourly rows only: any calm hour left unfilled
        # shows no direction rather than a made-up "N". Snapshot untouched.
        blank_unresolved_calm_direction(hourly)

    game["hourly"] = hourly
    # Rain chance across the game, not just the kickoff hour. See game_precip.
    game["forecast"] = annotate_card_gust(
        apply_game_window_precip(snapshot, hourly))
    game["weather_source"] = source
    game["weather_error"] = err

    # HRRR high-res overlay (3 km CONUS, includes wind gusts). Fetched per
    # game so the per-game HRRR toggle on the slate page has data. HRRR is
    # cached in-process by lat/lon so shared venues (MetLife: NYG+NYJ,
    # SoFi: LAR+LAC) get one fetch. Skip HRRR entirely for international
    # venues — HRRR is CONUS only. Fail-soft: no HRRR = no toggle.
    # skip_hrrr: next-week preview games (kickoff days away, beyond the
    # high-res window anyway) so the preview adds no Open-Meteo calls.
    if venue.get("nws_unsupported") or skip_hrrr:
        game["hrrr_hourly"] = []
    else:
        try:
            hrrr_periods = get_hrrr_periods(lat, lon)
            if hrrr_periods:
                game["hrrr_hourly"] = _hourly_window(hrrr_periods, kickoff_utc)
            else:
                game["hrrr_hourly"] = []
        except Exception as e:
            print(f"[nfl.slate] HRRR fetch failed for {lat},{lon}: {e}", flush=True)
            game["hrrr_hourly"] = []


def _fetch_weatherapi_only(lat: float, lon: float) -> tuple[list[dict], str, Optional[str]]:
    """Direct WeatherAPI path for international venues — NWS only serves
    US territory, no point trying NWS first for London / Munich / etc."""
    try:
        periods = fetch_weatherapi_hourly(lat, lon)
        if periods:
            return periods, "weatherapi-international", None
        return [], "all-failed", "WeatherAPI returned empty for international venue"
    except Exception as e:
        return [], "all-failed", f"WeatherAPI: {e}"


def _fetch_with_nws_fallback(lat: float, lon: float) -> tuple[list[dict], str, Optional[str]]:
    try:
        periods = fetch_cfb_hourly(lat, lon)
        if periods:
            return periods, "nws", None
        nws_err = "NWS returned None (circuit open, rate-limited, or empty)"
    except Exception as e:
        nws_err = str(e)
        print(f"[nfl.slate] NWS raised for {lat},{lon}: {e} — falling back to WeatherAPI",
              flush=True)

    try:
        periods = fetch_weatherapi_hourly(lat, lon)
        if periods:
            print(f"[nfl.slate] WeatherAPI fallback ok for {lat},{lon}", flush=True)
            return periods, "weatherapi-fallback", None
        return [], "all-failed", f"NWS: {nws_err}; WeatherAPI returned empty"
    except Exception as wa_err:
        return [], "all-failed", f"NWS: {nws_err}; WeatherAPI: {wa_err}"


def _hourly_window(periods: list[dict], kickoff_utc: datetime) -> list[dict]:
    """Extract 1h before kickoff through 4h after. Game-time flagged."""
    if not periods:
        return []
    kickoff = kickoff_utc.replace(minute=0, second=0, microsecond=0)
    start = kickoff - timedelta(hours=HOURS_BEFORE_KICKOFF)
    end = kickoff + timedelta(hours=HOURS_GAME_WINDOW)
    out = []
    for p in periods:
        try:
            st_raw = p.get("start_time") or ""
            st = datetime.fromisoformat(st_raw.replace("Z", "+00:00"))
            if st.tzinfo is None:
                st = st.replace(tzinfo=timezone.utc)
            if start <= st < end:
                p2 = dict(p)
                p2["is_game_hour"] = (kickoff <= st < kickoff + timedelta(hours=HOURS_HIGHLIGHTED))
                # Human-friendly Eastern hour label — "7 PM", "10 AM".
                # cfb/slate.py's _hourly_window has always produced this;
                # NFL's did not, so the HRRR panel on the game page fell
                # back to slicing the raw ISO string and rendered UTC
                # ("23:00") directly under a table showing "7 PM".
                try:
                    p2["hour_eastern"] = st.astimezone(_ET_LABEL).strftime("%-I %p").lstrip("0")
                except Exception:
                    p2["hour_eastern"] = st.strftime("%H:%M")
                out.append(p2)
        except (ValueError, AttributeError):
            continue
    return out


# EOF-CANARY 2026-07-04-cfb-recovery
