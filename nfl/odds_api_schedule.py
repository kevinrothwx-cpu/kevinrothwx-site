"""
nfl.odds_api_schedule — NFL schedule sourced from The Odds API.

Why this exists:
    ESPN's NFL scoreboard started 403-blocking our requests on 2026-08-14.
    We already pay for The Odds API (ODDS_API_KEY env var, used by MLB).
    Their NFL endpoint returns every scheduled game with kickoff time,
    home team, away team — everything we need to build a schedule. Bonus:
    when the NFL flexes a game to a different broadcast window, bettors
    care about accurate kickoff times, so The Odds API updates them
    automatically. That's a better feed than ESPN even without the block.

Data source:
    https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds
    Auth: apiKey query param (same key MLB uses)

Caveats:
    - International Series games (London/Munich/Madrid/Mexico City/São
      Paulo) are returned with the US "home" team. The Odds API doesn't
      flag them as neutral-site. We handle a small manual override list
      below; add rows as international games are announced each spring.
    - Games without posted odds don't appear. In practice this is
      never a problem for regular-season or preseason NFL — books post
      odds days in advance for every game. Playoffs same.
    - Preseason "TBD" games (rare, mostly Hall of Fame slot) may be
      posted late — we accept whatever The Odds API has and don't complain.
"""

from __future__ import annotations

import os
import threading
import time as _time
import requests
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from .venues import NFL_TEAMS, get_stadium, lookup_international_venue


# The Odds API has SEPARATE sport slugs for NFL regular season and
# preseason. Miss either one and you get an empty slate for that window.
# Both are 1 credit per fetch (2 credits total per warmer cycle).
ODDS_API_BASE = "https://api.the-odds-api.com/v4/sports"
NFL_SPORT_SLUGS = [
    "americanfootball_nfl",             # regular season + playoffs
    "americanfootball_nfl_preseason",   # August preseason only
]
REQUEST_TIMEOUT_SEC = 12

EASTERN_TZ = ZoneInfo("America/New_York")


# ── Team name → team_id lookup ─────────────────────────────────────────────
# The Odds API returns full team names like "Kansas City Chiefs".

def _build_team_name_index() -> dict[str, int]:
    """Build a case-insensitive lookup: team display name → NFL team_id.
    Supports both full name ("Kansas City Chiefs") and short ("Chiefs")."""
    idx: dict[str, int] = {}
    for team_id, team in NFL_TEAMS.items():
        for key in ("name", "short"):
            v = team.get(key)
            if v:
                idx[v.lower().strip()] = team_id
    return idx


_TEAM_NAME_INDEX: dict[str, int] = _build_team_name_index()


def _lookup_team_id(name: str) -> Optional[int]:
    """Return the NFL team_id for a given team name from The Odds API."""
    if not name:
        return None
    return _TEAM_NAME_INDEX.get(name.lower().strip())


# ── Neutral-site override list ─────────────────────────────────
# The table now lives in nfl/venues.py so that nfl/slate.py can apply it to
# whichever schedule source won — Odds API or the ESPN fallback. Re-exported
# here so this parser keeps resolving the venue on its own path too; add new
# games to nfl/venues.py, not here.
from .venues import NEUTRAL_SITE_OVERRIDES  # noqa: E402


# ── Fetch + parse ──────────────────────────────────────────────────────────

# Short-TTL cache of the RAW Odds API payload, shared with nfl/odds.py.
#
# The schedule and the totals come from the exact same request: this module
# fetches /americanfootball_nfl/odds?markets=totals to learn kickoff times
# and teams, and nfl/odds.py needs the bookmaker data in that SAME response
# to read the O/U. Without this cache a single slate build hit each slug
# twice — 4 credits per warmer cycle instead of 2, about 5,800 wasted
# calls a month.
#
# 120s is comfortably longer than one slate build (both consumers run
# seconds apart) and far shorter than the 25-minute warmer cycle, so the
# next cycle always fetches fresh.
_RAW_TTL_SECONDS = 120
_raw_cache: dict[str, tuple[float, list]] = {}
_raw_lock = threading.Lock()


def _fetch_one_sport(sport_slug: str, api_key: str) -> list[dict]:
    """Hit The Odds API for one sport slug and return the raw game list.
    Cached for _RAW_TTL_SECONDS so schedule + odds share one request.
    Empty list on any failure — never raises."""
    import time as _time
    with _raw_lock:
        hit = _raw_cache.get(sport_slug)
        if hit and (_time.time() - hit[0]) < _RAW_TTL_SECONDS:
            return hit[1]

    data = _fetch_one_sport_uncached(sport_slug, api_key)
    # Cache empty results too. The preseason slug is legitimately empty for
    # most of the year, and skipping the cache on empty meant it refetched
    # on every consumer — 3 credits per cycle instead of 2. A 120s window is
    # far shorter than the 25-minute warmer cycle, so pinning an empty
    # result briefly costs nothing in freshness.
    with _raw_lock:
        _raw_cache[sport_slug] = (_time.time(), data)
    return data


def fetch_raw_nfl_payload(api_key: str) -> list[dict]:
    """Raw Odds API games across both NFL slugs, de-duped by id.

    Public entry point for nfl/odds.py so both consumers share the cached
    fetch instead of each paying for its own."""
    out, seen = [], set()
    for slug in NFL_SPORT_SLUGS:
        for g in _fetch_one_sport(slug, api_key):
            gid = str(g.get("id") or "")
            if gid and gid in seen:
                continue
            if gid:
                seen.add(gid)
            out.append(g)
    return out


def _fetch_one_sport_uncached(sport_slug: str, api_key: str) -> list[dict]:
    """The actual HTTP call. Wrapped by _fetch_one_sport for caching."""
    try:
        resp = requests.get(
            f"{ODDS_API_BASE}/{sport_slug}/odds",
            params={
                "apiKey":     api_key,
                "regions":    "us",
                "markets":    "totals",
                "oddsFormat": "american",
                "dateFormat": "iso",
            },
            timeout=REQUEST_TIMEOUT_SEC,
        )
        if resp.status_code != 200:
            print(f"[nfl.odds_api] {sport_slug} returned {resp.status_code}: {resp.text[:200]}",
                  flush=True)
            return []
        raw = resp.json()
        if not isinstance(raw, list):
            print(f"[nfl.odds_api] {sport_slug} unexpected response type: {type(raw).__name__}",
                  flush=True)
            return []
        return raw
    except Exception as e:
        print(f"[nfl.odds_api] {sport_slug} fetch failed: {type(e).__name__}: {e}",
              flush=True)
        return []


def fetch_nfl_games_from_odds_api() -> list[dict]:
    """Pull upcoming NFL games from The Odds API across both regular-season
    and preseason sport slugs. Transforms into our internal NFL game shape.

    Costs 2 API credits per call (one per slug). Empty list on failure —
    caller (schedule.py) then falls back to ESPN."""
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    if not api_key:
        print("[nfl.odds_api] ODDS_API_KEY not set; skipping", flush=True)
        return []

    raw_games: list[dict] = []
    for slug in NFL_SPORT_SLUGS:
        chunk = _fetch_one_sport(slug, api_key)
        if chunk:
            print(f"[nfl.odds_api] {slug}: {len(chunk)} raw games", flush=True)
        raw_games.extend(chunk)

    # De-dupe by game id in case both slugs return the same game (shouldn't
    # happen for NFL — preseason and regular season are disjoint — but
    # defensive).
    seen: set[str] = set()
    out: list[dict] = []
    for g in raw_games:
        gid = str(g.get("id") or "")
        if gid and gid in seen:
            continue
        seen.add(gid)
        parsed = _parse_odds_api_game(g)
        if parsed is not None:
            out.append(parsed)

    # Fill in games the /odds feed leaves out (2026-12-20). /odds only lists
    # games that books have a total posted for, and books pull next week's
    # lines during Sunday games: on 12/20 it returned just the 5 games left
    # in Week 15, so Week 16 vanished from the "Next week" tab all afternoon.
    # /events lists every scheduled game, odds or not, and costs no credits.
    # Games added here simply have no O/U until books repost.
    added = 0
    for slug in NFL_SPORT_SLUGS:
        for ev in _fetch_events(slug, api_key):
            gid = str(ev.get("id") or "")
            if not gid or gid in seen:
                continue
            seen.add(gid)
            parsed = _parse_odds_api_game(ev)
            if parsed is not None:
                out.append(parsed)
                added += 1

    # Last resort for games no sportsbook is carrying right now (2026-12-20):
    # /events turned out to go blank with the lines (12/20 log: 5 games, no
    # Week 16), so fill from nflverse's schedule, which doesn't depend on
    # books. A game counts as already present when the same two teams kick off
    # within a day of each other, so nothing is ever listed twice.
    from_nflverse = 0
    try:
        from .nflverse_schedule import upcoming_games_raw
        have = [(g["home"]["abbrev"], g["away"]["abbrev"], g["kickoff_utc"]) for g in out
                if g.get("home") and g.get("away") and g.get("kickoff_utc")]
        names = {t["abbrev"]: t["name"] for t in NFL_TEAMS.values()}
        for raw in upcoming_games_raw(names):
            parsed = _parse_odds_api_game(raw)
            if parsed is None:
                continue
            h, a, ko = parsed["home"]["abbrev"], parsed["away"]["abbrev"], parsed["kickoff_utc"]
            if any(h == hh and a == aa and abs((ko - kk).total_seconds()) < 36 * 3600
                   for hh, aa, kk in have):
                continue
            out.append(parsed)
            have.append((h, a, ko))
            from_nflverse += 1
    except Exception as e:
        print(f"[nfl.odds_api] nflverse fill-in failed: {type(e).__name__}: {e}", flush=True)

    try:
        _stabilize_ids(out)
    except Exception as e:
        print(f"[nfl.odds_api] id stabilize failed: {type(e).__name__}: {e}", flush=True)

    out.sort(key=lambda g: g.get("kickoff_utc") or datetime.max.replace(tzinfo=timezone.utc))
    print(f"[nfl.odds_api] fetched {len(out)} games total (both slugs, deduped"
          f"{f'; {added} from the schedule feed with no odds posted yet' if added else ''}"
          f"{f'; {from_nflverse} from the nflverse schedule' if from_nflverse else ''})",
          flush=True)
    return out


# ── Stable game IDs across sources (2026-12-20) ─────────────────────────
# A game's ID is the Odds API event id while books carry it and an
# "nflverse-..." id while they don't. Write-ups are saved by ID and orphaned
# ones are deleted after every rebuild, so a flip would silently delete
# Kevin's note. We remember the last ID used per matchup:
#   - nflverse fill-in for a game the Odds API listed before -> reuse that ID
#     (the common case: lines were up, then pulled; nothing changes at all);
#   - Odds API listing a game that was nflverse-only before -> move its
#     write-up to the Odds ID before anything can delete it.
# Persisted (Postgres via persistence.py) so it survives deploys.
_ID_MAP_FILE = "nfl_game_ids.json"
_id_map: dict | None = None
_id_lock = threading.Lock()


def _stabilize_ids(games: list[dict]) -> None:
    global _id_map
    from persistence import load_json, save_json
    with _id_lock:
        if _id_map is None:
            _id_map = load_json(_ID_MAP_FILE, default={}) or {}
        changed = False
        now = datetime.now(timezone.utc)
        for g in games:
            ko = g.get("kickoff_utc"); home = (g.get("home") or {}).get("abbrev")
            away = (g.get("away") or {}).get("abbrev"); gid = str(g.get("event_id") or "")
            if not (ko and home and away and gid):
                continue
            key = f"{away}@{home}"
            entries = _id_map.setdefault(key, [])
            match = None
            for e in entries:
                try:
                    eko = datetime.fromisoformat(e["ko"])
                except Exception:
                    continue
                if abs((eko - ko).total_seconds()) < 4 * 86400:   # same meeting, flex-safe
                    match = e
                    break
            if gid.startswith("nflverse-"):
                if match and not str(match["id"]).startswith("nflverse-"):
                    g["id"] = g["event_id"] = str(match["id"])      # keep the Odds ID
                    continue
            elif match and str(match["id"]) != gid:
                try:
                    from . import storage as nfl_storage
                    if nfl_storage.rename_writeup(match["id"], gid):
                        print(f"[nfl.odds_api] moved write-up {match['id']} -> {gid} ({key})",
                              flush=True)
                except Exception as e:
                    print(f"[nfl.odds_api] write-up move failed for {key}: {e}", flush=True)
            if match is None:
                entries.append({"id": gid, "ko": ko.isoformat()}); changed = True
            elif str(match["id"]) != str(g["event_id"]) or match["ko"] != ko.isoformat():
                match.update(id=str(g["event_id"]), ko=ko.isoformat()); changed = True
        # prune meetings more than 3 weeks old
        cutoff = now - timedelta(days=21)
        for k in list(_id_map):
            keep = []
            for e in _id_map[k]:
                try:
                    if datetime.fromisoformat(e["ko"]) >= cutoff:
                        keep.append(e)
                except Exception:
                    pass
            if len(keep) != len(_id_map[k]):
                changed = True
            if keep:
                _id_map[k] = keep
            else:
                del _id_map[k]
        if changed:
            save_json(_ID_MAP_FILE, _id_map)


# Schedule-only feed. Free (does not count against the Odds API quota), but
# cached anyway: the schedule barely changes and this runs every rebuild.
_EVENTS_TTL_SECONDS = 30 * 60
_events_cache: dict[str, tuple[float, list]] = {}


def _fetch_events(sport_slug: str, api_key: str) -> list[dict]:
    """GET /v4/sports/{slug}/events: every scheduled game, no odds. Never raises."""
    hit = _events_cache.get(sport_slug)
    if hit and (_time.time() - hit[0]) < _EVENTS_TTL_SECONDS:
        return hit[1]
    try:
        resp = requests.get(f"{ODDS_API_BASE}/{sport_slug}/events",
                            params={"apiKey": api_key, "dateFormat": "iso"},
                            timeout=REQUEST_TIMEOUT_SEC)
        if resp.status_code != 200:
            print(f"[nfl.odds_api] {sport_slug} events returned {resp.status_code}: "
                  f"{resp.text[:200]}", flush=True)
            return hit[1] if hit else []
        data = resp.json()
        if not isinstance(data, list):
            return hit[1] if hit else []
        _events_cache[sport_slug] = (_time.time(), data)
        return data
    except Exception as e:
        print(f"[nfl.odds_api] {sport_slug} events fetch failed: {type(e).__name__}: {e}",
              flush=True)
        return hit[1] if hit else []


def _parse_odds_api_game(raw: dict) -> Optional[dict]:
    """Transform one Odds-API game dict into our internal NFL game shape.
    Returns None if teams don't resolve or kickoff is missing."""
    try:
        event_id = raw.get("id")
        commence_iso = raw.get("commence_time", "")
        home_name = raw.get("home_team", "")
        away_name = raw.get("away_team", "")
        if not (event_id and commence_iso and home_name and away_name):
            return None

        home_id = _lookup_team_id(home_name)
        away_id = _lookup_team_id(away_name)
        if home_id is None or away_id is None:
            print(f"[nfl.odds_api] skipping {event_id}: unknown team "
                  f"({home_name!r} vs {away_name!r})", flush=True)
            return None

        # Kickoff
        try:
            kickoff_utc = datetime.fromisoformat(commence_iso.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None
        if kickoff_utc.tzinfo is None:
            kickoff_utc = kickoff_utc.replace(tzinfo=timezone.utc)
        # Snap to the 5-minute mark (2026-12-30). In Week 17 the Odds API
        # started listing every game a minute late (18:01Z for a 1:00 PM ET
        # kickoff), so cards read "1:01 PM". NFL kickoffs are always on a
        # 5-minute mark; anything within 2 minutes of one is snapped to it.
        _m = kickoff_utc.minute % 5
        if _m:
            _delta = -_m if _m <= 2 else 5 - _m
            kickoff_utc = (kickoff_utc + timedelta(minutes=_delta)).replace(second=0, microsecond=0)

        # Team records — match nfl/schedule.py's _build_team_record shape
        home_team = NFL_TEAMS[home_id]
        away_team = NFL_TEAMS[away_id]
        home_rec = {
            "team_id": home_id,
            "name":    home_team["name"],
            "short":   home_team["short"],
            "abbrev":  home_team["abbrev"],
            "conf":    home_team["conf"],
            "div":     home_team["div"],
            "color":   home_team["color"],
            "logo_url": f"https://a.espncdn.com/i/teamlogos/nfl/500/{home_team['abbrev'].lower()}.png",
        }
        away_rec = {
            "team_id": away_id,
            "name":    away_team["name"],
            "short":   away_team["short"],
            "abbrev":  away_team["abbrev"],
            "conf":    away_team["conf"],
            "div":     away_team["div"],
            "color":   away_team["color"],
            "logo_url": f"https://a.espncdn.com/i/teamlogos/nfl/500/{away_team['abbrev'].lower()}.png",
        }

        # Venue lookup — check neutral override first, then home team's stadium
        kickoff_eastern = kickoff_utc.astimezone(EASTERN_TZ)
        date_ymd = kickoff_eastern.strftime("%Y-%m-%d")
        override_key = (date_ymd, home_rec["abbrev"], away_rec["abbrev"])
        venue = None

        # 1. Manual override wins. It is the path that still works when ESPN
        #    is down or throttling, so it stays authoritative.
        if override_key in NEUTRAL_SITE_OVERRIDES:
            venue_key = NEUTRAL_SITE_OVERRIDES[override_key]
            venue = lookup_international_venue(venue_key, "", "")

        # 2. Otherwise ask ESPN, which reports a venue country the Odds API
        #    does not carry at all. This is what stops a forgotten override
        #    from silently rendering the home team's US weather for a game
        #    played overseas — the failure that put a SoFi Stadium forecast
        #    on the Rams' Melbourne game.
        if not venue:
            try:
                from .schedule import fetch_international_venue_map
                venue = fetch_international_venue_map().get(override_key)
                if venue:
                    print(f"[nfl.odds_api] {away_rec['abbrev']} at "
                          f"{home_rec['abbrev']} {date_ymd}: international venue "
                          f"auto-detected from ESPN -> {venue.get('name')}",
                          flush=True)
            except Exception as e:
                print(f"[nfl.odds_api] international venue lookup failed "
                      f"({type(e).__name__}: {e}) — falling back to home stadium",
                      flush=True)

        # 3. Fall back to the home team's stadium.
        if not venue:
            venue = get_stadium(home_id)
        if not venue:
            print(f"[nfl.odds_api] skipping {event_id}: no venue for home team_id={home_id}",
                  flush=True)
            return None

        # Local kickoff conversion
        tz = ZoneInfo(venue["timezone"])
        kickoff_local = kickoff_utc.astimezone(tz)

        # Guess season type from date (rough heuristic — good enough for
        # display). Preseason: Aug 1 – first Thursday of September.
        # Regular: through mid-January. Postseason: Jan-Feb.
        month = kickoff_eastern.month
        if month == 8 or (month == 9 and kickoff_eastern.day <= 8):
            season_type = 1  # Preseason
            season_type_label = "Preseason"
        elif month in (1, 2):
            season_type = 3  # Postseason
            season_type_label = "Postseason"
        else:
            season_type = 2  # Regular Season
            season_type_label = "Regular Season"

        return {
            "id":                str(event_id),
            "event_id":          str(event_id),
            "home":              home_rec,
            "away":              away_rec,
            "venue":             venue,
            "kickoff_utc":       kickoff_utc,
            "kickoff_local":     kickoff_local,
            "kickoff_eastern":   kickoff_eastern,
            "kickoff_eastern_str": kickoff_eastern.strftime("%-I:%M %p ET").lstrip("0"),
            "kickoff_date_eastern": kickoff_eastern.strftime("%Y-%m-%d"),
            "date_local":        kickoff_local.strftime("%Y-%m-%d"),
            "season_type":       season_type,
            "season_type_label": season_type_label,
            "week":              None,  # The Odds API doesn't tell us week #
            "status":            "pre",
            "slug":              _make_slug(away_rec["abbrev"], home_rec["abbrev"]),
            "source":            "odds_api",
        }
    except Exception as e:
        print(f"[nfl.odds_api] parse failed: {type(e).__name__}: {e}", flush=True)
        return None


def _make_slug(away_abbrev: str, home_abbrev: str) -> str:
    """Mirror nfl/schedule.py's slug format."""
    a = (away_abbrev or "").lower().replace(" ", "-")
    h = (home_abbrev or "").lower().replace(" ", "-")
    return f"{a}-{h}"


def filter_to_window(games: list[dict], start_utc: datetime,
                      days_ahead: int = 8) -> list[dict]:
    """Trim to games whose kickoff falls in [start_utc, start_utc+days_ahead].
    Odds API returns all upcoming games; we cap to our slate window."""
    end_utc = start_utc + timedelta(days=days_ahead + 1)
    return [g for g in games if start_utc <= g["kickoff_utc"] <= end_utc]
