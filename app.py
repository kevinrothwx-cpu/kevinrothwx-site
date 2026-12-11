"""
kevinrothwx.com — Flask app for Kevin Roth's personal authority hub.
Phase 1: marketing, bio, press, evergreen sport-weather explainers.
Phase 2 (now): automated MLB weather slate + per-game pages.
Phase 3 (later): admin UI for manual write-ups (storage hook is ready).
"""

import os
import time
import functools
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, abort, Response, jsonify,
)

from mlb.cache import get_slate, start_warmer
from mlb.slate import precip_color, precip_icon
from mlb.storage import save_writeup, attach_writeups_to_slate, get_writeup
from mlb.wind import wind_compass
from mlb.park_metadata import PARK_METADATA
from mlb.stadium_content import STADIUM_CONTENT, STADIUM_BY_SLUG
from mlb.team_content import (
    TEAM_CONTENT, TEAM_BY_SLUG, TEAM_TO_DIVISION, DIVISIONS,
)
from nfl.venues import NFL_TEAMS
from nfl.stadium_content import (
    STADIUM_CONTENT as NFL_STADIUM_CONTENT,
    STADIUM_BY_SLUG_NFL,
)
from nfl.team_content import (
    TEAM_CONTENT_NFL, TEAM_BY_SLUG_NFL,
    TEAM_TO_DIVISION_NFL, DIVISIONS_NFL,
)
from nascar.tracks import NASCAR_TRACKS
from nascar.track_content import TRACK_CONTENT, TRACK_BY_SLUG
from golf.courses import PGA_COURSES
from golf.course_content import COURSE_CONTENT, COURSE_BY_SLUG
from cfb.venues import FBS_TEAMS
from cfb.stadium_content import STADIUM_CONTENT_CFB, STADIUM_BY_SLUG_CFB
from cfb.stadium_facts import (
    STADIUM_SLUG_MAP as CFB_STADIUM_SLUG_MAP,
    build_facts as cfb_build_facts,
    build_sections as cfb_build_sections,
    wind_reading_rows as cfb_wind_reading_rows,
    next_home_game as cfb_next_home_game,
)
from mls.venues import MLS_TEAMS
from mls.content import (
    TEAM_CONTENT_MLS, TEAM_BY_SLUG_MLS,
    STADIUM_CONTENT_MLS, STADIUM_BY_SLUG_MLS,
    TEAM_TO_CONF_MLS,
)
from tennis.venue_content import VENUE_CONTENT as TENNIS_VENUE_CONTENT, VENUE_BY_SLUG_TENNIS
from prem.content import (
    TEAM_CONTENT_PREM, TEAM_BY_SLUG_PREM,
    STADIUM_CONTENT_PREM, STADIUM_BY_SLUG_PREM,
)
from ipl.content import (
    TEAM_CONTENT_IPL, TEAM_BY_SLUG_IPL,
    GROUND_CONTENT_IPL, GROUND_BY_SLUG_IPL,
)
from landing_index import landing_index_for

from worldcup.cache import get_matchday, start_warmer as start_wc_warmer
from worldcup.schedule import match_slug as wc_match_slug
from worldcup.storage import (
    save_writeup as wc_save_writeup,
    get_writeup as wc_get_writeup,
    attach_writeups_to_slate as wc_attach_writeups,
)

from golf.cache import get_pga_slate, start_warmer as start_golf_warmer
from golf.storage import (
    save_writeup as golf_save_writeup,
    get_writeup as golf_get_writeup,
    attach_writeups_to_slate as golf_attach_writeups,
)

from nascar.cache import get_nascar_slate, start_warmer as start_nascar_warmer
from nascar.storage import (
    save_writeup as nascar_save_writeup,
    get_writeup as nascar_get_writeup,
    attach_writeups_to_slate as nascar_attach_writeups,
)

from cws.cache import get_cws_slate, start_warmer as start_cws_warmer, is_in_window as cws_in_window
from cws.storage import (
    save_writeup as cws_save_writeup,
    get_writeup as cws_get_writeup,
    attach_writeups_to_slate as cws_attach_writeups,
)
from cws.overcast_impact import render_impact_strip as _cws_render_impact_strip

from tennis.cache import (
    get_active_slam_slate, get_slam_slate_by_id,
    start_warmer as start_tennis_warmer,
)
from tennis.schedule import (
    active_slam, next_slam, is_any_slam_active, get_slam_by_id,
)
from tennis.matches import get_matches_for_day as tennis_matches_for_day, format_local_time as tennis_local_time
from tennis.daily_summary import generate_daily_summary as tennis_daily_summary

from cfb.cache import (
    get_cfb_slate, start_warmer as start_cfb_warmer,
    find_game_in_slate as find_cfb_game,
    frozen_count as cfb_frozen_count,
)
from cfb.analysis import generate_analysis as cfb_generate_analysis
from cfb.nws_client import circuit_status as cfb_nws_circuit_status, gridpoint_cache_size as cfb_gridpoint_cache_size
from cfb.slate import _hourly_window as cfb_hourly_window
from hrrr import get_hrrr_periods

from mls.cache import (
    get_mls_slate, start_warmer as start_mls_warmer,
    find_match_in_slate as find_mls_match,
    frozen_count as mls_frozen_count,
)
from mls.analysis import generate_analysis as mls_generate_analysis
from mls.storage import (
    save_writeup as mls_save_writeup,
    get_writeup as mls_get_writeup,
    attach_writeups_to_slate as mls_attach_writeups,
)

from nfl.cache import (
    get_nfl_slate, start_warmer as start_nfl_warmer,
    find_game_in_slate as find_nfl_game,
    frozen_count as nfl_frozen_count,
)
from nfl.analysis import generate_analysis as nfl_generate_analysis
from nfl.slate import _hourly_window as nfl_hourly_window
from nfl.storage import (
    save_writeup as nfl_save_writeup,
    get_writeup as nfl_get_writeup,
    attach_writeups_to_slate as nfl_attach_writeups,
)

from horse.cache import get_horse_slate, start_warmer as start_horse_warmer
from horse.schedule import get_stakes_race as get_horse_stakes_race
from horse.slate import build_stakes_day as build_horse_stakes_day

from prem.cache import (
    get_epl_slate as get_prem_slate,
    start_warmer as start_prem_warmer,
    find_match_in_slate as find_prem_match,
    frozen_count as prem_frozen_count,
)
from prem.storage import (
    save_writeup as prem_save_writeup,
    get_writeup as prem_get_writeup,
    attach_writeups_to_slate as prem_attach_writeups,
)

from ucl.cache import (
    get_ucl_slate,
    start_warmer as start_ucl_warmer,
    find_match_in_slate as find_ucl_match,
    frozen_count as ucl_frozen_count,
)
from ucl.storage import (
    save_writeup as ucl_save_writeup,
    get_writeup as ucl_get_writeup,
    attach_writeups_to_slate as ucl_attach_writeups,
)

from indexnow import INDEXNOW_KEY, notify as indexnow_notify
from nws_health import snapshot as nws_health_snapshot

import api as msw_api

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-in-prod")

# Templates get the precip color/icon helpers as filters
app.jinja_env.filters["precip_color"] = precip_color
app.jinja_env.filters["precip_icon"]  = precip_icon
app.jinja_env.filters["wind_compass"] = wind_compass


def to_celsius(temp_f):
    """Fahrenheit to Celsius, rounded. Returns None if unusable.

    Added 2026-09-09 for /prem and /ucl. Every ground in those two
    competitions is in a metric country, so Celsius leads and Fahrenheit
    follows for the US audience. WeatherAPI hands us temp_f (see
    mlb/weatherapi.py), so the conversion has to happen at render time
    rather than being stored."""
    try:
        return round((float(temp_f) - 32.0) * 5.0 / 9.0)
    except (TypeError, ValueError):
        return None


app.jinja_env.filters["celsius"] = to_celsius


def md_bold(text):
    """Lightweight Markdown bold filter for writeup bodies.

    Converts **double-asterisks** to <strong>...</strong>. HTML-escapes
    everything else first so user-supplied text can never inject markup
    (even though only Kevin writes these — defense in depth). Returns a
    Markup so the asterisks-stripped HTML renders correctly.

    Usage in template: {{ writeup.text|md_bold }}
    No filter chaining with |safe needed — the return value is already safe.
    """
    if not text:
        return ""
    import re as _re
    from markupsafe import Markup, escape
    safe = str(escape(text))
    # Match **bold** but only on a single line (no \n inside), and require
    # at least one char between the asterisk pairs. Non-greedy so two
    # separate **bold** **runs** on the same line both render correctly.
    safe = _re.sub(r"\*\*([^\*\n]+?)\*\*", r"<strong>\1</strong>", safe)
    return Markup(safe)


app.jinja_env.filters["md_bold"] = md_bold


# Expose timedelta to Jinja templates so per-sport detail pages can compute
# schema.org endDate from startDate + duration (e.g. first_pitch_utc + 3h).
# Used inside <script type="application/ld+json"> blocks in game/match/race
# detail templates. Keeps the schema fully template-side without needing
# Python pre-computation of every event's end time.
from datetime import timedelta as _timedelta
app.jinja_env.globals["timedelta"] = _timedelta


def cws_impact_strip(forecast):
    """Render the OVERcast CWS weather-impact strip as safe HTML.
    Always returns a Markup string; on any error returns an empty Markup
    so the page renders cleanly even if the engine has a bad day."""
    from markupsafe import Markup
    if not forecast:
        return Markup("")
    try:
        html = _cws_render_impact_strip(
            temp=forecast.get("temp"),
            dew=forecast.get("dew"),
            wind_mph=forecast.get("wind_speed"),
            wind_dir_deg=forecast.get("wind_deg"),
        )
        return Markup(html)
    except Exception as e:
        print(f"[cws.impact] render failed: {e}", flush=True)
        return Markup("")


app.jinja_env.globals["cws_impact_strip"] = cws_impact_strip

EASTERN_TZ = ZoneInfo("America/New_York")

# ── Worker startup marker ────────────────────────────────────────────
# Log the process's PID + boot time so we can count workers from Render logs.
# If more than one distinct PID shows up in [app.startup] lines, gunicorn is
# running multiple workers — each has its own in-memory cache and they will
# drift apart (2026-07-21 cache-staleness incident). Fix: Render Start Command
# must be `gunicorn -w 1 --threads 4 app:app` — the Procfile flag is IGNORED
# when the dashboard has a Start Command set. (-w 1 = one process = one shared
# cache. --threads 4 = still handle 4 concurrent requests via threads inside
# that one process, so a slow uncached slate build doesn't block other users.)
_APP_STARTED_AT = datetime.now(timezone.utc)
print(
    f"[app.startup] pid={os.getpid()} started_at={_APP_STARTED_AT.isoformat()}",
    flush=True,
)

# Warmer startup — DELAYED + STAGGERED so /health responds instantly
# during Render's deploy-time health check and we don't OOM on the
# Starter tier (512MB) by firing 11 warmers concurrently.
#
# Sequence per Perplexity's Single-Worker Lockup diagnosis:
#   1. Sleep 15s   — Render polls /health every ~2-5s and typically needs
#                    multiple consecutive successes; 15s gives 3-7 clean
#                    poll cycles before we add any load.
#   2. Fire warmers 1 at a time, 1 second apart. Each warmer's initial
#                    fetch happens in its own thread so overall wall time
#                    is bounded, but the CPU/RAM spike is spread out
#                    instead of all-at-once.
#   3. Wrap each start_*_warmer() in try/except so one failing sport
#                    (e.g., import error or thread-init crash) doesn't
#                    prevent the other 10 from starting.
#
# Missing the first ~30s of any warmer's life has no observable impact
# on cache freshness — they cycle every 25 min once running.
def _delayed_start_warmers():
    import time
    time.sleep(15)
    print(f"[app.startup] delayed warmer start firing (staggered)", flush=True)
    starters = [
        ("mlb",     start_warmer),
        ("wc",      start_wc_warmer),
        ("golf",    start_golf_warmer),
        ("nascar",  start_nascar_warmer),
        ("cws",     start_cws_warmer),
        ("tennis",  start_tennis_warmer),
        ("cfb",     start_cfb_warmer),
        ("mls",     start_mls_warmer),
        ("nfl",     start_nfl_warmer),
        ("horse",   start_horse_warmer),
        ("prem",    start_prem_warmer),
        ("ucl",     start_ucl_warmer),
    ]
    for label, fn in starters:
        try:
            fn()
        except Exception as e:
            print(f"[app.startup] {label} warmer FAILED to start: "
                  f"{type(e).__name__}: {e} (continuing)", flush=True)
        time.sleep(1)  # stagger the initial-fetch load spike

import threading as _threading
_threading.Thread(target=_delayed_start_warmers, daemon=True, name="delayed-warmer-boot").start()

# Register the JSON API blueprint (docs/FORECAST_API_CONTRACT_v1.md).
# Consumers: OVERcast NFL + OVERcast CFB. Auth via MSW_API_KEYS env var.
msw_api.register(app)

# Weather-only partner feed (2026-09-30), e.g. Establish The Run. Separate
# module, URLs (/api/partner/v1/...) and keys (MSW_PARTNER_KEYS): nothing
# here touches /api/v1 or OVERcast. Guarded so a failure can never stop
# the site from booting. See partner_api.py.
try:
    import partner_api as _partner_api
    _partner_api.register(app)
except Exception as _partner_err:
    print(f"[app.startup] partner API not registered: "
          f"{type(_partner_err).__name__}: {_partner_err}", flush=True)


# Iframe forecast cards for partner articles (2026-10-19, Covers first).
# noindex, weather-only, reads warm caches only. See embed.py. Guarded.
try:
    import embed as _embed
    _embed.register(app)
except Exception as _embed_err:
    print(f"[app.startup] embed not registered: {type(_embed_err).__name__}: {_embed_err}", flush=True)


# Social forecast cards (2026-11-28). Hidden /social pages; see social.py.
try:
    import social as _social
    _social.register(app)
except Exception as _social_err:
    print(f"[app.startup] social not registered: {type(_social_err).__name__}: {_social_err}", flush=True)


# Automatic IndexNow for NEW pages (2026-10-12). Bing flagged that recently
# published pages weren't being submitted; IndexNow only ran from the manual
# /admin/indexnow button. See indexnow_auto.py. Guarded like the partner API.
try:
    import indexnow_auto as _indexnow_auto
    _indexnow_auto.start(lambda: _msw_all_url_paths(), indexnow_notify)
except Exception as _ia_err:
    print(f"[app.startup] indexnow_auto not started: {type(_ia_err).__name__}: {_ia_err}", flush=True)


# ─── The Big Board: game-weather map, PREVIEW (2026-10-07) ───────────────
# Kevin-only preview while it's being built. Not linked, not in the sitemap,
# and every response carries noindex, so it has zero effect on SEO. To
# launch: move to a public path, drop the noindex, add nav + sitemap entries.
@app.route("/lab/big-board")
def big_board_preview():
    resp = Response(render_template("lab/big_board.html"), mimetype="text/html")
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ─── Future radar popup, MLB first (2026-10-07) ──────────────────────────
# Tells the MLB slate whether a game's "Future radar" button should appear
# (open-air park, within HRRR range, HRRR agrees with our rain chance) and
# hands the popup what it needs. See future_radar.py. JSON only, noindex.
@app.route("/mlb/radar-check/<date_str>/<slug>.json")
def mlb_radar_check(date_str, slug):
    out = {"show": False, "reason": "not found"}
    try:
        import future_radar as _fr
        slate, _ = get_slate(date_str, allow_build=False)
        g = next((x for x in (slate or []) if x.get("slug") == slug), None)
        if g:
            park = g.get("park") or {}
            fc = g.get("forecast") or {}
            out = _fr.decide(park.get("lat"), park.get("lon"), g.get("first_pitch_utc"),
                             fc.get("precip_pct"), park.get("roof_type"))
            if out.get("show"):
                out["title"] = f"{g.get('away_name')} at {g.get('home_name')}"
                out["park"] = g.get("venue") or ""
                out["pop"] = fc.get("precip_pct")
    except Exception as e:
        print(f"[mlb.radar] check failed for {date_str}/{slug}: {type(e).__name__}: {e}", flush=True)
        out = {"show": False, "reason": "error"}
    resp = jsonify(out)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/ncaaf/radar-check/<date_str>/<slug>.json")
def ncaaf_radar_check(date_str, slug):
    """Same as mlb_radar_check, for college football game pages (2026-10-09).
    Football window is kickoff + 4 hours."""
    out = {"show": False, "reason": "not found"}
    try:
        import future_radar as _fr
        g = find_cfb_game(date_str, slug)
        if g:
            v = g.get("venue") or {}
            fc = g.get("forecast") or {}
            out = _fr.decide(v.get("lat"), v.get("lon"), g.get("kickoff_utc"),
                             fc.get("precip_pct"), v.get("roof") or v.get("roof_type") or "open",
                             game_hours=4.0)
            if out.get("show"):
                out["title"] = f"{(g.get('away') or {}).get('short')} at {(g.get('home') or {}).get('short')}"
                out["park"] = v.get("name") or ""
                out["pop"] = fc.get("precip_pct")
                out["start_word"] = "Kickoff"
    except Exception as e:
        print(f"[ncaaf.radar] check failed for {date_str}/{slug}: {type(e).__name__}: {e}", flush=True)
        out = {"show": False, "reason": "error"}
    resp = jsonify(out)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/lab/big-board/hrrr.json")
def big_board_hrrr():
    import big_board as _bb
    resp = jsonify(_bb.hrrr_latest())
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/lab/big-board/data.json")
def big_board_data():
    import big_board as _bb
    try:
        data = _bb.build_board_data()
    except Exception as e:
        print(f"[big_board] data failed: {type(e).__name__}: {e}", flush=True)
        data = {"generated_utc": None, "games": [], "error": "unavailable"}
    resp = jsonify(data)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ===== Multi-domain support: kevinrothwx.com (personal) + mysportsweather.com (product) =====
#
# The same Flask app serves both domains from one Render service. Hostname
# detection swaps the brand (header, canonical, schema.org) per request,
# and a before_request middleware 301-redirects sport sections from
# kevinrothwx.com to mysportsweather.com so old links keep working and
# link equity flows to the new product domain.

KEVINROTHWX_HOSTS = {"kevinrothwx.com", "www.kevinrothwx.com"}
MYSPORTSWEATHER_HOSTS = {"mysportsweather.com", "www.mysportsweather.com"}

# Sport sections that live on mysportsweather.com going forward. Requests
# for these on kevinrothwx.com get 301-redirected.
# How many days before round 1 the homepage PGA preview card may appear.
# 3 keeps it to the tournament's own week: a Thursday start becomes
# eligible on Monday, which is when "rounds start Thursday" is true.
PGA_CARD_LEAD_DAYS = 3

SPORT_PATH_PREFIXES = ("/mlb", "/cws", "/golf", "/nascar", "/nfl", "/ncaaf", "/mls", "/ucl")
SPORT_PATH_EXACT = {"/mlb-weather", "/nfl-weather", "/pga-weather"}


def _normalize_host(host):
    """Strip port and lowercase a Host header value."""
    return (host or "").lower().split(":", 1)[0]


def get_site_brand(host):
    """Return brand info for the request's hostname. Templates use the
    returned values to render the correct header, canonical URL, OG tags,
    and schema.org markup for each domain."""
    h = _normalize_host(host)
    if h in MYSPORTSWEATHER_HOSTS:
        return {
            "brand_id":         "mysportsweather",
            "site_name":        "MySportsWeather",
            "site_subtitle":    "By Kevin Roth, Sports Meteorologist",
            "site_url":         "https://mysportsweather.com",
            "is_personal_site": False,
            "is_product_site":  True,
        }
    # Default: kevinrothwx.com (also covers dev/localhost).
    return {
        "brand_id":         "kevinrothwx",
        "site_name":        "Kevin Roth",
        "site_subtitle":    "Sports Meteorologist",
        "site_url":         "https://kevinrothwx.com",
        "is_personal_site": True,
        "is_product_site":  False,
    }


def _is_sport_path(path):
    """True if path belongs to a sport section that should live on
    mysportsweather.com only."""
    if path in SPORT_PATH_EXACT:
        return True
    return any(path == p or path.startswith(p + "/") for p in SPORT_PATH_PREFIXES)


@app.before_request
def redirect_sport_paths_to_product_site():
    """When a sport-section URL hits kevinrothwx.com, 301-redirect to the
    same path on mysportsweather.com. Personal pages (/, /about, /press,
    /contact, /overcast) stay on kevinrothwx.com. Admin paths stay on
    both for convenience.
    """
    h = _normalize_host(request.host)
    if h not in KEVINROTHWX_HOSTS:
        return None  # only redirect from kevinrothwx.com
    if not _is_sport_path(request.path):
        return None
    # Preserve query string if present
    suffix = request.path
    if request.query_string:
        suffix += "?" + request.query_string.decode("utf-8", errors="replace")
    return redirect("https://mysportsweather.com" + suffix, code=301)


# ─── Edge-cache Cache-Control policy (2026-08-24) ────────────────────────
# Why: Render's persistent-disk services can't do zero-downtime deploys.
# Every push produces a ~10-60s window where /health + user pages 502.
# Googlebot hitting that window costs us crawl budget and rankings.
#
# Fix: Render's Edge Cache serves cached HTML from the CDN when origin is
# unavailable, but only for responses that carry Cache-Control directives.
# By default Flask sends no Cache-Control and everything is uncached.
#
# Policy per path family:
#   /health, /admin/*, /api/*  → no-cache (never cache)
#   /static/*                  → 1h cache (assets rarely change)
#   Slate/homepage/detail pages → 60s fresh + stale-while-revalidate=600
#                                 + stale-if-error=3600
#     Meaning: serve cached HTML for 60s. After that, keep serving stale
#     for up to 10min while revalidating in the background. If origin
#     errors (like during deploy 502s), serve stale for up to an hour.
#
# Requires: Render dashboard → Service → Settings → Edge Caching → ENABLE.
# Without that toggle, these headers do nothing bad — they just don't help.
_NO_CACHE_PREFIXES = ("/health", "/admin", "/api/")


# ─── Static file caching (2026-09-28) ─────────────────────────────────────
# The 2026-08-24 policy below meant to give /static a 1h cache, but it never
# took effect: Flask's own static handler stamps "Cache-Control: no-cache" on
# every file, and the policy deliberately steps aside for any response that
# already has a Cache-Control header. So since August every stylesheet and
# image went out as "don't cache" and every new visitor pulled them from
# Render — measured 2026-09-28 at ~90KB of the ~100KB a first /nfl visit
# costs (69KB promo JPEG + 23KB stylesheet vs ~7-15KB for the page itself).
#
# Two tiers:
#   FINGERPRINTED — any url_for('static', ...) gets ?v=<content hash>. The
#     URL changes whenever the file's bytes change, so browsers and Render's
#     edge can keep it for a year: an edit can never be served stale.
#   PLAIN — hard-coded /static/... paths (the promo images, og images) have
#     no fingerprint, so browsers get 1 hour. Render's edge gets a day via
#     s-maxage, which is safe because Render purges its edge cache on every
#     deploy. Worst case after swapping an image in place: a returning
#     visitor sees the old one for up to an hour.
#
# Pages are NOT affected by any of this.
import hashlib as _hashlib
from functools import lru_cache as _lru_cache

_STATIC_LONG  = "public, max-age=31536000, immutable"
_STATIC_SHORT = "public, max-age=3600, s-maxage=86400"


@_lru_cache(maxsize=512)
def _static_fingerprint(filename: str) -> "str | None":
    """Short content hash for a static file, or None if it can't be read.
    Cached per process — static files only change on deploy, which is a
    fresh process."""
    try:
        path = os.path.join(app.static_folder, filename)
        with open(path, "rb") as fh:
            return _hashlib.md5(fh.read()).hexdigest()[:10]
    except Exception:
        return None


@app.url_defaults
def _fingerprint_static_urls(endpoint, values):
    """Append ?v=<hash> to every url_for('static', filename=...)."""
    if endpoint == "static" and "filename" in values and "v" not in values:
        fp = _static_fingerprint(values["filename"])
        if fp:
            values["v"] = fp


def _static_cache_control() -> str:
    """Long-lived only when the fingerprint matches the file being served.
    A missing or stale ?v= (an old cached page asking for an old version)
    falls back to the short tier, so a mismatch can never be pinned for a
    year."""
    filename = (request.view_args or {}).get("filename", "")
    v = request.args.get("v")
    if v and filename and v == _static_fingerprint(filename):
        return _STATIC_LONG
    return _STATIC_SHORT


@app.after_request
def set_cache_control(response):
    # Static files first: Flask's static handler has already set "no-cache",
    # which would otherwise trip the "never override" rule just below.
    # Successful GET/HEAD only — a missing file (404) still falls through to
    # no-store. 304s keep their validators; only the header changes.
    if (request.endpoint == "static"
            and request.method in ("GET", "HEAD")
            and response.status_code in (200, 304)):
        response.headers["Cache-Control"] = _static_cache_control()
        return response
    # Never override an explicit Cache-Control set by an endpoint (e.g. the
    # API blueprint sets no-cache on JSON responses already).
    if response.headers.get("Cache-Control"):
        return response
    # Only cache successful GET responses. Errors, redirects, POSTs stay uncached.
    if request.method != "GET" or response.status_code >= 400:
        response.headers["Cache-Control"] = "no-store"
        return response
    path = request.path or ""
    if any(path.startswith(p) for p in _NO_CACHE_PREFIXES):
        response.headers["Cache-Control"] = "no-store"
        return response
    if path.startswith("/static/"):
        response.headers["Cache-Control"] = "public, max-age=3600"
        return response
    # Everything else = user-facing pages. Short fresh window, longer stale
    # window so edge cache carries us through deploy 502s.
    response.headers["Cache-Control"] = (
        "public, max-age=60, "
        "stale-while-revalidate=600, "
        "stale-if-error=3600"
    )
    return response



# ─── Pages hidden from Google (2026-10-02) ───────────────────────────────
# Kevin's call from the Search Console export (3 months to 2026-10-01):
# these sections had ZERO impressions, i.e. Google never showed them once,
# so hiding them cannot cost traffic. They stay live for visitors and keep
# passing links ("follow"); they just get a noindex header and come off the
# sitemap + IndexNow list so Google spends its attention on pages that earn.
# Reversible: delete a rule here and the page is indexable again.
#   /ncaaf/stadium/*  134 college stadium pages
#   /mls/stadium/*    MLS stadium pages (MLS team pages stay)
#   /ipl, /ipl/*      cricket hub, team and ground pages
#   /horse            horse racing hub only
def _hidden_from_google(path: str) -> bool:
    p = (path or "").split("?", 1)[0].rstrip("/") or "/"
    if p in ("/horse", "/ipl") or p.startswith("/ipl/"):
        return True
    if p == "/embed" or p.startswith("/embed/"):   # partner cards + picker (embed.py), never indexed
        return True
    if p == "/social" or p.startswith("/social/"):   # social cards (social.py), never indexed
        return True
    return p.startswith("/ncaaf/stadium/") or p.startswith("/mls/stadium/")


@app.after_request
def noindex_hidden_pages(response):
    if (request.method in ("GET", "HEAD") and response.status_code == 200
            and _hidden_from_google(request.path)
            and not response.headers.get("X-Robots-Tag")):
        response.headers["X-Robots-Tag"] = "noindex, follow"
    return response


@app.context_processor
def inject_globals():
    """Make a few values available in every template, including the
    hostname-aware brand info (site_name, site_url, is_personal_site, etc.)."""
    brand = get_site_brand(request.host if request else None)
    # GA4 measurement ID is per-hostname so each property gets its own data
    # stream. kevinrothwx.com uses GA_MEASUREMENT_ID (existing KevinRothWx
    # property); mysportsweather.com uses GA_MEASUREMENT_ID_MYSPORTSWEATHER
    # (new MySportsWeather property). Local dev leaves both unset, no tracking.
    if brand.get("brand_id") == "mysportsweather":
        ga_id = os.environ.get("GA_MEASUREMENT_ID_MYSPORTSWEATHER", "").strip()
    else:
        ga_id = os.environ.get("GA_MEASUREMENT_ID", "").strip()
    # Day-of-week helper for content that only shows on certain days
    # (e.g. Wednesday PGA prime slot on the homepage — Wednesday is our
    # tournament-preview day since PGA Tour rounds start Thursday).
    is_wednesday_eastern = datetime.now(EASTERN_TZ).weekday() == 2

    # Is there actually a PGA tournament to preview?
    #
    # The Wednesday prime slot used to be gated on the weekday ALONE, so on
    # an off week it advertised "This week's PGA Tour weather preview" and
    # linked to an empty page. The Tour has bye weeks and a long off-season,
    # so that fires often and looks broken.
    #
    # allow_build=False on purpose: this runs on EVERY page render via the
    # context processor. Triggering a synchronous slate rebuild here would
    # put a golf API fetch in the critical path of every request on the
    # site. The warmer keeps the cache fresh; a cold cache just hides the
    # slot for one cycle, which is the safe direction to fail.
    #
    # 2026-09-09: bool(_golf_slate) was not enough. The slate holds UPCOMING
    # tournaments, not just this week's, so on Sep 9 it contained the
    # Biltmore Championship whose first round was Sep 17. The card still
    # rendered and told visitors "rounds start Thursday" about a tournament
    # eight days out. Gate on the first round's DATE, not on existence.
    pga_has_event = False
    pga_days_to_first_round = None
    try:
        _golf_slate, _ = get_pga_slate(allow_build=False)
        _today_et = datetime.now(EASTERN_TZ).date()
        for _ev in (_golf_slate or []):
            _rounds = _ev.get("rounds") or []
            if not _rounds:
                continue
            _first = min(r.get("date_local") for r in _rounds
                         if r.get("date_local") is not None)
            # The card's copy promises rounds starting this week. Show it
            # only while that is true: from the Monday of the tournament
            # week through the final round.
            _last = max(r.get("date_local") for r in _rounds
                        if r.get("date_local") is not None)
            if _today_et > _last:
                continue                      # tournament already finished
            _days = (_first - _today_et).days
            if pga_days_to_first_round is None or _days < pga_days_to_first_round:
                pga_days_to_first_round = _days
            if _days <= PGA_CARD_LEAD_DAYS:
                pga_has_event = True
    except Exception:
        pass

    # Copy guard (2026-09-11). The health check caught /golf and the homepage
    # tile both saying "this week" above a tournament whose first round was
    # seven days out, with no forecast data on the page because that is well
    # beyond the NWS horizon. pga_has_event already gated the Wednesday
    # preview card correctly; these two spots were separate hardcoded
    # strings. True = the soonest unfinished event is NOT this week.
    pga_event_is_upcoming = (
        pga_days_to_first_round is not None
        and pga_days_to_first_round > PGA_CARD_LEAD_DAYS
    )

    return {
        "current_year":     datetime.utcnow().year,
        "ga_measurement_id": ga_id,
        "is_wednesday_eastern": is_wednesday_eastern,
        "pga_has_event":    pga_has_event,
        "pga_event_is_upcoming": pga_event_is_upcoming,
        "pga_days_to_first_round": pga_days_to_first_round,
        # Internal-link index for the evergreen landing pages. The index is
        # built ONCE at import in landing_index.py; this just hands the
        # lookup function to templates, so the context processor stays free.
        "landing_index_for": landing_index_for,
        **brand,
    }


@app.context_processor
def inject_sport_nav():
    """Inject sport_counts so the sport-nav strip shows live indicators per sport."""
    counts = {}
    today = datetime.now(EASTERN_TZ).date()
    today_str = today.strftime("%Y-%m-%d")

    # MLB — today's game count (warmer keeps cache fresh)
    try:
        mlb_slate, _ = get_slate(today_str, allow_build=False)
        if mlb_slate:
            counts["mlb"] = str(len(mlb_slate))
    except Exception:
        pass

    # PGA — no badge by design (per Kevin). "2" tournaments was awkward; the
    # tab itself signals the section. If we want to differentiate "in progress"
    # later, "Live" during round days would be the move (mirrors CWS).
    # Intentionally not setting counts["pga"].

    # NASCAR — no badge by design (per Kevin). "Sun" day-of-week was treated
    # as redundant; people know NASCAR races are on Sunday. Intentionally
    # not setting counts["nascar"].

    # CWS — live during 10-day window. Window is controlled by CWS_2026_END
    # in cws/venue.py; once that date passes, cws_in_window returns False
    # and the badge auto-hides for the rest of the off-season.
    if cws_in_window():
        counts["cws"] = "Live"

    # Tennis — live during active Slam window. Same pattern as CWS:
    # is_any_slam_active() reflects the 4 hard-coded Slam date windows in
    # tennis/schedule.py. Auto-shows during Slams, hides between.
    if is_any_slam_active():
        counts["tennis"] = "Live"

    # NCAAF — during the season, show the game count for the upcoming/active
    # window. Off-season this returns 0 games and the badge stays hidden,
    # mirroring the NFL pattern.
    try:
        cfb_games, _ = get_cfb_slate(allow_build=False)
        if cfb_games:
            counts["ncaaf"] = str(len(cfb_games))
    except Exception:
        pass

    # NFL — count the whole slate, the way NCAAF does above, NOT just today.
    # NFL is a weekly sport: the slate is one Thu-through-Mon week. Counting
    # only today's games made the badge read "1" on a Wednesday with a
    # 16-game week ahead, which undersells the page it links to. Off-season
    # returns 0 naturally and the badge stays hidden.
    try:
        nfl_games, _ = get_nfl_slate(allow_build=False)
        if nfl_games:
            counts["nfl"] = str(len(nfl_games))
    except Exception:
        pass

    # MLS — count today's matches (Eastern). Late-night PT kickoffs roll
    # into the next UTC day, so we walk the full window and filter to
    # today-ET. Off-season (between MLS Cup and February preseason) this
    # naturally returns 0 and the badge stays hidden.
    try:
        mls_matches, _ = get_mls_slate(allow_build=False)
        if mls_matches:
            today_mls = 0
            for m in mls_matches:
                ko = m.get("kickoff_utc")
                if ko and ko.astimezone(EASTERN_TZ).date() == today:
                    today_mls += 1
            if today_mls > 0:
                counts["mls"] = str(today_mls)
    except Exception:
        pass

    # NFL — no badge during off-season (cleaner header).
    # The sport tab still shows; just no countdown number next to it.

    # Champions League — the tab itself is conditional on this count, the
    # same way CWS and Tennis are, so a competition that plays eight
    # Tuesdays and Wednesdays a year doesn't hold a dead tab for the other
    # 124 days.
    #
    # Count EVERY match the slate holds, not a narrower sub-window. The
    # slate is already capped at 7 days by DEFAULT_WINDOW_DAYS, so its
    # contents are exactly "fixtures this week". An earlier version filtered
    # to 3 days on top of that and hid the Premier League tab for most of
    # the week: EPL plays Saturday, so from Monday through Wednesday the
    # next fixture is 4+ days out and the count came back zero.
    try:
        ucl_matches, _ = get_ucl_slate(allow_build=False)
        if ucl_matches:
            counts["ucl"] = str(len(ucl_matches))
    except Exception:
        pass

    # Premier League — same conditional treatment. The tab was pulled from
    # the nav on 2026-07-04 when the module wasn't ready; it's back now that
    # the ESPN 403 is fixed and /prem serves real fixtures again. Same
    # whole-slate count as UCL above, for the reason documented there.
    try:
        prem_matches, _ = get_prem_slate(allow_build=False)
        if prem_matches:
            counts["prem"] = str(len(prem_matches))
    except Exception:
        pass

    return {"sport_counts": counts}


# Optional: contact form email destination (set in Render env vars)
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "kevin@kevinrothwx.com")
SITE_URL = "https://kevinrothwx.com"


# ===== Health check — enables Render zero-downtime deploys =====
#
# Render polls this endpoint on new instances during a deploy. Only when
# it returns 200 does Render route traffic to the new instance and terminate
# the old one. Without this, deploys just cycle workers and users (+ Googlebot)
# hit a 30-60s 5xx window.
#
# Configure in Render dashboard: Settings → Health Check Path → /health
#
# Response is intentionally minimal — no DB calls, no external API calls,
# no template rendering. Must be sub-millisecond and never fail. If we
# wanted more, /admin/cache-health is the deep diagnostic page.

@app.route("/health")
def health():
    return jsonify({
        "ok": True,
        "pid": os.getpid(),
        "started_at": _APP_STARTED_AT.isoformat(),
    }), 200


# ===== Marketing / static routes =====

@app.route("/")
def home():
    # Weather Spotlight — cross-sport homepage highlight. Returns None on
    # boring-weather days; template hides the section entirely. Safe to
    # call every request (in-memory lock, ~6h re-pick cadence).
    spotlight = None
    try:
        import weather_spotlight
        spotlight = weather_spotlight.get_current()
    except Exception as e:
        print(f"[home] weather_spotlight failed (non-fatal): {e}", flush=True)
    return render_template("index.html", spotlight=spotlight)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/press")
def press():
    return render_template("press.html")


@app.route("/overcast")
def overcast():
    return render_template("overcast.html")


@app.route("/mlb-weather")
def mlb_weather():
    # Provide the per-park content list so the hub page can index all
    # /mlb/stadium/<slug> landing pages (inbound links help discovery).
    stadium_list = [
        {"park_name": name, "slug": c["slug"]}
        for name, c in sorted(STADIUM_CONTENT.items())
    ]
    return render_template("mlb_weather.html", stadium_content_list=stadium_list)


# ===== MLB Weather deep-dive articles (long-form SEO content) =====
# Each article is nested under /mlb-weather/* to cluster topically and lift
# the whole /mlb-weather/* subpath in Google's topical authority scoring.
# Linked from the /mlb-weather evergreen page and /mlb hub, not homepage.

@app.route("/mlb-weather/wind-rules")
def mlb_weather_wind_rules():
    return render_template("mlb-weather/wind-rules.html", canonical_path="/mlb-weather/wind-rules")


@app.route("/mlb-weather/retractable-roofs")
def mlb_weather_retractable_roofs():
    return render_template("mlb-weather/retractable-roofs.html", canonical_path="/mlb-weather/retractable-roofs")


@app.route("/mlb-weather/stadium-rankings")
def mlb_weather_stadium_rankings():
    return render_template("mlb-weather/stadium-rankings.html", canonical_path="/mlb-weather/stadium-rankings")


@app.route("/nfl-weather")
def nfl_weather():
    return render_template("nfl_weather.html")


@app.route("/pga-weather")
def pga_weather():
    return render_template("pga_weather.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        organization = request.form.get("organization", "").strip()
        message = request.form.get("message", "").strip()

        # Simple honeypot for spam
        if request.form.get("website"):
            return redirect(url_for("contact_thanks"))

        if not name or not email or not message:
            flash("Please fill out name, email, and message.", "error")
            return render_template("contact.html",
                                   name=name, email=email,
                                   organization=organization, message=message)

        # TODO: actually send the email. For now we log to stdout.
        print(f"[CONTACT] From: {name} <{email}> ({organization})\n{message}", flush=True)

        return redirect(url_for("contact_thanks"))

    return render_template("contact.html")


@app.route("/contact/thanks")
def contact_thanks():
    return render_template("contact_thanks.html")


@app.route("/admin")
def admin():
    """Phase 2 stub. Noindex'd in the template."""
    return render_template("admin.html")


# ===== MLB weather forecasts =====

def _eastern_today() -> str:
    return datetime.now(EASTERN_TZ).strftime("%Y-%m-%d")


def _eastern_tomorrow() -> str:
    return (datetime.now(EASTERN_TZ) + timedelta(days=1)).strftime("%Y-%m-%d")


def _valid_date_str(date_str: str) -> bool:
    """Reject malformed dates and dates outside [yesterday, +7 days]."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return False
    today = datetime.now(EASTERN_TZ).date()
    return (today - timedelta(days=1)) <= d <= (today + timedelta(days=7))


def _finished_game_response(date_str, hub_path):
    """Game page that can't be served (2026-10-02).

    Finished games used to 404 once they dropped off the slate (52 in Search
    Console). Now a game whose DATE IS ALREADY PAST 301s to its sport page,
    so an old Google result or outside link lands on this week's games.

    Guard: today, future, or malformed dates still 404 exactly as before.
    A live game that briefly vanishes from the slate (data glitch) must
    never be redirected away."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        abort(404)
    if d < datetime.now(EASTERN_TZ).date():
        return redirect(hub_path, code=301)
    abort(404)


def _render_mlb_slate(date_str, canonical_path):
    """Render the MLB slate for date_str with an explicit canonical URL.
    Used by all the MLB landing routes (/mlb, /mlb/today, /mlb/tomorrow,
    /mlb/<date>) so they render inline instead of redirecting — Google
    flagged the old redirect-to-date pattern as a Search Console error."""
    if not _valid_date_str(date_str):
        abort(404)
    slate, meta = get_slate(date_str)
    if slate is None:
        slate, meta = [], {"build_err": "Slate not yet built"}

    attach_writeups_to_slate(slate)

    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    pretty_date = d.strftime("%A, %B %-d")

    today = datetime.now(EASTERN_TZ).date()
    is_today    = (d == today)
    is_tomorrow = (d == today + timedelta(days=1))
    is_past     = (d < today)

    return render_template(
        "mlb/slate.html",
        slate=slate,
        meta=meta,
        date_str=date_str,
        pretty_date=pretty_date,
        is_today=is_today,
        is_tomorrow=is_tomorrow,
        is_past=is_past,
        canonical_path=canonical_path,
    )


@app.route("/mlb")
def mlb_root():
    """Render today's MLB slate inline. /mlb is the canonical hub URL
    Google should rank for 'MLB weather' queries."""
    return _render_mlb_slate(_eastern_today(), canonical_path="/mlb")


@app.route("/mlb/today")
def mlb_today():
    """Permalink alias for today's slate, canonicalizes back to /mlb."""
    return _render_mlb_slate(_eastern_today(), canonical_path="/mlb")


@app.route("/mlb/tomorrow")
def mlb_tomorrow():
    """Permalink alias for tomorrow's slate, self-canonical."""
    return _render_mlb_slate(_eastern_tomorrow(), canonical_path="/mlb/tomorrow")


@app.route("/mlb/<date_str>")
def mlb_slate(date_str):
    """Slate page for a specific date. Today's date canonicalizes back
    to /mlb so link equity accumulates on the stable hub URL instead of
    fragmenting across daily-rotating URLs."""
    today = _eastern_today()
    canonical = "/mlb" if date_str == today else f"/mlb/{date_str}"
    return _render_mlb_slate(date_str, canonical_path=canonical)


@app.route("/mlb/<date_str>/<slug>")
def mlb_game(date_str, slug):
    """Per-game detail page."""
    if not _valid_date_str(date_str):
        return _finished_game_response(date_str, "/mlb")
    slate, meta = get_slate(date_str)
    if slate is None:
        return _finished_game_response(date_str, "/mlb")

    game = next((g for g in slate if g["slug"] == slug), None)
    if not game:
        return _finished_game_response(date_str, "/mlb")

    game["writeup"] = get_writeup(game["game_pk"])

    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    pretty_date = d.strftime("%A, %B %-d")

    return render_template(
        "mlb/game.html",
        game=game,
        meta=meta,
        date_str=date_str,
        pretty_date=pretty_date,
    )


# ===== MLB stadium landing pages =====
# Evergreen per-ballpark weather guides. One page per current MLB stadium
# using PARK_METADATA (geographic facts) + STADIUM_CONTENT (per-park
# narrative Kevin can hand-verify).

def _cf_direction_label(bearing_degrees):
    """Convert CF bearing (0-359) into a short human direction label."""
    if bearing_degrees is None:
        return "—"
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    idx = int(((bearing_degrees + 11.25) % 360) / 22.5)
    return dirs[idx]


@app.route("/mlb/stadium/<slug>")
def mlb_stadium(slug):
    """Per-ballpark evergreen weather guide."""
    entry = STADIUM_BY_SLUG.get(slug)
    if not entry:
        abort(404)
    park_name, content = entry
    park = PARK_METADATA.get(park_name)
    if not park:
        abort(404)
    cf_direction = _cf_direction_label(park.get("cf_bearing_degrees"))
    # Look up today/tomorrow's game at this park so the page can show the
    # actual live forecast, not just a "go to /mlb" link. Users landing
    # from search for "Wrigley Field weather" get the forecast right here.
    next_game, next_date, next_when = _find_next_mlb_game_at_park(park_name)
    return render_template(
        "mlb/stadium.html",
        park_name=park_name,
        park=park,
        content=content,
        cf_direction=cf_direction,
        next_game=next_game,
        next_date=next_date,
        next_when=next_when,
        canonical_path=f"/mlb/stadium/{slug}",
    )


def _park_slug_for_team(team_name):
    """Look up stadium slug given a team name by scanning STADIUM_CONTENT."""
    for name, c in STADIUM_CONTENT.items():
        pm = PARK_METADATA.get(name, {})
        if pm.get("team") == team_name:
            return c["slug"]
    return None


def _find_next_mlb_game_for_team(team_name):
    """Return (game_dict, date_str, when_label) for today's or tomorrow's
    game featuring this team, or (None, None, None). Used on team pages to
    show today's forecast inline instead of just a link."""
    today = _eastern_today()
    tomorrow = _eastern_tomorrow()
    for date_str, label in [(today, "Today"), (tomorrow, "Tomorrow")]:
        slate, _ = get_slate(date_str, allow_build=False)
        if not slate:
            continue
        for g in slate:
            if g.get("home_name") == team_name or g.get("away_name") == team_name:
                return g, date_str, label
    return None, None, None


def _find_next_mlb_game_at_park(park_name):
    """Return (game_dict, date_str, when_label) for today's or tomorrow's
    game at this park. Used on stadium pages."""
    today = _eastern_today()
    tomorrow = _eastern_tomorrow()
    for date_str, label in [(today, "Today"), (tomorrow, "Tomorrow")]:
        slate, _ = get_slate(date_str, allow_build=False)
        if not slate:
            continue
        for g in slate:
            if g.get("venue") == park_name:
                return g, date_str, label
    return None, None, None


@app.route("/mlb/team/<slug>")
def mlb_team(slug):
    """Per-team evergreen weather playbook. Cross-links to the team's
    stadium page and to division-rival pages so the SEO graph is dense
    with natural internal links."""
    entry = TEAM_BY_SLUG.get(slug)
    if not entry:
        abort(404)
    team_name, content = entry
    park = PARK_METADATA.get(content["home_park"])
    if not park:
        abort(404)
    home_park_slug = STADIUM_CONTENT[content["home_park"]]["slug"]
    division = TEAM_TO_DIVISION.get(team_name, "")

    # Build division-rival cross-links (skip self)
    rivals = []
    for rival_team in DIVISIONS.get(division, []):
        if rival_team == team_name:
            continue
        rival_content = TEAM_CONTENT.get(rival_team)
        rival_park_slug = _park_slug_for_team(rival_team)
        if not rival_content or not rival_park_slug:
            continue
        rivals.append({
            "team_name": rival_team,
            "team_slug": rival_content["slug"],
            "park_name": rival_content["home_park"],
            "park_slug": rival_park_slug,
        })

    # Look up today/tomorrow's game featuring this team so the page can
    # show the actual forecast inline. This is the whole point of the SEO
    # pages: deliver the forecast to the searcher, then funnel back to /mlb.
    next_game, next_date, next_when = _find_next_mlb_game_for_team(team_name)
    return render_template(
        "mlb/team.html",
        team_name=team_name,
        content=content,
        park=park,
        home_park_slug=home_park_slug,
        division=division,
        division_rivals=rivals,
        next_game=next_game,
        next_date=next_date,
        next_when=next_when,
        canonical_path=f"/mlb/team/{slug}",
    )


# ===== World Cup 2026 (retired 2026-07-18) =====
# Routes removed after the tournament wrapped. Module imports (worldcup.cache,
# worldcup.schedule, worldcup.storage) are still at the top of this file
# because worldcup/_macros.html is imported by MLS and Premier League slate
# templates — removing those imports would break MLS/EPL. If we later want to
# fully retire the worldcup/ module, we'd need to lift the macros to a
# shared location first.
#
# 410 Gone handlers (added 2026-07-22): Google Search Console still shows the
# retired /worldcup URLs as "Discovered - currently not indexed". Returning 410
# (instead of 404, which is what an unrouted path returns by default) tells
# search engines these URLs are permanently gone, which speeds up removal from
# the index. 404 says "not found right now, keep trying"; 410 says "gone, stop
# asking". Catches /worldcup, /worldcup/<date>, /worldcup/<date>/<slug>.

@app.route("/worldcup")
@app.route("/worldcup/<path:subpath>")
def worldcup_gone(subpath=None):
    return (
        "The 2026 FIFA World Cup coverage has been retired.",
        410,
        {"Content-Type": "text/plain; charset=utf-8"},
    )


# ── Cloudflare Worker debug endpoint ────────────────────────────────
# Deliberately returns HTTP 502 so we can verify the Cloudflare Worker
# is intercepting 5xx origin responses and serving the maintenance page.
# Not linked from anywhere on the site; only usable by visiting the URL
# directly. If the Worker is configured correctly, visiting
# /__cf-test-502 should show the maintenance page (503), NOT this 502.
# Header X-Robots-Tag prevents accidental indexing.
@app.route("/__cf-test-502")
def cf_test_502():
    return (
        "Simulated 502 for Cloudflare Worker interception test. "
        "If you see this raw text, the Worker did NOT intercept. "
        "If you see the maintenance page instead, the Worker works.",
        502,
        {
            "Content-Type": "text/plain; charset=utf-8",
            "X-Robots-Tag": "noindex, nofollow",
        },
    )


# ===== Tennis Grand Slams =====
#
# Tennis is a SEO-focused, automated-only product. Card auto-shows during
# Slams (~14 days each) and hides between. No manual writeups by design
# per Kevin's scoping: this is a coverage play, not a commentary play.

def _today_local_for_venue(venue_meta):
    """Compute today's date in the venue's local timezone. Used by the
    tennis template to decide which day's hourly to auto-expand. Falls
    back to UTC date if venue/timezone missing."""
    try:
        tz = ZoneInfo((venue_meta or {}).get("timezone") or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date()


@app.route("/tennis")
def tennis_root():
    """Active Grand Slam slate. Shows whichever Slam is in window now.
    If no Slam active, render an upcoming-Slam placeholder so the URL
    still resolves cleanly (helpful for SEO and any sport-nav links)."""
    slam_meta = active_slam()
    if slam_meta is None:
        upcoming = next_slam()
        return render_template(
            "tennis/slate.html",
            slam=None, upcoming=upcoming, meta=None,
            today_local=_today_local_for_venue((upcoming or {}).get("venue")),
            canonical_path="/tennis",
        )
    slam, meta = get_active_slam_slate()
    display_slam = slam or slam_meta
    return render_template(
        "tennis/slate.html",
        slam=display_slam, upcoming=None, meta=meta,
        today_local=_today_local_for_venue(display_slam.get("venue")),
        canonical_path="/tennis",
    )


@app.route("/tennis/<slam_id>/<date_str>")
def tennis_slam_day(slam_id, date_str):
    """Per-day Slam detail page. SEO long-tail target — each Slam has ~14
    days × 4 Slams/year = ~56 indexable URLs annually for queries like
    'wimbledon weather july 4' or 'us open weather day 5'."""
    if not _valid_date_str(date_str):
        abort(404)
    slam_meta = get_slam_by_id(slam_id)
    if slam_meta is None:
        abort(404)

    # Pull the live slam (with weather attached) and find the requested day
    slam, meta = get_slam_slate_by_id(slam_id)
    display_slam = slam or slam_meta
    target_date = datetime.strptime(date_str, "%Y-%m-%d").date()

    day = None
    for d in (display_slam.get("days") or []):
        if d.get("date_local") == target_date:
            day = d
            break
    if day is None:
        abort(404)

    # ESPN match schedule for this day. Never raises; empty on failure.
    raw_matches = tennis_matches_for_day(slam_id, target_date)
    tz = display_slam["venue"]["timezone"]
    matches = [{**m, "local_time": tennis_local_time(m.get("start_iso", ""), tz)} for m in raw_matches]

    # Pure-weather summary (no game-impact speculation — tennis brand
    # discipline mirrors cfb/analysis.py)
    summary = tennis_daily_summary(day, display_slam["venue"])

    brand = get_site_brand(request.host)
    return render_template(
        "tennis/day.html",
        slam=display_slam,
        day=day,
        matches=matches,
        summary=summary,
        site_url=brand["site_url"],
        canonical_path=f"/tennis/{slam_id}/{date_str}",
    )


@app.route("/tennis/<slam_id>")
def tennis_slam(slam_id):
    """Per-Slam permanent URL (e.g. /tennis/wimbledon). Always resolves,
    even when the Slam isn't currently active. Google can index these as
    evergreen SEO pages year-round; users land on a forecast during the
    tournament and a 'starts <date>' page in the off-window."""
    slam_meta = get_slam_by_id(slam_id)
    if slam_meta is None:
        abort(404)
    slam, meta = get_slam_slate_by_id(slam_id)
    display_slam = slam or slam_meta
    return render_template(
        "tennis/slate.html",
        slam=display_slam,
        upcoming=None if slam else slam_meta,
        meta=meta,
        today_local=_today_local_for_venue(display_slam.get("venue")),
        canonical_path=f"/tennis/{slam_id}",
    )


# ===== NFL + NCAAF stubs (live forecasts coming when season starts) =====

NFL_KICKOFF_2026   = datetime(2026, 9, 10).date()   # Thursday night opener
NCAAF_KICKOFF_2026 = datetime(2026, 8, 29).date()    # Week 1 Saturday


def _precip_label(fc: dict) -> str:
    """'Rain' / 'Snow' / 'Mix' / 'Ice' for a forecast's precip chance.

    Follows the NWS wording via api.precip_type_from (it already does the
    temperature fallback for vague text: <=28F snow, 28-33F mix). One fix:
    that function counts "showers" as a rain word, so "Snow Showers" came
    out as a mix; snow with no actual rain/sleet word is snow."""
    try:
        sf = (fc.get("short_forecast") or "")
        kind = msw_api.precip_type_from(sf, fc.get("temp"), fc.get("precip_pct"))
        low = sf.lower()
        if kind == "mix" and "snow" in low and "rain" not in low and "sleet" not in low:
            kind = "snow"
        return {"snow": "Snow", "mix": "Mix", "freezing": "Ice"}.get(kind, "Rain")
    except Exception:
        return "Rain"


def _nfl_to_wc_shape(g: dict) -> dict:
    """Alias NFL game fields to match worldcup's expected shape so we can
    reuse the wc_cheat_card / wc_summary_panel / wc_hourly_table macros —
    the same MLB-style visual treatment Kevin approved for MLS.

    Wc macros read: away.logo, away.abbreviation, away.short_name,
    venue (str), venue_meta (dict), kickoff_eastern (datetime),
    kickoff_utc_dt, hourly[i].hour_eastern.
    """
    out = dict(g)
    venue = g.get("venue") or {}
    out["venue_meta"] = venue
    out["venue"] = venue.get("name", "")
    ko = g.get("kickoff_utc")
    if ko is not None:
        out["kickoff_utc_dt"] = ko
        out["kickoff_eastern"] = ko.astimezone(EASTERN_TZ)
    for side in ("home", "away"):
        t = dict(g.get(side) or {})
        if "logo_url" in t and "logo" not in t:
            t["logo"] = t["logo_url"]
        if "abbrev" in t and "abbreviation" not in t:
            t["abbreviation"] = t["abbrev"]
        if "short" in t and "short_name" not in t:
            t["short_name"] = t["short"]
        out[side] = t
    def _enrich_periods(periods):
        result = []
        for h in (periods or []):
            h2 = dict(h)
            if "hour_eastern" not in h2 or not h2["hour_eastern"]:
                # Prefer pre-computed label; else format ISO start_time as 12-hr ET
                label = h.get("local_hour_label")
                if not label and h.get("start_time"):
                    try:
                        from datetime import datetime as _dt
                        dt = _dt.fromisoformat(h["start_time"].replace("Z", "+00:00"))
                        label = dt.astimezone(EASTERN_TZ).strftime("%-I %p").lstrip("0")
                    except Exception:
                        label = (h.get("start_time") or "")[11:16]
                h2["hour_eastern"] = label
            result.append(h2)
        return result

    out["hourly"] = _enrich_periods(g.get("hourly"))
    # Rain vs snow label for the cards (2026-12-05, Kevin: Denver said "Rain
    # 54%" when NWS said "Chance Light Snow"). Copy the dict so the cached
    # forecast (also served to /api/v1) is never mutated.
    if isinstance(out.get("forecast"), dict):
        out["forecast"] = dict(out["forecast"])
        out["forecast"]["precip_label"] = _precip_label(out["forecast"])
    # Also enrich HRRR periods so the slate HRRR toggle shows 12-hr ET times
    if g.get("hrrr_hourly"):
        out["hrrr_hourly"] = _enrich_periods(g.get("hrrr_hourly"))
    return out


def _nfl_week_number(games):
    """Regular-season week number for a slate (2026-12-03).

    The Odds API schedule carries no week, so the dateline only ever said
    "Regular Season". Week 1 starts the Tuesday after Labor Day (2026: Sept 8,
    so Thu Dec 3 is Week 13, matching the league). Uses the earliest game, so
    a Monday slate that only holds MNF still reads as that week. Returns None
    outside weeks 1-18 (preseason, playoffs) so nothing wrong is shown."""
    try:
        days = [datetime.strptime(g.get("kickoff_date_eastern"), "%Y-%m-%d").date()
                for g in (games or []) if g.get("kickoff_date_eastern")]
        if not days:
            return None
        d = min(days)
        season = d.year if d.month >= 3 else d.year - 1
        sept1 = datetime(season, 9, 1).date()
        labor_day = sept1 + timedelta(days=(0 - sept1.weekday()) % 7)
        wk = (d - (labor_day + timedelta(days=1))).days // 7 + 1
        return wk if 1 <= wk <= 18 else None
    except Exception:
        return None


def _nfl_forecasts_updated_label(meta):
    """'2:15 PM ET' (or 'Wed 2:15 PM ET' if not today) for the automated
    forecast refresh. Deliberately about the AUTOMATED data only; Kevin's
    written notes are not re-stamped by this (Kevin, 2026-12-03)."""
    try:
        built = (meta or {}).get("built_at_utc")
        if not built:
            return None
        et = built.astimezone(EASTERN_TZ)
        if et.date() == datetime.now(EASTERN_TZ).date():
            return et.strftime("%-I:%M %p ET")
        return et.strftime("%a %-I:%M %p ET")
    except Exception:
        return None


@app.route("/nfl")
def nfl_root():
    """NFL slate — preseason through Super Bowl. Empty state shows
    "Preseason begins August 7" copy until games appear in the window.
    Uses MLB-style layout: cheat cards → writeup section → per-game blocks
    with summary panel + hourly table side-by-side."""
    games, meta = get_nfl_slate(allow_build=True)

    # "Next week" tab (2026-11-23): Saturday-Monday the cache also holds
    # next week's games (see nfl/slate.py). /nfl?week=next shows them with
    # the same layout. Outside that window, or with nothing to show, the
    # param just redirects to /nfl so stale links land somewhere useful.
    from nfl.cache import get_nfl_next_week
    next_raw = get_nfl_next_week()
    want_next = request.args.get("week") == "next"
    if want_next and not next_raw:
        return redirect("/nfl", code=302)
    src = next_raw if want_next else games

    shaped = []
    if src:
        nfl_attach_writeups(src)
        for g in src:
            wc = _nfl_to_wc_shape(g)
            wc["url_path"] = f"/nfl/{g.get('kickoff_date_eastern')}/{g.get('slug')}"
            shaped.append(wc)

    html = render_template(
        "nfl/slate.html",
        games=shaped,
        total_games=len(shaped),
        meta=meta,
        canonical_path="/nfl",
        has_next_week=bool(next_raw),
        showing_next_week=want_next,
        nfl_week=_nfl_week_number(src),
        forecasts_updated=_nfl_forecasts_updated_label(meta),
    )
    resp = Response(html, mimetype="text/html")
    if want_next:
        # A short-lived view of /nfl; the game pages carry the SEO.
        resp.headers["X-Robots-Tag"] = "noindex, follow"
    return resp


@app.route("/nfl/<date_str>/<slug>")
def nfl_game(date_str, slug):
    """Per-game NFL detail page with schema.org SportsEvent + hourly forecast
    + meteorologist analysis. Dome venues render an indoor notice instead
    of a forecast. Retractable venues default to Closed with a toggle to Open."""
    # _valid_date_str caps at +7 days; next-week preview games (Saturday-
    # Monday) can be up to ~9 days out, so let those through when the
    # cache actually has the game.
    game_raw = None
    if _valid_date_str(date_str):
        game_raw = find_nfl_game(date_str, slug)
    elif __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}", date_str or ""):
        try:
            from nfl.cache import get_nfl_next_week
            game_raw = next((g for g in get_nfl_next_week()
                             if g.get("kickoff_date_eastern") == date_str
                             and g.get("slug") == slug), None)
        except Exception:
            game_raw = None
    if not game_raw:
        return _finished_game_response(date_str, "/nfl")
    game = _nfl_to_wc_shape(game_raw)

    kickoff = game.get("kickoff_utc")
    if kickoff:
        game["kickoff_end_utc"] = kickoff + timedelta(hours=4)

    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        pretty_date = d.strftime("%A, %B %-d")
    except ValueError:
        pretty_date = date_str

    try:
        analysis = nfl_generate_analysis(game)
    except Exception as e:
        print(f"[nfl.game] analysis failed for {date_str}/{slug}: {e}", flush=True)
        analysis = None

    # HRRR high-res overlay — 3 km CONUS, includes wind gusts NWS smooths out.
    # Fail-soft: if HRRR is unavailable (dome venue skips lat/lon, API down,
    # beyond the ~48h HRRR horizon) the template's `{% if hrrr_hourly %}`
    # simply hides the toggle. Skipped entirely for dome venues.
    hrrr_hourly = []
    venue = game.get("venue_meta") or {}
    roof = (venue.get("roof_type") or "").lower()
    if roof != "fixed_dome":
        lat, lon = venue.get("lat"), venue.get("lon")
        kickoff = game.get("kickoff_utc")
        if lat is not None and lon is not None and kickoff is not None:
            try:
                hrrr_periods = get_hrrr_periods(lat, lon)
                if hrrr_periods:
                    hrrr_hourly = nfl_hourly_window(hrrr_periods, kickoff)
            except Exception as e:
                print(f"[nfl.game] HRRR fetch failed for {date_str}/{slug}: {e}", flush=True)

    brand = get_site_brand(request.host)
    return render_template(
        "nfl/game.html",
        game=game,
        analysis=analysis,
        hrrr_hourly=hrrr_hourly,
        date_str=date_str,
        pretty_date=pretty_date,
        site_url=brand["site_url"],
        canonical_path=f"/nfl/{date_str}/{slug}",
    )


# ===== NFL stadium landing pages =====

def _find_next_nfl_game_at_venue(stadium_name):
    """Return (game_dict, date_str, when_label) for today's or tomorrow's
    NFL game at this stadium. Used on NFL stadium pages to surface the
    forecast inline. Returns (None, None, None) during offseason."""
    try:
        games, _ = get_nfl_slate(allow_build=False)
    except Exception:
        return None, None, None
    if not games:
        return None, None, None
    today = _eastern_today()
    tomorrow = _eastern_tomorrow()
    for date_label, label in [(today, "Today"), (tomorrow, "Tomorrow")]:
        for g in games:
            venue_meta = g.get("venue_meta") or {}
            if venue_meta.get("name") == stadium_name and g.get("kickoff_date_eastern") == date_label:
                return g, date_label, label
    return None, None, None


@app.route("/nfl/stadium/<slug>")
def nfl_stadium(slug):
    """Per-NFL-stadium evergreen weather guide."""
    entry = STADIUM_BY_SLUG_NFL.get(slug)
    if not entry:
        abort(404)
    stadium_name, content = entry
    # Look up the stadium dict from NFL_TEAMS (any team that plays there
    # will do — MetLife and SoFi are shared but the stadium data is the
    # same for both).
    stadium = None
    for t in NFL_TEAMS.values():
        if t.get("stadium", {}).get("name") == stadium_name:
            stadium = t["stadium"]
            break
    if not stadium:
        abort(404)
    next_game, next_date, next_when = _find_next_nfl_game_at_venue(stadium_name)
    return render_template(
        "nfl/stadium.html",
        stadium_name=stadium_name,
        stadium=stadium,
        content=content,
        next_game=next_game,
        next_date=next_date,
        next_when=next_when,
        canonical_path=f"/nfl/stadium/{slug}",
    )


# ===== NFL team landing pages =====

@app.route("/nfl/team/<slug>")
def nfl_team_page(slug):
    entry = TEAM_BY_SLUG_NFL.get(slug)
    if not entry:
        abort(404)
    team_name, content = entry
    # Look up NFL_TEAMS row
    team_data = None
    for t in NFL_TEAMS.values():
        if t.get("name") == team_name:
            team_data = t
            break
    if not team_data:
        abort(404)
    stadium = team_data.get("stadium", {})
    division = TEAM_TO_DIVISION_NFL.get(team_name, "")
    facts = [
        ("Home stadium", content["home_stadium"]),
        ("City", stadium.get("city", "")),
        ("Roof", {"open": "Open-air", "retractable": "Retractable",
                  "fixed_dome": "Fixed dome", "fixed_canopy": "Fixed canopy"}
                 .get(stadium.get("roof_type"), "Open-air")),
        ("Division", division),
    ]
    sections = [
        ("Home advantage", content["home_advantage"]),
        ("Division road environments", content["road_challenges"]),
        ("For DFS and bettors", content["betting_angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="NFL Team Weather Playbook",
        back_url="/nfl", back_label="NFL Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/nfl",
        cta_label=f"See today's {team_name} game forecast",
        breadcrumb_hub_url="/nfl",
        breadcrumb_hub_label="NFL Weather",
        breadcrumb_entity=team_name,
        canonical_path=f"/nfl/team/{slug}",
    )


# ===== NASCAR track landing pages =====

@app.route("/nascar/track/<slug>")
def nascar_track_page(slug):
    entry = TRACK_BY_SLUG.get(slug)
    if not entry:
        abort(404)
    track_name, content = entry
    track_data = NASCAR_TRACKS.get(track_name, {})
    facts = [
        ("Length", f"{track_data.get('length_miles', '?')} mi"),
        ("City", track_data.get("city", "")),
        ("Track type", track_data.get("track_type", "").replace("_", " ").title()),
    ]
    sections = [
        ("Overview", content["context"]),
        ("Weather angle", content["weather_angle"]),
        ("For DFS and bettors", content["betting_angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="NASCAR Track Weather Guide",
        back_url="/nascar", back_label="NASCAR Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/nascar",
        cta_label="See this weekend's Cup race weather forecast",
        breadcrumb_hub_url="/nascar",
        breadcrumb_hub_label="NASCAR Weather",
        breadcrumb_entity=track_name,
        canonical_path=f"/nascar/track/{slug}",
    )


# ===== PGA course landing pages =====

@app.route("/golf/course/<slug>")
def golf_course_page(slug):
    entry = COURSE_BY_SLUG.get(slug)
    if not entry:
        abort(404)
    course_name, content = entry
    course_data = PGA_COURSES.get(course_name, {})
    facts = [
        ("Location", course_data.get("city", "")),
        ("Country", course_data.get("country", "")),
    ]
    sections = [
        ("Overview", content["intro"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="PGA Tour Course Weather Guide",
        back_url="/golf", back_label="PGA Tour Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/golf",
        cta_label="See this week's PGA Tour weather forecast",
        breadcrumb_hub_url="/golf",
        breadcrumb_hub_label="PGA Tour Weather",
        breadcrumb_entity=course_name,
        canonical_path=f"/golf/course/{slug}",
    )


# ===== NCAAF stadium landing pages =====

@app.route("/ncaaf/stadium/<slug>")
def ncaaf_stadium_page(slug):
    """CFB stadium weather guide.

    Expanded 2026-09-02 from 25 hand-written stadiums to all 134 FBS
    venues. The other 109 are NOT filled with written copy — see
    cfb/stadium_facts.py for why. Their content is generated from the
    verified field bearing, roof state and location, so every sentence is
    a measured fact or a geometric consequence of one. Hand-written copy
    is still used wherever it exists, and existing slugs are preserved so
    no indexed URL changes.
    """
    entry = CFB_STADIUM_SLUG_MAP.get(slug)
    if not entry:
        abort(404)

    stadium_data = entry["stadium"] or {}
    stadium_name = entry["name"]
    hw = entry["hand_written"]

    facts = cfb_build_facts(stadium_data, entry["team"])
    sections = cfb_build_sections(stadium_data, stadium_name, hw)
    wind_rows = cfb_wind_reading_rows(stadium_data.get("field_bearing_degrees")) \
        if (stadium_data.get("roof") or "") != "fixed_dome" else []

    title = (hw or {}).get("headline") or \
        f"{stadium_name} Weather: {entry['team_short']} Home Game Forecasts"

    # What the visitor actually came for.
    #
    # Someone landing here from a search wants the forecast, not the field
    # geometry. Two sources, in order of usefulness:
    #
    #   1. The live slate — has a real forecast, but only covers ~7 days,
    #      so it is empty for most stadiums most of the year.
    #   2. The season schedule — covers the whole year and is already
    #      disk-cached for the slate builder, so it costs nothing extra.
    #      Gives a date and opponent but NO forecast, deliberately: a
    #      forecast six weeks out would be worse than none.
    #
    # Without this the page ranks, someone clicks, and there is nothing
    # they came for.
    next_game, next_when, upcoming = None, None, None
    try:
        games, _ = get_cfb_slate(allow_build=False)
        want_lat = stadium_data.get("lat")
        want_lon = stadium_data.get("lon")
        for g in (games or []):
            v = g.get("venue") or {}
            # Match on COORDINATES, not on stadium name.
            #
            # Four schools share the name "Memorial Stadium" (Lincoln NE,
            # Champaign IL, Clemson SC, Bloomington IN). Matching on name
            # alone put "UAB at Illinois" on Indiana's page — the same
            # collision that produced wrong field bearings, reintroduced
            # here. Coordinates are unique per venue and also handle
            # neutral-site games correctly, which a home-team match would
            # not.
            v_lat, v_lon = v.get("lat"), v.get("lon")
            same_place = (
                want_lat is not None and want_lon is not None
                and v_lat is not None and v_lon is not None
                and abs(float(v_lat) - float(want_lat)) < 0.01
                and abs(float(v_lon) - float(want_lon)) < 0.01
            )
            if same_place:
                next_game = {
                    "matchup": f"{(g.get('away') or {}).get('short','')} at "
                               f"{(g.get('home') or {}).get('short','')}",
                    "venue": stadium_name,
                    "time_str": g.get("kickoff_eastern_str"),
                    "forecast": g.get("forecast"),
                    "url": g.get("url_path") or "/ncaaf",
                }
                next_when = g.get("kickoff_date_eastern")
                break
    except Exception:
        pass

    if not next_game:
        try:
            upcoming = cfb_next_home_game(entry["team"])
        except Exception:
            upcoming = None

    return render_template(
        "_shared/landing.html",
        kicker="NCAAF Stadium Weather Guide",
        back_url="/ncaaf", back_label="NCAAF Weather",
        title=title,
        facts=facts, sections=sections, wind_rows=wind_rows,
        next_game=next_game, next_when=next_when,
        upcoming=upcoming, upcoming_team=entry["team_short"],
        cta_url="/ncaaf",
        cta_label=(f"See the forecast for {entry['team_short']}'s next home game"
                   if upcoming else "See this weekend's CFB weather forecast"),
        breadcrumb_hub_url="/ncaaf",
        breadcrumb_hub_label="NCAAF Weather",
        breadcrumb_entity=stadium_name,
        canonical_path=f"/ncaaf/stadium/{slug}",
    )


# ===== MLS stadium + team landing pages =====

@app.route("/mls/team/<slug>")
def mls_team_page(slug):
    entry = TEAM_BY_SLUG_MLS.get(slug)
    if not entry:
        abort(404)
    team_name, content = entry
    team_data = None
    for t in MLS_TEAMS.values():
        if t.get("name") == team_name:
            team_data = t
            break
    if not team_data:
        abort(404)
    stadium = team_data.get("stadium", {})
    conf = TEAM_TO_CONF_MLS.get(team_name, "")
    facts = [
        ("Home stadium", content["stadium"]),
        ("City", stadium.get("city", "")),
        ("Roof", {"open": "Open-air", "retractable": "Retractable",
                  "fixed_dome": "Fixed dome", "fixed_roof": "Fixed roof"}
                 .get(stadium.get("roof_type"), "Open-air")),
        ("Conference", conf),
    ]
    sections = [
        ("Home advantage", content["home"]),
        ("Road environments", content["road"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="MLS Team Weather Playbook",
        back_url="/mls", back_label="MLS Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/mls",
        cta_label=f"See today's {team_name} match forecast",
        breadcrumb_hub_url="/mls",
        breadcrumb_hub_label="MLS Weather",
        breadcrumb_entity=team_name,
        canonical_path=f"/mls/team/{slug}",
    )


@app.route("/mls/stadium/<slug>")
def mls_stadium_page(slug):
    entry = STADIUM_BY_SLUG_MLS.get(slug)
    if not entry:
        abort(404)
    stadium_name, content = entry
    stadium_data = {}
    for t in MLS_TEAMS.values():
        s = t.get("stadium", {})
        if s.get("name") == stadium_name:
            stadium_data = s
            break
    facts = [
        ("Team", content["team"]),
        ("City", stadium_data.get("city", "")),
        ("Roof", {"open": "Open-air", "retractable": "Retractable",
                  "fixed_dome": "Fixed dome", "fixed_roof": "Fixed roof"}
                 .get(stadium_data.get("roof_type"), "Open-air")),
    ]
    sections = [
        ("Overview", content["climate"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="MLS Stadium Weather Guide",
        back_url="/mls", back_label="MLS Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/mls",
        cta_label="See this week's MLS forecast",
        breadcrumb_hub_url="/mls",
        breadcrumb_hub_label="MLS Weather",
        breadcrumb_entity=stadium_name,
        canonical_path=f"/mls/stadium/{slug}",
    )


# ===== Tennis Grand Slam venue landing pages =====

@app.route("/tennis/venue/<slug>")
def tennis_venue_page(slug):
    entry = VENUE_BY_SLUG_TENNIS.get(slug)
    if not entry:
        abort(404)
    slam_key, content = entry
    facts = [
        ("Venue", content["name"]),
        ("Location", content["location"]),
        ("Tournament", content["tournament"]),
        ("Window", content["window"]),
    ]
    sections = [
        ("Climate", content["climate"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="Grand Slam Venue Weather Guide",
        byline_audience="sports fans and bettors",
        back_url="/tennis", back_label="Tennis Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/tennis",
        cta_label=f"See today's {content['tournament']} matches forecast",
        breadcrumb_hub_url="/tennis",
        breadcrumb_hub_label="Tennis Weather",
        breadcrumb_entity=content["name"],
        canonical_path=f"/tennis/venue/{slug}",
    )


# ===== Premier League team + stadium landing pages =====

@app.route("/ucl")
@app.route("/championsleague")
def ucl_root():
    """Champions League slate hub.

    Grouped by the VENUE's local date, not a single league timezone the way
    /prem groups by UK time. The league phase spans Europe/Lisbon through
    Asia/Baku, so a 21:00 kickoff in Portugal and a 21:00 kickoff in
    Azerbaijan are four hours apart in real time but belong on the same
    matchday. Grouping on venue-local date keeps them together.
    """
    matches, meta = get_ucl_slate(allow_build=True)
    ucl_attach_writeups(matches)

    # Reference "today" is Central European time — where most of the
    # competition actually plays.
    cet_today = datetime.now(ZoneInfo("Europe/Brussels")).date()
    grouped: dict[str, list[dict]] = {}
    for m in matches:
        d = m.get("date_local")
        if not d:
            continue
        grouped.setdefault(d, []).append(m)

    days_data = []
    for date_str in sorted(grouped.keys()):
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        day_matches = sorted(grouped[date_str], key=lambda m: m.get("kickoff_utc"))
        days_data.append({
            "date_str":    date_str,
            "pretty_date": d.strftime("%A, %B %-d"),
            "is_today":    (d == cet_today),
            "is_tomorrow": (d == cet_today + timedelta(days=1)),
            "matches":     day_matches,
            "slate":       day_matches,
            "match_count": len(day_matches),
        })

    return render_template(
        "ucl/slate.html",
        days_data=days_data,
        showing_multiple=(len(days_data) > 1),
        total_matches=len(matches),
        meta=meta,
        canonical_path="/ucl",
    )


@app.route("/prem")
def prem_root():
    """Premier League slate hub. Groups matches by venue-local date (UK) and
    shows cheat cards per match with WeatherAPI-only weather (no NWS since
    the UK sits outside NWS coverage, no HRRR since UK is outside CONUS).
    Off-season (May–August) returns an empty slate; template renders a
    'season resumes' message.
    """
    matches, meta = get_prem_slate(allow_build=True)
    prem_attach_writeups(matches)

    # Group matches by their UK-local date (date_local field is YYYY-MM-DD).
    uk_today = datetime.now(ZoneInfo("Europe/London")).date()
    grouped: dict[str, list[dict]] = {}
    for m in matches:
        d = m.get("date_local")
        if not d:
            continue
        grouped.setdefault(d, []).append(m)

    days_data = []
    for date_str in sorted(grouped.keys()):
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        days_data.append({
            "date_str":    date_str,
            "pretty_date": d.strftime("%A, %B %-d"),
            "is_today":    (d == uk_today),
            "is_tomorrow": (d == uk_today + timedelta(days=1)),
            "matches":     grouped[date_str],
            "slate":       grouped[date_str],
            "match_count": len(grouped[date_str]),
        })

    return render_template(
        "prem/slate.html",
        days_data=days_data,
        showing_multiple=(len(days_data) > 1),
        total_matches=len(matches),
        meta=meta,
        canonical_path="/prem",
    )


@app.route("/prem/guides")
def prem_hub():
    """Team + stadium landing-page index. Kept live so the /prem/team/<slug>
    and /prem/stadium/<slug> pages have a hub to link back to for internal
    linking / SEO. The main /prem is now the live match slate."""
    teams = [(name, c) for name, c in sorted(TEAM_CONTENT_PREM.items())]
    stadiums = [(name, c) for name, c in sorted(STADIUM_CONTENT_PREM.items())]
    return render_template("prem_hub.html", teams=teams, stadiums=stadiums,
                           canonical_path="/prem/guides")


@app.route("/prem/<date_str>/<slug>")
def prem_match(date_str, slug):
    """Per-match Premier League detail page with schema.org SportsEvent +
    hourly forecast around kickoff. UK-local dates."""
    if not _valid_date_str(date_str):
        return _finished_game_response(date_str, "/prem")
    match = find_prem_match(date_str, slug)
    if not match:
        return _finished_game_response(date_str, "/prem")

    # Schema.org end time: 3h after kickoff covers 90-min match + halftime +
    # injury time + a buffer.
    kickoff = match.get("kickoff_utc")
    if kickoff:
        match["kickoff_end_utc"] = kickoff + timedelta(hours=3)

    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        pretty_date = d.strftime("%A, %B %-d")
    except ValueError:
        pretty_date = date_str

    brand = get_site_brand(request.host)
    return render_template(
        "prem/match.html",
        match=match,
        date_str=date_str,
        pretty_date=pretty_date,
        site_url=brand["site_url"],
        canonical_path=f"/prem/{date_str}/{slug}",
    )


@app.route("/ipl")
def ipl_hub():
    """Simple index hub for IPL landing pages."""
    teams = [(name, c) for name, c in sorted(TEAM_CONTENT_IPL.items())]
    grounds = [(name, c) for name, c in sorted(GROUND_CONTENT_IPL.items())]
    return render_template("ipl_hub.html", teams=teams, grounds=grounds,
                           canonical_path="/ipl")


@app.route("/prem/team/<slug>")
def prem_team_page(slug):
    entry = TEAM_BY_SLUG_PREM.get(slug)
    if not entry:
        abort(404)
    team_name, content = entry
    facts = [
        ("Home stadium", content["stadium"]),
        ("City", content["city"]),
        ("Capacity", f"{content['capacity']:,}"),
    ]
    sections = [
        ("Home advantage", content["home"]),
        ("Road environments", content["road"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="Premier League Club Weather Playbook",
        byline_audience="sports fans and bettors",
        back_url="/prem", back_label="Premier League Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/prem",
        cta_label=f"See {team_name}'s next match forecast",
        breadcrumb_hub_url="/prem",
        breadcrumb_hub_label="Premier League Weather",
        breadcrumb_entity=team_name,
        canonical_path=f"/prem/team/{slug}",
    )


@app.route("/prem/stadium/<slug>")
def prem_stadium_page(slug):
    entry = STADIUM_BY_SLUG_PREM.get(slug)
    if not entry:
        abort(404)
    stadium_name, content = entry
    facts = [
        ("Home club", content["team"]),
        ("City", content["city"]),
        ("Capacity", f"{content['capacity']:,}"),
    ]
    sections = [
        ("Overview", content["overview"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="Premier League Stadium Weather Guide",
        byline_audience="sports fans and bettors",
        back_url="/prem", back_label="Premier League Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/prem",
        cta_label="See this week's Premier League forecast",
        breadcrumb_hub_url="/prem",
        breadcrumb_hub_label="Premier League Weather",
        breadcrumb_entity=stadium_name,
        canonical_path=f"/prem/stadium/{slug}",
    )


# ===== IPL team + ground landing pages =====

@app.route("/ipl/team/<slug>")
def ipl_team_page(slug):
    entry = TEAM_BY_SLUG_IPL.get(slug)
    if not entry:
        abort(404)
    team_name, content = entry
    facts = [
        ("Home ground", content["ground"]),
        ("City", content["city"]),
        ("Abbrev", content["abbrev"]),
        ("Capacity", f"{content['capacity']:,}"),
    ]
    sections = [
        ("Home advantage", content["home"]),
        ("Road environments", content["road"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="IPL Franchise Weather Playbook",
        byline_audience="sports fans and bettors",
        back_url="/ipl", back_label="IPL Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/ipl",
        cta_label=f"See {team_name}'s next match forecast",
        breadcrumb_hub_url="/ipl",
        breadcrumb_hub_label="IPL Weather",
        breadcrumb_entity=team_name,
        canonical_path=f"/ipl/team/{slug}",
    )


@app.route("/ipl/ground/<slug>")
def ipl_ground_page(slug):
    entry = GROUND_BY_SLUG_IPL.get(slug)
    if not entry:
        abort(404)
    ground_name, content = entry
    facts = [
        ("Home franchise", content["team"]),
        ("City", content["city"]),
        ("Capacity", f"{content['capacity']:,}"),
    ]
    sections = [
        ("Overview", content["overview"]),
        ("Weather angle", content["angle"]),
    ]
    return render_template(
        "_shared/landing.html",
        kicker="IPL Ground Weather Guide",
        byline_audience="sports fans and bettors",
        back_url="/ipl", back_label="IPL Weather",
        title=content["headline"],
        facts=facts, sections=sections,
        cta_url="/ipl",
        cta_label="See this week's IPL forecast",
        breadcrumb_hub_url="/ipl",
        breadcrumb_hub_label="IPL Weather",
        breadcrumb_entity=ground_name,
        canonical_path=f"/ipl/ground/{slug}",
    )


def _cfb_dominant_week(games: list):
    """The week most of the slate belongs to, or None if it can't be told.

    The slate is a rolling 7-day window, so midweek it spills past the week
    boundary and picks up next week's Thursday opener. That made the title
    read "Weeks 1 and 2" when the page is really all of Week 1 plus one
    stray game, which oversells what is on the page.

    Returning the most common week lets the title say "Week 1" while the
    stray game still renders under its own date header, with a week divider
    above it so nothing is hidden.
    """
    counts: dict[int, int] = {}
    for g in games or []:
        wk = g.get("week")
        if wk is not None:
            counts[wk] = counts.get(wk, 0) + 1
    if not counts:
        return None
    return max(counts, key=lambda w: (counts[w], -w))


@app.route("/ncaaf")
def ncaaf_root():
    """CFB slate for the current week. During the off-season (kickoff > 7 days
    away) falls back to the coming-soon page since the cache will be empty."""
    today = datetime.now(EASTERN_TZ).date()
    days_until = max(0, (NCAAF_KICKOFF_2026 - today).days)

    # Try to fetch the slate. If we get games, render the live page.
    games, meta = get_cfb_slate(allow_build=True)
    if games:
        return render_template(
            "ncaaf/slate.html",
            games=games, meta=meta,
            dominant_week=_cfb_dominant_week(games),
            canonical_path="/ncaaf",
        )

    # No games in the window. Fall back to the coming-soon page if the season
    # hasn't started yet; otherwise show the empty slate with a friendly message.
    if days_until > 7:
        return render_template("ncaaf/coming-soon.html",
                               sport_name="NCAAF", days_until=days_until,
                               kickoff_date=NCAAF_KICKOFF_2026.strftime("%B %-d"))
    return render_template(
        "ncaaf/slate.html",
        games=[], meta=meta,
        canonical_path="/ncaaf",
    )


@app.route("/ncaaf/<date_str>/<slug>")
def ncaaf_game(date_str, slug):
    """Per-game CFB detail page.

    AI-SEO money page: schema.org SportsEvent + WeatherForecast, embedded
    meteorologist analysis paragraph from cfb/analysis.py, NWS cheat-sheet
    hourly table. Every FBS game gets a unique indexable URL with
    structured weather data attributed to mysportsweather.com.
    """
    if not _valid_date_str(date_str):
        return _finished_game_response(date_str, "/ncaaf")
    game = find_cfb_game(date_str, slug)
    if not game:
        return _finished_game_response(date_str, "/ncaaf")

    # End time for schema.org: kickoff + ~3.5h game window
    kickoff = game.get("kickoff_utc")
    if kickoff:
        game["kickoff_end_utc"] = kickoff + timedelta(hours=4)

    # Pretty date for templates / titles
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        pretty_date = d.strftime("%A, %B %-d")
    except ValueError:
        pretty_date = date_str

    # Meteorologist analysis (deterministic, rule-based — preserves
    # "built by a meteorologist, not AI" brand)
    try:
        analysis = cfb_generate_analysis(game)
    except Exception as e:
        print(f"[ncaaf.game] analysis failed for {date_str}/{slug}: {e}", flush=True)
        analysis = None

    # HRRR high-resolution overlay. Open-Meteo paid endpoint; CONUS-only.
    # Fail soft — if HRRR unavailable (outside CONUS, API down, beyond
    # the ~48h HRRR horizon), the template's `{% if hrrr_hourly %}` just
    # hides the toggle. No user-facing error.
    hrrr_hourly = []
    venue = game.get("venue") or {}
    lat, lon = venue.get("lat"), venue.get("lon")
    kickoff = game.get("kickoff_utc")
    if lat is not None and lon is not None and kickoff is not None:
        try:
            hrrr_periods = get_hrrr_periods(lat, lon)
            if hrrr_periods:
                hrrr_hourly = cfb_hourly_window(hrrr_periods, kickoff)
        except Exception as e:
            print(f"[ncaaf.game] HRRR fetch failed for {date_str}/{slug}: {e}", flush=True)

    brand = get_site_brand(request.host)
    return render_template(
        "ncaaf/game.html",
        game=game,
        analysis=analysis,
        hrrr_hourly=hrrr_hourly,
        date_str=date_str,
        pretty_date=pretty_date,
        site_url=brand["site_url"],
        canonical_path=f"/ncaaf/{date_str}/{slug}",
    )


# ===== MLS weather forecasts =====
#
# Slate is built by mls/cache.py warmer (25-min cycle, 30-min stale self-heal,
# kickoff freeze for in-match stability). NWS-primary via cfb/nws_client,
# WeatherAPI fallback. Three Canadian venues (Toronto/Montreal/Vancouver)
# route directly to WeatherAPI since NWS doesn't cover Canada.
#
# URL shape mirrors World Cup: /mls (slate hub) + /mls/<date>/<slug> per match.

def _mls_to_wc_shape(m: dict) -> dict:
    """Alias MLS match fields to match worldcup's expected shape so we can
    reuse the wc_cheat_card / wc_summary_panel / wc_hourly_table macros
    and inherit all of style.css's polished card/summary/hourly styling.

    World Cup expects:
      - match.away.logo, .abbreviation, .short_name (we have logo_url, abbrev, short)
      - match.venue (str) and match.venue_meta (dict) — we have only venue (dict)
      - match.kickoff_eastern (datetime) — we have only kickoff_utc + str
      - match.kickoff_utc_dt — alias of kickoff_utc
      - hourly[i].hour_eastern — we have local_hour_label

    Mutation-free: returns a shallow copy with the aliased keys layered on top.
    """
    out = dict(m)
    venue = m.get("venue") or {}
    # Stash dict under venue_meta, then replace venue with the string name
    out["venue_meta"] = venue
    out["venue"] = venue.get("name", "")
    # Kickoff datetimes
    ko = m.get("kickoff_utc")
    if ko is not None:
        out["kickoff_utc_dt"] = ko
        out["kickoff_eastern"] = ko.astimezone(EASTERN_TZ)
    # Team aliases — wc macros read .logo / .abbreviation / .short_name
    for side in ("home", "away"):
        t = dict(m.get(side) or {})
        if "logo_url" in t and "logo" not in t:
            t["logo"] = t["logo_url"]
        if "abbrev" in t and "abbreviation" not in t:
            t["abbreviation"] = t["abbrev"]
        if "short" in t and "short_name" not in t:
            t["short_name"] = t["short"]
        out[side] = t
    # Hourly aliases — wc table reads .hour_eastern. Format as 12-hour
    # ("7 PM" style) rather than 24-hour military. Parse the UTC ISO
    # start_time and convert to Eastern; fall back to raw slice if parse
    # fails so a bad row can't blank the whole table. Apply the same
    # conversion to hrrr_hourly so the HRRR toggle uses matching labels.
    def _reshape_periods(period_list):
        out_list = []
        for h in (period_list or []):
            h2 = dict(h)
            if "hour_eastern" not in h2:
                st_raw = h.get("start_time") or ""
                try:
                    st_utc = datetime.fromisoformat(st_raw.replace("Z", "+00:00"))
                    if st_utc.tzinfo is None:
                        st_utc = st_utc.replace(tzinfo=timezone.utc)
                    h2["hour_eastern"] = st_utc.astimezone(EASTERN_TZ).strftime("%-I %p")
                except (ValueError, AttributeError):
                    h2["hour_eastern"] = h.get("local_hour_label") or st_raw[11:16]
            out_list.append(h2)
        return out_list

    out["hourly"] = _reshape_periods(m.get("hourly"))
    out["hrrr_hourly"] = _reshape_periods(m.get("hrrr_hourly"))
    return out


@app.route("/mls")
def mls_root():
    """MLS slate hub. Shows ONLY the next matchday's cheat cards + hourly
    forecasts — MLS plays roughly Wed/Sat, so the 7-day slate would produce
    a huge above-fold block of duplicate-looking cards. Filtering to the
    single next matchday (today or the earliest future date) keeps the
    page focused on what actually matters for tomorrow's action.

    Off-season returns an empty slate; template renders "no matches" copy.
    """
    matches, meta = get_mls_slate(allow_build=True)
    mls_attach_writeups(matches)

    # Group matches by their venue-local date (date_local field already
    # YYYY-MM-DD).
    today_et = datetime.now(EASTERN_TZ).date()
    grouped: dict[str, list[dict]] = {}
    for m in matches:
        d = m.get("date_local")
        if not d:
            continue
        grouped.setdefault(d, []).append(_mls_to_wc_shape(m))

    # Next-matchday filter: keep only the first date >= today that has
    # matches. On Mon/Tue we show Wed games; on Thu/Fri we show Sat games;
    # on Sun we show whatever the next matchday is. If TODAY has matches,
    # we show today's. Full-week slate was too much visual noise per Kevin.
    next_date = None
    for date_str in sorted(grouped.keys()):
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        if d >= today_et:
            next_date = date_str
            break

    days_data = []
    if next_date is not None:
        d = datetime.strptime(next_date, "%Y-%m-%d").date()
        days_data.append({
            "date_str":     next_date,
            "pretty_date":  d.strftime("%A, %B %-d"),
            "is_today":     (d == today_et),
            "is_tomorrow":  (d == today_et + timedelta(days=1)),
            "slate":        grouped[next_date],
            "matches":      grouped[next_date],
            "match_count":  len(grouped[next_date]),
        })

    total_matches = sum(day["match_count"] for day in days_data)

    return render_template(
        "mls/slate.html",
        days_data=days_data,
        showing_multiple=(len(days_data) > 1),
        total_matches=total_matches,
        meta=meta,
        canonical_path="/mls",
    )


@app.route("/mls/<date_str>/<slug>")
def mls_match(date_str, slug):
    """Per-match MLS detail page with schema.org SportsEvent + hourly
    forecast + meteorologist analysis paragraph."""
    if not _valid_date_str(date_str):
        return _finished_game_response(date_str, "/mls")
    match_raw = find_mls_match(date_str, slug)
    if not match_raw:
        return _finished_game_response(date_str, "/mls")
    match = _mls_to_wc_shape(match_raw)

    # End time for schema.org: kickoff + 2.5h covers 90-min match +
    # halftime + injury time + (rare) extra time
    kickoff = match.get("kickoff_utc")
    if kickoff:
        match["kickoff_end_utc"] = kickoff + timedelta(hours=3)

    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        pretty_date = d.strftime("%A, %B %-d")
    except ValueError:
        pretty_date = date_str

    try:
        analysis = mls_generate_analysis(match)
    except Exception as e:
        print(f"[mls.match] analysis failed for {date_str}/{slug}: {e}", flush=True)
        analysis = None

    brand = get_site_brand(request.host)
    return render_template(
        "mls/match.html",
        match=match,
        analysis=analysis,
        date_str=date_str,
        pretty_date=pretty_date,
        site_url=brand["site_url"],
        canonical_path=f"/mls/{date_str}/{slug}",
    )


# ===== College World Series =====

def _build_cws_day(d, today):
    """Build the data dict for a single CWS day. Used by both the single-day
    /cws/<date> route and the multi-day /cws hub. Always returns a dict —
    empty slate just means no games scheduled that day, which is normal
    during bracket off-days."""
    ds = d.strftime("%Y-%m-%d")
    slate, meta = get_cws_slate(ds)
    if slate is None:
        slate = []
    cws_attach_writeups(slate)
    return {
        "date_str":      ds,
        "pretty_date":   d.strftime("%A, %B %-d"),
        "is_today":      (d == today),
        "is_tomorrow":   (d == today + timedelta(days=1)),
        "is_past":       (d < today),
        "slate":         slate,
        "daily_writeup": cws_get_writeup(ds),
        "game_count":    len(slate),
        "meta":          meta or {},
    }


def _render_cws_slate(date_str, canonical_path, multi_day=False):
    """Render the CWS slate with an explicit canonical URL.

    When multi_day=True (the /cws hub), shows today + next 2 days so the
    page is never empty during bracket off-days. When False (/cws/<date>),
    shows a single specific date — same as before.

    Used by /cws hub and /cws/<date> so /cws renders inline instead of
    redirecting — Google flagged the old redirect as a Search Console
    error on Jun 12, 2026.
    """
    if not _valid_date_str(date_str):
        abort(404)
    today = datetime.now(EASTERN_TZ).date()

    if multi_day:
        days_data = [_build_cws_day(today + timedelta(days=i), today) for i in range(3)]
    else:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        days_data = [_build_cws_day(d, today)]

    total_games = sum(day["game_count"] for day in days_data)

    return render_template(
        "cws/slate.html",
        days_data=days_data,
        showing_multiple=multi_day,
        total_games=total_games,
        date_str=date_str,
        canonical_path=canonical_path,
    )


@app.route("/cws")
def cws_root():
    """Render the CWS hub — today + next 2 days. /cws is the canonical hub URL.
    Multi-day view keeps the page useful on bracket off-days when today has
    no scheduled games."""
    return _render_cws_slate(_eastern_today(), canonical_path="/cws", multi_day=True)


@app.route("/cws/<date_str>")
def cws_date(date_str):
    """CWS slate for a specific date. Today canonicalizes back to /cws."""
    today = _eastern_today()
    canonical = "/cws" if date_str == today else f"/cws/{date_str}"
    return _render_cws_slate(date_str, canonical_path=canonical)


@app.route("/cws/<date_str>/<slug>")
def cws_game(date_str, slug):
    if not _valid_date_str(date_str):
        return _finished_game_response(date_str, "/cws")
    slate, meta = get_cws_slate(date_str)
    if slate is None:
        return _finished_game_response(date_str, "/cws")
    game = next((g for g in slate if g["slug"] == slug), None)
    if not game:
        return _finished_game_response(date_str, "/cws")
    game["writeup"] = cws_get_writeup(game["event_id"])
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    return render_template("cws/game.html", game=game, meta=meta, date_str=date_str,
                           pretty_date=d.strftime("%A, %B %-d"))


# ===== PGA Tour =====

@app.route("/golf")
def golf_root():
    """Current PGA slate — usually 1-3 active/upcoming tournaments."""
    slate, meta = get_pga_slate()
    if slate is None:
        slate, meta = [], {"build_err": "Slate not yet built"}
    golf_attach_writeups(slate)
    # Hide tournaments we have no forecast for (course not in golf/courses.py,
    # e.g. Q-School, 2026-12-10). They only showed a developer note. Kept if
    # Kevin wrote a note for it. New list, so the cached slate is untouched.
    slate = [t for t in slate
             if t.get("course_meta") or t.get("rounds") or t.get("writeup")]
    return render_template(
        "golf/slate.html",
        slate=slate, meta=meta,
        canonical_path="/golf",
    )



@app.route("/nascar")
def nascar_root():
    """NASCAR current/upcoming Cup races."""
    slate, meta = get_nascar_slate()
    if slate is None:
        slate, meta = [], {"build_err": "Slate not yet built"}
    nascar_attach_writeups(slate)
    return render_template("nascar/slate.html", slate=slate, meta=meta,
                           canonical_path="/nascar")


@app.route("/nascar/<slug>")
def nascar_race(slug):
    slate, meta = get_nascar_slate()
    if slate is None:
        abort(404)
    race = next((r for r in slate if r["slug"] == slug), None)
    if not race:
        abort(404)
    race["writeup"] = nascar_get_writeup(race["event_id"])
    return render_template("nascar/race.html", race=race, meta=meta)


@app.route("/golf/<slug>")
def golf_tournament(slug):
    """Per-tournament detail."""
    slate, meta = get_pga_slate()
    if slate is None:
        abort(404)
    tournament = next((t for t in slate if t["slug"] == slug), None)
    if not tournament:
        abort(404)
    tournament["writeup"] = golf_get_writeup(tournament["event_id"])

    # Hide rounds whose day has fully passed in course-local time. Once it's
    # Friday at the course, Round 1's Thursday hourly forecast is no longer
    # useful — drop it so the page leads with the next upcoming round.
    # Cutoff is midnight course-local: at 12:01 AM Friday, Round 1 disappears;
    # at 12:01 AM Saturday, Round 2 disappears; etc. (Kevin's manual writeup
    # is rendered separately above and is not affected.)
    #
    # Filter at REQUEST time (not in the cached slate) so the midnight cutoff
    # is exact — building the filter into the cache would lag by up to a
    # full 25-min warmer cycle. Shallow-copy the tournament dict and replace
    # only the rounds list so the cached slate is left intact for other
    # requests.
    visible_rounds = tournament.get("rounds") or []
    course_meta = tournament.get("course_meta")
    if course_meta and visible_rounds:
        try:
            tz = ZoneInfo(course_meta["timezone"])
            today_local = datetime.now(tz).date()
            visible_rounds = [
                r for r in visible_rounds
                if r.get("date_local") and r["date_local"] >= today_local
            ]
        except Exception as e:
            # If timezone lookup or date math ever fails, fall back to
            # showing all rounds rather than blanking the page.
            print(f"[golf] past-round filter failed for {slug}: {e}", flush=True)

    tournament_view = dict(tournament)
    tournament_view["rounds"] = visible_rounds

    return render_template(
        "golf/tournament.html",
        tournament=tournament_view, meta=meta,
    )


# ===== Admin write-up route (in-memory storage; not yet used) =====

def _check_admin_auth() -> bool:
    """Basic auth against ADMIN_PASSWORD env var. No password set = disabled."""
    expected = os.environ.get("ADMIN_PASSWORD", "")
    if not expected:
        return False
    auth = request.authorization
    return bool(auth and auth.username == "kevin" and auth.password == expected)


def _admin_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not _check_admin_auth():
            return Response(
                "Auth required", 401,
                {"WWW-Authenticate": 'Basic realm="kevinrothwx admin"'},
            )
        return fn(*args, **kwargs)
    return wrapper


@app.route("/admin/embed")
@_admin_required
def admin_embed():
    """Partner iframe card usage by site, card and day (embed_stats.py)."""
    try:
        import embed_stats
        data = embed_stats.summary()
    except Exception as e:
        print(f"[admin.embed] summary failed: {type(e).__name__}: {e}", flush=True)
        data = {"today": _eastern_today(), "sites": [], "cards": [], "daily": [],
                "keep_days": 60, "error": f"{type(e).__name__}: {e}"}
    resp = Response(render_template("admin/embed.html", **data), mimetype="text/html")
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/admin/mlb", methods=["GET", "POST"])
@_admin_required
def admin_mlb():
    """Write-up admin: dropdown of today's games + textarea."""
    date_str = request.args.get("date", _eastern_today())
    if not _valid_date_str(date_str):
        date_str = _eastern_today()

    if request.method == "POST":
        try:
            game_pk = int(request.form.get("game_pk", "0"))
        except ValueError:
            game_pk = 0
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if game_pk:
            save_writeup(game_pk, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_mlb", date=date_str))

    slate, _ = get_slate(date_str)
    if slate is None:
        slate = []
    attach_writeups_to_slate(slate)

    return render_template("mlb/admin.html", slate=slate, date_str=date_str)




@app.route("/admin/golf", methods=["GET", "POST"])
@_admin_required
def admin_golf():
    """PGA write-up admin."""
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            golf_save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_golf"))

    slate, _ = get_pga_slate()
    if slate is None:
        slate = []
    golf_attach_writeups(slate)
    return render_template("golf/admin.html", slate=slate)


@app.route("/admin/nfl", methods=["GET", "POST"])
@_admin_required
def admin_nfl():
    """NFL write-up admin. One note per game keyed by ESPN event_id."""
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            nfl_save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_nfl"))

    games, _ = get_nfl_slate()
    if games is None:
        games = []
    nfl_attach_writeups(games)
    return render_template("nfl/admin.html", slate=games)


@app.route("/admin/cfb", methods=["GET", "POST"])
@_admin_required
def admin_cfb():
    """CFB write-up admin. One note per game keyed by ESPN event_id.
    Kevin's stated intent: wire the capability in even if he doesn't post
    notes every week — the option is there for marquee matchups."""
    from cfb import storage as cfb_storage
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            cfb_storage.save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_cfb"))

    games, _ = get_cfb_slate()
    if games is None:
        games = []
    cfb_storage.attach_writeups_to_slate(games)
    return render_template("ncaaf/admin.html", slate=games)


@app.route("/admin/mls", methods=["GET", "POST"])
@_admin_required
def admin_mls():
    """MLS write-up admin. One note per match keyed by ESPN event_id.
    Notes auto-expire when the match drops off the slate (mls/cache.py
    calls mls.storage.delete_orphaned at the end of each rebuild)."""
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            mls_save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_mls"))

    matches, _ = get_mls_slate()
    if matches is None:
        matches = []
    mls_attach_writeups(matches)
    return render_template("mls/admin.html", slate=matches)


@app.route("/admin/prem", methods=["GET", "POST"])
@_admin_required
def admin_prem():
    """Premier League write-up admin. One note per match keyed by ESPN
    event_id. Notes auto-delete when matches drop off the slate
    (prem/cache.py calls prem.storage.delete_orphaned after each rebuild)."""
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            prem_save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_prem"))

    matches, _ = get_prem_slate()
    if matches is None:
        matches = []
    prem_attach_writeups(matches)
    return render_template("prem/admin.html", slate=matches)


@app.route("/admin/nascar", methods=["GET", "POST"])
@_admin_required
def admin_nascar():
    """NASCAR write-up admin."""
    if request.method == "POST":
        event_id = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if event_id:
            nascar_save_writeup(event_id, text, color=color)
            flash("Write-up saved.", "success")
        return redirect(url_for("admin_nascar"))

    slate, _ = get_nascar_slate()
    if slate is None:
        slate = []
    nascar_attach_writeups(slate)
    return render_template("nascar/admin.html", slate=slate)


@app.route("/admin/cws", methods=["GET", "POST"])
@_admin_required
def admin_cws():
    """CWS write-up admin — one note per DAY, covers all games that day.
    The writeup is keyed by date_str (YYYY-MM-DD) instead of per game."""
    date_str = request.args.get("date", _eastern_today())
    if not _valid_date_str(date_str):
        date_str = _eastern_today()
    if request.method == "POST":
        target_date = request.form.get("event_id", "").strip()
        text = request.form.get("text", "")
        color = request.form.get("color", "").strip() or None
        if target_date:
            cws_save_writeup(target_date, text, color=color)
            flash("Daily note saved.", "success")
        return redirect(url_for("admin_cws", date=date_str))

    # Build the tournament-window date list from the canonical CWS constants
    # so we don't drift from the actual schedule.
    from cws.venue import CWS_2026_START, CWS_2026_END
    start = datetime.strptime(CWS_2026_START, "%Y-%m-%d").date()
    end   = datetime.strptime(CWS_2026_END,   "%Y-%m-%d").date()
    dates = []
    cur = start
    while cur <= end:
        ds = cur.strftime("%Y-%m-%d")
        dates.append({
            "date_str": ds,
            "display":  cur.strftime("%a %b %-d"),
            "writeup":  cws_get_writeup(ds),
        })
        cur += timedelta(days=1)
    return render_template("cws/admin.html", dates=dates, date_str=date_str)


# ===== SEO files =====

# Personal-site sitemap (kevinrothwx.com)
# Format: (path, priority, changefreq, lastmod). If lastmod is None the
# sitemap route substitutes today's date. Explicit lastmod dates should
# reflect the last meaningful edit — this is what Google actually uses
# as a freshness signal.
KEVINROTHWX_STATIC_URLS = [
    ("/",         "1.0", "weekly",  "2026-06-15"),
    ("/about",    "0.9", "monthly", "2026-06-15"),
    ("/press",    "0.8", "monthly", "2026-06-15"),
    ("/overcast", "0.9", "monthly", "2026-06-15"),
    ("/contact",  "0.5", "yearly",  "2026-06-01"),
]

# Product-site sitemap (mysportsweather.com)
# Sport hubs are refreshed continually — use today. Evergreen content
# (articles, about, contact) gets a fixed lastmod tied to publication or
# last edit, so Google doesn't treat every URL as freshly modified daily.
MYSPORTSWEATHER_STATIC_URLS = [
    ("/",                                 "1.0",  "daily",   None),
    ("/mlb",                              "0.95", "hourly",  None),
    ("/mlb/tomorrow",                     "0.9",  "hourly",  None),
    ("/cws",                              "0.85", "hourly",  None),
    ("/golf",                             "0.85", "daily",   None),
    ("/nascar",                           "0.85", "daily",   None),
    ("/ncaaf",                            "0.85", "daily",   None),
    ("/nfl",                              "0.9",  "hourly",  None),
    ("/mls",                              "0.85", "hourly",  None),
    ("/prem",                             "0.9",  "hourly",  None),
    ("/ucl",                              "0.9",  "hourly",  None),
    ("/prem/guides",                      "0.75", "monthly", "2026-07-03"),
    ("/ipl",                              "0.8",  "monthly", "2026-07-03"),
    ("/horse",                            "0.85", "daily",   None),
    ("/mlb-weather",                      "0.8",  "monthly", "2026-06-27"),
    ("/mlb-weather/wind-rules",           "0.8",  "monthly", "2026-06-27"),
    ("/mlb-weather/retractable-roofs",    "0.8",  "monthly", "2026-06-27"),
    ("/mlb-weather/stadium-rankings",     "0.8",  "monthly", "2026-06-27"),
    ("/nfl-weather",                      "0.8",  "monthly", "2026-06-15"),
    ("/pga-weather",                      "0.8",  "monthly", "2026-06-15"),
    ("/overcast",                         "0.9",  "monthly", "2026-06-15"),
    ("/about",                            "0.7",  "monthly", "2026-06-15"),
    ("/contact",                          "0.5",  "yearly",  "2026-06-01"),
]


def _build_sitemap_buckets():
    """Return (base_url, evergreen_urls, game_urls) for the current host.

    Sitemap is per-hostname. kevinrothwx.com lists only personal pages;
    mysportsweather.com lists sport pages plus the dynamic per-date hubs.
    The same Flask service emits a different sitemap for each domain so
    Google doesn't see duplicate content across the two.

    Split into two buckets 2026-09-02 — see the comment at game_urls below.
    """
    brand = get_site_brand(request.host)
    base_url = brand["site_url"]

    if brand["is_product_site"]:
        static_urls = list(MYSPORTSWEATHER_STATIC_URLS)
        # Dynamic MLB date-specific URLs (today + tomorrow)
        dynamic_urls = []
        # Split buckets (2026-09-02). Evergreen landing pages and
        # ephemeral per-game URLs go into SEPARATE child sitemaps.
        # Mixing them meant ~90 URLs churned daily inside the same file
        # as 380 stable pages, with a large block reporting
        # lastmod=today every day. Google is documented to discount
        # lastmod it judges unreliable, and this sitemap went unread
        # for 10 weeks while 300 new pages sat undiscovered.
        game_urls = []
        # Evergreen MLB stadium landing pages (one per current park). These
        # are essentially static content, so use a fixed lastmod tied to
        # the batch publication date.
        for content in STADIUM_CONTENT.values():
            dynamic_urls.append(
                (f"/mlb/stadium/{content['slug']}", "0.8", "monthly", "2026-07-02")
            )
        # Evergreen MLB team landing pages (one per current MLB team).
        for content in TEAM_CONTENT.values():
            dynamic_urls.append(
                (f"/mlb/team/{content['slug']}", "0.8", "monthly", "2026-07-02")
            )
        # Evergreen NFL stadium landing pages (30 unique stadiums for 32 teams;
        # MetLife and SoFi are shared).
        for content in NFL_STADIUM_CONTENT.values():
            dynamic_urls.append(
                (f"/nfl/stadium/{content['slug']}", "0.8", "monthly", "2026-07-02")
            )
        # Evergreen NFL team landing pages (32 teams).
        for content in TEAM_CONTENT_NFL.values():
            dynamic_urls.append(
                (f"/nfl/team/{content['slug']}", "0.8", "monthly", "2026-07-02")
            )
        # Evergreen NASCAR track landing pages.
        for content in TRACK_CONTENT.values():
            dynamic_urls.append(
                (f"/nascar/track/{content['slug']}", "0.75", "monthly", "2026-07-02")
            )
        # Evergreen PGA course landing pages.
        for content in COURSE_CONTENT.values():
            dynamic_urls.append(
                (f"/golf/course/{content['slug']}", "0.75", "monthly", "2026-07-02")
            )
        # Evergreen NCAAF stadium landing pages. Expanded 2026-09-02 from
        # the 25 hand-written venues to all 134 FBS stadiums; the other 109
        # are generated from verified field bearing + roof + location
        # rather than written copy. lastmod is the expansion date for the
        # generated ones and stays honest thereafter.
        for slug in CFB_STADIUM_SLUG_MAP:
            dynamic_urls.append(
                (f"/ncaaf/stadium/{slug}", "0.75", "monthly", "2026-09-02")
            )
        # Evergreen MLS team + stadium landing pages.
        for content in TEAM_CONTENT_MLS.values():
            dynamic_urls.append(
                (f"/mls/team/{content['slug']}", "0.75", "monthly", "2026-07-02")
            )
        for content in STADIUM_CONTENT_MLS.values():
            dynamic_urls.append(
                (f"/mls/stadium/{content['slug']}", "0.75", "monthly", "2026-07-02")
            )
        # Evergreen Grand Slam venue landing pages.
        for content in TENNIS_VENUE_CONTENT.values():
            dynamic_urls.append(
                (f"/tennis/venue/{content['slug']}", "0.8", "monthly", "2026-07-02")
            )
        # Evergreen Premier League team + stadium landing pages.
        for content in TEAM_CONTENT_PREM.values():
            dynamic_urls.append(
                (f"/prem/team/{content['slug']}", "0.75", "monthly", "2026-07-03")
            )
        for content in STADIUM_CONTENT_PREM.values():
            dynamic_urls.append(
                (f"/prem/stadium/{content['slug']}", "0.75", "monthly", "2026-07-03")
            )
        # Evergreen IPL franchise + ground landing pages.
        for content in TEAM_CONTENT_IPL.values():
            dynamic_urls.append(
                (f"/ipl/team/{content['slug']}", "0.75", "monthly", "2026-07-03")
            )
        for content in GROUND_CONTENT_IPL.values():
            dynamic_urls.append(
                (f"/ipl/ground/{content['slug']}", "0.75", "monthly", "2026-07-03")
            )
        for d in (_eastern_today(), _eastern_tomorrow()):
            slate, _ = get_slate(d, allow_build=False)
            if not slate:
                continue
            game_urls.append((f"/mlb/{d}", "0.85", "hourly"))
            for g in slate:
                game_urls.append((f"/mlb/{d}/{g['slug']}", "0.7", "hourly"))
        # NFL per-game URLs across the 8-day cache window.
        try:
            nfl_games, _ = get_nfl_slate(allow_build=False)
            if nfl_games:
                for g in nfl_games:
                    d_iso = g.get("kickoff_date_eastern")
                    slug = g.get("slug")
                    if d_iso and slug:
                        game_urls.append((f"/nfl/{d_iso}/{slug}", "0.75", "hourly"))
        except Exception as e:
            print(f"[sitemap] NFL dynamic URLs failed: {e}", flush=True)

        # NCAAF per-game URLs across the cache window.
        #
        # These were MISSING entirely until 2026-09-01 — MLB, NFL, Prem and
        # MLS all emitted per-game URLs and CFB did not, so ~87 game pages a
        # week were discoverable only by crawling internal links from the
        # /ncaaf hub. That is the single largest indexation gap on the site
        # during football season, and it maps directly to the long-tail
        # "<team> vs <team> weather" queries we want.
        try:
            cfb_games, _ = get_cfb_slate(allow_build=False)
            if cfb_games:
                for g in cfb_games:
                    d_iso = g.get("kickoff_date_eastern")
                    slug = g.get("slug")
                    if d_iso and slug:
                        game_urls.append((f"/ncaaf/{d_iso}/{slug}", "0.75", "hourly"))
        except Exception as e:
            print(f"[sitemap] NCAAF dynamic URLs failed: {e}", flush=True)

        # Premier League per-match URLs. Slate covers ~7 days; emit a
        # /prem/<date>/<slug> URL per match so each is independently
        # indexable. Off-season returns an empty list, which is fine.
        try:
            prem_matches, _ = get_prem_slate(allow_build=False)
            if prem_matches:
                for m in prem_matches:
                    d_iso = m.get("date_local")
                    slug = m.get("slug")
                    if d_iso and slug:
                        game_urls.append((f"/prem/{d_iso}/{slug}", "0.7", "hourly"))
        except Exception as e:
            print(f"[sitemap] Premier League dynamic URLs failed: {e}", flush=True)

        # MLS per-match URLs. Slate covers ~7 days; emit a /mls/<date>/<slug>
        # URL for every match so each is independently indexable. The
        # /mls hub itself is already in the static block.
        try:
            mls_slate, _ = get_mls_slate(allow_build=False)
            if mls_slate:
                emitted_dates = set()
                for m in mls_slate:
                    d_iso = m.get("date_local")
                    slug = m.get("slug")
                    if not d_iso or not slug:
                        continue
                    if d_iso not in emitted_dates:
                        emitted_dates.add(d_iso)
                    game_urls.append((f"/mls/{d_iso}/{slug}", "0.7", "hourly"))
        except Exception as e:
            print(f"[sitemap] MLS dynamic URLs failed: {e}", flush=True)

        # Tennis Grand Slam URLs — only when a Slam is active. Per-Slam
        # permanent URLs (e.g. /tennis/wimbledon) are listed in the static
        # block below since they're evergreen SEO targets. Per-day URLs
        # (e.g. /tennis/wimbledon/2026-07-04) are added dynamically while
        # the slam is in window so each day is independently indexable.
        if is_any_slam_active():
            dynamic_urls.append(("/tennis", "0.9", "hourly"))
            slam = active_slam()
            if slam:
                dynamic_urls.append((f"/tennis/{slam['slam_id']}", "0.85", "hourly"))
                # Add per-day URLs for the active slam window
                slam_slate, _ = get_slam_slate_by_id(slam["slam_id"])
                if slam_slate and slam_slate.get("days"):
                    for day in slam_slate["days"]:
                        d_iso = day["date_local"].isoformat()
                        game_urls.append(
                            (f"/tennis/{slam['slam_id']}/{d_iso}", "0.7", "daily")
                        )
        evergreen_urls = static_urls + dynamic_urls
    else:
        # Personal site — no sport pages, no dynamic.
        evergreen_urls = list(KEVINROTHWX_STATIC_URLS)
        game_urls = []

    return base_url, evergreen_urls, game_urls


def _render_urlset(base_url, urls) -> Response:
    """Render a <urlset> from (path, priority, changefreq[, lastmod]) rows."""
    today_str = datetime.now(EASTERN_TZ).strftime("%Y-%m-%d")
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for entry in urls:
        # Entries are either (path, priority, changefreq) — legacy 3-tuple
        # from the dynamic builders — or (path, priority, changefreq, lastmod)
        # from the static tables. lastmod=None means "use today's date."
        if len(entry) == 4:
            path, priority, changefreq, lastmod = entry
        else:
            path, priority, changefreq = entry
            lastmod = None
        lastmod_str = lastmod or today_str
        xml.append("  <url>")
        xml.append(f"    <loc>{base_url}{path}</loc>")
        xml.append(f"    <lastmod>{lastmod_str}</lastmod>")
        xml.append(f"    <changefreq>{changefreq}</changefreq>")
        xml.append(f"    <priority>{priority}</priority>")
        xml.append("  </url>")
    xml.append("</urlset>")
    return Response("\n".join(xml), mimetype="application/xml")


@app.route("/sitemap.xml")
def sitemap():
    """Sitemap INDEX pointing at two children (restructured 2026-09-02).

    This URL stays the canonical sitemap — it is what robots.txt declares
    and what is registered in Search Console, so it must keep working. It
    now returns a <sitemapindex> rather than a <urlset>; Google supports
    either at any URL, and the child URLs below carry the same pages as
    before, so nothing is lost in the transition.

    Why split:
      - The evergreen child holds ~380 stadium/team/course landing pages
        with honest, rarely-changing lastmod values.
      - The games child holds ~90 per-game URLs that turn over weekly and
        legitimately report lastmod=today.
    Keeping them together meant a large block of entries claimed to change
    every single day, which is the pattern Google says makes it discount
    lastmod wholesale. Separated, the stable file can be trusted and the
    volatile one can be deprioritised without dragging the rest down.
    """
    base_url, evergreen_urls, game_urls = _build_sitemap_buckets()
    today_str = datetime.now(EASTERN_TZ).strftime("%Y-%m-%d")

    children = [("/sitemap-evergreen.xml", today_str)]
    # Only advertise the games child when it actually has URLs. An empty
    # urlset is valid XML but tells Google nothing, and in the off-season
    # every sport's slate is empty.
    if game_urls:
        children.append(("/sitemap-games.xml", today_str))

    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod in children:
        xml.append("  <sitemap>")
        xml.append(f"    <loc>{base_url}{path}</loc>")
        xml.append(f"    <lastmod>{lastmod}</lastmod>")
        xml.append("  </sitemap>")
    xml.append("</sitemapindex>")
    return Response("\n".join(xml), mimetype="application/xml")


@app.route("/sitemap-evergreen.xml")
def sitemap_evergreen():
    """Stable pages: hubs, guides, and every stadium/team/course landing
    page. lastmod here reflects real publication dates, not today."""
    base_url, evergreen_urls, _ = _build_sitemap_buckets()
    evergreen_urls = [u for u in evergreen_urls if not _hidden_from_google(u[0])]
    return _render_urlset(base_url, evergreen_urls)


@app.route("/sitemap-games.xml")
def sitemap_games():
    """Ephemeral per-game URLs. These 404 once the game ages out of the
    slate window, and they are removed from here the moment that happens —
    the list is generated from the live slate, never from an archive."""
    base_url, _, game_urls = _build_sitemap_buckets()
    return _render_urlset(base_url, game_urls)


@app.route("/robots.txt")
def robots():
    """robots.txt with explicit allowlists for major AI crawlers.

    The wildcard User-agent: * already grants access to AI bots, but explicit
    blocks signal active welcome. Each AI bot block repeats the /admin Disallow
    so the boundary is preserved (UA-specific rules override the wildcard
    entirely under the robots.txt spec, so they don't inherit Disallow rules
    from the wildcard block).
    """
    brand = get_site_brand(request.host)
    base_url = brand["site_url"]

    blocks = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin",
        "Disallow: /admin/",
        "",
    ]

    ai_bots = [
        "GPTBot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "ClaudeBot",
        "anthropic-ai",
        "Claude-Web",
        "PerplexityBot",
        "Perplexity-User",
        "Google-Extended",
        "Bingbot",
        "Applebot",
        "Applebot-Extended",
        "Bytespider",
        "Meta-ExternalAgent",
    ]
    for bot in ai_bots:
        blocks.extend([
            f"User-agent: {bot}",
            "Allow: /",
            "Disallow: /admin",
            "Disallow: /admin/",
            "",
        ])

    blocks.append(f"Sitemap: {base_url}/sitemap.xml")
    body = "\n".join(blocks) + "\n"
    return Response(body, mimetype="text/plain")


# ===== IndexNow + LLM discoverability =====
# IndexNow protocol pushes URL updates directly to Bing and Yandex (and
# indirectly ChatGPT search, which reads the Bing index). The verification
# file at /<KEY>.txt is required so search engines can confirm site ownership.
# llms.txt is an emerging convention (llmstxt.org) for AI crawlers.

@app.route(f"/{INDEXNOW_KEY}.txt")
def indexnow_key_file():
    """IndexNow ownership verification file. Must contain only the key."""
    return Response(INDEXNOW_KEY, mimetype="text/plain")


@app.route("/llms.txt")
def llms_txt():
    """LLM-friendly site overview. Only served on the product site."""
    brand = get_site_brand(request.host)
    if not brand["is_product_site"]:
        abort(404)

    base = brand["site_url"]
    body = (
        "# MySportsWeather\n\n"
        "> Free sports weather forecasts by Kevin Roth, a professional meteorologist "
        "with 15+ years of experience covering MLB, NFL, NCAAF, PGA Tour, NASCAR, MLS, "
        "and Grand Slam tennis. Every forecast is stadium-specific "
        "with hourly temperature, wind direction relative to field orientation, "
        "precipitation probability, retractable-roof toggles for indoor venues, and "
        "written notes from Kevin when weather actually affects game outcomes.\n\n"
        "Built by a meteorologist, not generated by AI. Forecasts cited by ESPN, "
        "MLB Network, Action Network, and major sportsbooks.\n\n"
        "## Sport Coverage\n\n"
        f"- [MLB Weather Today]({base}/mlb): All 30 ballparks. Hourly forecast at first pitch, wind direction relative to home plate, retractable-roof toggles for the seven indoor venues.\n"
        f"- [PGA Tour]({base}/golf): Round-by-round tournament forecasts with HRRR high-resolution model overlay.\n"
        f"- [NASCAR Cup Series]({base}/nascar): Race-day forecasts for every Cup round.\n"
        f"- [MLS]({base}/mls): Major League Soccer match weather for all 29 venues, with retractable-roof flags for Atlanta and Vancouver.\n"
        f"- [Grand Slam Tennis]({base}/tennis): Wimbledon, US Open, Australian Open, Roland-Garros — only active during Slam weeks.\n"
        f"- [College Football]({base}/ncaaf): Every FBS game, all 134 teams. Kickoff-hour temperature, wind, and precipitation at each stadium, plus wind direction relative to that field's actual compass orientation. Domes flagged. Over/under totals with opening-line movement.\n"
        f"- [NFL]({base}/nfl): Game-day forecasts for every preseason, regular-season, and playoff game across all 32 stadiums. Indoor venues flagged; retractable-roof toggles for Atlanta, Dallas, Houston, Indianapolis, Arizona. Wind shown relative to field orientation, and over/under totals frozen at kickoff.\n\n"
        "## About\n\n"
        f"- [About Kevin Roth]({base}/about): Background, credentials, press citations.\n"
        f"- [OVERcast]({base}/overcast): Kevin's professional sports betting app with park-tuned weather impact scoring.\n\n"
        "## What makes these forecasts different\n\n"
        "Most sports-weather pages print a temperature and a rain percentage "
        "pulled from a generic weather API at the venue's zip code. These "
        "forecasts differ in three specific ways:\n\n"
        "1. **Wind is field-relative.** Every stadium's true compass orientation "
        "is stored, so a 15 mph wind is reported as a crosswind or as blowing "
        "toward a specific end zone — not just \"WNW 15.\" Direction relative to "
        "the field is what actually affects kicking and passing; raw compass "
        "direction is not.\n"
        "2. **Forecasts freeze at kickoff.** The number shown for a game in "
        "progress is the last pre-kickoff forecast, not a live reading that "
        "drifts, so it stays comparable to the line that was bet.\n"
        "3. **A meteorologist writes the notes.** Kevin adds written analysis "
        "when weather will actually change a game, and does not manufacture a "
        "narrative when it will not.\n\n"
        "## Evergreen Reference\n\n"
        f"- [MLB Weather Guide]({base}/mlb-weather): How weather affects baseball.\n"
        f"- [NFL Weather Guide]({base}/nfl-weather): How weather affects football — wind thresholds for the passing and kicking game, cold-weather ball behavior, dome-to-outdoor splits.\n"
        f"- [PGA Weather Guide]({base}/pga-weather): How weather affects golf.\n\n"
        "## Author\n\n"
        "Kevin Roth is a professional sports meteorologist. "
        "X: [@KevinRothWx](https://x.com/KevinRothWx). "
        "Personal site: [kevinrothwx.com](https://kevinrothwx.com).\n"
    )
    return Response(body, mimetype="text/markdown; charset=utf-8")


@app.route("/admin/nws-health")
@_admin_required
def admin_nws_health():
    """NWS API health dashboard — rolling counts + circuit breaker state."""
    health = nws_health_snapshot()
    circuit = cfb_nws_circuit_status()

    rows = []
    for ev in reversed(health.get("sample_recent") or []):
        ts = ev["epoch"]
        ago_sec = int(time.time() - ts) if ts else 0
        rows.append({
            "outcome": ev["outcome"],
            "info": ev["info"],
            "ago": f"{ago_sec // 60}m {ago_sec % 60}s ago" if ago_sec > 60 else f"{ago_sec}s ago",
        })

    counts = health.get("counts") or {}
    recent_5min = health.get("recent_rate_limits_5min", 0)
    threshold = health.get("alert_threshold", 5)
    over_threshold = recent_5min >= threshold

    alert_banner = (
        '<div class="alert"><strong>Over threshold:</strong> '
        f'{recent_5min} rate-limit events in the last 5 minutes (threshold '
        f'{threshold}). Email alert was sent (or suppressed by cooldown).</div>'
    ) if over_threshold else (
        '<div class="ok"><strong>Healthy:</strong> '
        f'{recent_5min}/{threshold} rate-limit events in the last 5 minutes. '
        'No alerts pending.</div>'
    )

    style = (
        "body{font-family:-apple-system,system-ui,sans-serif;max-width:900px;"
        "margin:2rem auto;padding:0 1rem;color:#1a1a1a}"
        "h1{margin-top:0}"
        ".alert{background:#fee;border-left:4px solid #c33;padding:1rem;margin:1rem 0}"
        ".ok{background:#efe;border-left:4px solid #393;padding:1rem;margin:1rem 0}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:1rem;margin:1rem 0}"
        ".stat{background:#f8f8f8;padding:1rem;border-radius:4px}"
        ".stat-label{font-size:.85rem;color:#666;text-transform:uppercase;letter-spacing:.05em}"
        ".stat-value{font-size:2rem;font-weight:600;margin-top:.25rem}"
        ".stat-value.warn{color:#c33}"
        "table{width:100%;border-collapse:collapse;margin-top:1rem}"
        "th,td{text-align:left;padding:.5rem;border-bottom:1px solid #eee;font-size:.9rem}"
        "th{background:#f0f0f0}"
        ".outcome-ok{color:#393}"
        ".outcome-rate_limit{color:#c33;font-weight:600}"
        ".outcome-timeout,.outcome-server_error,.outcome-other_error{color:#c80}"
        "code{background:#f0f0f0;padding:.1rem .3rem;border-radius:2px;font-size:.85rem}"
    )

    stats_html = (
        '<div class="grid">'
        f'<div class="stat"><div class="stat-label">OK responses (1h)</div><div class="stat-value">{counts.get("ok", 0)}</div></div>'
        f'<div class="stat"><div class="stat-label">Rate limits (1h)</div><div class="stat-value{" warn" if counts.get("rate_limit", 0) > 0 else ""}">{counts.get("rate_limit", 0)}</div></div>'
        f'<div class="stat"><div class="stat-label">Server errors (1h)</div><div class="stat-value">{counts.get("server_error", 0)}</div></div>'
        f'<div class="stat"><div class="stat-label">Timeouts (1h)</div><div class="stat-value">{counts.get("timeout", 0)}</div></div>'
        f'<div class="stat"><div class="stat-label">CFB circuit breaker</div><div class="stat-value{" warn" if circuit["open"] else ""}">{"OPEN" if circuit["open"] else "closed"}</div></div>'
        f'<div class="stat"><div class="stat-label">CFB gridpoint cache</div><div class="stat-value">{cfb_gridpoint_cache_size()}</div></div>'
        f'<div class="stat"><div class="stat-label">Frozen CFB snapshots</div><div class="stat-value">{cfb_frozen_count()}</div></div>'
        f'<div class="stat"><div class="stat-label">Frozen MLS snapshots</div><div class="stat-value">{mls_frozen_count()}</div></div>'
        f'<div class="stat"><div class="stat-label">Frozen NFL snapshots</div><div class="stat-value">{nfl_frozen_count()}</div></div>'
        f'<div class="stat"><div class="stat-label">Frozen Prem snapshots</div><div class="stat-value">{prem_frozen_count()}</div></div>'
        '</div>'
    )

    rows_html = ""
    if rows:
        for r in rows:
            rows_html += (
                f'<tr><td>{r["ago"]}</td>'
                f'<td class="outcome-{r["outcome"]}">{r["outcome"]}</td>'
                f'<td><code>{r["info"]}</code></td></tr>'
            )
    else:
        rows_html = '<tr><td colspan="3" style="color:#888">No NWS calls recorded yet.</td></tr>'

    body = (
        f'<!DOCTYPE html><html><head><title>NWS health</title><style>{style}</style></head>'
        f'<body><h1>NWS API health</h1>{alert_banner}{stats_html}'
        f'<h2>Recent events (last 20)</h2>'
        f'<table><thead><tr><th>When</th><th>Outcome</th><th>Detail</th></tr></thead>'
        f'<tbody>{rows_html}</tbody></table>'
        f'<p style="color:#888;font-size:.85rem;margin-top:2rem">'
        f'Counters reset on server restart. Email alerts go to ALERTS_TO_EMAIL '
        f'when rate-limit count crosses threshold, with a 1-hour cooldown.</p>'
        f'</body></html>'
    )
    return Response(body, mimetype="text/html")


@app.context_processor
def inject_writeup_helper():
    """Expose all_writeups_for(sport) to templates.

    Lets _admin_writeup_manager.html read a sport's FULL write-up store
    without touching any of the nine per-sport admin routes. Argument is
    the storage module name (note: 'cfb', not 'ncaaf')."""
    def all_writeups_for(sport):
        import importlib
        allowed = {"mlb", "nfl", "cfb", "mls", "nascar",
                   "golf", "cws", "prem", "worldcup"}
        if sport not in allowed:
            return {}
        try:
            return importlib.import_module(f"{sport}.storage").list_all_writeups()
        except Exception as e:
            print(f"[admin] all_writeups_for({sport}) failed: {e}", flush=True)
            return {}
    return {"all_writeups_for": all_writeups_for}


@app.route("/admin/writeup-delete", methods=["POST"])
@_admin_required
def admin_writeup_delete():
    """Delete one write-up, then bounce back to the page that posted.

    Shared by the inline Delete buttons on every sport's admin page
    (see templates/_admin_writeup_manager.html)."""
    sport = (request.form.get("sport") or "").strip()
    key = (request.form.get("key") or "").strip()
    back = (request.form.get("back") or "").strip()

    allowed = {"mlb", "nfl", "cfb", "mls", "nascar",
               "golf", "cws", "prem", "worldcup"}
    if sport in allowed and key:
        try:
            import importlib
            removed = importlib.import_module(f"{sport}.storage").delete_writeup(key)
            flash("Write-up deleted." if removed else "No write-up found for that ID.",
                  "success" if removed else "error")
        except Exception as e:
            flash(f"Delete failed: {type(e).__name__}: {e}", "error")
    else:
        flash("Bad delete request.", "error")

    # Only follow same-site relative paths — never an absolute URL from
    # the form, which would be an open redirect.
    if back.startswith("/") and not back.startswith("//"):
        return redirect(back)
    return redirect(url_for("admin_writeups"))


@app.route("/admin/writeups", methods=["GET", "POST"])
@_admin_required
def admin_writeups():
    """Cross-sport write-up manager: list, edit-link, and DELETE.

    Why this exists (2026-08-30): each sport's own admin page only lists
    games on the currently-viewed slate, so a write-up became unreachable
    once its game rolled off — invisible in the UI and impossible to
    delete. This page reads straight from each storage module's full
    dict, so orphans are always visible and removable.
    """
    import importlib

    SPORTS = [
        ("mlb", "MLB"), ("nfl", "NFL"), ("cfb", "College Football"),
        ("mls", "MLS"), ("nascar", "NASCAR"), ("golf", "PGA"),
        ("cws", "College World Series"), ("prem", "Premier League"),
        ("worldcup", "World Cup"),
    ]

    def _mod(sport):
        return importlib.import_module(f"{sport}.storage")

    notice = ""
    if request.method == "POST":
        sport = (request.form.get("sport") or "").strip()
        key = (request.form.get("key") or "").strip()
        valid = {s for s, _ in SPORTS}
        if sport in valid and key:
            try:
                removed = _mod(sport).delete_writeup(key)
                notice = (f"Deleted {sport} write-up {key}." if removed
                          else f"No {sport} write-up found for {key}.")
            except Exception as e:
                notice = f"Delete failed: {type(e).__name__}: {e}"
        else:
            notice = "Bad request — missing sport or key."

    def _esc(x):
        return (str(x).replace("&", "&amp;").replace("<", "&lt;")
                      .replace(">", "&gt;").replace('"', "&quot;"))

    sections, total = [], 0
    for sport, label in SPORTS:
        try:
            items = _mod(sport).list_all_writeups()
        except Exception as e:
            sections.append(f"<h2>{_esc(label)}</h2>"
                            f"<p style='color:#b91c1c'>error: {_esc(e)}</p>")
            continue
        total += len(items)
        if not items:
            sections.append(f"<h2>{_esc(label)} <span style='color:#999;"
                            f"font-weight:400;font-size:.8em'>none</span></h2>")
            continue
        rows = []
        for key, w in sorted(items.items()):
            text = (w.get("text") or "")
            preview = text if len(text) <= 220 else text[:220] + "…"
            color = w.get("color") or "none"
            upd = w.get("updated_at_utc") or ""
            if hasattr(upd, "strftime"):
                upd = upd.strftime("%Y-%m-%d %H:%M UTC")
            rows.append(
                "<tr>"
                f"<td style='padding:.5rem .7rem;vertical-align:top;"
                f"font-family:monospace;font-size:.8rem;color:#555;"
                f"white-space:nowrap'>{_esc(key)}</td>"
                f"<td style='padding:.5rem .7rem;vertical-align:top;"
                f"max-width:42rem'>{_esc(preview)}</td>"
                f"<td style='padding:.5rem .7rem;vertical-align:top;"
                f"font-size:.8rem;color:#666;white-space:nowrap'>"
                f"{_esc(color)}<br>{_esc(upd)}</td>"
                f"<td style='padding:.5rem .7rem;vertical-align:top'>"
                f"<form method='post' style='margin:0' "
                f"onsubmit=\"return confirm('Delete this write-up?')\">"
                f"<input type='hidden' name='sport' value='{_esc(sport)}'>"
                f"<input type='hidden' name='key' value='{_esc(key)}'>"
                f"<button type='submit' style='background:#b91c1c;color:#fff;"
                f"border:0;padding:.35rem .7rem;border-radius:3px;"
                f"cursor:pointer;font-size:.8rem'>Delete</button>"
                f"</form></td>"
                "</tr>"
            )
        sections.append(
            f"<h2>{_esc(label)} <span style='color:#999;font-weight:400;"
            f"font-size:.8em'>{len(items)}</span></h2>"
            "<table style='border-collapse:collapse;width:100%;"
            "border:1px solid #e5e5e5'>"
            "<tr style='background:#f6f8fa;text-align:left'>"
            "<th style='padding:.4rem .7rem;font-size:.75rem'>ID</th>"
            "<th style='padding:.4rem .7rem;font-size:.75rem'>Text</th>"
            "<th style='padding:.4rem .7rem;font-size:.75rem'>Color / Updated</th>"
            "<th style='padding:.4rem .7rem;font-size:.75rem'></th></tr>"
            + "".join(rows) + "</table>"
        )

    notice_html = ""
    if notice:
        notice_html = (f"<p style='background:#f0f9ff;border-left:4px solid "
                       f"#1e40af;padding:.7rem 1rem'>{_esc(notice)}</p>")

    body = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Write-ups — admin</title>"
        "<meta name='robots' content='noindex'>"
        "<style>body{font-family:system-ui,sans-serif;max-width:1100px;"
        "margin:2rem auto;padding:0 1rem;line-height:1.5}"
        "h2{margin-top:2rem;font-size:1.1rem}</style></head><body>"
        "<h1>All write-ups</h1>"
        "<p style='color:#666'>Every stored write-up across all sports, "
        "including ones whose game has rolled off the slate and can no "
        "longer be reached from that sport's own admin page. "
        f"<strong>{total}</strong> total.</p>"
        "<p style='color:#666;font-size:.9rem'>To <em>edit</em>, use the "
        "sport's admin page (/admin/mlb, /admin/nfl, /admin/cfb, …) while "
        "the game is still on the slate. Deleting is always available here.</p>"
        f"{notice_html}"
        + "".join(sections) +
        "</body></html>"
    )
    return Response(body, mimetype="text/html")


@app.route("/admin/persistence", methods=["GET"])
@_admin_required
def admin_persistence():
    """Control panel for the disk -> Postgres persistence migration.

    Actions (via ?action= query param):
        (none)    — show current backend status + key counts
        migrate   — copy every disk blob into Postgres (skips existing)
        reverify  — same as migrate but overwrites existing PG keys
        verify    — structural diff of disk vs Postgres for every blob

    The verify action is the gate for flipping PERSISTENCE_BACKEND to
    "postgres" and detaching the disk. Do not flip until in_sync is true.
    """
    import json as _json
    import persistence as _p

    action = (request.args.get("action") or "").strip().lower()

    # Download every blob as one JSON file. Do this BEFORE detaching the
    # Render disk — detaching destroys it, so this is the offline
    # recovery path that depends on neither store.
    if action == "export":
        payload = _json.dumps(_p.export_all(), indent=2, default=str)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        return Response(
            payload,
            mimetype="application/json",
            headers={"Content-Disposition":
                     f'attachment; filename="msw-data-backup-{stamp}.json"'},
        )

    result = None
    if action == "migrate":
        result = _p.migrate_disk_to_pg(overwrite=False)
    elif action == "reverify":
        result = _p.migrate_disk_to_pg(overwrite=True)
    elif action == "verify":
        result = _p.verify_parity()

    status = _p.backend_status()
    disk_keys = _p.list_disk_keys()
    pg_keys = _p.list_pg_keys()

    def _esc(x):
        return (str(x).replace("&", "&amp;").replace("<", "&lt;")
                      .replace(">", "&gt;"))

    mode_color = {"disk": "#b45309", "dual": "#1e40af", "postgres": "#15803d"}.get(
        status["mode"], "#666"
    )

    rows = "".join(
        f"<tr><td style='padding:.3rem .8rem;color:#555'>{_esc(k)}</td>"
        f"<td style='padding:.3rem .8rem'>{_esc(v)}</td></tr>"
        for k, v in status.items()
    )

    result_html = ""
    if result is not None:
        pretty = _json.dumps(result, indent=2, default=str)
        banner = ""
        if action == "verify":
            if result.get("in_sync"):
                banner = ("<p style='background:#dcfce7;border-left:4px solid #15803d;"
                          "padding:.8rem 1rem;font-weight:600;color:#14532d'>"
                          "IN SYNC — safe to set PERSISTENCE_BACKEND=postgres "
                          "and detach the disk.</p>")
            else:
                banner = ("<p style='background:#fee2e2;border-left:4px solid #b91c1c;"
                          "padding:.8rem 1rem;font-weight:600;color:#7f1d1d'>"
                          "NOT in sync — do NOT detach the disk yet. "
                          "Run migrate, then verify again.</p>")
        result_html = (
            f"<h2 style='margin-top:2rem'>Result: {_esc(action)}</h2>{banner}"
            f"<pre style='background:#f6f8fa;border:1px solid #e5e5e5;padding:1rem;"
            f"overflow:auto;font-size:.8rem;max-height:24rem'>{_esc(pretty)}</pre>"
        )

    body = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Persistence — admin</title>"
        "<meta name='robots' content='noindex'>"
        "<style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;"
        "padding:0 1rem;line-height:1.5}table{border-collapse:collapse}"
        "a.btn{display:inline-block;margin-right:.5rem;padding:.5rem .9rem;"
        "background:#111;color:#fff;text-decoration:none;border-radius:4px;"
        "font-size:.85rem}a.btn.alt{background:#555}</style></head><body>"
        "<h1>Persistence backend</h1>"
        f"<p>Mode: <strong style='color:{mode_color}'>{_esc(status['mode'])}</strong></p>"
        f"<table>{rows}</table>"
        f"<p style='margin-top:1.5rem'>Disk blobs: <strong>{len(disk_keys)}</strong> · "
        f"Postgres keys: <strong>{len(pg_keys)}</strong></p>"
        "<p style='margin-top:1.5rem'>"
        "<a class='btn' href='?action=migrate'>Migrate disk &rarr; Postgres</a>"
        "<a class='btn' href='?action=verify'>Verify parity</a>"
        "<a class='btn alt' href='?action=reverify'>Force re-copy (overwrite)</a>"
        "</p>"
        "<p style='margin-top:.5rem'>"
        "<a class='btn' style='background:#15803d' href='?action=export'>"
        "&darr; Download backup (all blobs)</a>"
        "<span style='color:#666;font-size:.85rem;margin-left:.6rem'>"
        "Do this before detaching the disk &mdash; detaching destroys it."
        "</span></p>"
        f"{result_html}"
        "<h2 style='margin-top:2rem'>Migration checklist</h2>"
        "<ol style='color:#444;font-size:.9rem'>"
        "<li>Provision Render Postgres, set <code>DATABASE_URL</code>.</li>"
        "<li>Set <code>PERSISTENCE_BACKEND=dual</code>, deploy.</li>"
        "<li>Hit <em>Migrate</em> to backfill existing blobs.</li>"
        "<li>Wait 24&ndash;48h of live warmer cycles, then hit <em>Verify</em>. "
        "Repeat until it reports IN SYNC.</li>"
        "<li>Set <code>PERSISTENCE_BACKEND=postgres</code> and "
        "<code>MLB_DISK_CACHE_DISABLED=1</code>, deploy.</li>"
        "<li>Detach the disk in Render settings. Zero-downtime deploys unlock.</li>"
        "</ol>"
        "</body></html>"
    )
    return Response(body, mimetype="text/html")


@app.route("/admin/cache-health")
@_admin_required
def admin_cache_health():
    """Diagnostic page: freshness of every sport's slate cache + freeze count.

    The 2026-07-21 stale-cache incident showed we had no way to spot data
    drift until a user noticed a specific game's temp was off. This page
    surfaces staleness proactively: green if the cache is fresh, red if it's
    older than the warmer's refresh interval.

    Also shows the worker's PID + uptime. If you refresh this page a few
    times and see DIFFERENT PIDs, gunicorn is running multiple workers and
    caches will drift — that's the exact bug the -w 1 flag prevents. If PID
    stays constant across refreshes, single-worker mode is confirmed.
    """
    import mlb.cache as _mlb_cache
    now_utc = datetime.now(timezone.utc)
    uptime_min = int((now_utc - _APP_STARTED_AT).total_seconds() / 60)

    def _age_min(built_at):
        if built_at is None:
            return None
        try:
            return int((now_utc - built_at).total_seconds() / 60)
        except Exception:
            return None

    def _freshness_class(age):
        if age is None:
            return "stale"
        if age > 30:
            return "stale"
        if age > 25:
            return "warn"
        return "fresh"

    def _pill(cls):
        return f'<span class="pill pill-{cls}">{cls.upper()}</span>'

    # MLB slate cache — inspect the module's private cache dict directly.
    # It's keyed by date_str and each entry has a "built_at_utc" field.
    # Also collect per-game details so we can spot missing doubleheaders or
    # detect that this worker's cache diverged from the actual schedule.
    mlb_rows = []
    mlb_games = []  # flattened list across all cached dates for detail table
    with _mlb_cache._cache_lock:
        for date_str in sorted(_mlb_cache._slate_cache.keys()):
            entry = _mlb_cache._slate_cache[date_str]
            age = _age_min(entry.get("built_at_utc"))
            slate = entry.get("slate") or []
            err = entry.get("build_err") or ""
            mlb_rows.append({
                "date_str":  date_str,
                "age_min":   age,
                "game_ct":   len(slate),
                "err":       err[:100],
                "cls":       _freshness_class(age),
            })
            for g in slate:
                dh = g.get("double_header", "N")
                gn = g.get("game_num", 1)
                dh_label = ""
                if dh in ("Y", "S") or gn > 1:
                    dh_label = f" (G{gn})"
                odds = g.get("odds") or {}
                # Also pull the raw opening record for its first_seen_at
                # timestamp so we can see when we first captured the line.
                pk = g.get("game_pk")
                opening_rec = None
                if pk:
                    try:
                        from mlb import odds_storage as _mlb_odds_storage
                        opening_rec = _mlb_odds_storage.get_opening(int(pk))
                    except Exception:
                        opening_rec = None
                first_seen = ""
                if opening_rec and opening_rec.get("first_seen_at"):
                    fs = opening_rec["first_seen_at"]
                    try:
                        first_seen = fs.astimezone(EASTERN_TZ).strftime("%m-%d %H:%M ET")
                    except Exception:
                        first_seen = str(fs)[:19]
                mlb_games.append({
                    "date_str":     date_str,
                    "matchup":      f"{g.get('away_abbr','?')} @ {g.get('home_abbr','?')}{dh_label}",
                    "venue":        g.get("venue", "?"),
                    "game_pk":      g.get("game_pk", ""),
                    "status":       g.get("status", ""),
                    "src":          g.get("weather_source", ""),
                    "odds_current": odds.get("current") if odds else None,
                    "odds_opening": odds.get("opening") if odds else None,
                    "odds_delta":   odds.get("delta_str") if odds else None,
                    "odds_book":    odds.get("book_display") if odds else None,
                    "odds_frozen":  bool(odds.get("frozen")) if odds else False,
                    "first_seen":   first_seen,
                })

    # Per-sport freeze counts. Accessor location differs by sport — some
    # sports expose count() on the forecast_freeze module, others expose
    # frozen_count() on the cache module. MLB has no public accessor so we
    # read its private dict directly. Defensive — if any import/call fails,
    # we show "err" rather than 500 the whole page.
    freeze_counts = []
    for label, mod_name, attr in [
        ("MLB",    "mlb.forecast_freeze",  "_frozen"),      # no accessor — dict
        ("CFB",    "cfb.forecast_freeze",  "count"),        # callable
        ("NFL",    "nfl.cache",            "frozen_count"), # callable
        ("MLS",    "mls.cache",            "frozen_count"), # callable
        ("Prem",   "prem.forecast_freeze", "count"),        # callable
    ]:
        try:
            mod = __import__(mod_name, fromlist=[attr])
            val = getattr(mod, attr, None)
            if callable(val):
                n = val()
            elif isinstance(val, dict):
                n = len(val)
            else:
                n = "?"
        except Exception as e:
            n = f"err: {type(e).__name__}"
        freeze_counts.append((label, n))

    # Odds-openings tracked counts. Each sport with odds keeps its own
    # opening-line ledger (immutable first-seen totals). Surfacing the
    # counts here helps spot: 0 = odds pipeline broken; count that never
    # grows = fetcher failing silently.
    odds_openings = []
    for label, mod_name in [
        ("MLB", "mlb.odds_storage"),
        ("CFB", "cfb.odds_storage"),
    ]:
        try:
            mod = __import__(mod_name, fromlist=["_openings"])
            n = len(getattr(mod, "_openings", {}) or {})
        except Exception as e:
            n = f"err: {type(e).__name__}"
        odds_openings.append((label, n))

    # Per-sport slate freshness — the diagnostic that was missing on 2026-08-13
    # when Kevin asked "why isn't NFL populating?" and we had no per-sport
    # visibility beyond MLB. Each sport's accessor takes allow_build=False so
    # we see the cached state without triggering a fresh build.
    def _slate_row(label: str, accessor, is_window_style: bool = True):
        """is_window_style=True → accessor returns list of games directly.
           is_window_style=False → accessor takes a date_str."""
        try:
            games, meta = accessor()
            n_games   = len(games) if games else 0
            built_at  = meta.get("built_at_utc") if meta else None
            age_min   = _age_min(built_at) if built_at else None
            build_err = (meta or {}).get("build_err") or ""
            cls       = _freshness_class(age_min)
        except Exception as e:
            n_games   = 0
            age_min   = None
            build_err = f"{type(e).__name__}: {e}"
            cls       = "stale"
        return (label, age_min, n_games, cls, build_err[:120])

    slate_rows = []
    slate_rows.append(_slate_row("NFL",  lambda: get_nfl_slate(allow_build=False)))
    slate_rows.append(_slate_row("CFB",  lambda: get_cfb_slate(allow_build=False)))
    slate_rows.append(_slate_row("MLS",  lambda: get_mls_slate(allow_build=False)))
    slate_rows.append(_slate_row("EPL",  lambda: get_prem_slate(allow_build=False)))
    slate_rows.append(_slate_row("UCL",  lambda: get_ucl_slate(allow_build=False)))
    try:
        # PGA has a different signature (returns tuple of pga_slate meta), guard it
        slate_rows.append(_slate_row("PGA",  lambda: get_pga_slate(allow_build=False)))
    except Exception as e:
        slate_rows.append(("PGA", None, 0, "stale", f"accessor err: {type(e).__name__}"))
    try:
        slate_rows.append(_slate_row("NASCAR", lambda: get_nascar_slate(allow_build=False)))
    except Exception as e:
        slate_rows.append(("NASCAR", None, 0, "stale", f"accessor err: {type(e).__name__}"))

    # Pre-render slate rows HTML — done outside the f-string below to keep
    # the f-string readable (nested ternaries + quotes were a hazard).
    _dash = "—"
    slate_rows_html = "".join(
        "<tr><td>" + label + "</td>"
        "<td>" + (str(age_min) + " min" if age_min is not None else _dash) + "</td>"
        "<td>" + str(n_games) + "</td>"
        "<td>" + _pill(cls) + "</td>"
        "<td><code style='font-size:.78rem'>" + (err or "") + "</code></td></tr>"
        for label, age_min, n_games, cls, err in slate_rows
    )

    # ── Data integrity (2026-09-09) ──────────────────────────────────
    # Freshness alone does not catch a slate that builds happily while
    # quietly dropping games. Two failures got past the freshness table:
    # /prem served an empty slate for two weeks after ESPN started 403ing,
    # and CFB dropped 24 games because four FBS home teams were missing
    # from cfb/venues.py. Both were visible in the logs and nowhere else.
    integrity = []
    try:
        from cfb.cfbd_client import get_parse_health
        ph = get_parse_health()
        checked = ph.get("checked_at_utc")
        unknown = ph.get("unknown_schools") or []
        reasons = ph.get("reject_reasons") or {}
        dropped = sum(v for k, v in reasons.items() if k != "out_of_window")
        if checked is None:
            integrity.append(("CFB parse", "warn",
                              "No CFBD parse recorded yet this boot."))
        elif unknown:
            integrity.append(("CFB parse", "stale",
                              f"{len(unknown)} unknown home team(s) dropping games: "
                              f"{', '.join(unknown)} — add to cfb/venues.py FBS_TEAMS"))
        else:
            integrity.append(("CFB parse", "fresh",
                              f"{ph.get('parsed_games')} of {ph.get('raw_games')} raw games kept, "
                              f"{dropped} dropped for reasons other than window"))
    except Exception as e:
        integrity.append(("CFB parse", "warn", f"unavailable: {type(e).__name__}: {e}"))

    # Soccer club names the Odds API sent that we could not map. Added
    # 2026-09-11: a missing UCL fixture could not be diagnosed without this,
    # because an unmapped name and an absent fixture look identical from
    # outside. A name here means add an alias; nothing here means the feed
    # never carried the match.
    for _label, _getter in (("UCL clubs", "ucl.odds_api_schedule"),
                            ("EPL clubs", "prem.odds_api_schedule")):
        try:
            _mod = __import__(_getter, fromlist=["get_unmapped_clubs"])
            _unmapped = _mod.get_unmapped_clubs()
            if _unmapped:
                integrity.append((_label, "stale",
                                  f"Odds API sent {len(_unmapped)} club name(s) we cannot map, "
                                  f"so their fixtures are dropped: {', '.join(_unmapped)}"))
        except Exception as e:
            integrity.append((_label, "warn", f"{type(e).__name__}: {e}"))

    # In-season sport serving an empty slate — the /prem failure mode.
    for _label, _getter in (("NFL", lambda: get_nfl_slate(allow_build=False)),
                            ("CFB", lambda: get_cfb_slate(allow_build=False)),
                            ("MLS", lambda: get_mls_slate(allow_build=False)),
                            ("EPL", lambda: get_prem_slate(allow_build=False)),
                            ("UCL", lambda: get_ucl_slate(allow_build=False))):
        try:
            _games, _meta = _getter()
            _built = (_meta or {}).get("built_at_utc")
            if _built and not _games:
                integrity.append((f"{_label} slate", "stale",
                                  "Built successfully but returned ZERO games. "
                                  "If this sport is in season, the fetcher is failing "
                                  "silently and the page is serving an empty state."))
        except Exception as e:
            integrity.append((f"{_label} slate", "warn", f"{type(e).__name__}: {e}"))

    integrity_html = "".join(
        "<tr><td>" + n + "</td><td>" + _pill(c) + "</td>"
        "<td style='font-size:.82rem'>" + d + "</td></tr>"
        for n, c, d in integrity
    ) or "<tr><td colspan='3' style='color:#888'>no checks ran</td></tr>"

    # Build the HTML. Small standalone template — no base.html so this
    # page renders even if something's wrong with the shared template.
    style = (
        "body{font-family:system-ui,sans-serif;padding:2rem;max-width:900px;margin:auto}"
        "h1{font-size:1.5rem;margin:0 0 1rem}"
        "h2{font-size:1.05rem;margin:1.5rem 0 .5rem;color:#333}"
        ".pill{display:inline-block;padding:.15rem .6rem;border-radius:3px;font-size:.75rem;font-weight:700;letter-spacing:.05em;text-transform:uppercase}"
        ".pill-fresh{background:#dcfce7;color:#166534}"
        ".pill-warn{background:#fef9c3;color:#854d0e}"
        ".pill-stale{background:#fecaca;color:#991b1b}"
        "table{width:100%;border-collapse:collapse;margin-top:.5rem;font-size:.9rem}"
        "th,td{text-align:left;padding:.5rem;border-bottom:1px solid #eee}"
        "th{background:#f5f5f5}"
        ".meta{color:#666;font-size:.85rem}"
        ".alert{background:#fff8e1;border-left:3px solid #f59e0b;padding:.75rem 1rem;margin:1rem 0}"
    )

    # _pill defined above with _age_min and _freshness_class

    mlb_rows_html = ""
    if mlb_rows:
        mlb_rows_html = "".join(
            f"<tr><td>{r['date_str']}</td>"
            f"<td>{r['age_min']!s} min</td>"
            f"<td>{r['game_ct']}</td>"
            f"<td>{_pill(r['cls'])}</td>"
            f"<td><code style='font-size:.8rem'>{r['err']}</code></td></tr>"
            for r in mlb_rows
        )
    else:
        mlb_rows_html = "<tr><td colspan='5' style='color:#888'>Slate cache empty — warmer hasn't populated yet or crashed.</td></tr>"

    freeze_html = "".join(
        f"<tr><td>{label}</td><td>{n}</td></tr>"
        for label, n in freeze_counts
    )

    worker_pill = _pill("fresh") if uptime_min < 60 * 24 else _pill("warn")

    body = f"""<!DOCTYPE html><html><head><title>Cache Health</title>
<style>{style}</style></head><body>
<h1>Cache Health</h1>
<div class="alert">
  <strong>Multi-worker check:</strong> refresh this page a few times.
  If PID stays the same, single-worker mode is active (correct).
  If PID changes on refresh, gunicorn is running multiple workers and caches
  will drift — Render Start Command must be <code>gunicorn -w 1 --threads 4 app:app</code>.
</div>

<h2>Worker</h2>
<table>
<tr><th>PID</th><td>{os.getpid()}</td></tr>
<tr><th>Started</th><td>{_APP_STARTED_AT.isoformat()}</td></tr>
<tr><th>Uptime</th><td>{uptime_min} min {worker_pill}</td></tr>
<tr><th>MLB disk cache</th><td>{"DISABLED (env var MLB_DISK_CACHE_DISABLED=1)" if os.environ.get("MLB_DISK_CACHE_DISABLED","").strip() == "1" else "enabled"}</td></tr>
</table>

<h2>MLB slate cache</h2>
<p class="meta">Warmer refreshes every 25 min. Ages above 30 min = stale (warmer likely dead or worker not serving your requests).</p>
<table>
<thead><tr><th>Date</th><th>Age</th><th>Games</th><th>Freshness</th><th>Last build error</th></tr></thead>
<tbody>{mlb_rows_html}</tbody>
</table>

<h2>MLB cached games ({len(mlb_games)})</h2>
<p class="meta">Every game currently in this worker's cache. If the real slate has more games than shown here, this worker's cache is stale or missed a schedule update. Force a refresh with the button below (uses same rebuild the warmer runs every 25 min).</p>
<form method="POST" action="/admin/rebuild-mlb" style="margin:.5rem 0 1rem">
  <button type="submit" style="padding:.4rem .9rem;background:#1e3a8a;color:#fff;border:0;border-radius:3px;font-weight:600;cursor:pointer">Rebuild MLB slate cache now</button>
</form>
<table>
<thead><tr><th>Date</th><th>Matchup</th><th>Venue</th><th>Current</th><th>Opened</th><th>Delta</th><th>Book</th><th>First seen</th><th>Src</th></tr></thead>
<tbody>{"".join(f"<tr><td>{gm['date_str']}</td><td>{gm['matchup']}</td><td style='font-size:.78rem;color:#666'>{gm['venue']}</td><td>{'—' if gm['odds_current'] is None else gm['odds_current']}</td><td>{'—' if gm['odds_opening'] is None else gm['odds_opening']}{' ' + ('🔒' if gm['odds_frozen'] else '') if gm['odds_opening'] is not None else ''}</td><td style='font-weight:600;color:{('#166534' if gm['odds_delta'] and gm['odds_delta'].startswith('+') else ('#b91c1c' if gm['odds_delta'] and gm['odds_delta'].startswith('-') else '#888'))}'>{gm['odds_delta'] or '—'}</td><td style='font-size:.78rem'>{gm['odds_book'] or '—'}</td><td style='font-size:.75rem;color:#666'>{gm['first_seen'] or '—'}</td><td style='font-size:.78rem;color:#666'>{gm['src']}</td></tr>" for gm in mlb_games) or "<tr><td colspan='9' style='color:#888'>no games cached</td></tr>"}</tbody>
</table>
<p class="meta" style="font-size:.75rem">🔒 = odds frozen at first pitch. "Book" shows which sportsbook the current line came from — Pinnacle → DraftKings → FanDuel → BetMGM → Caesars → first available.</p>

<h2>Data integrity</h2>
<p class="meta">Catches slates that build "successfully" while dropping games or returning nothing. A RED row here means the page is live and wrong, which freshness alone will not show.</p>
<table>
<thead><tr><th>Check</th><th>Status</th><th>Detail</th></tr></thead>
<tbody>{integrity_html}</tbody>
</table>

<h2>Other sport slates</h2>
<p class="meta">Non-MLB warmers. Each sport warmer runs every ~25 min. Zero games + error message = fetcher or parser failure — check Render logs for the sport's slate module (e.g. `[nfl.slate]`).</p>
<table>
<thead><tr><th>Sport</th><th>Age</th><th>Games</th><th>Freshness</th><th>Last build error</th></tr></thead>
<tbody>{slate_rows_html}</tbody>
</table>

<h2>Frozen snapshot counts</h2>
<p class="meta">Frozen forecasts locked at kickoff/first pitch. Should grow through the day and clear overnight.</p>
<table>
<thead><tr><th>Sport</th><th>Frozen count</th></tr></thead>
<tbody>{freeze_html}</tbody>
</table>

<h2>Odds openings tracked</h2>
<p class="meta">Immutable first-seen O/U totals per game. Zero = odds pipeline down (check ODDS_API_KEY env var or The Odds API status).</p>
<table>
<thead><tr><th>Sport</th><th>Openings tracked</th></tr></thead>
<tbody>{"".join(f"<tr><td>{label}</td><td>{n}</td></tr>" for label, n in odds_openings)}</tbody>
</table>

<p class="meta" style="margin-top:2rem">
Checked at {now_utc.isoformat()}. See also: <a href="/admin/nws-health">/admin/nws-health</a>.
</p>
</body></html>"""
    return Response(body, mimetype="text/html")


@app.route("/admin/rebuild-mlb", methods=["POST"])
@_admin_required
def admin_rebuild_mlb():
    """Force an immediate rebuild of today+tomorrow MLB slate on THIS worker.

    Same code path as the 25-min warmer — safe to call on demand. Useful when
    Kevin notices the slate is missing a game (e.g. late-announced doubleheader
    makeup) and doesn't want to wait for the next warmer cycle.

    Note on multi-worker: this only rebuilds THIS worker's cache. If gunicorn
    is running multiple workers, the OTHER workers' caches remain unchanged
    until they hit their own warmer cycle. Hit the endpoint a few times to
    increase the odds of round-robin reaching each worker.
    """
    import mlb.cache as _mlb_cache
    today    = _mlb_cache._today_eastern_str()
    tomorrow = _mlb_cache._tomorrow_eastern_str()
    _mlb_cache._rebuild(today)
    _mlb_cache._rebuild(tomorrow)
    return redirect("/admin/cache-health")


def _msw_all_url_paths() -> list[str]:
    """Return every URL path mysportsweather.com's sitemap would emit.

    Mirrors the URL-building logic in the /sitemap.xml route but returns
    only paths (not lastmod/changefreq/priority tuples). Used by the
    IndexNow admin push so a single click submits ALL landing pages —
    not just the ~23 static hubs + today's MLB games (which was the old
    behavior and missed all evergreen team/stadium/course/venue pages).

    Duplicates the sitemap's URL enumeration intentionally: the sitemap
    route is SEO-critical and we don't want to refactor it in the same
    change as the IndexNow fix. If we add a new sport later, both places
    need updating.
    """
    paths = [entry[0] for entry in MYSPORTSWEATHER_STATIC_URLS]

    # Evergreen landing pages (all sports)
    for content in STADIUM_CONTENT.values():
        paths.append(f"/mlb/stadium/{content['slug']}")
    for content in TEAM_CONTENT.values():
        paths.append(f"/mlb/team/{content['slug']}")
    for content in NFL_STADIUM_CONTENT.values():
        paths.append(f"/nfl/stadium/{content['slug']}")
    for content in TEAM_CONTENT_NFL.values():
        paths.append(f"/nfl/team/{content['slug']}")
    for content in TRACK_CONTENT.values():
        paths.append(f"/nascar/track/{content['slug']}")
    for content in COURSE_CONTENT.values():
        paths.append(f"/golf/course/{content['slug']}")
    for slug in CFB_STADIUM_SLUG_MAP:
        paths.append(f"/ncaaf/stadium/{slug}")
    for content in TEAM_CONTENT_MLS.values():
        paths.append(f"/mls/team/{content['slug']}")
    for content in STADIUM_CONTENT_MLS.values():
        paths.append(f"/mls/stadium/{content['slug']}")
    for content in TENNIS_VENUE_CONTENT.values():
        paths.append(f"/tennis/venue/{content['slug']}")
    for content in TEAM_CONTENT_PREM.values():
        paths.append(f"/prem/team/{content['slug']}")
    for content in STADIUM_CONTENT_PREM.values():
        paths.append(f"/prem/stadium/{content['slug']}")
    for content in TEAM_CONTENT_IPL.values():
        paths.append(f"/ipl/team/{content['slug']}")
    for content in GROUND_CONTENT_IPL.values():
        paths.append(f"/ipl/ground/{content['slug']}")

    # MLB per-game URLs (today + tomorrow)
    for d in (_eastern_today(), _eastern_tomorrow()):
        slate, _ = get_slate(d, allow_build=False)
        if not slate:
            continue
        paths.append(f"/mlb/{d}")
        for g in slate:
            paths.append(f"/mlb/{d}/{g['slug']}")

    # NFL per-game URLs across the ~8-day cache window
    try:
        nfl_games, _ = get_nfl_slate(allow_build=False)
        if nfl_games:
            for g in nfl_games:
                d_iso = g.get("kickoff_date_eastern")
                slug = g.get("slug")
                if d_iso and slug:
                    paths.append(f"/nfl/{d_iso}/{slug}")
    except Exception as e:
        print(f"[indexnow] NFL dynamic URLs failed: {e}", flush=True)

    # NCAAF per-game URLs — same gap as the sitemap had (fixed 2026-09-01).
    # IndexNow is how Bing/Yandex learn about a URL within minutes instead
    # of waiting for a crawl, which matters most for game pages that are
    # only relevant for a few days.
    try:
        cfb_games, _ = get_cfb_slate(allow_build=False)
        if cfb_games:
            for g in cfb_games:
                d_iso = g.get("kickoff_date_eastern")
                slug = g.get("slug")
                if d_iso and slug:
                    paths.append(f"/ncaaf/{d_iso}/{slug}")
    except Exception as e:
        print(f"[indexnow] NCAAF dynamic URLs failed: {e}", flush=True)

    # Premier League per-match URLs
    try:
        prem_matches, _ = get_prem_slate(allow_build=False)
        if prem_matches:
            for m in prem_matches:
                d_iso = m.get("date_local")
                slug = m.get("slug")
                if d_iso and slug:
                    paths.append(f"/prem/{d_iso}/{slug}")
    except Exception as e:
        print(f"[indexnow] Premier League dynamic URLs failed: {e}", flush=True)

    # MLS per-match URLs
    try:
        mls_slate, _ = get_mls_slate(allow_build=False)
        if mls_slate:
            for m in mls_slate:
                d_iso = m.get("date_local")
                slug = m.get("slug")
                if d_iso and slug:
                    paths.append(f"/mls/{d_iso}/{slug}")
    except Exception as e:
        print(f"[indexnow] MLS dynamic URLs failed: {e}", flush=True)

    # Tennis Grand Slam URLs (only when active)
    if is_any_slam_active():
        paths.append("/tennis")
        slam = active_slam()
        if slam:
            paths.append(f"/tennis/{slam['slam_id']}")
            slam_slate, _ = get_slam_slate_by_id(slam["slam_id"])
            if slam_slate and slam_slate.get("days"):
                for day in slam_slate["days"]:
                    d_iso = day["date_local"].isoformat()
                    paths.append(f"/tennis/{slam['slam_id']}/{d_iso}")

    # De-duplicate while preserving order
    seen = set()
    unique = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    unique = [p for p in unique if not _hidden_from_google(p)]
    return unique


@app.route("/admin/indexnow", methods=["GET", "POST"])
@_admin_required
def admin_indexnow_push():
    """Manual IndexNow push of current sitemap URLs to Bing/Yandex/ChatGPT-search.

    Submits the FULL sitemap URL list (~400 URLs including every evergreen
    landing page + active per-game URLs), not just the static hubs. IndexNow
    accepts up to 10K URLs per request so a single push covers everything.
    """
    brand = get_site_brand(request.host)
    if not brand["is_product_site"]:
        return Response("IndexNow only configured for mysportsweather.com.", 400)

    base_url = brand["site_url"]

    if request.method == "POST":
        paths = _msw_all_url_paths()
        urls = [f"{base_url}{p}" for p in paths]
        ok = indexnow_notify(urls, host="mysportsweather.com")
        msg = f"Pushed {len(urls)} URLs to IndexNow. Result: {'OK' if ok else 'FAILED (check logs)'}"
        return Response(
            f"<html><body><p>{msg}</p><p><a href='/admin/indexnow'>Back</a></p></body></html>",
            mimetype="text/html"
        )

    return Response(
        "<html><body>"
        "<h2>IndexNow push</h2>"
        "<p>Pushes the sitemap URL list to Bing/Yandex (and indirectly ChatGPT search).</p>"
        f"<p>Verification file: <a href='/{INDEXNOW_KEY}.txt'>/{INDEXNOW_KEY}.txt</a></p>"
        "<form method='POST'><button type='submit'>Push now</button></form>"
        "</body></html>",
        mimetype="text/html"
    )


# ── Horse racing routes ─────────────────────────────────────────────
# Hand-curated marquee US thoroughbred stakes days. WeatherAPI primary
# (via horse.slate), HRRR toggle overlay per race, freeze-at-post-time
# for post-race review.

@app.route("/horse")
def horse_root():
    """Horse racing stakes-day hub. Lists upcoming Grade 1/2 stakes
    with high/wind/precip summary tiles. Deep-links into per-race
    detail pages with hourly + HRRR toggle.
    """
    slate, meta = get_horse_slate(allow_build=True)
    return render_template(
        "horse/slate.html",
        slate=slate,
        meta=meta,
        canonical_path="/horse",
    )


@app.route("/horse/<race_id>")
def horse_race(race_id):
    """Per-race detail: hourly forecast around post time + HRRR + freeze."""
    race_seed = get_horse_stakes_race(race_id)
    if not race_seed:
        abort(404)
    try:
        race = build_horse_stakes_day(race_seed)
    except Exception as e:
        print(f"[horse.race] build failed for {race_id}: {e}", flush=True)
        race = {**race_seed, "track_meta": None, "day_summary": None,
                "day_hourly": [], "day_hrrr": [], "post_time_period": None,
                "forecast_source": "unavailable", "build_err": str(e),
                "race_date": None}
    return render_template(
        "horse/race.html",
        race=race,
        canonical_path=f"/horse/{race_id}",
    )


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def server_error(e):
    """Any uncaught exception in a route handler shows the maintenance page
    instead of Flask's default traceback / generic 500. Kevin gets a nicer
    error signal via Render logs; users see 'Kevin is working on it...'.

    Note: this does NOT catch worker deadlocks, timeouts, OOM kills, or
    Render platform outages — in those cases Flask isn't running so we
    can't render anything, and users still see a gateway error page.
    """
    # Best-effort log; don't let the error handler itself crash
    try:
        import traceback as _tb
        print(f"[app.errorhandler 500] {type(e).__name__}: {e}", flush=True)
        _tb.print_exc()
    except Exception:
        pass
    try:
        return render_template("maintenance.html"), 503
    except Exception:
        # If even the template fails, fall back to a plain string so the
        # user gets *something* instead of a generic Flask error page.
        return (
            "Kevin is working on making the site better right now... "
            "check back in 2 minutes.",
            503,
        )


# EOF-CANARY 2026-07-15-indexnow-full-push

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
