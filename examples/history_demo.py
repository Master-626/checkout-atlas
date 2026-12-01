"""Create a deterministic, checkout-free Git history for the Atlas walkthrough.

Usage: python examples/history_demo.py relay.git  (destination must be new).
Eight first-parent commits, one side commit, four distinct checkout hazards.
"""
import argparse
import os
from pathlib import Path
import subprocess


def make_demo(destination: Path) -> dict[str, str]:
    """Build the fictional Relay release history as a real bare Git repository."""
    dest = Path(destination).resolve()
    dest.mkdir(parents=False, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_AUTHOR_NAME="Relay fixture", GIT_COMMITTER_NAME="Relay fixture",
        GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_EMAIL="fixture@example.invalid",
        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
    )

    def git(*args, data=b""):
        return subprocess.run(["git", *args], cwd=dest, env=env, input=data,
                              stdout=subprocess.PIPE, check=True).stdout.strip().decode("ascii")

    git("init", "--bare", "--template=", "--object-format=sha1", "--initial-branch=main", "--quiet", ".")
    blob = git("hash-object", "-w", "--stdin", data=b"Relay public demonstration fixture\n")

    def tree(paths):
        root = {}
        for path in paths:
            node = root
            parts = path.split("/")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = None

        def write(node):
            records = []
            for name, child in sorted(node.items()):
                obj = "100644 blob " + blob if child is None else "040000 tree " + write(child)
                records.append((obj + "\t" + name).encode("utf-8") + b"\0")
            return git("mktree", "-z", data=b"".join(records))

        return write(root)

    def commit(day, subject, paths, *parents):
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"2025-04-{day:02}T10:00:00+00:00"
        parent_args = [arg for oid in parents for arg in ("-p", oid)]
        return git("commit-tree", tree(paths), *parent_args, "-m", subject)

    paths = {"README.md", "src/relay.py", "legacy/AUX.txt", "docs/guide.md"}
    base = commit(1, "Import Relay release archive", paths)
    alias_paths = paths | {"Docs/quickstart.md"}
    alias = commit(3, "Add the contributor quickstart", alias_paths, base)
    localized_paths = alias_paths | {"i18n/en./messages.json"}
    localized = commit(4, "Import locale bundles", localized_paths, alias)

    # The preview exists on a sibling branch first; it is observed on the main
    # route at the merge, not at the sibling's authoring date.
    preview_path = {"exports/nightly:preview.csv"}
    side = commit(5, "Prototype nightly export", alias_paths | preview_path, alias)
    merged_paths = localized_paths | preview_path
    merged = commit(7, "Merge export preview into main", merged_paths, localized, side)
    fixed_alias = merged_paths - {"Docs/quickstart.md"} | {"docs/quickstart.md"}
    docs = commit(8, "Unify documentation directories", fixed_alias, merged)
    fixed_locale = fixed_alias - {"i18n/en./messages.json"} | {"i18n/en/messages.json"}
    locale = commit(10, "Normalize locale directories", fixed_locale, docs)
    cleaned = fixed_locale - preview_path | {"exports/nightly-preview.csv"}
    portable = commit(12, "Rename the nightly export", cleaned, locale)
    tip = commit(14, "Prepare release handoff", cleaned | {"RELEASE.md"}, portable)
    refs = {"refs/heads/main": tip, "refs/heads/preview": side,
            "refs/tags/release-base": base, "refs/tags/release-candidate": merged,
            "refs/tags/release-fixed": tip}
    for ref, oid in refs.items():
        git("update-ref", ref, oid)
    return refs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path, help="a new directory (must not exist)")
    args = cli.parse_args()
    try:
        refs = make_demo(args.destination)
    except FileExistsError:
        cli.exit(2, "Choose a new directory. Nothing was changed.\n")
    print("Created the Relay bare repository (no working checkout).")
    for ref, oid in refs.items():
        print(f"{oid[:12]}  {ref}")
