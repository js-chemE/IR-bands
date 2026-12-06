"""Checks on the data build. Run from the repo root:

    python -m unittest discover tests

The build itself is the main validator (build.py fails on bad data); these
pin what it does not check: that nothing private reaches docs/, and that the
bibliography cleaner keeps what it should.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import build  # noqa: E402
from ir_bands.references import BIB_FIELDS, clean_bib_text  # noqa: E402

DOCS = ROOT / "docs" / "data"


class CleanBib(unittest.TestCase):
    RAW = (
        "@article{Key.Title.2020,\n"
        "\ttitle = {A {DRIFTS} study \\{ of x},\n"
        "\tabstract = {line one\nline two {nested}\nline three},\n"
        "\tfile = {a.pdf:C\\:\\\\Users\\\\someone\\\\a.pdf:application/pdf},\n"
        "\tkeywords = {read-next},\n"
        "\tdate = {2020},\n"
        "}\n"
    )

    def test_drops_private_fields_and_keeps_the_rest(self):
        cleaned, dropped = clean_bib_text(self.RAW)
        self.assertEqual(dropped, {"abstract": 1, "file": 1, "keywords": 1})
        self.assertEqual(
            cleaned,
            "@article{Key.Title.2020,\n\ttitle = {A {DRIFTS} study \\{ of x},\n\tdate = {2020},\n}\n",
        )

    def test_clean_text_is_left_alone(self):
        cleaned, _ = clean_bib_text(self.RAW)
        self.assertEqual(clean_bib_text(cleaned), (cleaned, {}))

    def test_unbalanced_braces_stop_the_build(self):
        with self.assertRaises(ValueError):
            clean_bib_text("@article{k,\n\ttitle = {open,\n")


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exit_code = build.main()
        cls.bands = json.loads((DOCS / "bands.json").read_text(encoding="utf-8"))["bands"]
        cls.refs = json.loads((DOCS / "references.json").read_text(encoding="utf-8"))

    def test_build_succeeds(self):
        self.assertEqual(self.exit_code, 0)

    def test_published_references_carry_only_citation_fields(self):
        for key, entry in self.refs.items():
            extra = {f for f in entry if not f.startswith("_")} - BIB_FIELDS
            self.assertFalse(extra, f"{key}: {sorted(extra)}")

    def test_no_local_paths_in_anything_published(self):
        for path in DOCS.iterdir():
            text = path.read_text(encoding="utf-8")
            for needle in ("C:\\", "C\\:", "/Users/", "OneDrive"):
                self.assertNotIn(needle, text, f"{path.name} contains {needle!r}")

    def test_every_claim_cites_a_known_reference(self):
        missing = {r["key"] for b in self.bands for r in b["references"]} - set(self.refs)
        self.assertFalse(missing)

    def test_band_ids_are_unique(self):
        ids = [b["id"] for b in self.bands]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
