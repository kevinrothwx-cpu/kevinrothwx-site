"""
hrrr.py — Short-range CONUS forecast via Open-Meteo, backed by NBM.

WHAT: NBM (National Blend of Models) is NOAA's operational statistical
blend of multiple NWP models (HRRR, RAP, GFS, NAM, ensembles). It runs
hourly, publishes at 2.5-km CONUS resolution, and — critically —
outputs **ensemble-calibrated probability of precipitation as a native
variable**, not derived from a deterministic model run.

WHY we switched from HRRR to NBM (2026-08-25):
    We were previously calling Open-Meteo's `gfs_hrrr` blend and
    displaying its `precipitation_probability`. HRRR is a deterministic
    model — it doesn't output POP natively. Open-Meteo was synthesizing
    a POP from HRRR's deterministic precip amounts, which is
    systematically low (raw HRRR predicts amounts, not probabilities).
    Kevin flagged that our "POP" numbers never matched what he saw when
    checking HRRR directly. Root cause: derivation, not the model.

    NBM fixes this at the source — it's an ensemble product with a real
    calibrated POP field. Same hourly update cadence, same CONUS
    coverage, slightly higher resolution than HRRR (2.5 km vs 3 km),
    and adds native snowfall, freezing-rain probability, and
    precipitation-type probabilities we can surface later.

    The file is still named hrrr.py and the public function is still
    get_hrrr_periods() so callers don't need to change. Internal fetch
    now hits NBM.

DATA SOURCE:
    Open-Meteo, model=ncep_nbm_conus.
    Docs: https://open-meteo.com/en/docs/gfs-api  (NBM section)

COVERAGE:
    - Domain: US + Canada CONUS. Outside → returns None, caller falls
      back to NWS / WeatherAPI alone. (Same behavior as before.)
    - Horizon: hourly to 36 h, then 3-hourly to 8 days, 6-hourly to 11
      days. Longer coverage than HRRR's ~48 h.

OUTPUT FORMAT:
    Same period dict shape mlb.nws.extract_forecast produces, so
    existing _hourly_window helpers slice interchangeably.
"""

from __future__ import annotations

import os
import requests
from datetime import datetime, timedelta, timezone
from typing import Optional


# Open-Meteo serves two endpoints:
#   - api.open-meteo.com:           free, anonymous, IP-rate-limited
#   - customer-api.open-meteo.com:  paid, API-key authenticated, no IP throttle
# When OPEN_METEO_API_KEY env var is set we use the paid endpoint and
# include the key as a query param. When it isn't, we fall back to the
# free endpoint (where Render's shared IP gets throttled).
OPEN_METEO_FREE_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_PAID_URL = "https://customer-api.open-meteo.com/v1/forecast"

HRRR_USER_AGENT = "kevinrothwx.com (contact: kevinrothwx@gmail.com)"

# Backoff windows — how long to refuse retries after a failure. Open-Meteo's
# free tier rate-limits per IP, and Render uses shared egress, so a 429 can
# happen even when our own request volume is tiny. Long backoff on 429
# stops us from hammering them and getting throttled harder; short backoff
# on other errors (network blip, 5xx) so we recover quickly when they pass.
_BACKOFF_429 = timedelta(hours=1)
_BACKOFF_OTHER = timedelta(minutes=10)

# (lat,lon) key → list of period dicts. Cleared by the per-sport warmers
# every 25 min to get fresh HRRR runs.
_hrrr_cache: dict[str, list] = {}

# (lat,lon) key → datetime when we're allowed to retry. NOT cleared by the
# warmer — backoffs need to survive cache flushes to be effective. Cleared
# only on success in get_hrrr_periods.
_backoff_until: dict[str, datetime] = {}


def clear_periods_cache() -> None:
    """Called by background warmers (golf, nascar) to force fresh fetches.
    Backoff timestamps are intentionally preserved — a warmer cycle alone
    is not a signal that rate-limiting has lifted."""
    _hrrr_cache.clear()


def _is_conus(lat: float, lon: float) -> bool:
    """HRRR domain bounding box. Generous to avoid false negatives at edges."""
    return 24.0 <= lat <= 50.0 and -125.0 <= lon <= -66.5


def get_hrrr_periods(lat: float, lon: float) -> Optional[list]:
    """
    Fetch and cache HRRR hourly periods for a lat/lon. Returns a list of
    period dicts (shape matches mlb.nws.extract_forecast output) or None
    if outside CONUS or on fetch failure.

    Caching mirrors mlb.nws.get_nws_periods: lookup by lat/lon, cache miss
    triggers fetch + store, cache hit returns the stored list. The warmer
    clears this every 25 min so each cycle gets a fresh HRRR run.

    A previous failure is cached as an empty list — that way a single
    Open-Meteo blip doesn't trigger a retry on every subsequent page load
    in the same warmer cycle.
    """
    if not _is_conus(lat, lon):
        return None

    key = f"{lat:.4f},{lon:.4f}"
    if key in _hrrr_cache:
        cached = _hrrr_cache[key]
        return cached if cached else None  # empty list = previous failure

    # Respect backoff. Survives warmer cache clears so we don't keep
    # hammering Open-Meteo when they're already telling us to stop.
    now = datetime.now(timezone.utc)
    backoff_until = _backoff_until.get(key)
    if backoff_until and now < backoff_until:
        return None

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m,dewpoint_2m,"
                  "precipitation_probability,wind_speed_10m,"
                  "wind_direction_10m,wind_gusts_10m",
        # NBM (National Blend of Models) — see module docstring for the
        # HRRR→NBM switch rationale (2026-08-25). NBM is an ensemble
        # blend with a REAL calibrated precipitation_probability field
        # (unlike HRRR, which is deterministic and where POP has to be
        # synthesized from precip amounts). Same hourly cadence, 2.5-km
        # CONUS grid, purpose-built for short-range forecasting.
        "models": "ncep_nbm_conus",
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        # forecast_days=3 returns today + next 2 days. HRRR's model
        # horizon is ~48-60 hours, so the 3rd day will often be partially
        # null — our parser drops null entries. The reason we need 3
        # (not 2) is that Open-Meteo counts from today 00:00 UTC; for a
        # tournament starting in 2-3 days, forecast_days=2 cuts off
        # before the round and we'd never have HRRR for it.
        "forecast_days": 3,
    }
    # Try paid endpoint first if an API key is configured. If it returns ANY
    # error (auth, quota, server error, network), fall back to the free
    # endpoint instead of failing outright. This protects against the
    # situation Kevin hit on 2026-06-24 where HRRR went site-wide dark
    # because the paid endpoint had some kind of issue our code couldn't
    # see (no error logged) and the slate cache got stuck with no HRRR
    # data even though the warmer was still running.
    api_key = (os.environ.get("OPEN_METEO_API_KEY") or "").strip()
    headers = {"User-Agent": HRRR_USER_AGENT}

    def _fetch(use_paid):
        endpoint = OPEN_METEO_PAID_URL if use_paid else OPEN_METEO_FREE_URL
        p = dict(params)
        if use_paid and api_key:
            p["apikey"] = api_key
        return requests.get(endpoint, params=p, headers=headers, timeout=15)

    resp = None
    endpoint_used = None
    try:
        if api_key:
            try:
                resp = _fetch(use_paid=True)
                endpoint_used = "paid"
                if resp.status_code != 200:
                    # Non-2xx from paid — log and fall through to free
                    print(f"[hrrr] paid endpoint returned {resp.status_code} for "
                          f"{lat},{lon}: {resp.text[:120]!r} — trying free fallback",
                          flush=True)
                    resp = None
                    endpoint_used = None
            except Exception as paid_err:
                print(f"[hrrr] paid endpoint failed for {lat},{lon}: {paid_err} "
                      f"— trying free fallback", flush=True)
                resp = None
                endpoint_used = None
        if resp is None:
            resp = _fetch(use_paid=False)
            endpoint_used = "free"

        # Detect rate-limit explicitly so we can apply a longer backoff
        # than other transient errors.
        if resp.status_code == 429:
            _backoff_until[key] = now + _BACKOFF_429
            print(f"[hrrr] 429 rate-limited for {lat},{lon} on {endpoint_used} "
                  f"endpoint — backing off until {_backoff_until[key].isoformat()}",
                  flush=True)
            _hrrr_cache[key] = []
            return None
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        _backoff_until[key] = now + _BACKOFF_OTHER
        print(f"[hrrr] fetch failed for {lat},{lon} on {endpoint_used or 'unknown'} "
              f"endpoint: {e} — short backoff until {_backoff_until[key].isoformat()}",
              flush=True)
        _hrrr_cache[key] = []
        return None

    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    rhs   = hourly.get("relative_humidity_2m") or []
    dews  = hourly.get("dewpoint_2m") or []
    pops  = hourly.get("precipitation_probability") or []
    winds = hourly.get("wind_speed_10m") or []
    wdirs = hourly.get("wind_direction_10m") or []
    gusts = hourly.get("wind_gusts_10m") or []

    periods = []
    for i, t_str in enumerate(times):
        if i >= len(temps) or temps[i] is None:
            continue
        # Open-Meteo returns "YYYY-MM-DDTHH:MM" in UTC when timezone unset.
        # Append seconds + explicit UTC offset so downstream fromisoformat()
        # parses without ambiguity.
        start_time = f"{t_str}:00+00:00"
        periods.append({
            "start_time":     start_time,
            "temp":           round(float(temps[i])),
            "dew":            round(float(dews[i])) if i < len(dews) and dews[i] is not None else None,
            "wind_speed":     round(float(winds[i])) if i < len(winds) and winds[i] is not None else 0,
            "wind_deg":       float(wdirs[i]) if i < len(wdirs) and wdirs[i] is not None else 0,
            "gust":           round(float(gusts[i])) if i < len(gusts) and gusts[i] is not None else None,
            "precip_pct":     int(pops[i]) if i < len(pops) and pops[i] is not None else 0,
            "humidity_pct":   int(rhs[i]) if i < len(rhs) and rhs[i] is not None else None,
            "short_forecast": "",
        })

    if not periods:
        print(f"[hrrr] empty period list for {lat},{lon}", flush=True)
        _hrrr_cache[key] = []
        return None

    # Success — clear any leftover backoff so future cycles run normally
    _backoff_until.pop(key, None)
    _hrrr_cache[key] = periods
    print(f"[hrrr] fetched {len(periods)} periods for {lat},{lon} via {endpoint_used} endpoint", flush=True)
    return periods


# ── NBM extended range: "early forecast" for games NWS hourly can't reach ──
# (2026-12-20, Kevin.) NWS's hourly forecast runs ~6.5 days, so next week's
# NFL games showed "Forecast posts about a week before kickoff". NBM is
# NOAA's own blend and the backbone of NWS's gridded forecast, so it hands
# off cleanly when NWS takes over. Same Open-Meteo endpoints and API-key
# switch as get_hrrr_periods above: set OPEN_METEO_API_KEY in Render and
# this moves to the paid (commercial) endpoint with no code change.
# Separate cache with a 1-hour life (the extended blend changes slowly), so
# the short-range HRRR/NBM cache above is untouched.
_NBM_EXT_TTL = timedelta(hours=1)
_nbm_ext_cache: dict[str, tuple[datetime, list]] = {}
_nbm_ext_backoff: dict[str, datetime] = {}


def get_nbm_extended_periods(lat: float, lon: float) -> Optional[list]:
    """Hourly NBM periods out to ~11 days (same dict shape as get_hrrr_periods).
    None outside CONUS or on failure. Never raises."""
    if not _is_conus(lat, lon):
        return None
    key = f"{lat:.4f},{lon:.4f}"
    now = datetime.now(timezone.utc)
    hit = _nbm_ext_cache.get(key)
    if hit and now - hit[0] < _NBM_EXT_TTL:
        return hit[1] or None
    if _nbm_ext_backoff.get(key) and now < _nbm_ext_backoff[key]:
        return (hit[1] or None) if hit else None
    params = {
        "latitude": lat, "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m,dewpoint_2m,"
                  "precipitation_probability,wind_speed_10m,"
                  "wind_direction_10m,wind_gusts_10m",
        "models": "ncep_nbm_conus",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        "forecast_days": 11,
    }
    api_key = (os.environ.get("OPEN_METEO_API_KEY") or "").strip()
    headers = {"User-Agent": HRRR_USER_AGENT}
    try:
        resp = None
        if api_key:
            try:
                resp = requests.get(OPEN_METEO_PAID_URL, params=dict(params, apikey=api_key),
                                    headers=headers, timeout=15)
                if resp.status_code != 200:
                    resp = None
            except Exception:
                resp = None
        if resp is None:
            resp = requests.get(OPEN_METEO_FREE_URL, params=params, headers=headers, timeout=15)
        if resp.status_code == 429:
            _nbm_ext_backoff[key] = now + _BACKOFF_429
            print(f"[nbm-ext] 429 rate-limited for {lat},{lon}", flush=True)
            return (hit[1] or None) if hit else None
        resp.raise_for_status()
        hourly = (resp.json() or {}).get("hourly") or {}
    except Exception as e:
        _nbm_ext_backoff[key] = now + _BACKOFF_OTHER
        print(f"[nbm-ext] fetch failed for {lat},{lon}: {type(e).__name__}: {e}", flush=True)
        return (hit[1] or None) if hit else None

    def col(name, i):
        v = hourly.get(name) or []
        return v[i] if i < len(v) else None

    periods = []
    for i, t_str in enumerate(hourly.get("time") or []):
        t = col("temperature_2m", i)
        if t is None:
            continue
        w, d, g = col("wind_speed_10m", i), col("wind_direction_10m", i), col("wind_gusts_10m", i)
        p, rh, dw = col("precipitation_probability", i), col("relative_humidity_2m", i), col("dewpoint_2m", i)
        start = datetime.fromisoformat(f"{t_str}:00+00:00")
        periods.append({
            "start_time":     start.isoformat(),
            "end_time":       (start + timedelta(hours=1)).isoformat(),
            "temp":           round(float(t)),
            "dew":            round(float(dw)) if dw is not None else None,
            "wind_speed":     round(float(w)) if w is not None else 0,
            "wind_deg":       float(d) if d is not None else 0,
            "gust":           round(float(g)) if g is not None else None,
            "precip_pct":     int(p) if p is not None else 0,
            "humidity_pct":   int(rh) if rh is not None else None,
            "short_forecast": "",
        })
    _nbm_ext_cache[key] = (now, periods)
    _nbm_ext_backoff.pop(key, None)
    print(f"[nbm-ext] fetched {len(periods)} periods for {lat},{lon}", flush=True)
    return periods or None
