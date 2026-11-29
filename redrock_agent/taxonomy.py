"""Validate calendar and email subjects against taxonomy/taxonomy.json.

    python -m redrock_agent lint --calendar data/source/outlook_export_2026H2.csv
    python -m redrock_agent lint --subject "P1 | DECIDE | DEAL | REDR | Project Falcon - IC memo | DUE 2026-12-03"
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache

from .config import ROOT

TAXONOMY_PATH = ROOT / "taxonomy" / "taxonomy.json"


@lru_cache(maxsize=1)
def load() -> dict:
    return json.loads(TAXONOMY_PATH.read_text())


@dataclass
class Check:
    subject: str
    kind: str            # calendar | email
    ok: bool
    fields: dict
    problems: list

    def to_dict(self) -> dict:
        return {"subject": self.subject, "kind": self.kind, "ok": self.ok, "fields": self.fields, "problems": self.problems}


def _codes(tx: dict, fields: dict) -> list[str]:
    problems = []
    if fields.get("type") not in tx["types"]:
        problems.append(f"TYPE '{fields.get('type')}' is not in the registry")
    if fields.get("entity") not in tx["entities"]:
        problems.append(f"ENTITY '{fields.get('entity')}' is not in the registry")
    if fields.get("type") == "FLT" and not re.match(r"^[A-Z]{3}>[A-Z]{3} [A-Z0-9]{2}\d{1,4}$", fields.get("topic", "")):
        problems.append("Flight topic must be ORIG>DEST Carrier#### (e.g. LGA>CLT UA2533)")
    return problems


def check_calendar(subject: str) -> Check:
    tx = load()
    m = re.match(tx["calendar_subject"]["regex"], subject.strip())
    if not m:
        return Check(subject, "calendar", False, {}, [f"Does not match {tx['calendar_subject']['format']}"])
    f = dict(zip(("tier", "type", "entity", "topic", "cadence"), m.groups()))
    p = _codes(tx, f)
    return Check(subject, "calendar", not p, f, p)


def check_email(subject: str) -> Check:
    tx = load()
    m = re.match(tx["email_subject"]["regex"], subject.strip())
    if not m:
        return Check(subject, "email", False, {}, [f"Does not match {tx['email_subject']['format']}"])
    f = dict(zip(("tier", "action", "type", "entity", "topic", "due"), m.groups()))
    p = _codes(tx, f)
    if f["action"] in ("DECIDE", "APPROVE", "ACT") and f["due"] == "NONE":
        p.append(f"{f['action']} emails need a DUE date")
    return Check(subject, "email", not p, f, p)


def suggest_calendar(subject: str, tier: str = "P2", entity: str = "REDR", cadence: str = "ONE",
                     type_code: str = "INT") -> str:
    """Wrap a free-text subject in the convention (a starting point for the EA to correct)."""
    topic = re.sub(r"\s*\|\s*", " - ", subject).strip()[:60]
    return f"{tier} | {type_code} | {entity} | {topic} | {cadence}"
