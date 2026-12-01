"""Real first-parent, shallow-clone, cache and governance integration checks."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from atlas import history


@unittest.skipUnless(shutil.which("git"), "requires Git")
class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.db = self.root / "atlas.sqlite"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.git("init", "-q")
        self.git("config", "core.protectNTFS", "false")
        self.blob = self.git("hash-object", "-w", "--stdin", data=b"not accessed\n").strip()

    def git(self, *args, data=b""):
        p = subprocess.run(["git", "-C", str(self.repo), *args], env=self.env, input=data,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def commit(self, names, *parents, subject="Fixture", ref=None):
        records = b"".join(b"100644 blob " + self.blob + b"\t" + p + b"\0" for p in names)
        tree = self.git("mktree", "-z", data=records).decode().strip()
        opts = []
        for parent in parents:
            opts.extend(["-p", parent])
        oid = self.git("commit-tree", tree, *opts, "-m", subject).decode().strip()
        if ref:
            self.git("update-ref", ref, oid)
        return oid

    def indexed(self, ref="HEAD", limit=100):
        return history.report(self.db, history.index(self.repo, self.db, ref, limit))

    def test_introduction_resolution_recurrence_and_governance(self):
        root = self.commit([b"safe.txt"])
        intro = self.commit([b"CON.txt"], root)
        fix = self.commit([b"safe.txt"], intro)
        repeat = self.commit([b"CON.txt"], fix, ref="HEAD")
        data = self.indexed()
        self.assertEqual(data["run"]["boundary"], "root")
        self.assertEqual([(e["kind"], e["oid"]) for e in data["events"]],
                         [("introduced", intro), ("resolved", fix), ("introduced", repeat)])
        f, = data["findings"]
        self.assertEqual((f["active"], f["first_seen"], f["last_seen"]), (True, intro, repeat))
        history.triage(self.db, f["id"], "planned", "maintainer", "rename on next release")
        report = history.report(self.db)
        self.assertEqual((report["findings"][0]["status"], report["findings"][0]["owner"]), ("planned", "maintainer"))
        self.assertEqual(history.index(self.repo, self.db), data["run"]["id"])
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM trees").fetchone()[0], 2)
            self.assertEqual(con.execute("SELECT count(*) FROM commits").fetchone()[0], 4)
            self.assertEqual(con.execute("SELECT count(*) FROM governance_log").fetchone()[0], 1)

    def test_merge_and_unrelated_branches_never_diffed(self):
        root = self.commit([b"safe"])
        left = self.commit([b"safe", b"README"], root)
        side = self.commit([b"AUX"], root)
        merge = self.commit([b"AUX", b"README"], left, side, ref="HEAD")
        data = self.indexed()
        self.assertEqual([c["oid"] for c in data["commits"]], [root, left, merge])
        self.assertEqual(data["commits"][-1]["parent_count"], 2)
        self.assertEqual([(e["kind"], e["oid"]) for e in data["events"]], [("introduced", merge)])
        side_data = self.indexed(side)
        other = self.commit([b"safe"], ref="refs/heads/other")
        clean = self.indexed(other)
        self.assertEqual(clean["events"], [])
        self.assertEqual([e["oid"] for e in side_data["events"]], [side])
        self.assertEqual(history.report(self.db, data["run"]["id"]), data)

    def test_window_is_observation_not_introduction(self):
        root = self.commit([b"NUL"])
        old = self.commit([b"NUL", b"ok"], root)
        fix = self.commit([b"ok"], old, ref="HEAD")
        data = self.indexed(limit=2)
        self.assertEqual(data["run"]["boundary"], "window")
        self.assertEqual([(e["oid"], e["kind"]) for e in data["events"]], [(old, "observed"), (fix, "resolved")])
        self.assertFalse(data["findings"][0]["active"])
        self.assertEqual(data["commits"][0]["parent"], root)
        self.assertEqual(self.indexed(limit=3)["run"]["boundary"], "root")

    def test_shallow_and_deepening_do_not_rewrite_old_run(self):
        root = self.commit([b"ok"])
        mid = self.commit([b"COM1"], root)
        tip = self.commit([b"COM1", b"other"], mid, ref="HEAD")
        clone = self.root / "shallow"
        self.git("clone", "-q", "--no-checkout", "--depth=2", self.repo.as_uri(), str(clone))
        rid = history.index(clone, self.db)
        data = history.report(self.db, rid)
        self.assertEqual(data["run"]["boundary"], "shallow")
        self.assertEqual([(e["oid"], e["kind"]) for e in data["events"]], [(mid, "observed")])
        self.assertEqual(data["run"]["tip"], tip)
        # Fetch is test setup, never performed by the indexer.
        self.git("-C", str(clone), "fetch", "-q", "--unshallow")
        new = history.index(clone, self.db)
        self.assertNotEqual(new, rid)
        self.assertEqual(history.report(self.db, new)["events"][0]["kind"], "introduced")
        self.assertEqual(history.report(self.db, rid), data)

    def test_alias_group_membership_is_change_not_false_resolution(self):
        root = self.commit([b"README", b"ReadMe"])
        more = self.commit([b"README", b"ReadMe", b"readme"], root)
        less = self.commit([b"ReadMe", b"readme"], more, ref="HEAD")
        data = self.indexed()
        self.assertEqual(len(data["findings"]), 1)
        self.assertEqual([e["kind"] for e in data["events"]], ["introduced", "changed", "changed"])
        self.assertEqual(data["events"][-1]["previous_paths"], ["README", "ReadMe", "readme"])
        self.assertEqual(data["events"][-1]["paths"], ["ReadMe", "readme"])
        self.assertEqual(data["findings"][0]["last_seen"], less)

    def test_ref_resolution_missing_and_distinct_repo_rejected(self):
        tip = self.commit([b"ok"], ref="HEAD")
        data = self.indexed()
        with self.assertRaises(history.AtlasError):
            self.indexed("--all")
        with self.assertRaises(history.AtlasError):
            self.indexed("missing")
        for limit in [0, -1, 10001]:
            with self.assertRaises(history.AtlasError):
                self.indexed(limit=limit)
        clone = self.root / "other"
        self.git("clone", "--bare", "-q", str(self.repo), str(clone))
        with self.assertRaisesRegex(history.AtlasError, "another repository"):
            history.index(clone, self.db)
        self.assertEqual(history.report(self.db), data)
        self.assertEqual(history.report(self.db)["run"]["tip"], tip)

    def test_non_utf8_and_unsafe_strings_roundtrip_in_json_not_commands(self):
        self.commit([b"bad\xff::error::.txt"], subject="subject <script> ::warning::", ref="HEAD")
        data = self.indexed()
        files = [f for f in data["findings"] if f["rule"] == "non-utf8"]
        self.assertEqual(files[0]["paths"][0].encode("utf-8", "surrogateescape"), b"bad\xff::error::.txt")
        self.assertEqual(json.loads(json.dumps(data)), data)
        self.assertIn("<script>", data["commits"][0]["subject"])

    def test_missing_blob_in_tree_and_external_git_dir_ignored(self):
        self.blob = b"1" * len(self.blob)
        tree = self.git("mktree", "--missing", "-z", data=b"100644 blob " + self.blob + b"\tCOM1\0").decode().strip()
        tip = self.git("commit-tree", tree, "-m", "blobless").decode().strip()
        self.git("update-ref", "HEAD", tip)
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / "nonexistent")}):
            data = self.indexed()
        self.assertEqual(data["findings"][0]["rule"], "windows-device")

    def test_missing_tree_failure_rolls_back_every_table(self):
        base = self.commit([b"ok"], ref="HEAD")
        previous = self.indexed()
        ahead = self.commit([b"NUL"], base, ref="HEAD")
        tree = self.git("rev-parse", ahead + "^{tree}").decode().strip()
        obj = self.repo / ".git" / "objects" / tree[:2] / tree[2:]
        obj.chmod(0o600)  # loose Git objects are read-only on Windows
        obj.unlink()
        with self.assertRaises(history.AtlasError):
            self.indexed()
        self.assertEqual(history.report(self.db), previous)
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM runs").fetchone()[0], 1)
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_unsupported_indexes_and_missing_runs_do_not_create_or_modify(self):
        absent = self.root / "absent.db"
        with self.assertRaises(history.AtlasError):
            history.report(absent)
        self.assertFalse(absent.exists())
        other = self.root / "other.sqlite"
        with closing(sqlite3.connect(other)) as con:
            con.execute("CREATE TABLE unrelated(n integer)")
        before = other.read_bytes()
        self.commit([b"ok"], ref="HEAD")
        with self.assertRaisesRegex(history.AtlasError, "Not a Checkout"):
            history.index(self.repo, other)
        self.assertEqual(other.read_bytes(), before)
        self.indexed()
        with self.assertRaises(history.AtlasError):
            history.report(self.db, 999)
        with self.assertRaises(history.AtlasError):
            history.triage(self.db, "not-a-finding", "open")
        with self.assertRaises(history.AtlasError):
            history.triage(self.db, "not-a-finding", "silence")

    def test_list_runs_and_append_only_governance_history(self):
        start = self.commit([b"CON"])
        self.commit([b"NUL"], start, ref="HEAD")
        short = self.indexed(limit=1)
        full = self.indexed()
        self.assertEqual([r["id"] for r in history.runs(self.db)], [full["run"]["id"], short["run"]["id"]])
        fid = short["findings"][0]["id"]
        self.assertEqual(history.log(self.db, fid), [])
        history.triage(self.db, fid, "planned", "build", "rename")
        history.triage(self.db, fid, "open", "", "revisit")
        trail = history.log(self.db, fid)
        self.assertEqual([r["status"] for r in trail], ["planned", "open"])
        self.assertEqual((trail[0]["owner"], trail[1]["note"]), ("build", "revisit"))
        self.assertTrue(trail[0]["at"])
        with self.assertRaises(history.AtlasError):
            history.log(self.db, "missing")

    def test_replacement_refs_do_not_change_observed_history(self):
        base = self.commit([b"ok"])
        tip = self.commit([b"NUL"], base, ref="HEAD")
        replacement = self.commit([b"looks-clean"])
        self.git("replace", tip, replacement)
        data = self.indexed()
        self.assertEqual([c["oid"] for c in data["commits"]], [base, tip])
        self.assertEqual([(e["kind"], e["paths"]) for e in data["events"]], [("introduced", ["NUL"])])

    def test_bare_repo_and_sha256_object_format(self):
        repo = self.root / "bare256"
        p = subprocess.run(["git", "init", "--bare", "--object-format=sha256", str(repo)],
                           env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode:
            self.skipTest("installed Git does not support SHA-256")
        self.repo = repo
        self.blob = self.git("hash-object", "-w", "--stdin", data=b"fixture").strip()
        tip = self.commit([b"AUX"], ref="HEAD")
        data = self.indexed()
        self.assertEqual(len(tip), 64)
        self.assertEqual(data["run"]["tip"], tip)
        self.assertEqual(data["events"][0]["paths"], ["AUX"])
