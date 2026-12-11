"""Source-to-distribution and checkout-free governance workflow."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class DistributionFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.env = {k:v for k,v in os.environ.items() if not k.startswith(("GIT_","PYTHONPATH"))}
        self.env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")

    def runpy(self, *args, expected=0):
        p = subprocess.run([sys.executable, *map(str,args)], cwd=self.work, env=self.env,
                           capture_output=True, text=True, encoding="utf8")
        self.assertEqual(p.returncode, expected, (args,p.stderr,p.stdout))
        return p.stdout

    def test_reproducible_archives_and_distinct_input_outputs(self):
        for folder in ["a","b"]:
            self.runpy(ROOT/"tools/atlas_build.py", folder)
        a,b = self.work/"a", self.work/"b"
        self.assertEqual((a/"SHA256SUMS.txt").read_bytes(), (b/"SHA256SUMS.txt").read_bytes())
        for line in (a/"SHA256SUMS.txt").read_text().splitlines():
            digest, name = line.split()
            self.assertEqual(hashlib.sha256((a/name).read_bytes()).hexdigest(), digest)
            self.assertEqual((a/name).read_bytes(), (b/name).read_bytes())
            with ZipFile(a/name) as z:
                self.assertIsNone(z.testzip())
                self.assertFalse(any(n.startswith((".git","docs/","examples/","tests/")) for n in z.namelist()))
                if name.endswith(".whl"):
                    metadata = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
                    contents = z.read(metadata).decode("utf-8")
                    self.assertIn("Provides-Extra: dev", contents)
                    self.assertIn('Requires-Dist: pytest>=8.0; extra == "dev"', contents)
                    self.assertIn('Requires-Dist: ruff>=0.8; extra == "dev"', contents)

    def test_zipapp_end_to_end_from_fresh_directory(self):
        self.runpy(ROOT/"tools/atlas_build.py", "dist")
        self.runpy(ROOT/"examples/history_demo.py","relay.git")
        self.runpy(ROOT/"examples/history_demo.py","relay.git",expected=2)
        cli = self.work/"dist/checkout-atlas.pyz"
        g = ["gate","--repo","relay.git","--base","release-base","--head"]
        fail=json.loads(self.runpy(cli,*g,"release-candidate","--format","json",expected=1))
        self.assertEqual((fail["new_count"],fail["baseline_count"]),(3,1))
        fixed=json.loads(self.runpy(cli,*g,"release-fixed","--format","json"))
        self.assertEqual((fixed["new_count"],fixed["current_count"]),(0,1))
        self.runpy(cli,*g,"nonexistent-ref",expected=2)
        self.runpy(cli,"index","--db","r.sqlite","--repo","relay.git","--ref","main")
        d=["--db","r.sqlite"]
        runs=json.loads(self.runpy(cli,"runs",*d))
        self.assertEqual(len(runs),1)
        rows=json.loads(self.runpy(cli,"query",*d,"--state","active","--format","json"))
        self.assertEqual(len(rows),1)
        fid=rows[0]["id"]
        self.runpy(cli,"triage",*d,"--id",fid,"--status","planned","--owner","release","--note","Fix next")
        log=json.loads(self.runpy(cli,"log",*d,"--id",fid))
        self.assertEqual([v["note"] for v in log], ["Fix next"])
        self.runpy(cli,"report",*d,"--out","index.html")
        self.runpy(cli,"report",*d,"--out","index.html",expected=2)
        self.runpy(cli,"report",*d,"--out","r.sqlite","--force",expected=2)
        self.runpy(cli,"report",*d,"--format","json","--out","index.json")
        doc=json.loads((self.work/"index.json").read_text(encoding="utf8"))
        self.assertEqual(len(doc["commits"]),8)
        self.assertEqual(len(doc["events"]),7)
        self.assertEqual(next(f for f in doc["findings"] if f["active"])["owner"],"release")
        self.assertIn("Fix next",(self.work/"index.html").read_text(encoding="utf8"))
