"""nfl.nflverse_schedule: bookmaker-independent NFL schedule (2026-12-20).

Why: both Odds API feeds (/odds and the free /events) only list games that
sportsbooks are carrying. Books pull next week's lines during Sunday games,
so on 12/20 both feeds returned just the 5 games left in Week 15 and the
"Next week" tab went blank all afternoon (Render log: "fetched 5 games
total", "schedule returned no games past this week's cutoff").

nflverse's public games.csv (the same file OVERcast NFL builds from) lists
every scheduled game with date and Eastern kickoff time, odds or not. It is
only used to FILL IN games the Odds API is missing; it never replaces them.

Returns rows in the Odds API's raw shape (id, commence_time, home_team,
away_team) so nfl.odds_api_schedule parses them with the same code. Never
raises; any failure returns [] and the site behaves exactly as before.
"""
from __future__ import annotations

import csv
import io
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
_HDRS = {"User-Agent": "MySportsWeather/1.0 (+https://mysportsweather.com)"}
_TTL_SECONDS = 6 * 3600          # the schedule barely changes; flex moves are rare
_TIMEOUT = 20
_ET = ZoneInfo("America/New_York")

# nflverse abbreviations -> ours (cfb.venues NFL_TEAMS "abbrev"). Old codes kept
# so a stray historical row can't break anything.
_ABBR_ALIASES = {"LA": "LAR", "STL": "LAR", "SD": "LAC", "OAK": "LV", "WSH": "WAS", "JAC": "JAX"}

_cache: dict = {"at": 0.0, "rows": []}


def _download() -> list[dict]:
    if _cache["rows"] and time.time() - _cache["at"] < _TTL_SECONDS:
        return _cache["rows"]
    try:
        r = requests.get(GAMES_URL, headers=_HDRS, timeout=_TIMEOUT)
        if r.status_code != 200:
            print(f"[nfl.nflverse] games.csv returned {r.status_code}", flush=True)
            return _cache["rows"]
        rows = list(csv.DictReader(io.StringIO(r.text)))
        _cache.update(at=time.time(), rows=rows)
        return rows
    except Exception as e:
        print(f"[nfl.nflverse] games.csv fetch failed: {type(e).__name__}: {e}", flush=True)
        return _cache["rows"]


def upcoming_games_raw(abbrev_to_name: dict, days_ahead: int = 16) -> list[dict]:
    """Scheduled, unplayed games kicking off between yesterday and +days_ahead,
    as Odds-API-shaped dicts. abbrev_to_name maps our abbrev -> full team name."""
    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(days=1), now + timedelta(days=days_ahead)
    out = []
    for row in _download():
        try:
            if (row.get("result") or "").strip():          # already played
                continue
            day, hhmm = (row.get("gameday") or "").strip(), (row.get("gametime") or "").strip()
            if not day or not hhmm:
                continue
            ko = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=_ET)
            ko = ko.astimezone(timezone.utc)
            if not (lo <= ko <= hi):
                continue
            home = _ABBR_ALIASES.get(row.get("home_team", ""), row.get("home_team", ""))
            away = _ABBR_ALIASES.get(row.get("away_team", ""), row.get("away_team", ""))
            if home not in abbrev_to_name or away not in abbrev_to_name:
                continue
            out.append({"id": f"nflverse-{row.get('game_id')}",
                        "commence_time": ko.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "home_team": abbrev_to_name[home], "away_team": abbrev_to_name[away],
                        "_source": "nflverse"})
        except Exception:
            continue
    return out
