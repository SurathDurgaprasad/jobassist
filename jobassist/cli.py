"""Command line interface: analyze, generate, track add/list/update/export/dashboard."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime

from .factguard import FactGuardError
from .llm import get_rewriter
from .tracker import STATUSES, Tracker


def _date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jobassist", description="Resume + job post assistant (offline, deterministic by default).")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="Match score and gap table")
    a.add_argument("--resume", required=True)
    a.add_argument("--job", required=True)
    a.add_argument("--json", action="store_true", help="Print JSON instead of text")
    a.add_argument("--today", type=_date, help="Reference date for 'Present' (YYYY-MM-DD)")

    g = sub.add_parser("generate", help="Write match report, tailored resume (md+docx) and cover letter")
    g.add_argument("--resume", required=True)
    g.add_argument("--job", required=True)
    g.add_argument("--out", required=True, help="Output folder")
    g.add_argument("--llm", action="store_true", help="Use Claude to polish wording (needs ANTHROPIC_API_KEY)")
    g.add_argument("--model", help="Override the model id (default claude-opus-5-5 or JOBASSIST_MODEL)")
    g.add_argument("--today", type=_date)

    t = sub.add_parser("track", help="Application tracker")
    t.add_argument("--db", default=os.environ.get("JOBASSIST_DB", os.path.join("data", "tracker.db")))
    ts = t.add_subparsers(dest="tcmd", required=True)
    ta = ts.add_parser("add")
    ta.add_argument("--company", required=True)
    ta.add_argument("--role", required=True)
    ta.add_argument("--date", type=_date, help="Date applied (default today)")
    ta.add_argument("--status", default="applied", choices=STATUSES)
    ta.add_argument("--follow-up", type=_date, help="Next follow-up date (default date + 7 days)")
    ta.add_argument("--score", type=int, help="Match score 0-100")
    ta.add_argument("--notes", default="")
    tl = ts.add_parser("list")
    tl.add_argument("--status", choices=STATUSES)
    tl.add_argument("--due", action="store_true", help="Only follow-ups due today or earlier")
    tu = ts.add_parser("update")
    tu.add_argument("id", type=int)
    tu.add_argument("--status", choices=STATUSES)
    tu.add_argument("--follow-up", type=_date)
    tu.add_argument("--score", type=int)
    tu.add_argument("--notes")
    tu.add_argument("--company")
    tu.add_argument("--role")
    te = ts.add_parser("export")
    te.add_argument("--xlsx")
    te.add_argument("--csv")
    td = ts.add_parser("dashboard")
    td.add_argument("--out", default=os.path.join("data", "dashboard.html"))
    td.add_argument("--today", type=_date)

    sv = sub.add_parser("serve", help="Web app on 127.0.0.1 (tool, tracker, optional AI polish)")
    sv.add_argument("--port", type=int, default=8790)
    sub.add_parser("serve-cloud", help="Hosted mode (e.g. a free Render web service): 0.0.0.0:$PORT (default 7860), no tracker")
    return p


def _print_rows(rows):
    if not rows:
        print("No applications.")
        return
    print(f"{'id':>3}  {'company':<26} {'role':<32} {'applied':<10} {'status':<12} {'follow-up':<10} {'score':>5}  notes")
    for r in rows:
        score = "" if r["match_score"] is None else r["match_score"]
        print(f"{r['id']:>3}  {r['company'][:26]:<26} {r['role'][:32]:<32} {r['date_applied'] or '':<10} "
              f"{r['status']:<12} {r['next_follow_up'] or '':<10} {score:>5}  {r['notes']}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "analyze":
            from .pipeline import analyze
            from .report import match_report_text

            _, _, match, gaps = analyze(args.resume, args.job, args.today)
            if args.json:
                print(json.dumps({"score": match.to_dict(), "gaps": [g.to_dict() for g in gaps]}, indent=2))
            else:
                print(match_report_text(match, gaps))
            return 0

        if args.cmd == "generate":
            from .pipeline import generate

            try:
                rewriter = get_rewriter(args.llm, args.model)
            except RuntimeError as e:
                print(f"error: {e}", file=sys.stderr)
                return 2
            res = generate(args.resume, args.job, args.out, rewriter=rewriter, today=args.today)
            print(f"Match score: {res['score']}/100 | cover letter: {res['cover_words']} words | fact guard: passed")
            for name, path in res["paths"].items():
                print(f"  wrote {path}")
            return 0

        if args.cmd == "serve":
            from .web import serve

            serve("127.0.0.1", args.port)
            return 0
        if args.cmd == "serve-cloud":
            from .web import serve_from_env

            serve_from_env()
            return 0

        if args.cmd == "track":
            tr = Tracker(args.db)
            if args.tcmd == "add":
                i = tr.add(company=args.company, role=args.role, date_applied=args.date, status=args.status,
                           next_follow_up=args.follow_up, match_score=args.score, notes=args.notes)
                print(f"Added application {i}.")
            elif args.tcmd == "list":
                _print_rows(tr.due() if args.due else tr.list(status=args.status))
            elif args.tcmd == "update":
                tr.update(args.id, status=args.status, next_follow_up=args.follow_up, match_score=args.score,
                          notes=args.notes, company=args.company, role=args.role)
                print(f"Updated application {args.id}.")
            elif args.tcmd == "export":
                if not (args.xlsx or args.csv):
                    print("error: give --xlsx PATH and/or --csv PATH", file=sys.stderr)
                    return 2
                if args.xlsx:
                    print(f"Wrote {tr.export_xlsx(args.xlsx)}")
                if args.csv:
                    print(f"Wrote {tr.export_csv(args.csv)}")
            elif args.tcmd == "dashboard":
                print(f"Wrote {tr.render_dashboard(args.out, today=args.today)}")
            return 0
    except FactGuardError as e:
        print(f"error: {e}\nNothing was written for the blocked document. Remove the unsupported claims "
              f"(or run without --llm).", file=sys.stderr)
        return 3
    except KeyError as e:
        print(f"error: {e.args[0] if e.args else e}", file=sys.stderr)
        return 1
    except (FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 1
