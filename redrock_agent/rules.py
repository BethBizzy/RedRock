"""Delegation rules D1-D11: can Elena miss this, and who covers it?"""
from __future__ import annotations

from dataclasses import dataclass

from .config import SETTINGS
from .models import Event
from .reference import Reference

NON_PERSON = {"None", "None - chair", "Reschedule same week", "Reschedule", "Written update",
              "Async email", "Watch recording", ""}


@dataclass
class Cover:
    can_miss: bool
    cover: str | None      # a person, or None
    rule_id: str
    how: str               # one line: what the cover / EA does


def _rule_for(e: Event) -> str:
    t, p, topic = e.type_code, e.priority, e.topic.lower()
    if p == "TR":
        return "D11"
    if p == "HD":
        return "D10"
    if p == "P3":
        return "D9"
    if p == "P1":
        if t == "BRD":
            return "D1"
        if "investment committee" in topic or "valuation committee" in topic:
            return "D2"
        if t == "1x1" and "ceo" in topic:
            return "D3"
        if t == "MBR":
            return "D4"
        return "D5"
    # P2
    if t in ("PCO", "MBR"):
        return "D6"
    if t in ("INT", "ADM"):
        return "D7"
    if t == "1x1":
        return "D6" if e.entity and e.entity != "REDR" else "D8"
    return "D8"


def _redrock_colleague(name: str, ref: Reference) -> bool:
    p = ref.people.get(name)
    return bool(p) and p["entity_code"] == "REDR" and name not in (SETTINGS.executive, SETTINGS.ea)


def cover_for(e: Event, ref: Reference) -> Cover:
    rule = _rule_for(e)
    series = ref.series.get(e.series_id or "")
    delegate = (series or {}).get("delegate", "") or e.meta.get("Delegate", "")
    t, topic = e.type_code, e.topic.lower()

    if rule == "D11":
        return Cover(False, None, rule, "Travel is fixed once booked; only the EA changes it.")
    if rule == "D10":
        return Cover(True, None, rule, "Heads-down moves only for a P1; rebook the same week, same length.")
    if rule == "D9":
        who = delegate if delegate not in NON_PERSON and delegate != e.organizer else None
        how = {"Watch recording": "Watch the recording.", "Written update": "Decline and ask for a written update."}.get(
            delegate, "Book over it; decline and ask for a written update.")
        return Cover(True, who, rule, how)
    if rule == "D1":
        return Cover(False, "David Asante", rule,
                     "Can't miss. If unavoidable, David Asante sits as alternate director; notify the company GC "
                     "and board chair 5 business days ahead.")
    if rule == "D2":
        who = "Samuel Greer" if "valuation" in topic else "David Asante"
        return Cover(False, who, rule, f"Can't miss. {who} can chair; Elena votes by email within 24h.")
    if rule == "D3":
        return Cover(False, None, rule, "Not delegated. Move it within the same week; offer 2 alternate slots.")
    if rule == "D4":
        who = delegate if delegate not in NON_PERSON else SETTINGS.entity_cover.get(e.entity or "", None)
        return Cover(True, who, rule, f"{who} attends only if a P1 conflicts; 3-bullet summary within 24h.")
    if rule == "D5":
        if t == "DEAL":
            who = e.organizer if _redrock_colleague(e.organizer, ref) else "Isaac Novak"
            return Cover(False, who, rule, f"Can't miss. Escalate to Elena today; {who} is the fallback.")
        return Cover(False, None, rule, "Can't miss and no cover. Escalate to Elena today.")

    # P2: D6 / D7 / D8
    if delegate and delegate not in NON_PERSON:
        who = delegate
    elif t == "DEAL":
        who = e.organizer if e.organizer in ("Isaac Novak", "Ana Ruiz") else "Isaac Novak"
    elif t == "LP":
        who = "Camille Durand"
    elif t == "HIRE":
        who = "Mei Tanaka"
    elif t == "ADM":
        who = SETTINGS.ea
    elif t == "INT" and _redrock_colleague(e.organizer, ref):
        who = e.organizer
    else:
        who = SETTINGS.entity_cover.get(e.entity or "", "Priyanka Shah")
    if delegate == "Async email":
        return Cover(True, SETTINGS.ea, rule, "Skip; EA sends the priorities by email.")
    how = {
        "D6": f"Swap {who} onto the invite, keep Elena optional; summary within 24h.",
        "D7": f"{who} runs it; action items posted in Teams.",
        "D8": f"Ask the organizer if {who} can attend instead; debrief by email the same day.",
    }[rule]
    return Cover(True, who, rule, how)
