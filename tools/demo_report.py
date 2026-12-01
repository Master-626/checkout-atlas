"""Run the real checkout-free demo, capture gate exits and export an offline report.

    python tools/demo_report.py DEST

DEST must be new. Its relay.git, relay.sqlite, walkthrough.txt and demo.html are
all built locally. No remote repository, HTML template, or network required.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def build(destination: Path) -> None:
    destination = destination.resolve()
    destination.mkdir(exist_ok=False)
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    transcript = [
        "Checkout Atlas | Relay release walkthrough",
        "Real subprocess output from a generated public fixture. No repository checkout.",
        "The fixture script is shown by its source-relative name. All commands use one fresh working directory.",
        "",
    ]

    def run(args, expected=0, display=None):
        p = subprocess.run([sys.executable, *args], cwd=destination, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        transcript.extend(["$ " + shlex.join(["python", *(display or args)]), p.stdout.rstrip()])
        if p.stderr:
            transcript.append("[stderr] " + p.stderr.rstrip())
        transcript.extend([f"[exit {p.returncode}]", ""])
        if p.returncode != expected:
            raise RuntimeError(f"Unexpected result: {transcript[-4:]!r}")
        return p.stdout

    run([str(ROOT / "examples/history_demo.py"), "relay.git"], display=["examples/history_demo.py", "relay.git"])
    base = ["-m", "atlas"]
    for ref, code in [("release-candidate", 1), ("release-fixed", 0)]:
        run([*base, "gate", "--repo", "relay.git", "--base", "release-base", "--head", ref], code)
    db = ["--db", "relay.sqlite"]
    run([*base, "index", "--repo", "relay.git", "--ref", "main", *db])
    active = json.loads(run([*base, "query", *db, "--state", "active", "--format", "json"]))
    if len(active) != 1 or active[0]["paths"] != ["legacy/AUX.txt"]:
        raise RuntimeError("Expected the one inherited device path at the demo tip.")
    run([*base, "triage", *db, "--id", active[0]["id"], "--status", "planned",
         "--owner", "release-eng", "--note", "Rename the archived device path before the next Windows build."])
    run([*base, "query", *db, "--state", "active", "--status", "planned"])
    run([*base, "report", *db, "--out", "demo.html"])
    (destination / "walkthrough.txt").write_text("\n".join(transcript), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    arg = parser.parse_args()
    try:
        build(arg.destination)
    except FileExistsError:
        parser.exit(2, "Choose a new destination. Nothing was changed.\n")
    print("Built the indexed Relay demo, offline report and CLI transcript.")
