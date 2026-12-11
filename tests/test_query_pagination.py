"""Focused CLI tests for bounded, deterministic finding queries."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch
import unittest

from atlas.cli import main, parser


class QueryPaginationTests(unittest.TestCase):
    def setUp(self):
        self.findings = [
            {"id": f"{n:064x}", "active": True, "status": "open", "rule": "alias",
             "paths": [["Alpha", "alpha", "ALPHA"][n - 1]], "owner": ""}
            for n in range(1, 4)
        ]
        self.data = {"findings": self.findings}

    def test_limit_and_offset_return_stable_json_page(self):
        output = io.StringIO()
        with patch("atlas.history.report", return_value=self.data), redirect_stdout(output):
            result = main(["query", "--db", "unused.sqlite", "--format", "json", "--offset", "1", "--limit", "1"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), [self.findings[1]])

    def test_offset_beyond_matches_returns_empty_page(self):
        output = io.StringIO()
        with patch("atlas.history.report", return_value=self.data), redirect_stdout(output):
            result = main(["query", "--db", "unused.sqlite", "--format", "json", "--offset", "9"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), [])

    def test_pagination_arguments_reject_invalid_values(self):
        for args in (("--limit", "0"), ("--limit", "-1"), ("--offset", "-1")):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                parser().parse_args(["query", "--db", "unused.sqlite", *args])
