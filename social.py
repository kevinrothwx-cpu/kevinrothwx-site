"""social — screen-grab forecast cards for X / Instagram (2026-11-28).

Kevin: "a really sharp look that I could easily screen grab for social."
Hidden pages, same pattern as embed.py:
    /social                          -> sport picker
    /social/nfl                      -> this week's (and next week's) games
    /social/nfl/<date>/<slug>        -> the card; ?size=x|square|story

The art is drawn in the browser (templates/social/card.html): an original
illustrated stadium, a 3D field with the wind arrow laid on it relative to
the field's measured bearing, and a canvas weather layer (rain, downpour,
snow, flurries, storm, wind, fog, clear). No photos, so no rights issues.

SEO: noindex + nofollow, listed in app._hidden_from_google, not in the
sitemap. Reads the warm caches only, never builds a slate.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, Response, render_template, request

social_bp = Blueprint("social", __name__)

EASTERN = ZoneInfo("America/New_York")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SLUG_RE = re.compile(r"^[a-z0-9-]{1,120}$")
SIZES = {"x": (1200, 675), "square": (1080, 1080), "story": (1080, 1920)}
_COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def _noindex(html: str, status: int = 200):
    resp = Response(html, status=status, mimetype="text/html")
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _compass(deg):
    d = _num(deg)
    if d is None:
        return None
    return _COMPASS[int(((d % 360) + 11.25) // 22.5) % 16]


def _effect(short_forecast: str, pct, temp, wind, gust) -> str:
    """Pick the weather layer. Order matters: storms beat rain, snow beats
    rain, and a dry windy day gets the wind layer."""
    sf = (short_forecast or "").lower()
    pct = pct or 0
    if ("thunder" in sf or "storm" in sf) and pct >= 40:
        return "storm"
    if "snow" in sf or "flurr" in sf or "sleet" in sf or "wintry" in sf:
        if pct >= 60:
            return "snow"
        if pct >= 25:
            return "flurries"
    if ("rain" in sf or "shower" in sf or "drizzle" in sf) and pct >= 25:
        if temp is not None and temp <= 33 and pct >= 40:
            return "snow" if pct >= 60 else "flurries"
        # Back to chance-based intensity (Kevin preferred the heavier look,
        # 2026-11-28). The mismatch with NWS wording like "Light Rain" is a
        # wording question still open; "lightrain" exists in the scene but
        # nothing selects it right now.
        return "downpour" if pct >= 65 else "rain"
    if "fog" in sf or "mist" in sf:
        return "fog"
    if (wind or 0) >= 15 or (gust or 0) >= 25:
        return "wind"
    if pct >= 45:
        return "rain"
    return "clear"


def _wind_relation(wind_deg, bearing):
    """Plain-English wind vs. the field, and the arrow's angle on the
    top-down field: degrees clockwise from "toward the right end zone",
    so 90 = toward the near sideline (the camera side) and 270 = toward the
    far sideline. Same math as the site's field icon in nfl/_macros.html."""
    wd, fb = _num(wind_deg), _num(bearing)
    if wd is None or fb is None:
        return None, None
    wind_to = (wd + 180) % 360
    rel = (wind_to - fb) % 360            # 0 = blowing toward the "right" end zone
    off_axis = min(rel % 180, 180 - rel % 180)   # 0 = along the field, 90 = across
    if off_axis <= 25:
        label = "Blowing down the field"
    elif off_axis >= 65:
        label = "Crosswind"
    else:
        label = "Diagonal wind"      # Kevin: "diagonal", not "quartering"
    return label, round(rel, 1)


def _card_context(raw: dict, date_str: str, slug: str) -> dict:
    venue = raw.get("venue") or {}
    fc = raw.get("forecast") or None
    roof = (venue.get("roof_type") or "open").lower()
    ko = raw.get("kickoff_utc")
    ko_et = ko.astimezone(EASTERN) if isinstance(ko, datetime) else None
    tz_name = venue.get("timezone") or "America/New_York"
    try:
        local_hour = ko.astimezone(ZoneInfo(tz_name)).hour if ko_et else 13
    except Exception:
        local_hour = ko_et.hour if ko_et else 13

    def team(t):
        t = t or {}
        return {"name": t.get("name") or "", "short": t.get("short") or t.get("name") or "",
                "abbrev": t.get("abbrev") or "", "logo": t.get("logo_url") or t.get("logo") or "",
                "color": t.get("color") or "#1e3a8a"}

    temp = wind = gust = pct = None
    conditions = ""
    feels = None
    if fc:
        temp = _num(fc.get("temp"))
        wind = _num(fc.get("wind_speed"))
        gust = _num(fc.get("gust"))
        pct = _num(fc.get("precip_pct"))
        conditions = fc.get("short_forecast") or ""
        feels = _num(fc.get("feels_like"))
    gust_show = bool(fc and fc.get("gust_notable"))
    wind_label, arrow_angle = _wind_relation(fc.get("wind_deg") if fc else None,
                                             venue.get("field_bearing_degrees"))

    if roof == "fixed_dome":
        state, effect = "indoor", "none"
    elif not fc:
        state, effect = "pending", "none"
    else:
        state = "ok"
        effect = _effect(conditions, pct, temp, wind, gust)
        # The downpour picture is chosen from the rain CHANCE, so the NWS
        # wording ("Light Rain" at 99%) can contradict it. Kevin's call
        # (2026-12-03): label every downpour card "Scattered downpours".
        if effect == "downpour":
            conditions = "Scattered downpours"

    if local_hour >= 18 or local_hour < 6:
        tod = "night"
    elif local_hour >= 16:
        tod = "dusk"
    else:
        tod = "day"

    return {
        "sport": "NFL",
        "away": team(raw.get("away")),
        "home": team(raw.get("home")),
        "date_label": ko_et.strftime("%a, %b %-d").upper() if ko_et else "",
        "kickoff_label": (ko_et.strftime("%-I:%M %p ET") if ko_et else ""),
        "venue": venue.get("name") or "",
        "city": venue.get("city") or "",
        "roof": roof,
        "state": state,
        "effect": effect,
        "tod": tod,
        "temp": None if temp is None else round(temp),
        "feels": None if feels is None else round(feels),
        "conditions": conditions,
        "pct": None if pct is None else round(pct),
        "wind": None if wind is None else round(wind),
        "gust": round(gust) if (gust is not None and gust_show) else None,
        "gust_all": round(gust) if gust is not None else None,   # minimal card always shows gusts
        "wind_from": _compass(fc.get("wind_deg")) if fc else None,
        "wind_label": wind_label,
        "arrow_angle": arrow_angle,      # None = no measured field bearing
        "page_url": f"mysportsweather.com/nfl/{date_str}/{slug}",
    }


@social_bp.route("/social")
@social_bp.route("/social/")
@social_bp.route("/social/nfl")
def social_picker():
    from nfl.cache import get_nfl_slate, get_nfl_next_week
    games, _ = get_nfl_slate(allow_build=False)
    rows = []
    for label, src in (("This week", games or []), ("Next week", get_nfl_next_week())):
        items = []
        for g in sorted(src, key=lambda x: x.get("kickoff_utc") or datetime.max):
            ko = g.get("kickoff_utc")
            ko_et = ko.astimezone(EASTERN) if isinstance(ko, datetime) else None
            items.append({
                "away": (g.get("away") or {}).get("name") or "",
                "home": (g.get("home") or {}).get("name") or "",
                "when": ko_et.strftime("%a %b %-d · %-I:%M %p ET") if ko_et else "",
                "venue": (g.get("venue") or {}).get("name") or "",
                "dome": ((g.get("venue") or {}).get("roof_type") == "fixed_dome"),
                "has_fc": bool(g.get("forecast")),
                "url": f"/social/nfl/{g.get('kickoff_date_eastern')}/{g.get('slug')}",
            })
        if items:
            rows.append((label, items))
    return _noindex(render_template("social/picker.html", groups=rows))


@social_bp.route("/social/nfl/<date_str>/<slug>")
def social_card(date_str, slug):
    if not (_DATE_RE.match(date_str or "") and _SLUG_RE.match(slug or "")):
        return _noindex("Not found", 404)
    from nfl.cache import find_game_in_slate
    raw = find_game_in_slate(date_str, slug)
    if not raw:
        return _noindex(render_template("social/picker.html", groups=[], missing=True), 404)
    size = request.args.get("size") or "x"
    if size not in SIZES:
        size = "x"
    # real = the locked-in realistic card; min = same scene, bare-essentials
    # text (no date/kickoff line, no stadium line); art = illustrated.
    # Default is the Minimal realistic card, Kevin's locked-in look
    # (2026-11-28). The other two stay reachable with ?style=real / ?style=art.
    style = request.args.get("style")
    if style not in ("real", "min", "art"):
        style = "min"
    ctx = _card_context(raw, date_str, slug)
    w, h = SIZES[size]
    return _noindex(render_template("social/card.html", c=ctx, c_json=json.dumps(ctx),
                                    size=size, style=style, w=w, h=h, sizes=list(SIZES),
                                    base_path=f"/social/nfl/{date_str}/{slug}"))


def register(app):
    app.register_blueprint(social_bp)


# EOF-CANARY 2026-11-28-social
