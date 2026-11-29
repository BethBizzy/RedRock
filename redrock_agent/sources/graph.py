"""Live source: Microsoft Graph calendarView (Outlook / Exchange Online).

Uses the client-credentials flow with an Entra ID app registration that has the
application permission Calendars.Read (admin consent required). Set:

    GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET, GRAPH_USER (UPN of the executive)

Events come back in Eastern time and are mapped onto the same Event model the
CSV source uses, so every check runs unchanged. This adapter is written to the
documented Graph v1.0 API but has not been run against a live tenant here.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import requests

from ..models import Event, parse_meta

GRAPH = "https://graph.microsoft.com/v1.0"
TZ = "Eastern Standard Time"


def _token() -> str:
    tenant = os.environ["GRAPH_TENANT_ID"]
    r = requests.post(
        f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        data={"client_id": os.environ["GRAPH_CLIENT_ID"],
              "client_secret": os.environ["GRAPH_CLIENT_SECRET"],
              "scope": "https://graph.microsoft.com/.default",
              "grant_type": "client_credentials"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _dt(obj: dict) -> datetime:
    return datetime.fromisoformat(obj["dateTime"][:19])


def load(start: datetime, end: datetime) -> list[Event]:
    """Fetch every instance (recurring ones expanded) between start and end."""
    user = os.environ["GRAPH_USER"]
    headers = {"Authorization": f"Bearer {_token()}", "Prefer": f'outlook.timezone="{TZ}", outlook.body-content-type="text"'}
    url = f"{GRAPH}/users/{user}/calendarView"
    params = {
        "startDateTime": start.isoformat(), "endDateTime": end.isoformat(), "$top": "200",
        "$select": "id,subject,start,end,isAllDay,organizer,attendees,categories,location,showAs,body,seriesMasterId,type,isCancelled",
    }
    events = []
    while url:
        r = requests.get(url, headers=headers, params=params, timeout=60)
        r.raise_for_status()
        data = r.json()
        for g in data.get("value", []):
            if g.get("isCancelled"):
                continue
            att = g.get("attendees", [])
            meta = parse_meta((g.get("body") or {}).get("content", ""))
            if g.get("seriesMasterId") and "SeriesID" not in meta:
                meta["SeriesID"] = g["seriesMasterId"][:12]
            events.append(Event(
                subject=g.get("subject", ""), start=_dt(g["start"]), end=_dt(g["end"]),
                all_day=g.get("isAllDay", False),
                organizer=((g.get("organizer") or {}).get("emailAddress") or {}).get("name", ""),
                required=[a["emailAddress"]["name"] for a in att if a.get("type") == "required"],
                optional=[a["emailAddress"]["name"] for a in att if a.get("type") == "optional"],
                categories=g.get("categories", []),
                location=(g.get("location") or {}).get("displayName", ""),
                show_as={"free": "Free", "tentative": "Tentative", "busy": "Busy", "oof": "Out of Office",
                         "workingElsewhere": "Working Elsewhere"}.get(g.get("showAs"), "Busy"),
                meta=meta, source="graph", source_id=g["id"][:40],
            ))
        url, params = data.get("@odata.nextLink"), None
    events.sort(key=lambda e: (e.start, e.end))
    return events


def load_window(as_of: datetime, days: int) -> list[Event]:
    # Pull a few weeks either side so moved / pushed recurring meetings are visible.
    return load(as_of - timedelta(days=21), as_of + timedelta(days=days + 21))
