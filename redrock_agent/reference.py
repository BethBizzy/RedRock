"""Load the reference tables in data/reference/."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import SETTINGS


def read_csv(name: str, ref_dir: Path | None = None) -> list[dict]:
    with open((ref_dir or SETTINGS.reference_dir) / f"{name}.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@dataclass
class Reference:
    series: dict          # series_id -> row
    rules: dict           # rule_id -> row
    cover_matrix: dict    # name -> row
    people: dict          # name -> row
    entities: dict        # code -> row
    trips: list           # planned itinerary rows
    categories: list
    type_codes: dict


@lru_cache(maxsize=4)
def load(ref_dir: Path | None = None) -> Reference:
    return Reference(
        series={r["series_id"]: r for r in read_csv("recurring_series", ref_dir)},
        rules={r["rule_id"]: r for r in read_csv("delegation_rules", ref_dir)},
        cover_matrix={r["name"]: r for r in read_csv("cover_matrix", ref_dir)},
        people={r["name"]: r for r in read_csv("people", ref_dir)},
        entities={r["entity_code"]: r for r in read_csv("entities", ref_dir)},
        trips=read_csv("trips", ref_dir),
        categories=read_csv("categories", ref_dir),
        type_codes={r["type_code"]: r for r in read_csv("type_codes", ref_dir)},
    )
