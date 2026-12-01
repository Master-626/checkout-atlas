"""Integration tests: construct impossible-to-check-out Git trees with plumbing."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("git"), "requires Git")
class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.env = os.environ.copy()
        # In particular, a developer running these tests inside a git hook may
        # have an alternate index/repository. Never write to that real index.
        for key in list(self.env):
            if key.startswith("GIT_"):
                del self.env[key]
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                        GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                        PYTHONPATH=str(PROJECT), PYTHONDONTWRITEBYTECODE="1")
        self.git("init", "-q")
        self.git("config", "core.ignorecase", "false")
        self.git("config", "core.protectNTFS", "false")
        self.blob = self.git("hash-object", "-w", "--stdin", stdin=b"test blob\n").strip()

    def git(self, *args, stdin=b""):
        p = subprocess.run(["git", "-C", str(self.repo), *args], env=self.env, input=stdin,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def tree(self, *names):
        entries = b"".join(b"100644 blob " + self.blob + b"\t" + name + b"\0" for name in names)
        return self.git("mktree", "-z", stdin=entries).strip().decode("ascii")

    def commit(self, tree):
        oid = self.git("commit-tree", tree, "-m", "fixture").strip().decode("ascii")
        self.git("update-ref", "HEAD", oid)
        return oid

    def cli(self, *args, repo=None, cwd=None):
        cmd = [sys.executable, "-m", "pathgate"]
        if repo is not None:
            cmd += ["--repo", str(repo)]
        return subprocess.run(cmd + list(args), cwd=cwd or self.repo, env=self.env, check=False,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_clean_head_and_schema(self):
        self.commit(self.tree(b"README.md"))
        p = self.cli("--format", "json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {
            "schema_version": 1, "baseline_count": 0, "current_count": 0, "new_count": 0, "findings": [],
        })

    def test_audit_succeeds_even_when_a_blob_does_not_exist(self):
        # Mimic a blobless clone entirely offline. Even this absent blob is not
        # needed to identify the portability problem in its *name*.
        absent = b"1" * len(self.blob)
        tree = self.git("mktree", "--missing", "-z", stdin=b"100644 blob " + absent + b"\tNUL.txt\0")
        p = self.cli("--head", tree.decode("ascii").strip(), "--format", "json")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(json.loads(p.stdout)["findings"], [{"rule": "windows-device", "paths": ["NUL.txt"]}])

    def test_compare_unrelated_exact_trees_without_a_merge_base(self):
        base = self.tree(b"ReadMe", b"README")
        original = self.commit(base)
        unrelated = self.commit(self.tree(b"ReadMe", b"README", b"Con.txt"))
        p = self.cli("--base", original, "--head", unrelated, "--format", "json")
        self.assertEqual(p.returncode, 1, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual((r["baseline_count"], r["current_count"], r["new_count"]), (1, 2, 1))
        self.assertEqual(r["findings"], [{"rule": "windows-device", "paths": ["Con.txt"]}])
        text = self.cli("--base", original, "--head", unrelated)
        self.assertEqual(text.returncode, 1)
        self.assertIn(b"Current findings not newly introduced: 1", text.stdout)
        self.assertIn(b'"Con.txt"', text.stdout)
        self.assertNotIn(b"ReadMe", text.stdout)

    def test_shrinking_a_collision_group_is_not_a_regression(self):
        base = self.tree(b"FILENAME", b"FileName", b"filename")
        smaller = self.tree(b"FILENAME", b"filename")
        p = self.cli("--base", base, "--head", smaller, "--format", "json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["current_count"], 1)
        self.assertEqual(json.loads(p.stdout)["findings"], [])
        grown = self.cli("--base", smaller, "--head", base, "--format", "json")
        self.assertEqual(grown.returncode, 1)
        self.assertEqual(json.loads(grown.stdout)["new_count"], 1)

    def test_staged_is_whole_index_from_subdirectory_ignoring_worktree(self):
        clean = self.tree(b"ReadMe")
        self.commit(clean)
        index = self.tree(b"ReadMe", b"README")
        self.git("read-tree", index)  # does not check out conflicting names
        nested = self.repo / "subdir"
        nested.mkdir()
        (nested / "untracked-file").write_bytes(b"x")
        staged = self.cli("--staged", "--base", "HEAD", "--format", "json", cwd=nested)
        self.assertEqual(staged.returncode, 1, staged.stderr)
        self.assertEqual(json.loads(staged.stdout)["findings"], [{"rule": "alias", "paths": ["README", "ReadMe"]}])
        tree = self.cli("--head", index, "--format", "json", cwd=nested)
        self.assertEqual(tree.returncode, 1, tree.stderr)
        self.git("read-tree", clean)
        self.assertEqual(self.cli("--staged", "--base", "HEAD", cwd=nested).returncode, 0)

    def test_unborn_index_and_unmerged_stages(self):
        clean = self.cli("--staged", "--format", "json")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        stages = b"".join(b"100644 " + self.blob + b" " + n + b"\tconflict.txt\0" for n in [b"1", b"2", b"3"])
        self.git("update-index", "-z", "--index-info", stdin=stages)
        p = self.cli("--staged", "--format", "json")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn(b"unmerged", p.stderr)
        self.assertEqual(p.stdout, b"")

    def test_bare_commit_tree_without_a_worktree(self):
        self.commit(self.tree(b"A", b"a"))
        bare = Path(self.temp.name) / "bare.git"
        self.git("clone", "--bare", "--quiet", str(self.repo), str(bare))
        p = self.cli("--format", "json", repo=bare)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(json.loads(p.stdout)["new_count"], 1)
        staged = self.cli("--staged", repo=bare)
        self.assertEqual(staged.returncode, 2)
        self.assertIn(b"bare", staged.stderr)

    def test_missing_history_and_invalid_usage_fail_closed(self):
        self.commit(self.tree(b"ok"))
        for args in [("--base", "HEAD~5"), ("--head=--help",), ("--head", ""),
                     ("--head", "HEAD", "--staged"), ("--format", "invalid")]:
            with self.subTest(args=args):
                p = self.cli(*args)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, b"")
                self.assertTrue(p.stderr)
        missing = self.cli(repo=Path(self.temp.name) / "not-a-repo")
        self.assertEqual(missing.returncode, 2)
        self.assertIn(b"Git repository", missing.stderr)

    def test_control_bytes_workflow_commands_and_markdown_are_inert_but_roundtrip(self):
        bad = b"foo\n::warning::inject\x1b\n```\n##[error]bad\xff"
        head = self.tree(bad)
        for fmt in ["text", "markdown", "json"]:
            with self.subTest(fmt=fmt):
                p = self.cli("--head", head, "--format", fmt)
                self.assertEqual(p.returncode, 1, p.stderr)
                self.assertFalse(any(x in p.stdout for x in [b"::warning", b"##[error", b"\x1b"]))
                p.stdout.decode("ascii")
                if fmt == "json":
                    findings = json.loads(p.stdout)["findings"]
                    self.assertIn(bad.decode("utf-8", errors="surrogateescape"), findings[0]["paths"])
                if fmt == "markdown":
                    self.assertIn(b"## Git Pathgate", p.stdout)
                    self.assertEqual(sum(line.startswith(b"```") for line in p.stdout.splitlines()), 2)
