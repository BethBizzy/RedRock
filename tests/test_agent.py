from datetime import date
from pathlib import Path

import pytest

from redrock_agent import db, lookahead, recurring, reference, report_docx
from redrock_agent.config import ROOT
from redrock_agent.models import Event
from redrock_agent.sources import outlook_csv

BASE = ROOT / "data" / "source" / "outlook_export_2026H2.csv"
LIVE = ROOT / "data" / "synthetic" / "outlook_live_snapshot.csv"
AS_OF = date(2026, 11, 29)


@pytest.fixture(scope="module")
def ref():
    return reference.load()


@pytest.fixture(scope="module")
def baseline():
    return outlook_csv.load(BASE)


@pytest.fixture(scope="module")
def report(ref):
    return lookahead.build(outlook_csv.load(LIVE), ref, AS_OF, source_label="test")


def test_subject_parsing():
    e = Event("P1 | BRD | HALC | Board of Directors Meeting | QTR", start=None, end=None)
    assert (e.priority, e.type_code, e.entity, e.topic, e.cadence) == ("P1", "BRD", "HALC", "Board of Directors Meeting", "QTR")
    bad = Event("Lunch with Sam", start=None, end=None, categories=["P3 Can Schedule Over (Mustard)"])
    assert not bad.naming_ok and bad.priority == "P3"


def test_baseline_follows_naming_convention(baseline):
    assert len(baseline) == 1340
    assert all(e.naming_ok for e in baseline)


def test_series_rules_match_clean_baseline(baseline, ref):
    """The clean export has every recurring instance exactly where its series rule says."""
    assert recurring.find_exceptions(baseline, ref, date(2026, 7, 1), date(2026, 12, 23)) == []


def test_recurring_pushes_found(report):
    got = {(r["series_id"], r["status"]) for r in report["recurring"]}
    assert ("R12", "pushed_out_of_week") in got      # CEO 1:1 pushed into next week (breaks D3)
    assert ("R05", "moved_same_week") in got
    assert ("R10", "moved_same_week") in got
    assert ("R16", "missing") in got
    assert ("R19", "missing") in got
    r12 = next(r for r in report["recurring"] if r["series_id"] == "R12")
    assert r12["severity"] == "High"


def test_travel_gaps(report):
    gaps = {(g["destination"], g["gap_type"]) for g in report["travel_gaps"]}
    assert ("Charlotte", "NO_HOTEL") in gaps
    assert ("Charlotte", "NO_CAR_FROM_AIRPORT") in gaps
    assert ("Boston", "NO_CAR_HOME") in gaps
    for t in ("NO_CAR_TO_AIRPORT", "NO_CAR_FROM_AIRPORT", "NO_HOTEL", "NO_RETURN_FLIGHT"):
        assert ("Nashville", t) in gaps
    assert ("Boston", "NO_HOTEL") not in gaps      # Boston hotel is booked


def test_baseline_trips_fully_booked(baseline, ref):
    rep = lookahead.build(baseline, ref, AS_OF)
    booking = [g for g in rep["travel_gaps"] if g["gap_type"] != "IN_PERSON_WHILE_AWAY"]
    assert booking == []


def test_conflict_cover(report):
    lender = [c for c in report["conflicts"] if "Lender Meeting - Project Juniper" in c["miss"]["topic"]]
    assert lender and all(c["cover"] == "Isaac Novak" and c["rule_id"] == "D8" and c["can_miss"] for c in lender)
    vcp = next(c for c in report["conflicts"] if c["miss"]["topic"] == "Value Creation Plan Sync")
    assert vcp["cover"] == "Priyanka Shah" and vcp["keep"]["priority"] == "P1"


def test_decisions_include_p1_while_away(report):
    assert any("Partners Meeting" in d["meeting"] for d in report["decisions"])


def test_word_and_db(report, ref, tmp_path: Path):
    out = report_docx.render(report, ref, tmp_path / "r.docx")
    assert out.exists() and out.stat().st_size > 20_000
    con = db.connect(tmp_path / "t.db")
    db.load_reference(con)
    db.save_report(con, report)
    assert con.execute("SELECT COUNT(*) FROM travel_gaps").fetchone()[0] == len(report["travel_gaps"])
    assert con.execute("SELECT COUNT(*) FROM recurring_series").fetchone()[0] == 41


def test_taxonomy_accepts_whole_export(baseline):
    from redrock_agent import taxonomy
    assert all(taxonomy.check_calendar(e.subject).ok for e in baseline)


def test_email_subject_samples():
    import csv
    from redrock_agent import taxonomy
    with open(ROOT / "data" / "synthetic" / "email_subjects_sample.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            assert taxonomy.check_email(r["subject"]).ok == (r["expected_valid"] == "Y"), r["subject"]
