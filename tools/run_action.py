"""Trusted composite-action launcher. No user checkout modules on sys.path (-I)."""
import contextlib
import io
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.cli import main  # noqa: E402


def run():
    args = ["gate", "--repo=" + os.environ["PATHGATE_REPO"], "--head=" + os.environ["PATHGATE_HEAD"], "--format=markdown"]
    if os.environ.get("PATHGATE_BASE"):
        args.append("--base=" + os.environ["PATHGATE_BASE"])
    with contextlib.redirect_stdout(io.StringIO()) as report:
        code = main(args)
    text = report.getvalue()
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if text and summary:
        # GitHub step summaries have a 1 MiB limit. Keep only complete lines.
        body = text.encode("utf-8")
        if len(body) > 900_000:
            body = body[:900_000].rsplit(b"\n", 1)[0] + b"\n\n_Report truncated. Use the CLI for the complete result._\n"
        with open(summary, "ab") as handle:
            handle.write(body + b"\n")
    elif text:
        print(text, end="")
    print({0: "Checkout Atlas: passed.", 1: "Checkout Atlas: new path hazards detected. See the step summary.", 2: "Checkout Atlas: could not complete the comparison."}.get(code, "Checkout Atlas: failed."))
    return code


if __name__ == "__main__":
    raise SystemExit(run())
