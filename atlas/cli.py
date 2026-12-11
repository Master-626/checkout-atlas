"""Unified command line. The gate is stateless; the other commands use a local ledger."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from pathgate import cli as gate
from . import __version__


def _positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _nonnegative_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a non-negative integer") from None
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def parser():
    p = gate.Parser(prog="checkout-atlas", description=__doc__, allow_abbrev=False)
    p.add_argument("--version", action="version", version="Checkout Atlas " + __version__)
    subs = p.add_subparsers(dest="command", required=True)
    g = subs.add_parser("gate", help="fail on new hazards in a tree or the staging index")
    g.add_argument("--repo", default=".")
    g.add_argument("--base", help="exact baseline tree-ish; omitted means empty baseline")
    heads = g.add_mutually_exclusive_group()
    heads.add_argument("--head", help="candidate, defaults to HEAD")
    heads.add_argument("--staged", action="store_true", help="candidate is the entire index")
    g.add_argument("--format", choices=["text", "json", "markdown"], default="text")
    i = subs.add_parser("index", help="record one ref's first-parent lineage")
    i.add_argument("--repo", default=".")
    i.add_argument("--ref", default="HEAD")
    i.add_argument("--limit", type=int, default=100, help="maximum commits (default 100)")
    t = subs.add_parser("triage", help="attach a disposition to a finding; never silences the gate")
    t.add_argument("--id", required=True, metavar="FINDING_ID")
    t.add_argument("--status", choices=["open", "planned", "accepted"], required=True)
    t.add_argument("--owner", default="")
    t.add_argument("--note", default="")
    q = subs.add_parser("query", help="filter findings, including resolved ones")
    q.add_argument("--rule")
    q.add_argument("--status", choices=["open", "planned", "accepted"])
    q.add_argument("--state", choices=["all", "active", "resolved"], default="all")
    q.add_argument("--search", default="", help="case-insensitive substring in path or owner")
    q.add_argument("--limit", type=_positive_int, help="maximum findings to return")
    q.add_argument("--offset", type=_nonnegative_int, default=0, help="skip this many matching findings")
    q.add_argument("--format", choices=["text", "json"], default="text")
    r = subs.add_parser("report", help="export a portable offline HTML or JSON snapshot")
    r.add_argument("--out", required=True, type=Path)
    r.add_argument("--format", choices=["html", "json"], default="html")
    r.add_argument("--force", action="store_true", help="replace an existing report")
    u = subs.add_parser("runs", help="list saved history runs, newest first")
    lg = subs.add_parser("log", help="show governance changes for one finding")
    lg.add_argument("--id", required=True, metavar="FINDING_ID")
    for sub in (i,t,q,r,u,lg):
        sub.add_argument("--db", required=True, type=Path, help="local SQLite index (one project per DB)")
    for sub in (q,r):
        sub.add_argument("--run", type=int, help="history run number; defaults to latest")
    return p


def _output(path, data, force, db):
    if path.resolve() == db.resolve() or (path.exists() and db.exists() and path.samefile(db)):
        raise ValueError("Refusing to overwrite the SQLite index.")
    if not force:
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(data)
        return
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=".atlas-") as f:
            temp = f.name
            f.write(data)
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "gate":
            data = gate.report(args)
            out = gate.render(data, args.format)
            if args.format != "json":
                out = out.replace("Git Pathgate", "Checkout Atlas | baseline gate", 1)
            print(out)
            return int(bool(data["new_count"]))
        from . import history
        if args.command == "index":
            rid = history.index(str(args.repo), str(args.db), args.ref, args.limit)
            print(f"Indexed run {rid}. Use query or report with --run {rid}.")
        elif args.command in ("runs", "log"):
            rows = history.runs(str(args.db)) if args.command == "runs" else history.log(str(args.db), args.id)
            print(gate._inert(json.dumps(rows, ensure_ascii=True, indent=2)))
        elif args.command == "triage":
            history.triage(str(args.db), args.id, args.status, args.owner, args.note)
            print("Disposition saved. It does not affect the baseline gate.")
        else:
            d = history.report(str(args.db), args.run)
            if args.command == "report":
                if args.format == "html":
                    from .report import render
                    data = render(d)
                else:
                    data = json.dumps(d, ensure_ascii=True, indent=2) + "\n"
                _output(args.out, data, args.force, args.db)
                print("Exported report. Review paths, commit subjects and notes before sharing.")
            else:
                matches = [f for f in d["findings"]
                           if (not args.rule or f["rule"] == args.rule)
                           and (not args.status or f["status"] == args.status)
                           and (args.state == "all" or f["active"] == (args.state == "active"))
                           and any(args.search.casefold() in s.casefold() for s in [*f["paths"], f["owner"]])]
                rows = matches[args.offset:]
                if args.limit is not None:
                    rows = rows[:args.limit]
                if args.format == "json":
                    print(gate._inert(json.dumps(rows, ensure_ascii=True, indent=2)))
                else:
                    for f in rows:
                        print(f['id'], "active" if f["active"] else "resolved", f["status"], f["rule"],
                              gate._quoted(f["paths"]))
                    if args.limit is not None or args.offset:
                        print(f"Showing {len(rows)} of {len(matches)} matching finding(s).")
                    else:
                        print(f"{len(rows)} matching finding(s).")
        return 0
    except (gate.InputError, ValueError, OSError, sqlite3.Error) as exc:
        print("checkout-atlas: " + gate._quoted(str(exc)), file=sys.stderr)
        return 2
