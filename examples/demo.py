"""Create a tiny, bare Git repository to try Pathgate; no checkout needed."""
import argparse
import os
from pathlib import Path
import subprocess


def make_demo(dest: Path) -> None:
    # Require a NEW folder. Never write to the caller's own Git repository.
    dest = dest.resolve()
    dest.mkdir(parents=False, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="Pathgate Demo", GIT_COMMITTER_NAME="Pathgate Demo",
               GIT_AUTHOR_EMAIL="demo@example.invalid", GIT_COMMITTER_EMAIL="demo@example.invalid",
               GIT_AUTHOR_DATE="2025-01-01T12:00:00+00:00", GIT_COMMITTER_DATE="2025-01-01T12:00:00+00:00",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*args, data=b""):
        return subprocess.run(["git", *args], cwd=dest, env=env, input=data,
                              stdout=subprocess.PIPE, check=True).stdout.strip()

    git("init", "--bare", "--template=", "--initial-branch=main", "--quiet", ".")
    blob = git("hash-object", "-w", "--stdin", data=b"demo\n")

    def tree(entries):
        records = []
        for name, nested in sorted(entries.items()):
            info = b"100644 blob " + blob if nested is None else b"040000 tree " + tree(nested)
            records.append(info + b"\t" + name.encode() + b"\0")
        return git("mktree", "-z", data=b"".join(records))

    def commit(label, entries, parent=None):
        args = ["commit-tree", tree(entries).decode()]
        if parent:
            args.extend(["-p", parent.decode()])
        oid = git(*args, "-m", label)
        git("update-ref", "refs/tags/" + label, oid.decode())
        return oid

    legacy = {"AUX.txt": None}
    base = commit("demo-base", {"legacy": legacy, "docs": {"guide.md": None}})
    regression = commit("demo-regression", {"legacy": legacy, "docs": {"guide.md": None},
                                             "Docs": {"setup.md": None}}, base)
    cleanup = commit("demo-cleanup", {"legacy": legacy, "docs": {"guide.md": None, "setup.md": None}},
                     regression)
    git("update-ref", "refs/heads/main", cleanup.decode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="a new directory (must not exist)")
    args = parser.parse_args()
    try:
        make_demo(args.destination)
    except FileExistsError:
        parser.exit(2, "Choose a new directory. Nothing was changed.\n")
    print("Created a bare Git repository with demo-base, demo-regression and demo-cleanup tags.")
