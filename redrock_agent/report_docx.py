"""Fill the Word template with a look-ahead report."""
from __future__ import annotations

import copy
from datetime import date, datetime
from pathlib import Path

from docxtpl import DocxTemplate

from .config import SETTINGS
from .reference import Reference

TIER_HEX = {"P1": "F4CCCC", "P2": "FCE5CD", "P3": "FFF2CC", "TR": "CFE2F3", "HD": "D9D2E9",
            "GREEN": "D9EAD3", None: "EFEFEF"}
SEV_HEX = {"High": "F4CCCC", "Medium": "FCE5CD", "Low": "EFEFEF"}


def _tint(ev: dict) -> dict:
    ev = dict(ev)
    ev["hex"] = TIER_HEX.get(ev.get("priority"), "EFEFEF")
    return ev


def context(report: dict, ref: Reference) -> dict:
    r = copy.deepcopy(report)
    for a in r["actions"]:
        a["sev_hex"] = SEV_HEX[a["severity"]]
        a["day"] = date.fromisoformat(a["date"]).strftime("%a %b %-d")
    for c in r["conflicts"]:
        c["sev_hex"] = SEV_HEX[c["severity"]]
        c["keep"], c["miss"] = _tint(c["keep"]), _tint(c["miss"])
    for m in r["can_miss"]:
        m["event"] = _tint(m["event"])
    for x in r["recurring"]:
        x["sev_hex"] = SEV_HEX[x["severity"]]
    for t in r["trips"]:
        for g in t["gaps"]:
            g["sev_hex"] = SEV_HEX[g["severity"]]
    legend = [dict(k, hex=TIER_HEX.get(k["token"], "EFEFEF")) for k in ref.categories]
    generated = datetime.fromisoformat(r["meta"]["generated_at"])
    return {**r, "s": r["summary"], "legend": legend,
            "generated_label": generated.strftime("%b %-d, %Y %-I:%M %p")}


def render(report: dict, ref: Reference, out_path: Path | None = None,
           template: Path | None = None) -> Path:
    tpl = DocxTemplate(str(template or SETTINGS.template_path))
    tpl.render(context(report, ref), autoescape=True)
    if out_path is None:
        SETTINGS.reports_dir.mkdir(parents=True, exist_ok=True)
        out_path = SETTINGS.reports_dir / f"Lookahead_{report['meta']['window_start']}_to_{report['meta']['window_end']}.docx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tpl.save(str(out_path))
    return out_path
