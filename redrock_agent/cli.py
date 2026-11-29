"""Command line.

    python -m redrock_agent run   [--as-of 2026-11-29] [--days 14] [--source outlook_csv|graph] [--csv PATH]
    python -m redrock_agent watch [--every 60]          # re-run whenever the calendar changes
    python -m redrock_agent serve [--port 8000]         # serve the dashboard locally
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import threading
import time
from datetime import date
from pathlib import Path

from .config import ROOT, SETTINGS
from .pipeline import run


def _as_of(s: str | None) -> date:
    s = s or os.environ.get("REDROCK_AS_OF")
    return date.fromisoformat(s) if s else date.today()


def _print(res: dict) -> None:
    s, m = res["report"]["summary"], res["report"]["meta"]
    print(f"Look-ahead {m['window_label']}  ({m['source']}, hash {m['source_hash']})")
    print(f"  {s['meetings']} meetings / {s['meeting_hours']} hrs · {s['conflicts']} conflicts "
          f"({s['can_miss']} can be missed, {s['needs_elena']} for Elena) · {s['recurring_pushed']} recurring pushed, "
          f"{s['recurring_dropped']} dropped · {s['trips']} trips, {s['travel_gaps']} travel gaps")
    if res["json"]:
        print(f"  dashboard data -> {Path(res['json']).relative_to(ROOT)}")
    if res["docx"]:
        print(f"  Word report    -> {res['docx']}")


def cmd_run(a) -> None:
    res = run(_as_of(a.as_of), source=a.source, csv_path=a.csv, days=a.days, word=not a.no_word,
              docx_path=Path(a.out) if a.out else None)
    _print(res)


def _fingerprint(a):
    if (a.source or SETTINGS.source) == "graph":
        return time.time() // max(a.every, 60)   # Graph: poll on the interval
    p = Path(a.csv or SETTINGS.csv_path)
    return p.stat().st_mtime if p.exists() else None


def cmd_watch(a) -> None:
    print(f"Watching {'Microsoft Graph' if (a.source or SETTINGS.source) == 'graph' else (a.csv or SETTINGS.csv_path)}"
          f" every {a.every}s. Ctrl-C to stop.")
    last = None
    while True:
        fp = _fingerprint(a)
        if fp != last:
            res = run(_as_of(a.as_of), source=a.source, csv_path=a.csv, days=a.days, word=not a.no_word, force=False)
            if res["changed"]:
                _print(res)
            else:
                print(f"  {time.strftime('%H:%M:%S')} no calendar changes")
            last = fp
        time.sleep(a.every)


def cmd_serve(a) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "dashboard"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    print(f"Dashboard on http://127.0.0.1:{a.port}/  (auto-refreshes every 60s)")
    if a.watch:
        threading.Thread(target=cmd_watch, args=(a,), daemon=True).start()
    srv.serve_forever()


def cmd_lint(a) -> None:
    from . import taxonomy
    from .sources import outlook_csv
    checks = []
    if a.calendar:
        checks += [taxonomy.check_calendar(e.subject) for e in outlook_csv.load(Path(a.calendar))]
    for s in a.subject:
        # six pipe-separated fields = email, five = calendar
        checks.append(taxonomy.check_email(s) if s.count("|") == 5 else taxonomy.check_calendar(s))
    bad = [c for c in checks if not c.ok]
    for c in bad[:200]:
        print(f"FAIL  {c.subject}\n      " + "; ".join(c.problems))
    for c in checks:
        if c.ok and a.subject and c.subject in a.subject:
            print(f"OK    {c.subject}  {c.fields}")
    print(f"{len(checks) - len(bad)}/{len(checks)} subjects pass taxonomy v{taxonomy.load()['version']}")
    raise SystemExit(1 if bad else 0)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="redrock_agent", description="Two-week calendar look-ahead agent")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--as-of", help="report date (YYYY-MM-DD); window starts the next day. Default: today")
        sp.add_argument("--days", type=int, default=None, help="window length, default 14")
        sp.add_argument("--source", choices=["outlook_csv", "graph"], default=None)
        sp.add_argument("--csv", default=None, help="Outlook CSV export to read")
        sp.add_argument("--no-word", action="store_true", help="skip the Word report")

    r = sub.add_parser("run", help="run once")
    common(r)
    r.add_argument("--out", help="Word report path")
    r.set_defaults(fn=cmd_run)

    w = sub.add_parser("watch", help="re-run whenever the calendar changes")
    common(w)
    w.add_argument("--every", type=int, default=60, help="seconds between checks")
    w.set_defaults(fn=cmd_watch)

    s = sub.add_parser("serve", help="serve the dashboard locally")
    common(s)
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--every", type=int, default=60)
    s.add_argument("--watch", action="store_true", help="also re-run the agent when the calendar changes")
    s.set_defaults(fn=cmd_serve)

    lt = sub.add_parser("lint", help="check subjects against taxonomy/taxonomy.json")
    lt.add_argument("--calendar", help="Outlook CSV export to check")
    lt.add_argument("--subject", action="append", default=[], help="a calendar or email subject (repeatable)")
    lt.set_defaults(fn=cmd_lint)

    a = p.parse_args(argv)
    a.fn(a)
