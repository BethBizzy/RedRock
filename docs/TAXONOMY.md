# Company-wide taxonomy: calendar labels, invite names and email subjects

**Version 1.0 · Owner: Executive Office (EA team) · Machine-readable copy: [`taxonomy/taxonomy.json`](../taxonomy/taxonomy.json)**

## 1. Why this exists

An agent can only act on what it can read. Today the look-ahead agent in this repo works because one executive's calendar follows one convention: `P1 | BRD | HALC | Board of Directors Meeting | QTR`. From that single line it knows the meeting can't be missed, that it is a board meeting, which company it is for, and how often it recurs. It does not need a language model to guess.

If every invite and every email across Redrock used the same short grammar, then any agent or skill built for one person would work for everyone. You could build it on one calendar, test it on synthetic data, and hand it to another department without rewriting it. This document is that grammar. It extends the existing executive convention, so nothing already on Elena's calendar has to change.

The rule of thumb: **subject lines carry the five or six facts an agent needs to route the item; the `[META]` block in the body carries everything else.**

## 2. The four layers

| Layer | Where it lives | Who sets it | What agents use it for |
|---|---|---|---|
| 1. Subject line | Invite subject, email subject | Organizer or sender (EA for executives) | Priority, type, company, cadence, action, due date |
| 2. Outlook category (colour) | Category on the item | Set automatically from the tier | Human scanning; a fallback when the subject is wrong |
| 3. `[META]` block | First line of the invite or email body | Organizer or a template | Series id, owner, department, delegate, project, travel details |
| 4. Registry | `taxonomy/taxonomy.json` in Git | Taxonomy owners, by pull request | The list of valid codes every agent loads |

## 3. Calendar invite subjects

```
TIER | TYPE | ENTITY | Topic | CADENCE
P1   | BRD  | HALC   | Board of Directors Meeting | QTR
```

| Field | Values | Rule |
|---|---|---|
| TIER | `P1` can't miss (Red) · `P2` can miss, delegate OK (Orange) · `P3` can schedule over (Mustard) · `TR` travel (Blue) · `HD` heads-down (Purple) · `OO` out of office (Gray) | From the attendee's point of view. The most senior required attendee's EA sets it. |
| TYPE | 2–5 characters from the registry, for example `1x1`, `INT`, `PCO`, `MBR`, `BRD`, `DEAL`, `IC`, `LP`, `HIRE`, `FIN`, `LGL`, `IT`, `FOCUS`, `FLT`, `GND`, `HTL`, `RAIL`, `PTO` | What kind of meeting it is. Departments may add types (section 9). |
| ENTITY | 4 letters: `REDR` for the firm, one code per portfolio company, `PROS` for a prospect, `VEND` for a vendor | Which company the time is spent on. This is what makes time-by-company reporting possible. |
| Topic | Free text, 60 characters max, no pipes | Human-readable. Use fixed patterns where one exists (below). |
| CADENCE | `WKLY` `BIWK` `MTHLY` `QTR` `ANNL` `ONE` | Recurring meetings must also carry a `SeriesID` in `[META]`. |

Fixed topic patterns, so agents can parse them:

| Type | Topic pattern | Example |
|---|---|---|
| CEO 1:1 | `CEO 1:1 - First Last` | `P1 \| 1x1 \| IRON \| CEO 1:1 - Priya Raman \| WKLY` |
| Deal work | `Project Codename - what` | `P2 \| DEAL \| REDR \| Operating Diligence - Project Sable \| ONE` |
| Flight | `ORIG>DEST Carrier####` | `TR \| FLT \| BRWT \| LGA>CLT UA2533 \| ONE` |
| Car | `Car A to B` | `TR \| GND \| BRWT \| Car CLT to hotel - Charlotte \| ONE` |
| Hotel | `Hotel - City (N night)`, all-day event per night | `TR \| HTL \| BRWT \| Hotel - Charlotte (1 night) \| ONE` |
| Heads-down | `Heads-Down - what` | `HD \| FOCUS \| REDR \| Heads-Down - IC Memo Review \| ONE` |

## 4. Email subjects

Email adds one field, the **action** the sender needs, and replaces cadence with a **due date**.

```
TIER | ACTION | TYPE | ENTITY | Topic | DUE
P1   | DECIDE | DEAL | REDR   | Project Falcon - IC memo sign-off | DUE 2026-12-03
```

| Action | Meaning | Reply expected | Due date |
|---|---|---|---|
| `DECIDE` | A decision only the recipient can make | Yes | Required |
| `APPROVE` | Sign-off on something already decided | Yes | Required |
| `ACT` | A task for the recipient | Yes | Required |
| `REVIEW` | Read and comment | Yes | Recommended |
| `SCHED` | Create, move or cancel an invite | Yes | Optional |
| `CONF` | Confirmation: booking, receipt, meeting confirmed | No | `NONE` |
| `FYI` | Information only | No | `NONE` |

Rules:

* Keep the subject when replying or forwarding; `RE:` and `FW:` prefixes are allowed in front of it.
* Use the same `TYPE`, `ENTITY` and Topic as the related invite. Matching Topic text is how an agent joins the email thread, the invite, the pre-read and the Teams channel.
* Tier sets the reply SLA in the registry: P1 4 hours, P2 24 hours, P3 72 hours.
* Travel confirmations use `TR | CONF | FLT/HTL/GND/RAIL | ENTITY | ... | NONE`. The travel-completeness check can then tick off a segment when its confirmation email arrives, and flag the ones that never do.

Examples (all in [`data/synthetic/email_subjects_sample.csv`](../data/synthetic/email_subjects_sample.csv)):

```
P2 | SCHED | PCO | HALC | CFO Cash & KPI Review - move Dec 11 | NONE
TR | CONF  | HTL | REDR | Boston hotel - 1 night Dec 2 | NONE
P2 | FYI   | MBR | HALC | MBR summary - 3 bullets | NONE           <- the delegate's 24h summary
RE: P2 | SCHED | SITE | HALC | Add-on site visit Nashville Dec 14 | NONE
```

## 5. The `[META]` block

The first line of the body, `Key=Value` pairs separated by `; `. Outlook shows it as plain text, and agents read it without parsing the whole body.

```
[META] v=1.0; Dept=POR; Owner=Marcus Delaney; Priority=P1; Cadence=QTR; SeriesID=R35; Delegate=None; Decision=Y; Conf=Restricted
```

| Key | Required | Meaning |
|---|---|---|
| `v` | Yes | Taxonomy version |
| `Dept` | Yes | Department code of the organizer (section 6) |
| `Owner` | Yes | The accountable person |
| `Priority`, `Cadence` | Yes | Repeat the subject, so a renamed subject can be caught |
| `SeriesID` | For recurring | Key into the Recurring Register; lets an agent see a meeting was pushed or dropped |
| `Delegate` | Recommended | A named cover, or `Reschedule`, `Written update`, `Watch recording` |
| `Project` | For deals and initiatives | Codename that joins email, invites, documents and Teams |
| `Decision` | Optional | `Y` if a decision is expected |
| `PreRead` | Optional | Link to the pre-read |
| `Conf` | Optional | `Public` / `Internal` / `Restricted` / `MNPI`. Agents must skip `MNPI` unless approved for it. |
| `TripPurpose`, `Destination`, `Booking` | Travel | Why, where, confirmation code |
| `Agent` | Optional | Which agents may act on this item, for example `lookahead,travel-check` |

The existing executive invites already carry `SeriesID`, `Owner`, `Priority`, `Cadence`, `Delegate`, `Entity`, `TripPurpose` and `Destination`. Adding `v` and `Dept` is the only change for them.

## 6. Departments and the org chart

| Code | Department | Example calendar types it owns |
|---|---|---|
| `EXO` | Executive Office | `ADM`, `ALLH` |
| `INV` | Investment / Deal Team | `DEAL`, `IC` |
| `POR` | Portfolio Operations | `PCO`, `MBR`, `BRD`, `SITE` |
| `FIN` | Finance | `FIN` |
| `IR` | Investor Relations | `LP` |
| `TAL` | Talent | `HIRE`, `TRNG` |
| `LEG` | Legal & Compliance | `LGL` |
| `OPS` | Firm Operations & IT | `IT` |

People are mapped to a department and a role in [`data/reference/people.csv`](../data/reference/people.csv). Delegation follows the org chart: the cover matrix ([`data/reference/cover_matrix.csv`](../data/reference/cover_matrix.csv)) says who can stand in for whom, and at what authority (Decide, Attend & recommend, Attend & report). Any department can publish its own cover matrix in the same shape and the look-ahead agent will use it.

## 7. What this makes easy

Because every item carries the same fields, a skill written once runs on anyone's mailbox and calendar:

| Agent or skill | Reads | Gives back |
|---|---|---|
| Two-week look-ahead (this repo) | Tier, type, entity, `SeriesID`, `Delegate`, travel types | Conflicts, what can be missed and who covers, pushed recurring meetings, missing travel bookings |
| Inbox triage | Email tier and action, due date | A "decide / approve / act today" list ordered by SLA |
| Travel completeness | `TR` invites and `TR \| CONF` emails | Segments booked but not confirmed, and trips with no car or hotel |
| Delegation router | Tier, type, `Delegate`, cover matrix | A forwarded invite and a pre-filled "please cover" email to the named person |
| Time-by-company report | Entity and type | Hours by portfolio company, department and meeting type |
| Cadence review | `GREEN` flag, `SeriesID`, attendance | Series to shorten, merge or cancel at the quarterly audit |
| Meeting hygiene linter | Subject regex and `[META]` | Items that break the convention, with a suggested fix |

## 8. Prototype, test and share

1. **Prototype on synthetic data.** Copy `data/source/outlook_export_2026H2.csv` and change names and entity codes for your department. Every check in this repo runs on it unchanged.
2. **Lint first.** `python -m redrock_agent lint --calendar your_export.csv` lists every subject that breaks the convention and why. `--subject "..."` checks a single calendar or email subject.
3. **Test against known answers.** Put deliberate problems in a scenario file (see `data/synthetic/scenario_changes.csv`) and assert the agent finds each one (see `tests/test_agent.py`).
4. **Share by registry, not by copy.** Agents load codes from `taxonomy/taxonomy.json`. A new department adds its codes there; every agent picks them up on the next run.
5. **Go live per mailbox.** Point the Microsoft Graph source at the person's mailbox (`REDROCK_SOURCE=graph`, `GRAPH_USER=...`). Nothing else changes.

## 9. Governance

* **One owner per code.** Each type lists an `owner_dept` in the registry. Only that department changes its meaning.
* **Change by pull request.** Add a code to `taxonomy/taxonomy.json`, add an example, and run `python -m pytest`. Bump the minor version for new codes and the major version for a renamed or removed one.
* **Never reuse a code.** Retire it, and leave it in the registry marked retired, so old invites still parse.
* **Adoption in three steps.** (1) EAs apply it to executive calendars; this is already done for Elena. (2) Outlook templates and Quick Parts for each department add the subject skeleton and `[META]` line. (3) A nightly lint report goes to each department head with the percentage of items that follow the convention. The target is 95% before agents act on that department's mail.
* **Privacy.** Agents act only on mailboxes whose owners have opted in, never read items marked `Conf=MNPI` unless approved, and the convention itself contains no personal data beyond names already on the invite.

## 10. Quick reference

```
Calendar  TIER | TYPE | ENTITY | Topic | CADENCE
Email     TIER | ACTION | TYPE | ENTITY | Topic | DUE YYYY-MM-DD   (or NONE)
Body      [META] v=1.0; Dept=XXX; Owner=Name; Priority=P1; Cadence=ONE; ...

TIER      P1 Red · P2 Orange · P3 Mustard · TR Blue · HD Purple · OO Gray   (+ GREEN flag = review cadence)
ACTION    DECIDE · APPROVE · ACT · REVIEW · SCHED · CONF · FYI
CADENCE   WKLY · BIWK · MTHLY · QTR · ANNL · ONE
```
