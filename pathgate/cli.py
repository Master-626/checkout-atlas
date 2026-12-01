"""Compare path findings from two Git snapshots without checking out their blobs."""

import argparse
import json
import os
import re
import subprocess
import sys

from .rules import new_findings, scan


class InputError(Exception):
    """An expected, safely repeatable diagnostic for a repository read failure."""


def _inert(text):
    # A workflow runner can parse command markers even in quoted JSON or code
    # blocks. Escaping these *inside JSON strings* preserves decoded path bytes.
    return text.replace("::", r"\u003a\u003a").replace("##[", r"\u0023\u0023[")


def _quoted(value):
    return _inert(json.dumps(value, ensure_ascii=True))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: invalid arguments: {_quoted(message)}\n")


def _arguments(argv):
    p = Parser(prog="pathgate", allow_abbrev=False, description=__doc__)
    p.add_argument("--repo", default=".", metavar="DIR", help="Git repository or a directory inside it")
    p.add_argument("--base", metavar="REV", help="exact baseline tree-ish (default: empty baseline)")
    rev = p.add_mutually_exclusive_group()
    rev.add_argument("--head", metavar="REV", help="tree-ish to audit (default: HEAD)")
    rev.add_argument("--staged", action="store_true", help="audit the index instead of a commit")
    p.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="output format")
    return p.parse_args(argv)


def _git(repo, args, failure):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    # Resolve Git from an absolute PATH entry, never implicitly from the audited cwd.
    name = "git.exe" if os.name == "nt" else "git"
    git = next((os.path.join(d, name) for d in os.get_exec_path()
                if os.path.isabs(d) and os.path.isfile(os.path.join(d, name))
                and os.access(os.path.join(d, name), os.X_OK)), None)
    if git is None:
        raise InputError("Git is not available on PATH.")
    env.update({
        "GIT_ALLOW_PROTOCOL": "",       # prohibit transports, including local file
        "GIT_NO_LAZY_FETCH": "1",       # fail fast for missing partial-clone trees
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_REPLACE_OBJECTS": "1",
    })
    try:
        result = subprocess.run(
            [git, "--no-pager", "--no-lazy-fetch", "-c", "core.fsmonitor=false", "-C", repo, *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, check=False,
        )
    except FileNotFoundError:
        raise InputError("Git is not available on PATH.") from None
    except (ValueError, OSError):
        raise InputError(failure) from None
    if result.returncode:
        raise InputError(failure)
    return result.stdout


def _repo_root(repo, staged):
    bare = _git(repo, ["rev-parse", "--is-bare-repository"],
                "Not an accessible Git repository. Check --repo.")
    if bare.strip() == b"true":
        if staged:
            raise InputError("--staged needs a working tree; use --head for a bare repository.")
        return repo
    if not staged:
        # --full-tree makes ls-tree independent of the prefix (also in .git).
        return repo
    line = _git(repo, ["rev-parse", "--show-toplevel"], "Cannot locate the working tree for --staged.")
    if not line.endswith(b"\n"):
        raise InputError("Git returned an invalid working-tree directory.")
    return os.fsdecode(line[:-1])


def _names(raw):
    if not raw:
        return []
    if not raw.endswith(b"\0"):
        raise InputError("Git returned a truncated path list.")
    return raw[:-1].split(b"\0")


def _tree(repo, revision, flag):
    if not revision:
        raise InputError(f"{flag} requires a nonempty tree-ish.")
    oid = _git(repo, ["rev-parse", "--verify", "--end-of-options", revision + "^{tree}"],
               f"Cannot resolve {flag} to a local Git tree. Check the revision and check out sufficient history in CI.")
    oid = oid.strip()
    if not re.fullmatch(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid):
        raise InputError(f"Git did not resolve {flag} to a tree object ID.")
    return _names(_git(repo, ["ls-tree", "-rz", "--name-only", "--full-tree", oid.decode("ascii")],
                       f"Cannot read all {flag} trees locally. Check for missing partial-clone objects."))


def _index(repo):
    conflicts = _git(repo, ["ls-files", "--unmerged", "-z", "--full-name"],
                     "Cannot inspect index conflict stages.")
    if conflicts:
        raise InputError("Index contains unmerged entries. Resolve conflicts before using --staged.")
    return _names(_git(repo, ["ls-files", "--cached", "-z", "--full-name"],
                       "Cannot read paths from the index."))


def report(args):
    repo = _repo_root(args.repo, args.staged)
    baseline = scan(_tree(repo, args.base, "--base")) if args.base is not None else []
    current = scan(_index(repo) if args.staged else
                   _tree(repo, args.head if args.head is not None else "HEAD", "--head"))
    findings = new_findings(current, baseline)
    return {
        "schema_version": 1, "baseline_count": len(baseline), "current_count": len(current),
        "new_count": len(findings), "findings": findings,
    }


def render(data, fmt):
    if fmt == "json":
        return _inert(json.dumps(data, ensure_ascii=True, indent=2))
    md = fmt == "markdown"
    lines = ["## Git Pathgate" if md else "Git Pathgate", ""]
    count = data["new_count"]
    lines.append(f"{count} new path finding{'s' if count != 1 else ''}." if count else "No new path hazards.")
    lines.append(f"Baseline: {data['baseline_count']} | Current: {data['current_count']} | "
                 f"Current findings not newly introduced: {data['current_count'] - count}")
    if data["findings"]:
        lines.append("")
        if md:
            lines.append("```text")
        for finding in data["findings"]:
            lines.append(f"[{finding['rule']}]")
            # Each Git path is a single JSON-quoted ASCII line, never markup or a
            # workflow command. Includes surrogate escapes for non-UTF-8 bytes.
            lines.extend("  - " + _quoted(path) for path in finding["paths"])
        if md:
            lines.append("```")
    return "\n".join(lines)


def main(argv=None):
    args = _arguments(argv)
    try:
        data = report(args)
    except InputError as exc:
        print(f"pathgate: {exc}", file=sys.stderr)
        return 2
    except ValueError:
        print("pathgate: Git returned a malformed path.", file=sys.stderr)
        return 2
    print(render(data, args.format))
    return int(data["new_count"] != 0)
