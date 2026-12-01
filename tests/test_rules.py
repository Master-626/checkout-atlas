"""No platform-specific files are created; every test operates on raw Git names."""

import itertools
import unittest

from pathgate.rules import new_findings, scan


def paths(*names):
    return [name.encode("utf-8") for name in names]


def groups(findings, rule):
    return [f["paths"] for f in findings if f["rule"] == rule]


class ScanTests(unittest.TestCase):
    def test_clean_tree_and_exact_duplicates(self):
        self.assertEqual(scan([]), [])
        self.assertEqual(scan(iter([b"Docs/guide.md", b"Docs/guide.md", b".gitignore"])), [])

    def test_case_normalization_and_casefold(self):
        found = scan(paths("Straße", "STRASSE", "café", "cafe\u0301", "x/Ｔ", "x/T"))
        self.assertEqual(groups(found, "alias"), [["STRASSE", "Straße"], ["cafe\u0301", "café"]])

    def test_mixed_file_directory_and_nested_aliases(self):
        found = scan(paths("Doc/readme", "DOC", "doc/ReadMe", "doc/different"))
        self.assertEqual(groups(found, "alias"), [
            ["DOC", "Doc", "doc"], ["Doc/readme", "doc/ReadMe"],
        ])

    def test_no_phantom_child_collision_and_distinct_parents_are_independent(self):
        found = scan(paths("a/l/one", "A/r/two", "a/Readme", "z/readme", "q/README"))
        self.assertEqual(groups(found, "alias"), [["A", "a"]])

    def test_device_roots_and_all_supported_digits(self):
        devices = ["cOn", "aUX", "PrN", "Nul"] + [
            f"{prefix}{n}.tar.gz" for prefix in ("com", "lPt") for n in "123456789¹²³"
        ]
        found = scan(paths(*(f"x/{name}/readme" for name in devices)))
        self.assertEqual(groups(found, "windows-device"), [[f"x/{name}"] for name in sorted(devices)])

    def test_device_edge_policy(self):
        found = scan(paths("COM10", "LPT0", "com⁴", "XCON", " con.txt", ".NUL", "ＣＯＮ",
                           "con .csv", "aux ", "con....bak", "no-con"))
        self.assertEqual(groups(found, "windows-device"), [["aux "], ["con .csv"], ["con....bak"]])
        self.assertEqual(groups(found, "windows-trailing"), [["aux "]])

    def test_punctuation_and_controls_checked_on_individual_components(self):
        components = [b"a" + bytes([i]) + b"z" for i in range(32)] + [
            b"a" + bytes([c]) + b"b" for c in b'<>:"\\|?*'
        ]
        found = scan([b"src/" + part + b"/file" for part in components] + [b"src/dir/file"])
        self.assertEqual(groups(found, "windows-character"),
                         [[f"src/{name.decode()}"] for name in sorted(components)])

    def test_bad_component_only_once_not_per_descendant(self):
        found = scan([b"bad?/a", b"bad?/A", b"bad?/b", b"bad?/b", b"aux./p", b"aux./q"])
        self.assertEqual(groups(found, "windows-character"), [["bad?"]])
        self.assertEqual(groups(found, "windows-trailing"), [["aux."]])
        self.assertEqual(groups(found, "windows-device"), [["aux."]])
        self.assertEqual(groups(found, "alias"), [["bad?/A", "bad?/a"]])

    def test_invalid_utf8_preserves_distinct_bytes(self):
        found = scan([b"d/\xff/a", b"d/\xff/b", b"d/\xfe/c", b"d/\xff/A", b"ok"])
        reported = [group[0].encode("utf-8", "surrogateescape") for group in groups(found, "non-utf8")]
        self.assertEqual(reported, [b"d/\xfe", b"d/\xff"])
        self.assertEqual(groups(found, "alias"), [["d/\udcff/A", "d/\udcff/a"]])

    def test_scan_is_independent_of_input_order(self):
        items = [b"bad?", b"BAD?", b"COn", b"con", b"nul."]
        expected = scan(items)
        for order in itertools.permutations(items):
            self.assertEqual(scan(iter(order)), expected)

    def test_long_chains_use_no_python_recursion(self):
        p = b"/".join([b"d"] * 2000 + [b"aux.txt"])
        self.assertEqual(scan([p]), [{"rule": "windows-device", "paths": [p.decode()]}])

    def test_invalid_api_inputs_have_no_ambiguous_paths(self):
        for p in [b"", b"/a", b"a/", b"a//b"]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                scan([p])
        with self.assertRaises(TypeError):
            scan(["unicode is not raw bytes"])


class BaselineTests(unittest.TestCase):
    def test_unchanged_shrunken_and_removed(self):
        before = scan(paths("Readme", "README", "readme", "aux", "gone?"))
        self.assertEqual(new_findings(before, before), [])
        self.assertEqual(new_findings(scan(paths("readme", "README", "aux")), before), [])
        self.assertEqual(new_findings([], before), [])

    def test_added_member_reports_whole_current_group(self):
        before = scan(paths("Readme", "readme", "old?"))
        current = scan(paths("README", "Readme", "readme", "old?", "AUX"))
        self.assertEqual(new_findings(current, before), [
            {"rule": "alias", "paths": ["README", "Readme", "readme"]},
            {"rule": "windows-device", "paths": ["AUX"]},
        ])

    def test_replacing_one_member_is_new_even_when_cardinality_does_not_change(self):
        before = scan(paths("README", "Readme", "foo", "FOO"))
        current = scan(paths("README", "readme", "foo", "FOO"))
        self.assertEqual(new_findings(current, before), [{"rule": "alias", "paths": ["README", "readme"]}])

    def test_nested_diff_and_added_unary_independent_of_alias_ancestors(self):
        before = scan(paths("DIR/f", "dir/F", "Dir/X"))
        current = scan(paths("DIR/f", "dir/F", "DIR/AUX", "dir/aux", "DIR/Y"))
        self.assertEqual(new_findings(current, before), [
            {"rule": "alias", "paths": ["DIR/AUX", "dir/aux"]},
            {"rule": "windows-device", "paths": ["DIR/AUX"]},
            {"rule": "windows-device", "paths": ["dir/aux"]},
        ])

    def test_baseline_with_surrogates_and_completely_new_alias(self):
        before = scan([b"d/\xff?", b"X", b"x"])
        current = scan([b"d/\xff?", b"Z", b"z"])
        self.assertEqual(new_findings(current, before), [{"rule": "alias", "paths": ["Z", "z"]}])
        self.assertEqual(new_findings(current, []), current)


if __name__ == "__main__":
    unittest.main()
