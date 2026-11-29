"""Trips on the calendar and the bookings that are missing from them.

A trip is built from flight events (TR | FLT | ENTITY | ORIG>DEST Carrier#### | ONE).
For every trip the agent expects:
  outbound flight, car to the departure airport, car from the arrival airport,
  a hotel for every night away, a return flight, a car to the return airport,
  and a car home. It also flags in-person New York meetings while Elena is away,
  flights with no flight number, and planned trips that have no flight at all.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .config import SETTINGS
from .models import Event
from .reference import Reference


@dataclass
class Gap:
    gap_type: str
    date: date
    detail: str
    severity: str
    action: str

    def to_dict(self) -> dict:
        return {"gap_type": self.gap_type, "label": GAP_LABEL[self.gap_type],
                "date": self.date.isoformat(), "day": self.date.strftime("%a %b %-d"),
                "detail": self.detail, "severity": self.severity, "action": self.action}


GAP_LABEL = {
    "NO_OUTBOUND_FLIGHT": "No outbound flight",
    "NO_CAR_TO_AIRPORT": "No car to the airport",
    "NO_CAR_FROM_AIRPORT": "No car from the airport",
    "NO_HOTEL": "No hotel",
    "NO_RETURN_FLIGHT": "No return flight",
    "NO_CAR_HOME": "No car home",
    "MISSING_FLIGHT_NUMBER": "Flight number missing",
    "IN_PERSON_WHILE_AWAY": "In-person NYC meeting while away",
}


@dataclass
class Trip:
    destination: str
    depart: date
    outbound: Event | None
    ret: Event | None
    segments: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    purpose: str = ""

    @property
    def key(self) -> str:
        return f"{self.destination} {self.depart:%Y-%m-%d}"

    @property
    def return_date(self) -> date | None:
        return self.ret.day if self.ret else None

    @property
    def nights(self) -> int:
        return (self.return_date - self.depart).days if self.return_date else 0

    @property
    def status(self) -> str:
        if any(g.severity == "High" for g in self.gaps):
            return "Action needed"
        return "Check" if self.gaps else "Fully booked"

    def to_dict(self) -> dict:
        return {
            "key": self.key, "destination": self.destination, "purpose": self.purpose,
            "depart": self.depart.isoformat(), "depart_label": self.depart.strftime("%a %b %-d"),
            "return": self.return_date.isoformat() if self.return_date else None,
            "return_label": self.return_date.strftime("%a %b %-d") if self.return_date else "Not booked",
            "nights": self.nights, "status": self.status,
            "segments": [s.brief() for s in sorted(self.segments, key=lambda s: (s.start, s.all_day is False))],
            "gaps": [g.to_dict() for g in self.gaps],
        }


def _city(code: str) -> str:
    return SETTINGS.airports.get(code, code)


def _gnd(events, d: date, test) -> Event | None:
    return next((e for e in events if e.type_code == "GND" and e.day == d and test(e)), None)


def build_trips(events: list[Event], ref: Reference, start: date, end: date) -> list[Trip]:
    tr = [e for e in events if e.is_travel]
    flights = [e for e in tr if e.type_code == "FLT"]
    trips: list[Trip] = []
    used: set = set()
    for f in sorted(flights, key=lambda e: e.start):
        fl = f.flight
        if not fl or f.event_id in used:
            continue
        orig, dest = fl[0], fl[1]
        if orig not in SETTINGS.home_airports:
            continue
        if not (start <= f.day <= end):
            continue
        used.add(f.event_id)
        dest_city = f.meta.get("Destination") or _city(dest)
        ret = next((r for r in sorted(flights, key=lambda e: e.start)
                    if r.flight and r.flight[0] == dest and r.flight[1] in SETTINGS.home_airports
                    and f.start < r.start <= f.start + timedelta(days=10) and r.event_id not in used), None)
        if ret:
            used.add(ret.event_id)
        trips.append(Trip(dest_city, f.day, f, ret, purpose=f.meta.get("TripPurpose", "")))

    for t in trips:
        _check(t, events, tr)

    # Planned trips (travel log) in the window with no flight on the calendar
    booked = {(t.destination, t.depart) for t in trips}
    for p in ref.trips:
        d = date.fromisoformat(p["depart_date"])
        if start <= d <= end and (p["destination"], d) not in booked:
            t = Trip(p["destination"], d, None, None, purpose=p["purpose"])
            t.gaps.append(Gap("NO_OUTBOUND_FLIGHT", d, f"Itinerary says {p['destination']} on {d:%b %-d} "
                              f"({p['purpose']}) but no flight is on the calendar.", "High",
                              "Book the flight or remove the trip from the travel log."))
            trips.append(t)
    trips.sort(key=lambda t: t.depart)
    return trips


def _check(t: Trip, events: list[Event], tr: list[Event]) -> None:
    f, r = t.outbound, t.ret
    orig, dest = f.flight[0], f.flight[1]
    t.segments.append(f)
    if not f.flight[2]:
        t.gaps.append(Gap("MISSING_FLIGHT_NUMBER", f.day, f"{f.topic} has no carrier / flight number.",
                          "Medium", "Add the confirmed flight number to the subject."))

    to_ap = _gnd(tr, f.day, lambda e: orig in e.location.split("->")[-1] and e.end <= f.start + timedelta(minutes=5))
    if to_ap:
        t.segments.append(to_ap)
    else:
        t.gaps.append(Gap("NO_CAR_TO_AIRPORT", f.day, f"Nothing booked to get Elena to {orig} for {f.topic} "
                          f"at {f.start:%-I:%M %p}.", "High", f"Book a car to {orig}, arriving 75 minutes before departure."))

    from_ap = _gnd(tr, f.day if f.end.date() == f.day else f.end.date(),
                   lambda e: e.location.startswith(dest) and e.start >= f.end - timedelta(minutes=5))
    if from_ap:
        t.segments.append(from_ap)
    else:
        t.gaps.append(Gap("NO_CAR_FROM_AIRPORT", f.day, f"No car from {dest} after {f.topic} lands at "
                          f"{f.end:%-I:%M %p}.", "High", f"Book a car from {dest} to the hotel or venue."))

    last_night = (r.day if r else f.day + timedelta(days=1))
    d = f.day
    while d < last_night:
        h = next((e for e in tr if e.type_code == "HTL" and e.day == d), None)
        if h:
            t.segments.append(h)
        else:
            t.gaps.append(Gap("NO_HOTEL", d, f"No hotel on the calendar for the night of {d:%a %b %-d} in "
                              f"{t.destination}.", "High", f"Book a hotel in {t.destination} and add it as an all-day TR | HTL event."))
        d += timedelta(days=1)

    if not r:
        t.gaps.append(Gap("NO_RETURN_FLIGHT", f.day, f"No flight back from {dest} after {f.topic}.", "High",
                          f"Book the return {dest}>{orig} flight once the {t.destination} schedule is final."))
    else:
        t.segments.append(r)
        if not r.flight[2]:
            t.gaps.append(Gap("MISSING_FLIGHT_NUMBER", r.day, f"{r.topic} has no carrier / flight number.",
                              "Medium", "Add the confirmed flight number to the subject."))
        to_ret = _gnd(tr, r.day, lambda e: dest in e.location.split("->")[-1] and e.end <= r.start + timedelta(minutes=5))
        if to_ret:
            t.segments.append(to_ret)
        else:
            t.gaps.append(Gap("NO_CAR_TO_AIRPORT", r.day, f"No car to {dest} for the return {r.topic}.", "High",
                              f"Book a car to {dest}, arriving 75 minutes before departure."))
        home = _gnd(tr, r.end.date(), lambda e: e.location.startswith(r.flight[1]) and e.start >= r.end - timedelta(minutes=5))
        if home:
            t.segments.append(home)
        else:
            t.gaps.append(Gap("NO_CAR_HOME", r.day, f"No car from {r.flight[1]} after {r.topic} lands at "
                              f"{r.end:%-I:%M %p}.", "Medium", f"Book a car from {r.flight[1]} to home."))

    # In-person New York meetings while Elena is away
    away_from = f.start
    away_to = r.end if r else datetime.combine(f.day + timedelta(days=1), datetime.max.time())
    for e in events:
        if e.is_meeting and not e.all_day and e.needs_nyc and e.start < away_to and e.end > away_from:
            sev = "High" if e.priority == "P1" else "Medium" if e.priority == "P2" else "Low"
            t.gaps.append(Gap("IN_PERSON_WHILE_AWAY", e.day,
                              f"{e.subject} ({e.start:%a %-I:%M %p}, {e.location}) needs Elena in New York, "
                              f"but she is in {t.destination}.", sev,
                              "Add a Teams link so she can join remotely, or send the named cover."))
