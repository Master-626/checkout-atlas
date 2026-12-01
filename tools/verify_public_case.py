"""Recheck the public OrFeed case. Downloads Git tree metadata; never checks out source."""
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pathgate.rules import scan


def fetch(endpoint):
    req = Request("https://api.github.com/repos/ProofSuite/OrFeed/" + endpoint,
                  headers={"User-Agent": "checkout-atlas-case-study"})
    with urlopen(req, timeout=45) as res:
        return json.load(res)


def main():
    evidence = json.loads((ROOT / "docs/case-study/orfeed.json").read_text(encoding="utf-8"))
    for phase in ("before", "after"):
        item = evidence[phase]
        commit = fetch("git/commits/" + item["sha"])
        if commit["tree"]["sha"] != item["tree"]:
            raise ValueError("commit/tree mismatch")
        tree = fetch("git/trees/" + item["tree"] + "?recursive=1")
        if tree.get("truncated") is not False or tree["sha"] != item["tree"]:
            raise ValueError("tree incomplete or mismatched")
        paths = sorted(x["path"].encode("utf-8") for x in tree["tree"] if x["type"] != "tree")
        hits = scan(paths)
        if len(paths) != item["leaf_paths"] or hits != item["findings"]:
            raise ValueError("public case no longer reproduces")
        affected = sum(any(p == q.encode() or p.startswith(q.encode() + b"/") for f in hits
                           for q in f["paths"]) for p in paths)
        if affected != item["affected_descendant_paths"]:
            raise ValueError("affected path count differs")
        print(f"{phase}: {item['sha'][:12]}, {len(paths)} paths, {len(hits)} findings, {affected} affected paths")
        digest = hashlib.sha256(b"".join(p+b"\0" for p in paths)).hexdigest()
        if digest != item["path_list_sha256"]:
            raise ValueError("path digest differs")
        print("sorted NUL-terminated path list SHA256:", digest)


if __name__ == "__main__":
    main()
