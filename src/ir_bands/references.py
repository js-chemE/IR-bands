"""The bibliography: cleaning data/references.bib and parsing it to a dict.
"""
from __future__ import annotations

import re
from dataclasses import fields
from pathlib import Path


# The only BibTeX fields that leave the machine. A Zotero export also carries
# local PDF paths (file), private tags (keywords), publisher abstracts and
# free-text notes; none of that belongs in a public repository, so anything
# not listed here is dropped, both from data/references.bib and from the JSON.
BIB_FIELDS = frozenset({
    "author", "editor", "title", "shorttitle", "titleaddon", "booktitle",
    "journaltitle", "journal", "shortjournal", "date", "year", "volume",
    "number", "issue", "pages", "pagetotal", "publisher", "location",
    "series", "edition", "isbn", "issn", "doi", "url", "langid",
})


_BIB_FIELD_START = re.compile(r"\s*([A-Za-z_-]+)\s*=")


_BIB_BRACE = re.compile(r"(?<!\\)[{}]")


def clean_bib_text(text: str) -> tuple[str, dict[str, int]]:
    """A .bib with every field outside BIB_FIELDS removed, and what was removed.

    Walks the file by brace depth, so a value that runs over several lines is
    kept or dropped whole. Entries, keys and the kept fields are untouched.

    Parameters
    ----------
    text : str
        Content of a .bib file.

    Returns
    -------
    tuple
        The cleaned text, and how often each removed field occurred.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    out: list[str] = []
    dropped: dict[str, int] = {}
    depth, keep = 0, True
    for line in text.splitlines(keepends=True):
        if depth == 1:  # inside an entry, between fields
            m = _BIB_FIELD_START.match(line)
            if m:
                name = m.group(1).lower()
                keep = name in BIB_FIELDS
                if not keep:
                    dropped[name] = dropped.get(name, 0) + 1
            else:
                keep = True  # the closing brace of the entry
        elif depth == 0:
            keep = True
        if keep:
            out.append(line)
        for b in _BIB_BRACE.findall(line):
            depth += 1 if b == "{" else -1
    if depth != 0:
        raise ValueError("references.bib: unbalanced braces, not cleaned")
    return "".join(out), dropped


def clean_bib_file(path: str | Path) -> dict[str, int]:
    """Clean a .bib in place (see clean_bib_text). Returns {field: times removed};
    the file is only rewritten when something was removed.

    Parameters
    ----------
    path : str | Path
        Path of the .bib file. It is rewritten when something is removed.

    Returns
    -------
    dict
        How often each removed field occurred. Empty when the file was already clean.
    """
    path = Path(path)
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    cleaned, dropped = clean_bib_text(text)
    if dropped:
        path.write_text(cleaned, encoding="utf-8", newline="")
    return dropped


def load_references(path: str | Path) -> dict[str, dict]:
    """Parse a BibTeX file into a dict {citekey: {field: value, ...}}, keeping
    only the fields in BIB_FIELDS.

    Returns empty dict if the file doesn't exist (so the build can run before
    references.bib has been created).

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        The fields of every entry, by citekey.
    """
    path = Path(path)
    if not path.exists():
        return {}

    refs = _parse_bibtex_minimal(path.read_text(encoding="utf-8"))

    return {
        key: _clean_bibtex_fields(
            {k: v for k, v in fields.items() if k.startswith("_") or k.lower() in BIB_FIELDS}
        )
        for key, fields in refs.items()
    }


# BibTeX escapes what it has to; the frontend should never see any of it.
_BIB_ESCAPES = {r"\&": "&", r"\%": "%", r"\_": "_", r"\$": "$", r"\#": "#"}


# Zotero brace-protects words to keep their case: {DRIFTS}, {IFP}.
_BIB_PROTECTED = re.compile(r"\{([^{}]*)\}")


def _clean_bibtex_value(value: str) -> str:
    """One field, as a reader should see it: escapes undone, the braces that
    only protect capitals removed, and a page range as an en dash."""
    for old, new in _BIB_ESCAPES.items():
        value = value.replace(old, new)
    value = _BIB_PROTECTED.sub(r"\1", value)
    return value.replace("--", "–")


def _clean_bibtex_fields(fields: dict) -> dict:
    return {
        k: _clean_bibtex_value(v) if isinstance(v, str) and not k.startswith("_") else v
        for k, v in fields.items()
    }


_BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.DOTALL)


_BIB_FIELD_RE = re.compile(
    r"(\w+)\s*=\s*"
    r"(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|([^,\n]+))",
    re.DOTALL,
)


def _parse_bibtex_minimal(text: str) -> dict[str, dict]:
    """Bare-minimum BibTeX parser: handles {value} and "value" field syntax,
    and balanced single-level braces inside values. Doesn't expand strings,
    crossrefs, or @string definitions. Adequate for hand-written .bib files.
    """
    refs: dict[str, dict] = {}
    for m in _BIB_ENTRY_RE.finditer(text):
        entry_type, key, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        fields = {"_type": entry_type}
        for fm in _BIB_FIELD_RE.finditer(body):
            name = fm.group(1).lower()
            value = fm.group(2) or fm.group(3) or fm.group(4) or ""
            fields[name] = value.strip()
        refs[key] = fields
    return refs
