"""Index immutable Git trees along exactly one first-parent lineage.

No checkout, diff driver, author lookup, blob read, lazy fetch or service required.
The SQLite file is operator-owned state; do not open untrusted downloaded indexes.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import unicodedata

from pathgate.rules import scan, _key


class AtlasError(ValueError):
    """Actionable, expected input/index failure."""


_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_APP = 0x41544C53
_POLICY = "pathgate-v1/unicode-" + unicodedata.unidata_version
_SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE trees(tree TEXT PRIMARY KEY, path_count INTEGER NOT NULL);
CREATE TABLE signatures(id TEXT PRIMARY KEY, rule TEXT NOT NULL);
CREATE TABLE tree_findings(tree TEXT NOT NULL REFERENCES trees, finding_id TEXT NOT NULL REFERENCES signatures, paths TEXT NOT NULL, PRIMARY KEY(tree,finding_id));
CREATE TABLE commits(oid TEXT PRIMARY KEY, parent TEXT, parent_count INTEGER NOT NULL, tree TEXT NOT NULL REFERENCES trees, date TEXT NOT NULL, subject TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY, ref TEXT NOT NULL, tip TEXT NOT NULL REFERENCES commits, oldest TEXT NOT NULL REFERENCES commits, boundary TEXT NOT NULL, "limit" INTEGER NOT NULL, UNIQUE(ref,tip,oldest,boundary,"limit"));
CREATE TABLE run_commits(run_id INTEGER NOT NULL REFERENCES runs, seq INTEGER NOT NULL, oid TEXT NOT NULL REFERENCES commits, PRIMARY KEY(run_id,seq), UNIQUE(run_id,oid));
CREATE TABLE events(run_id INTEGER NOT NULL REFERENCES runs, seq INTEGER NOT NULL, oid TEXT NOT NULL REFERENCES commits, kind TEXT NOT NULL, finding_id TEXT NOT NULL REFERENCES signatures, paths TEXT NOT NULL, previous_paths TEXT, PRIMARY KEY(run_id,seq,finding_id));
CREATE INDEX events_by_finding ON events(finding_id,run_id,seq);
CREATE TABLE governance(finding_id TEXT PRIMARY KEY REFERENCES signatures, status TEXT NOT NULL CHECK(status IN ('open','planned','accepted')), owner TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE governance_log(id INTEGER PRIMARY KEY, finding_id TEXT NOT NULL REFERENCES signatures, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, status TEXT NOT NULL, owner TEXT NOT NULL, note TEXT NOT NULL);
"""


def _json(value):
    # Avoid storing unpaired surrogates from raw Git names in SQLite TEXT.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _id(raw):
    if not _OID.fullmatch(raw):
        raise AtlasError("Git did not return a complete object ID.")
    return raw.decode("ascii")


def _env():
    # Do not let a host hook's alternate index or an inherited GIT_DIR redirect
    # a command away from the explicitly selected repository.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    return env


def _git_cmd(repo):
    # Only use a Git executable from an absolute PATH entry. In particular do
    # not let Windows implicitly pick up a git.exe in the current repository.
    name = "git.exe" if os.name == "nt" else "git"
    for entry in os.get_exec_path():
        if not os.path.isabs(entry):
            continue
        candidate = os.path.join(entry, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return [candidate, "--no-pager", "--no-lazy-fetch", "-c", "core.fsmonitor=false", "-C", os.fspath(repo)]
    raise AtlasError("Git is not available on PATH.")


def _git(cmd, *args):
    p = subprocess.run([*cmd, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, env=_env(), check=False)
    if p.returncode:
        raise AtlasError("Cannot read local Git metadata. Check the repository, ref and available tree objects.")
    return p.stdout


def _git_path(cmd, flag, *args):
    raw = _git(cmd, "rev-parse", "--path-format=absolute", flag, *args)
    if not raw.endswith(b"\n"):
        raise AtlasError("Git returned an incomplete metadata path.")
    return Path(os.fsdecode(raw[:-1]))


def _shallow(cmd):
    path = _git_path(cmd, "--git-path", "shallow")
    try:
        with path.open("rb") as f:
            return {_id(line.rstrip(b"\r\n")) for line in f}
    except FileNotFoundError:
        return set()


def _commit(raw):
    headers, _, message = raw.partition(b"\n\n")
    tree, parents, date = None, [], ""
    for line in headers.split(b"\n"):
        if line.startswith(b"tree "):
            tree = _id(line[5:])
        elif line.startswith(b"parent "):
            parents.append(_id(line[7:]))
        elif line.startswith(b"committer "):
            try:
                epoch = int(line.rsplit(b" ", 2)[1])
                date = datetime.fromtimestamp(epoch, timezone.utc).isoformat()
            except (IndexError, ValueError, OSError, OverflowError):
                pass  # unconventional Git timestamp; order is based on parents
    if not tree:
        raise AtlasError("Commit has no valid tree header.")
    # Subjects are display labels, not IDs. Never decode with a repo-supplied codec.
    subject = message.lstrip(b"\r\n").split(b"\n", 1)[0][:1024].decode("utf-8", "replace")
    return tree, parents, date, subject


def _walk(cmd, tip, limit, shallow):
    history = []
    seen = set()
    oid = tip
    with subprocess.Popen([*cmd, "cat-file", "--batch-command"], env=_env(), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        try:
            while True:
                if oid in seen:
                    raise AtlasError("Cycle in Git first-parent chain.")
                seen.add(oid)
                # Check both type and size *before* requesting object contents.
                # A corrupt parent header must never turn this into a blob reader.
                p.stdin.write(b"info " + oid.encode("ascii") + b"\n")
                p.stdin.flush()
                hdr = p.stdout.readline(256).strip().split()
                if len(hdr) != 3 or hdr[:2] != [oid.encode("ascii"), b"commit"] or not hdr[2].isdigit():
                    raise AtlasError("A required commit is unavailable; deepen or repair your local clone.")
                size = int(hdr[2])
                if size > 16 * 1024 * 1024:
                    raise AtlasError("Commit metadata exceeds the 16 MiB per-commit safety limit.")
                p.stdin.write(b"contents " + oid.encode("ascii") + b"\n")
                p.stdin.flush()
                if p.stdout.readline(256).strip().split() != hdr:
                    raise AtlasError("Git object metadata changed while reading this commit.")
                raw = p.stdout.read(size)
                if len(raw) != size or p.stdout.read(1) != b"\n":
                    raise AtlasError("Git returned incomplete commit metadata.")
                tree, parents, date, subject = _commit(raw)
                parent = parents[0] if parents else None
                history.append((oid, parent, len(parents), tree, date, subject))
                if not parent:
                    boundary = "root"
                elif oid in shallow:
                    boundary = "shallow"
                elif len(history) >= limit:
                    boundary = "window"
                else:
                    oid = parent
                    continue
                break
        finally:
            # In particular, never hang on exit when metadata exceeds our cap.
            p.kill()
    return list(reversed(history)), boundary


def _fingerprint(f):
    path = f["paths"][0]
    if f["rule"] == "alias":
        path = "/".join(_key(piece) for piece in path.split("/"))
    return hashlib.sha256(_json([f["rule"], path]).encode("ascii")).hexdigest()


@contextmanager
def _db(db, *, write=False, create=False):
    path = Path(db).resolve()
    mode = "rwc" if create else ("rw" if write else "ro")
    con = None
    try:
        con = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        app = con.execute("PRAGMA application_id").fetchone()[0]
        ver = con.execute("PRAGMA user_version").fetchone()[0]
        if app == 0 and ver == 0 and create and not con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            for statement in _SCHEMA.split(";"):
                if statement.strip():
                    con.execute(statement)
            con.execute(f"PRAGMA application_id={_APP}")
            con.execute("PRAGMA user_version=1")
        elif app != _APP or ver != 1:
            raise AtlasError("Not a Checkout Atlas v1 index. Use a new database file.")
        yield con
        con.commit()
    except sqlite3.Error as exc:
        raise AtlasError("Cannot use SQLite index (" + (getattr(exc, "sqlite_errorname", None) or "SQLite error")
                         + "). Check its path, permissions, free space and exclusive writers.") from exc
    finally:
        if con is not None:
            con.close()


def _snapshot(cmd, con, tree):
    if not con.execute("SELECT 1 FROM trees WHERE tree=?", (tree,)).fetchone():
        raw = _git(cmd, "ls-tree", "-rz", "--name-only", "--full-tree", tree)
        if raw and not raw.endswith(b"\0"):
            raise AtlasError("Git returned a truncated tree.")
        names = raw[:-1].split(b"\0") if raw else []
        con.execute("INSERT INTO trees VALUES (?,?)", (tree, len(names)))
        for f in scan(names):
            fid = _fingerprint(f)
            con.execute("INSERT OR IGNORE INTO signatures VALUES (?,?)", (fid, f["rule"]))
            con.execute("INSERT INTO tree_findings VALUES (?,?,?)", (tree, fid, _json(f["paths"])))
    return dict(con.execute("SELECT finding_id,paths FROM tree_findings WHERE tree=?", (tree,)))


def index(repo, db, ref="HEAD", limit=100):
    """Atomically index up to limit commits from one exact first-parent tip."""
    if not isinstance(limit, int) or not 1 <= limit <= 10000:
        raise AtlasError("History limit must be between 1 and 10000 commits.")
    if not isinstance(ref, str) or not ref or "\x00" in ref:
        raise AtlasError("Supply a nonempty Git commit ref.")
    try:
        cmd = _git_cmd(repo)
        common = _git_path(cmd, "--git-common-dir")
        binding = hashlib.sha256(os.fsencode(os.path.normcase(str(common.resolve())))).hexdigest()
        tip = _id(_git(cmd, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip())
        commits, boundary = _walk(cmd, tip, limit, _shallow(cmd))
        with _db(db, write=True, create=True) as con:
            for key, value in [("repo", binding), ("policy", _POLICY)]:
                row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
                if row and row[0] != value:
                    raise AtlasError("Index belongs to another repository location or Unicode policy. Use a new database.")
                con.execute("INSERT OR IGNORE INTO meta VALUES (?,?)", (key, value))
            params = (ref, tip, commits[0][0], boundary, limit)
            existing = con.execute('SELECT id FROM runs WHERE ref=? AND tip=? AND oldest=? AND boundary=? AND "limit"=?', params).fetchone()
            if existing:
                return existing[0]
            # Defer runs FK references until all immutable commits are present.
            con.execute("PRAGMA defer_foreign_keys=ON")
            run_id = con.execute('INSERT INTO runs(ref,tip,oldest,boundary,"limit") VALUES (?,?,?,?,?)', params).lastrowid
            previous = {}
            for seq, row in enumerate(commits):
                oid, _, _, tree, _, _ = row
                current = _snapshot(cmd, con, tree)
                con.execute("INSERT OR IGNORE INTO commits VALUES (?,?,?,?,?,?)", row)
                con.execute("INSERT INTO run_commits VALUES (?,?,?)", (run_id, seq, oid))
                changes = []
                for fid in sorted(previous.keys() | current.keys()):
                    old, new = previous.get(fid), current.get(fid)
                    if old == new:
                        continue
                    kind = ("resolved" if new is None else "changed" if old is not None else
                            "observed" if seq == 0 and boundary != "root" else "introduced")
                    changes.append((run_id, seq, oid, kind, fid, new if new is not None else old,
                                    old if kind == "changed" else None))
                con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?)", changes)
                previous = current
            return run_id
    except OSError as exc:
        raise AtlasError("Cannot read the repository or start local Git. Check paths and access.") from exc


def triage(db, finding_id, status, owner="", note=""):
    """Update the operator's durable disposition; does not suppress PR checks."""
    if status not in ("open", "planned", "accepted"):
        raise AtlasError("Status must be open, planned, or accepted.")
    if not isinstance(owner, str) or not isinstance(note, str) or len(owner) > 256 or len(note) > 8192:
        raise AtlasError("Owner must be at most 256 characters, note at most 8192.")
    with _db(db, write=True) as con:
        if not con.execute("SELECT 1 FROM signatures WHERE id=?", (finding_id,)).fetchone():
            raise AtlasError("Unknown finding ID. Copy the full ID from this index.")
        values = (finding_id, status, owner, note)
        con.execute("INSERT OR REPLACE INTO governance VALUES (?,?,?,?)", values)
        con.execute("INSERT INTO governance_log(finding_id,status,owner,note) VALUES (?,?,?,?)", values)


def report(db, run_id=None):
    """Export one run, with the current cross-run governance for its findings."""
    with _db(db) as con:
        row = (con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1") if run_id is None else
               con.execute("SELECT * FROM runs WHERE id=?", (run_id,))).fetchone()
        if not row:
            raise AtlasError("No such indexed run. Index a local Git ref first.")
        run = dict(row)
        rid = run["id"]
        commits = [dict(r) for r in con.execute("""
            SELECT c.*, t.path_count,
            (SELECT count(*) FROM tree_findings tf WHERE tf.tree=c.tree) AS finding_count
            FROM run_commits rc JOIN commits c ON c.oid=rc.oid JOIN trees t ON t.tree=c.tree
            WHERE rc.run_id=? ORDER BY rc.seq""", (rid,))]
        states = {}
        for r in con.execute("""
            SELECT rc.oid, tf.finding_id, s.rule, tf.paths, g.status, g.owner, g.note
            FROM run_commits rc JOIN commits c ON c.oid=rc.oid JOIN tree_findings tf ON tf.tree=c.tree
            JOIN signatures s ON s.id=tf.finding_id LEFT JOIN governance g ON g.finding_id=s.id
            WHERE rc.run_id=? ORDER BY rc.seq,tf.finding_id""", (rid,)):
            fid = r["finding_id"]
            if fid not in states:
                states[fid] = dict(id=fid, rule=r["rule"], first_seen=r["oid"],
                                   status=r["status"] or "open", owner=r["owner"] or "", note=r["note"] or "")
            states[fid].update(paths=json.loads(r["paths"]), last_seen=r["oid"], active=(r["oid"] == run["tip"]))
        events = []
        for r in con.execute("""SELECT e.oid,e.kind,e.finding_id,s.rule,e.paths,e.previous_paths
            FROM events e JOIN signatures s ON s.id=e.finding_id
            WHERE run_id=? ORDER BY seq,finding_id""", (rid,)):
            event = dict(r)
            event["paths"] = json.loads(event["paths"])
            if event["previous_paths"] is None:
                del event["previous_paths"]
            else:
                event["previous_paths"] = json.loads(event["previous_paths"])
            events.append(event)
    return dict(schema_version=1, run=run, commits=commits,
                findings=sorted(states.values(), key=lambda f: (not f["active"], f["rule"], f["id"])), events=events)


def runs(db):
    """Return indexed windows, newest insertion first (not commit date order)."""
    with _db(db) as con:
        return [dict(r) for r in con.execute('SELECT id,ref,tip,boundary,"limit" FROM runs ORDER BY id DESC')]


def log(db, finding_id):
    """Return the complete local governance history, in recorded order."""
    with _db(db) as con:
        if not con.execute("SELECT 1 FROM signatures WHERE id=?", (finding_id,)).fetchone():
            raise AtlasError("Unknown finding ID. Copy the full ID from this index.")
        return [dict(r) for r in con.execute("""
            SELECT at,status,owner,note FROM governance_log WHERE finding_id=? ORDER BY id""", (finding_id,))]
