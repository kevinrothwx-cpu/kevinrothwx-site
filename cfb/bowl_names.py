"""cfb.bowl_names: readable bowl / playoff labels for CFB game pages (2026-12-31).

Kevin: people search "Rose Bowl weather", but game pages only said the teams.
The schedule feeds already carry the bowl name (CFBD `notes`, ESPN
`competitions[0].notes[0].headline`); this turns it into a clean label.

    "College Football Playoff Quarterfinal at the Rose Bowl Presented by Prudential"
        -> ("Rose Bowl", "CFP Quarterfinal")
    "College Football Playoff First Round Game"   -> ("CFP First Round", None)
    "TaxSlayer Gator Bowl"                         -> ("TaxSlayer Gator Bowl", None)
    "Rose Bowl Game presented by Prudential"       -> ("Rose Bowl Game", None)

Sponsor names are kept (people search "Duke's Mayo Bowl"); only the
"presented by ..." tail is dropped. Anything that isn't recognizably a bowl
or playoff game returns (None, None), so regular-season pages never change.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

_PRESENTED = re.compile(r"\s+presented\s+by\s+.*$", re.I)
_CFP = re.compile(r"^college football playoff\s+(?P<round>.+?)(?:\s+game)?(?:\s+at\s+the\s+(?P<bowl>.+))?$", re.I)


def bowl_label(notes: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """(bowl_name, playoff_round) for a schedule note, or (None, None)."""
    text = _PRESENTED.sub("", (notes or "").strip()).strip(" -·,")
    if not text:
        return None, None
    m = _CFP.match(text)
    if m:
        rnd = "CFP " + m.group("round").strip().title().replace("Of", "of")
        bowl = (m.group("bowl") or "").strip() or None
        return (bowl, rnd) if bowl else (rnd, None)
    if re.search(r"\bbowl\b|\bclassic\b|\bchampionship\b", text, re.I):
        return text, None
    return None, None
