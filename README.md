# RedRock: executive calendar agent

A small, rules-based agent that reads an executive's Outlook calendar and, every time it runs, produces a **two-week look-ahead**:

* **Conflicts**: every overlap in the next 14 days, which meeting wins under the priority tiers, and whether the other one can be missed.
* **Who covers**: the named delegate for each meeting Elena can miss, from the Recurring Register, the delegation rules (D1–D11) and the cover matrix.
* **Recurring meetings that got pushed**: each series compared with its rule, so moved, pushed-to-next-week and dropped instances show up (for example, a CEO 1:1 pushed out of its week breaks rule D3).
* **Travel details missing from the calendar**: for every flight, is there a car to the airport, a car from the airport, a hotel for each night, a return flight and a car home? Plus in-person New York meetings booked while she is away.
* **An action list** for the EA, sorted by severity, with an owner on every row.

It writes the results three ways: a **Word report** from an editable template, a **live dashboard** that re-syncs on a schedule, and a **SQLite database** with the table schemas below.

Everything runs on synthetic data for a fictional executive, Elena Marchetti, Managing Partner at Redrock Capital (a fictional PE firm). All people, companies and email domains are made up.

## Quick start

```bash
pip install -r requirements.txt
python -m redrock_agent run --as-of 2026-11-29        # window Mon Nov 30 – Sun Dec 13, 2026
python -m redrock_agent serve --watch                 # dashboard at http://127.0.0.1:8000, re-runs when the calendar changes
python -m pytest -q                                   # 11 tests
```

`run` prints a one-line summary and writes:

* `reports/Lookahead_<start>_to_<end>.docx` (Word report)
* `dashboard/data/lookahead.json` and `history.json` (dashboard data)
* `build/redrock.db` (SQLite)

A finished example is in [`reports/sample/`](reports/sample/).

## What's in the repo

```
data/
  source/       outlook_export_2026H2.csv        clean 6-month Outlook export (1,340 events)
                calendar_analysis_2026H2.xlsx     analysis workbook (legend, register, rules, totals)
  reference/    categories, type_codes, entities, people, cover_matrix,
                delegation_rules, recurring_series (41 series), trips      <- extracted from the workbook
  synthetic/    scenario_changes.csv              11 deliberate problems for the look-ahead window
                outlook_live_snapshot.csv         export + those problems (what the agent reads by default)
                email_subjects_sample.csv         email subjects for the taxonomy linter
schemas/schema.sql                                table schemas (SQLite / PostgreSQL)
taxonomy/taxonomy.json                            company-wide code registry for calendar + email naming
docs/TAXONOMY.md                                  the naming convention and how to roll it out
templates/lookahead_report_template.docx          Word template (edit it in Word)
redrock_agent/                                    the agent (Python 3.11+)
  sources/outlook_csv.py, sources/graph.py        calendar sources: CSV export or Microsoft Graph
  rules.py        delegation rules D1–D11 -> can miss? who covers?
  conflicts.py    overlaps and which side gives way
  recurring.py    expected series instances vs. calendar -> moved / pushed / dropped
  travel.py       trips and missing bookings
  lookahead.py    assembles the report
  report_docx.py  fills the Word template
  db.py           writes SQLite
  taxonomy.py     subject linter
dashboard/index.html                              live dashboard (static, polls its JSON every 60s)
.github/workflows/sync.yml                        scheduled re-sync + publish to GitHub Pages
scripts/                                          rebuild reference data, synthetic snapshot, Word template
tests/
```

## The rules it applies

Subjects follow `TIER | TYPE | ENTITY | Topic | CADENCE`, for example `P1 | BRD | HALC | Board of Directors Meeting | QTR`.

| Tier | Colour | Meaning | When it conflicts |
|---|---|---|---|
| P1 | Red | Can't miss | Never scheduled over. Two P1s, or a P1 during a flight, go to Elena the same day. |
| P2 | Orange | Can miss, delegate OK | Named delegate attends and sends a summary within 24h. |
| P3 | Mustard | Can schedule over | Book over it; ask for a written update. |
| TR | Blue | Travel | Fixed once booked; only the EA changes it. |
| HD | Purple | Heads-down | Moves only for a P1; rebook the same week. |
| GREEN | Green | Review the cadence | Secondary flag for the quarterly audit. |

Priority order when two items overlap: P1 > TR > HD > P2 > P3. Cover comes from the series delegate first, then the rule for the meeting type (BRD → David Asante as alternate director, DEAL → deal lead, LP → Camille Durand, HIRE → Mei Tanaka, portfolio one-offs → the partner who covers that company).

## Synthetic scenario in the sample window

The clean export has no problems, so the snapshot adds these (see `data/synthetic/scenario_changes.csv`):

| | Change | What the agent should report |
|---|---|---|
| C01 | CEO 1:1 Marcus Delaney moved Tue → Fri, same week | Moved (same week), low |
| C02 | CEO 1:1 Jonah Whitfield pushed Thu Dec 3 → Mon Dec 7 | Pushed to a later week, high (breaks D3) |
| C03 | Operating Partners Roundtable moved Wed → Fri | Moved (same week) |
| C04 | CFO Cash & KPI Review Dec 11 deleted | Dropped, not rebooked; Samuel Greer to cover |
| C05 | CHRO Council Dec 3 deleted | Dropped (P3), written update |
| C06–C07 | Charlotte trip: no hotel, no car from CLT | Two high travel gaps |
| C08 | Boston trip: no car home from LGA | Travel gap |
| C09–C10 | New Sunday flight to Nashville, nothing else booked | No cars, no hotel, no return flight; Monday IC in New York while she's in Nashville |
| C11 | Lender call booked on top of the LP Advisory Committee | Can miss; Isaac Novak covers (D8) |

`tests/test_agent.py` asserts every one of these is found, and that the clean export produces zero recurring exceptions and zero booking gaps.

## Table schemas

Full DDL with comments: [`schemas/schema.sql`](schemas/schema.sql).

| Table | Grain | Key columns |
|---|---|---|
| `entities` | company | `entity_code`, `name`, `hq_city` |
| `categories` | colour tier | `token`, `outlook_category`, `color`, `attendance_rule` |
| `type_codes` | meeting type | `type_code`, `reporting_class` |
| `people` | person | `name`, `role`, `entity_code`, `dept`, `email`, `is_executive_cover` |
| `cover_matrix` | covering executive | `name`, `covers`, `authority` |
| `delegation_rules` | rule D1–D11 | `tier`, `applies_to`, `cover`, `ea_action` |
| `recurring_series` | series R01–R41 | `frequency`, `days`, `start_time`, `week_rule`, `delegate` |
| `trips` | planned trip | `depart_date`, `return_date`, `destination`, `nights` |
| `events` | calendar item | `start_at`, `end_at`, `priority`, `type_code`, `entity_code`, `series_id`, `location`, `meta_json` |
| `report_runs` | one agent run | `window_start`, `window_end`, `source_hash`, `summary_json` |
| `conflicts` | overlap per run | `keep_event_id`, `miss_event_id`, `can_miss`, `cover`, `rule_id`, `severity` |
| `recurring_exceptions` | series instance per run | `expected_start`, `actual_start`, `status`, `days_shift` |
| `travel_gaps` | missing booking per run | `trip_key`, `gap_type`, `detail`, `action` |
| `sync_state` | key/value | `last_source_hash`, `last_run_id` |

## Word report

`templates/lookahead_report_template.docx` is an ordinary Word file with [docxtpl](https://docxtpl.readthedocs.io/) tags (`{{ ... }}`, `{%tr for ... %}`). Open it in Word to change the look; keep the tags. Sections: KPI strip, action list, decisions only Elena can make, what can be missed and who covers, recurring meetings pushed or dropped, travel per trip (booked segments and gaps), every overlap, legend. `python scripts/build_word_template.py` resets it to the default.

## Dashboard that keeps syncing

Three pieces keep it current:

1. **The page polls.** `dashboard/index.html` re-reads `data/lookahead.json` every 60 seconds, flashes when the data changes, shows "+N since last sync" on each tile, and turns its status dot amber if the data is more than two hours old.
2. **The agent re-runs.** Locally, `python -m redrock_agent watch` (or `serve --watch`) checks the calendar source every minute and rebuilds only when its content hash changes. In GitHub, `.github/workflows/sync.yml` runs every 30 minutes on weekdays (about 6 am to 7 pm New York time), on every push to `data/`, and on demand.
3. **The source is live.** Set `REDROCK_SOURCE=graph` and the agent reads Outlook directly through Microsoft Graph `calendarView` instead of a CSV export.

### Turn on the hosted dashboard

1. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
2. Actions → *Sync calendar look-ahead* → **Run workflow**. Put `2026-11-29` in *as_of* to see the sample window (the synthetic calendar ends Dec 23, 2026).
3. The dashboard is published at `https://<owner>.github.io/<repo>/`, with the newest Word report linked at the top. Each run's report is also kept as a workflow artifact for 30 days.

To pin the demo date for scheduled runs, add a repository variable `REDROCK_AS_OF=2026-11-29`.

### Connect a real Outlook calendar (Microsoft Graph)

1. In Entra ID, register an app with the **application** permission `Calendars.Read` and grant admin consent. Restrict it to the executive's mailbox with an application access policy.
2. Add repository secrets `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `GRAPH_USER` (the executive's UPN), and a repository variable `REDROCK_SOURCE=graph`.
3. Make the repository private before using real data, since the dashboard JSON contains meeting titles. GitHub Pages on a private repo needs a paid plan; otherwise run `serve --watch` on an internal machine.

The Graph adapter (`redrock_agent/sources/graph.py`) follows the documented v1.0 API but has not been run against a live tenant yet.

## Configuration

Environment variables: `REDROCK_SOURCE` (`outlook_csv` | `graph`), `REDROCK_CSV`, `REDROCK_AS_OF`, `REDROCK_DAYS` (default 14), `REDROCK_DB`, `REDROCK_REPORTS`, `REDROCK_EXECUTIVE`, `REDROCK_EA`. Holidays, PTO weeks, home airports and the company-to-cover map are in `redrock_agent/config.py`.

## Company-wide naming taxonomy

[`docs/TAXONOMY.md`](docs/TAXONOMY.md) extends the executive convention to every invite **and every email subject** in the firm (`TIER | ACTION | TYPE | ENTITY | Topic | DUE`), plus a standard `[META]` line, department codes and a governance process. The codes live in [`taxonomy/taxonomy.json`](taxonomy/taxonomy.json), so any agent or skill can load them and run on anyone's mailbox. Check subjects with:

```bash
python -m redrock_agent lint --calendar data/source/outlook_export_2026H2.csv
python -m redrock_agent lint --subject "P1 | DECIDE | DEAL | REDR | Project Falcon - IC memo | DUE 2026-12-03"
```

## Rebuilding the data

```bash
python scripts/build_reference_data.py    # workbook -> data/reference/*.csv
python scripts/make_live_snapshot.py      # export + scenario_changes -> outlook_live_snapshot.csv
python scripts/build_word_template.py     # reset the Word template
```
