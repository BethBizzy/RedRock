"""Extract the reference tables from the analysis workbook into flat CSVs.

Run once (or whenever the workbook changes):

    python scripts/build_reference_data.py

Reads  data/source/calendar_analysis_2026H2.xlsx
Writes data/reference/*.csv  (entities, categories, type_codes, recurring_series,
       delegation_rules, cover_matrix, people, trips)
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
XLSX = ROOT / "data" / "source" / "calendar_analysis_2026H2.xlsx"
OUT = ROOT / "data" / "reference"

# Roles for everyone who appears in the export. All people are fictional.
PEOPLE = [
    # name, role, entity_code, is_executive_cover
    ("Elena Marchetti", "Managing Partner & Head of Portfolio Operations", "REDR", 0),
    ("Jordan Blake", "Executive Assistant to Elena Marchetti", "REDR", 0),
    ("David Asante", "Founding Partner", "REDR", 1),
    ("Isaac Novak", "Partner, Deal Team", "REDR", 1),
    ("Samuel Greer", "Finance Partner / CFO", "REDR", 1),
    ("Mei Tanaka", "Talent Partner", "REDR", 1),
    ("Priyanka Shah", "Vice President, Portfolio Operations", "REDR", 1),
    ("Ana Ruiz", "Principal", "REDR", 1),
    ("Camille Durand", "Head of Investor Relations", "REDR", 1),
    ("Rachel Stein", "General Counsel", "REDR", 0),
    ("Grant Whitaker", "Operating Partner", "REDR", 0),
    ("Tomás Reyes", "Associate", "REDR", 0),
    ("Marcus Delaney", "CEO", "HALC", 0),
    ("Owen Patel", "CFO", "HALC", 0),
    ("Laura Kim", "VP Integration", "HALC", 0),
    ("Priya Raman", "CEO", "IRON", 0),
    ("Tessa McAllister", "COO", "IRON", 0),
    ("Jonah Whitfield", "CEO", "BRWT", 0),
    ("Leo Kaminski", "Chief Transformation Officer", "BRWT", 0),
    ("Derek Song", "VP Pricing", "BRWT", 0),
    ("Sofia Lindqvist", "CEO", "KEST", 0),
    ("Nadia Farouk", "Chief Revenue Officer", "KEST", 0),
    ("Arjun Mehta", "CTO", "KEST", 0),
    ("Ben Okoro", "VP Customer Success", "KEST", 0),
    ("Gabriel Ortiz", "CEO", "SMRF", 0),
    ("Victor Hale", "COO", "SMRF", 0),
    ("Hannah Brookes", "CEO", "NRTH", 0),
    ("Rafael Dominguez", "VP Safety & Operations", "NRTH", 0),
    ("Paul Ferreira", "Executive Search Partner (external)", "EXT", 0),
]

DEPT = {"Elena Marchetti": "EXO", "Jordan Blake": "EXO", "David Asante": "EXO", "Isaac Novak": "INV",
        "Samuel Greer": "FIN", "Mei Tanaka": "TAL", "Priyanka Shah": "POR", "Ana Ruiz": "INV",
        "Camille Durand": "IR", "Rachel Stein": "LEG", "Grant Whitaker": "POR", "Tomás Reyes": "INV"}

DOMAINS = {"REDR": "redrockcap.example", "HALC": "halcyonhealth.example",
           "IRON": "ironvale.example", "BRWT": "brightwater.example",
           "KEST": "kestrelsoft.example", "SMRF": "summitridge.example",
           "NRTH": "northlake.example", "EXT": "search-partners.example"}


def rows(ws):
    return [r for r in ws.iter_rows(values_only=True)]


def write(name, header, data):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(data)
    print(f"wrote data/reference/{name}.csv ({len(data)} rows)")


def slug_email(name, entity):
    local = re.sub(r"[^a-z.]", "", name.lower().replace(" ", ".").replace("á", "a"))
    return f"{local}@{DOMAINS[entity]}"


def main():
    wb = openpyxl.load_workbook(XLSX, read_only=True)

    # Categories (colour legend)
    legend = rows(wb["Category Legend"])[1:]
    cat = []
    for r in legend:
        if not r[0] or r[0].startswith("Type -"):
            continue
        cat.append([r[2] if r[2] != "(secondary)" else "GREEN", r[0], r[1], r[3], r[4], r[5], r[6]])
    write("categories", ["token", "outlook_category", "color", "ea_meaning",
                         "attendance_rule", "outlook_behavior", "show_time_as"], cat)

    # Type codes + entities (both live in the Naming Convention tab)
    nc = rows(wb["Naming Convention"])
    types, ents, mode = [], [], None
    for r in nc:
        if r[0] == "TYPE code":
            mode = "type"; continue
        if r[0] == "ENTITY code":
            mode = "ent"; continue
        if not r[0]:
            continue
        if mode == "type":
            types.append([r[0], r[1], r[2]])
        elif mode == "ent":
            ents.append([r[0], r[1], r[2]])
    write("type_codes", ["type_code", "meaning", "reporting_class"], types)
    write("entities", ["entity_code", "name", "hq_city"], ents)

    # Recurring register
    reg = []
    for r in rows(wb["Recurring Register"])[1:]:
        if not r[0] or not str(r[0]).startswith("R"):
            continue
        reg.append([r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10],
                    r[14], r[15], "Y" if r[16] == "Yes" else "N"])
    write("recurring_series", ["series_id", "subject", "owner", "priority", "outlook_category",
                               "type_class", "frequency", "days", "start_time", "duration_min",
                               "week_rule", "delegate", "location", "cadence_review"], reg)

    # Delegation rules + cover matrix
    dr, cm, in_matrix = [], [], False
    for r in rows(wb["Delegation Rules"])[1:]:
        if r[0] == "Executive cover matrix":
            in_matrix = True; continue
        if not r[0]:
            continue
        if in_matrix:
            name, role = r[0].split(" — ", 1)
            cm.append([name, role, r[1], r[2]])
        else:
            tier, applies = r[1].split(" · ", 1)
            dr.append([r[0], tier, applies, r[2], r[3], r[4], r[5], r[6]])
    write("delegation_rules", ["rule_id", "tier", "applies_to", "can_cover", "cover",
                               "cover_authority", "escalation", "ea_action"], dr)
    write("cover_matrix", ["name", "role", "covers", "authority"], cm)

    # Trips
    trips = []
    for i, r in enumerate(rows(wb["Travel Log"])[1:], 1):
        if r[0]:
            trips.append([f"T{i:02d}", r[0], r[1], r[2], r[3], r[4]])
    write("trips", ["trip_id", "depart_date", "return_date", "destination", "purpose", "nights"], trips)

    write("people", ["name", "role", "entity_code", "dept", "email", "is_executive_cover"],
          [[n, role, e, DEPT.get(n, ""), slug_email(n, e), c] for n, role, e, c in PEOPLE])


if __name__ == "__main__":
    main()
