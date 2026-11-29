"""Normalized calendar event and subject-line parsing."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime

SUBJECT_RE = re.compile(
    r"^(P1|P2|P3|TR|HD) \| ([A-Z0-9x]{2,5}) \| ([A-Z]{4}) \| (.+?) \| (WKLY|BIWK|MTHLY|QTR|ONE)$"
)
FLIGHT_RE = re.compile(r"^([A-Z]{3})>([A-Z]{3})(?: ([A-Z0-9]{2})(\d{1,4}))?$")

# Lower number = more important. Travel is fixed once booked; heads-down moves only for a P1.
RANK = {"P1": 1, "TR": 2, "HD": 3, "P2": 4, "P3": 5, None: 6}
COLORS = {"P1": "Red", "P2": "Orange", "P3": "Mustard", "TR": "Blue", "HD": "Purple", None: "Gray"}


def parse_meta(description: str) -> dict:
    """Read the '[META] Key=Value; Key=Value' block from an invite body."""
    if not description or "[META]" not in description:
        return {}
    block = description.split("[META]", 1)[1].strip().splitlines()[0]
    out = {}
    for part in block.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


@dataclass
class Event:
    subject: str
    start: datetime
    end: datetime
    all_day: bool = False
    organizer: str = ""
    required: list = field(default_factory=list)
    optional: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    location: str = ""
    show_as: str = "Busy"
    meta: dict = field(default_factory=dict)
    source: str = "outlook_csv"
    source_id: str = ""

    # parsed from subject
    priority: str | None = None
    type_code: str | None = None
    entity: str | None = None
    topic: str = ""
    cadence: str | None = None
    naming_ok: bool = True

    def __post_init__(self):
        m = SUBJECT_RE.match(self.subject.strip())
        if m:
            self.priority, self.type_code, self.entity, self.topic, self.cadence = m.groups()
        else:
            self.naming_ok = False
            self.topic = self.subject
            # fall back to the Outlook category for the tier
            for c in self.categories:
                for tok in ("P1", "P2", "P3", "TR", "HD"):
                    if c.startswith(tok + " "):
                        self.priority = tok

    @property
    def event_id(self) -> str:
        if self.source_id:
            return self.source_id
        raw = f"{self.subject}|{self.start.isoformat()}"
        return hashlib.sha1(raw.encode()).hexdigest()[:12]

    @property
    def series_id(self) -> str | None:
        return self.meta.get("SeriesID")

    @property
    def day(self) -> date:
        return self.start.date()

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def is_travel(self) -> bool:
        return self.priority == "TR"

    @property
    def is_meeting(self) -> bool:
        return self.priority in ("P1", "P2", "P3")

    @property
    def is_virtual(self) -> bool:
        from .config import SETTINGS
        return any(v.lower() in (self.location or "").lower() for v in SETTINGS.virtual_markers)

    @property
    def needs_nyc(self) -> bool:
        from .config import SETTINGS
        loc = self.location or ""
        return (not self.is_virtual) and any(m in loc for m in SETTINGS.nyc_in_person_markers)

    @property
    def flight(self):
        """(origin, dest, carrier, number) for FLT events, else None."""
        if self.type_code != "FLT":
            return None
        m = FLIGHT_RE.match(self.topic)
        return m.groups() if m else None

    def label(self) -> str:
        return f"{self.start:%a %b %-d} {self.start:%-I:%M %p}  {self.subject}"

    def brief(self) -> dict:
        return {
            "id": self.event_id, "subject": self.subject, "topic": self.topic,
            "priority": self.priority, "color": COLORS.get(self.priority, "Gray"),
            "type": self.type_code, "entity": self.entity, "cadence": self.cadence,
            "series_id": self.series_id, "date": self.start.strftime("%Y-%m-%d"),
            "day": self.start.strftime("%a %b %-d"),
            "start": self.start.strftime("%-I:%M %p"), "end": self.end.strftime("%-I:%M %p"),
            "location": self.location, "organizer": self.organizer,
        }
