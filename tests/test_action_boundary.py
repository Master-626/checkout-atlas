"""Integration checks for the trusted launcher boundary used by the composite Action."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from examples.history_demo import make_demo


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "tools" / "run_action.py"


@unittest.skipUnless(shutil.which("git"), "requires Git")
class ActionBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.work = Path(cls.temp.name)
        cls.repo = cls.work / "release fixture with spaces.git"
        make_demo(cls.repo)

    def call(self, *, head, base):
        # Use the very same -I/launcher contract as action.yml, from a separate
        # working directory; Git paths and both refs are environment data.
        with tempfile.TemporaryDirectory(dir=self.work) as tmp:
            summary = Path(tmp) / "step-summary.md"
            env = os.environ.copy()
            env.update(PATHGATE_BASE=base, PATHGATE_HEAD=head, PATHGATE_REPO=str(self.repo),
                       GITHUB_STEP_SUMMARY=str(summary), GIT_DIR=str(Path(tmp) / "other.git"),
                       PYTHONPATH=str(Path(tmp) / "unrelated"))
            res = subprocess.run([sys.executable, "-I", str(LAUNCHER)], cwd=tmp, env=env,
                                 capture_output=True, text=True, check=False, timeout=30)
            return res, summary.read_text(encoding="utf-8") if summary.exists() else ""

    def test_action_summarizes_delta_not_baseline_debt(self):
        p, summary = self.call(base="release-base", head="release-candidate")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("3 new path findings", summary)
        self.assertIn("nightly:preview.csv", summary)
        self.assertNotIn("legacy/AUX.txt", summary)
        self.assertNotIn("nightly:preview.csv", p.stdout)
        self.assertIn("See the step summary", p.stdout)

    def test_action_repaired_vs_full_audit(self):
        p, summary = self.call(base="release-base", head="release-fixed")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("No new path hazards", summary)
        p, summary = self.call(base="", head="release-fixed")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("legacy/AUX.txt", summary)

    def test_action_missing_requested_baseline_never_passes(self):
        p, summary = self.call(base="not-a-local-baseline", head="release-fixed")
        self.assertEqual(p.returncode, 2)
        self.assertIn("Cannot resolve --base", p.stderr)
        self.assertNotIn(str(self.repo), p.stderr)
        self.assertFalse(summary)
