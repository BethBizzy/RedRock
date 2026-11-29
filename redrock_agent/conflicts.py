"""Overlapping events: which one wins, can the other be missed, who covers it."""
from __future__ import annotations

from dataclasses import dataclass

from .models import RANK, Event
from .reference import Reference
from .rules import Cover, cover_for


@dataclass
class Conflict:
    keep: Event
    miss: Event
    overlap_min: int
    kind: str
    can_miss: bool
    cover: str | None
    rule_id: str
    action: str
    severity: str

    def to_dict(self, idx: int) -> dict:
        return {
            "id": f"X{idx:03d}", "date": self.keep.start.strftime("%Y-%m-%d"),
            "day": min(self.keep.start, self.miss.start).strftime("%a %b %-d"),
            "keep": self.keep.brief(), "miss": self.miss.brief(), "overlap_min": self.overlap_min,
            "kind": self.kind, "kind_label": KIND_LABEL[self.kind], "can_miss": self.can_miss,
            "cover": self.cover or "", "rule_id": self.rule_id, "action": self.action, "severity": self.severity,
        }


KIND_LABEL = {
    "P1_VS_P1": "Two can't-miss meetings",
    "P1_VS_FLIGHT": "Can't-miss meeting during a flight",
    "P1_VS_GROUND": "Can't-miss meeting during a car ride",
    "MEETING_VS_FLIGHT": "Meeting during a flight",
    "MEETING_VS_GROUND": "Meeting during a car ride",
    "REBOOK_FOCUS": "Heads-down block overlapped",
    "DELEGATE": "Can miss: send cover",
    "SCHEDULE_OVER": "Can miss: schedule over",
    "SAME_TIER": "Same-tier double booking",
    "TRAVEL_OVERLAP": "Travel segments overlap",
}


def _pick(a: Event, b: Event, ref: Reference) -> tuple[Event, Event]:
    """Return (keep, miss)."""
    ra, rb = RANK[a.priority], RANK[b.priority]
    if ra != rb:
        return (a, b) if ra < rb else (b, a)
    # same tier: miss the one that has a named person to cover it, else the later one
    ca, cb = cover_for(a, ref), cover_for(b, ref)
    if bool(ca.cover) != bool(cb.cover):
        return (b, a) if ca.cover else (a, b)
    return (a, b) if a.start <= b.start else (b, a)


def _classify(keep: Event, miss: Event, c: Cover) -> tuple[str, bool, str | None, str, str]:
    """-> kind, can_miss, cover, action, severity"""
    kp, mp = keep.priority, miss.priority
    if kp == "TR" and mp == "TR":
        return "TRAVEL_OVERLAP", False, None, "Travel segments overlap; EA to re-time the bookings.", "Medium"
    if kp == "P1" and mp == "P1":
        return ("P1_VS_P1", False, c.cover,
                f"Two P1s: Elena picks today. Then: {c.how}", "High")
    if "TR" in (kp, mp):
        travel, other = (keep, miss) if kp == "TR" else (miss, keep)
        flight = travel.type_code == "FLT"
        if other.priority == "P1":
            if flight:
                return ("P1_VS_FLIGHT", False, c.cover if other is miss else None,
                        "Elena is in the air. Move the P1 or change the flight (D11: only the EA changes travel).",
                        "High")
            if other.is_virtual:
                return ("P1_VS_GROUND", False, None,
                        "Elena joins by phone from the car; send dial-in and pre-read to her phone.", "Medium")
            return ("P1_VS_GROUND", False, None,
                    "In-person P1 overlaps ground transport. Re-time the car or make the meeting virtual.", "High")
        oc = c if other is miss else None
        kind = "MEETING_VS_FLIGHT" if flight else "MEETING_VS_GROUND"
        if other.priority == "HD":
            return kind, True, None, "Rebook the heads-down block the same week (D10).", "Low"
        if oc and oc.cover:
            return kind, True, oc.cover, oc.how, "Medium" if other.priority == "P2" else "Low"
        if oc:
            return kind, True, None, oc.how, "Medium" if other.priority == "P2" else "Low"
        return kind, True, None, "Travel conflicts with this; EA to adjust.", "Medium"
    if mp == "HD":
        return "REBOOK_FOCUS", True, None, c.how, "Low"
    if kp == mp:
        if c.can_miss:
            return "SAME_TIER", True, c.cover, c.how, "Medium" if mp == "P2" else "Low"
        return "SAME_TIER", False, c.cover, c.how, "High"
    if mp == "P3":
        return "SCHEDULE_OVER", True, c.cover, c.how, "Low"
    if c.can_miss:
        return "DELEGATE", True, c.cover, c.how, "Medium"
    return "SAME_TIER", False, c.cover, c.how, "High"


def find_conflicts(events: list[Event], ref: Reference) -> list[Conflict]:
    timed = [e for e in events if not e.all_day]
    timed.sort(key=lambda e: e.start)
    out: list[Conflict] = []
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            if b.start >= a.end:
                break
            overlap = int((min(a.end, b.end) - max(a.start, b.start)).total_seconds() // 60)
            if overlap <= 0:
                continue
            keep, miss = _pick(a, b, ref)
            c = cover_for(miss, ref)
            kind, can_miss, cover, action, sev = _classify(keep, miss, c)
            out.append(Conflict(keep, miss, overlap, kind, can_miss, cover, c.rule_id, action, sev))
    return out
