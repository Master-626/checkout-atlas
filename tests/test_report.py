"""Serialization and file:// browser checks for a portable history report."""
import base64
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from atlas.report import render


def example():
    old, tip, finding = "a" * 40, "b" * 40, "1" * 64
    hostile = "file</script><img src=x onerror=window.injected=1>&\udc80"
    return {
        "schema_version": 1, "run": {"ref": "main", "tip": tip, "boundary": "window", "limit": 2},
        "commits": [
            {"oid": old, "tree": "c" * 40, "parent": "e" * 40, "date": "2025-01-01T12:00:00Z",
             "subject": "Import\u202earchive", "path_count": 2, "finding_count": 1},
            {"oid": tip, "tree": "d" * 40, "parent": old, "date": "2025-01-02T12:00:00Z",
             "subject": "Publish release", "path_count": 2, "finding_count": 0},
        ],
        "findings": [{"id": finding, "rule": "non-utf8", "paths": [hostile], "active": False,
                      "status": "planned", "owner": "Release engineering", "note": "Rename before packaging.",
                      "first_seen": old, "last_seen": old}],
        "events": [{"oid": oid, "kind": action, "finding_id": finding, "rule": "non-utf8", "paths": [hostile]}
                   for oid, action in [(old, "observed"), (tip, "resolved")]],
    }


class Parts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.style = ""
        self.policy = ""
        self.tag = None

    def handle_starttag(self, tag, attrs):
        self.tag = tag
        attrs = dict(attrs)
        if tag == "script":
            self.scripts.append("")
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy":
            self.policy = attrs["content"]

    def handle_data(self, data):
        if self.tag == "script":
            self.scripts[-1] += data
        elif self.tag == "style":
            self.style += data

    def handle_endtag(self, tag):
        self.tag = None


def browser_executable():
    """Return an existing configured browser, or discover a local one."""
    override = os.environ.get("ATLAS_TEST_BROWSER")
    if override:
        return override if Path(override).is_file() else None
    return next((c for c in (
        shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ) if c and Path(c).is_file()), None)


class ReportTests(unittest.TestCase):
    def test_missing_explicit_browser_override_is_treated_as_unavailable(self):
        with patch.dict(os.environ, {"ATLAS_TEST_BROWSER": "/missing/checkout-atlas-browser"}):
            self.assertIsNone(browser_executable())

    def test_untrusted_bytes_do_not_leave_data_island(self):
        report = example()
        p = Parts()
        p.feed(render(report))
        self.assertEqual(len(p.scripts), 2)
        self.assertEqual(json.loads(p.scripts[0]), report)
        for char in "<>&":
            self.assertNotIn(char, p.scripts[0])
        self.assertIn(r"\udc80", p.scripts[0])

    def test_offline_policy_pins_complete_style_and_script(self):
        p = Parts()
        p.feed(render(example()))
        self.assertIn("connect-src 'none'", p.policy)
        self.assertIn("default-src 'none'", p.policy)
        self.assertNotIn("unsafe-inline", p.policy)
        for asset in (p.style, p.scripts[1]):
            digest = base64.b64encode(hashlib.sha256(asset.encode("utf-8")).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", p.policy)

    def test_schema_validation_and_determinism(self):
        sample = example()
        self.assertEqual(render(sample), render(sample))
        with self.assertRaises(ValueError):
            render(dict(sample, schema_version=0))
        with self.assertRaises(ValueError):
            render(dict(sample, commits=None))

    def test_browser_offline_interactions(self):
        # Uses the machine's installed browser; does not download a browser or packages.
        node = shutil.which("node")
        chrome = browser_executable()
        if not node or not chrome or subprocess.run(
            [node, "-e", "process.exit(typeof WebSocket==='function'?0:1)"], check=False
        ).returncode:
            self.skipTest("requires local Chromium and Node.js with built-in WebSocket (22+)")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.html"
            path.write_text(render(example()), encoding="utf-8")
            subprocess.run([node, str(Path(__file__).with_name("browser_smoke.cjs")), str(chrome), str(path)],
                           check=True, timeout=55)
