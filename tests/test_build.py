"""Checks on the data build. Run from the repo root:

    python -m unittest discover tests

The build itself is the main validator (build.py fails on bad data); these
pin what it does not check: that nothing private reaches docs/, and that the
bibliography cleaner keeps what it should.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import build  # noqa: E402
from ir_bands.references import BIB_FIELDS, clean_bib_text  # noqa: E402
from ir_bands.schema import (  # noqa: E402
    DESCRIPTION_MAX_WORDS,
    REFERENCE_NOTE_MAX_WORDS,
    SUBSCRIPT_CHARS,
)

FRONTEND_LIB = ROOT / "frontend" / "src" / "lib"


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

    def test_drops_private_fields_and_keeps_the_rest(self) -> None:
        cleaned, dropped = clean_bib_text(self.RAW)
        self.assertEqual(dropped, {"abstract": 1, "file": 1, "keywords": 1})
        self.assertEqual(
            cleaned,
            "@article{Key.Title.2020,\n\ttitle = {A {DRIFTS} study \\{ of x},\n\tdate = {2020},\n}\n",
        )

    def test_clean_text_is_left_alone(self) -> None:
        cleaned, _ = clean_bib_text(self.RAW)
        self.assertEqual(clean_bib_text(cleaned), (cleaned, {}))

    def test_unbalanced_braces_stop_the_build(self) -> None:
        with self.assertRaises(ValueError):
            clean_bib_text("@article{k,\n\ttitle = {open,\n")


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Build into a temporary folder, so running the tests never rewrites docs/data.
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.exit_code = build.main(cls.out)
        cls.bands = json.loads((cls.out / "bands.json").read_text(encoding="utf-8"))["bands"]
        cls.refs = json.loads((cls.out / "references.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_build_succeeds(self) -> None:
        self.assertEqual(self.exit_code, 0)

    def test_published_references_carry_only_citation_fields(self) -> None:
        for key, entry in self.refs.items():
            extra = {f for f in entry if not f.startswith("_")} - BIB_FIELDS
            self.assertFalse(extra, f"{key}: {sorted(extra)}")

    def test_no_local_paths_in_anything_published(self) -> None:
        for path in self.out.iterdir():
            text = path.read_text(encoding="utf-8")
            for needle in ("C:\\", "C\\:", "/Users/", "OneDrive"):
                self.assertNotIn(needle, text, f"{path.name} contains {needle!r}")

    def test_every_claim_cites_a_known_reference(self) -> None:
        missing = {r["key"] for b in self.bands for r in b["references"]} - set(self.refs)
        self.assertFalse(missing)

    def test_band_ids_are_unique(self) -> None:
        ids = [b["id"] for b in self.bands]
        self.assertEqual(len(ids), len(set(ids)))


class RulesInStep(unittest.TestCase):
    """Rules written once in Python and once in TypeScript must agree."""

    def test_word_limits_match_the_style_guide(self) -> None:
        tokens = (FRONTEND_LIB / "tokens.ts").read_text(encoding="utf-8")
        hard = [int(n) for n in re.findall(r"\bhard:\s*(\d+)", tokens)]
        self.assertEqual(hard, [DESCRIPTION_MAX_WORDS, REFERENCE_NOTE_MAX_WORDS])

    def test_subscript_map_matches_the_frontend(self) -> None:
        notation = (FRONTEND_LIB / "notation.ts").read_text(encoding="utf-8")
        block = re.search(r"SUB_CHARS[^=]*=\s*\{(.*?)\};", notation, re.S).group(1)
        self.assertEqual(dict(re.findall(r"'(.)':'(.)'", block)), SUBSCRIPT_CHARS)


if __name__ == "__main__":
    unittest.main()
