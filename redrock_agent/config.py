"""Settings for one executive's calendar. Override with environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _env_path(name: str, default: Path) -> Path:
    v = os.environ.get(name)
    return Path(v) if v else default


@dataclass
class Settings:
    executive: str = os.environ.get("REDROCK_EXECUTIVE", "Elena Marchetti")
    ea: str = os.environ.get("REDROCK_EA", "Jordan Blake")
    home_city: str = "New York"
    home_airports: tuple = ("LGA", "JFK", "EWR")
    # Locations that need Elena physically in New York.
    nyc_in_person_markers: tuple = ("Redrock HQ", "New York", "Elena's office")
    virtual_markers: tuple = ("Teams", "Zoom", "Webex", "Google Meet", "Phone")

    source: str = os.environ.get("REDROCK_SOURCE", "outlook_csv")  # outlook_csv | graph
    csv_path: Path = _env_path("REDROCK_CSV", ROOT / "data" / "synthetic" / "outlook_live_snapshot.csv")
    reference_dir: Path = ROOT / "data" / "reference"
    schema_path: Path = ROOT / "schemas" / "schema.sql"
    db_path: Path = _env_path("REDROCK_DB", ROOT / "build" / "redrock.db")
    template_path: Path = ROOT / "templates" / "lookahead_report_template.docx"
    reports_dir: Path = _env_path("REDROCK_REPORTS", ROOT / "reports")
    dashboard_data_dir: Path = ROOT / "dashboard" / "data"

    lookahead_days: int = int(os.environ.get("REDROCK_DAYS", "14"))

    # Firm holidays and PTO weeks: recurring meetings are not expected on these days.
    holidays: tuple = (date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26),
                       date(2026, 11, 27), date(2026, 12, 24), date(2026, 12, 25))
    pto_weeks: tuple = (date(2026, 8, 17), date(2026, 12, 28))  # Mondays

    # Who covers one-off meetings, by portfolio company (cover matrix).
    entity_cover: dict = field(default_factory=lambda: {
        "HALC": "Samuel Greer", "IRON": "Priyanka Shah", "BRWT": "Priyanka Shah",
        "KEST": "Priyanka Shah", "SMRF": "Ana Ruiz", "NRTH": "Mei Tanaka", "REDR": "Priyanka Shah",
    })

    # Airport code -> city, for trip building.
    airports: dict = field(default_factory=lambda: {
        "LGA": "New York", "JFK": "New York", "EWR": "New York", "BNA": "Nashville",
        "AUS": "Austin", "MSP": "Minneapolis", "CLE": "Cleveland", "CLT": "Charlotte",
        "IAH": "Houston", "HOU": "Houston", "ORD": "Chicago", "SFO": "San Francisco", "BOS": "Boston",
    })


SETTINGS = Settings()
