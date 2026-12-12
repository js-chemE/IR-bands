"""Reading the JSONC data files into schema objects.

Comment-stripping is handled in pure Python so we don't take a dependency on
json5 or jsonc-parser. The regex correctly skips strings. Nothing here
validates across files or derives anything: see validate.py and derive.py.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ir_bands.schema import (
    Band,
    BasedOn,
    Dataset,
    Group,
    GroupSet,
    Molecule,
    Reference,
    Region,
    Species,
    Surface,
    Topology,
    Vibration,
    VibrationMode,
    Vibrations,
    SURFACE_RANK,
    REFINEMENT_ATTRIBUTES,
    IONIC_SITE_KINDS,
    VALID_TECHNIQUES,
)


# Match either a JSON string (which we keep verbatim) OR a comment to strip.
# This pattern matters: the string branch comes first so comment-like text
# inside a string ("URL: http://example.com") is preserved.
_JSONC_PATTERN = re.compile(
    r'"(?:\\.|[^"\\])*"'   # JSON string (non-greedy via char class)
    r'|//[^\n]*'           # // line comment
    r'|/\*.*?\*/',         # /* block comment */
    re.DOTALL,
)


def strip_jsonc_comments(text: str) -> str:
    """Remove // and /* */ comments from JSONC text, preserving strings.

    Parameters
    ----------
    text : str
        JSONC source text.

    Returns
    -------
    str
        The text without comments.
    """
    def _replace(m: re.Match) -> str:
        s = m.group(0)
        return s if s.startswith('"') else ""
    return _JSONC_PATTERN.sub(_replace, text)


def load_jsonc(path: str | Path) -> dict:
    """Load and parse a .jsonc file.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        The parsed content.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    text = Path(path).read_text(encoding="utf-8")
    cleaned = strip_jsonc_comments(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        # Show context around the error to make debugging painless.
        lines = cleaned.splitlines()
        line_no = e.lineno - 1
        start = max(0, line_no - 2)
        end = min(len(lines), line_no + 3)
        context = "\n".join(
            f"{i + 1:4d} {'>' if i == line_no else ' '} {lines[i]}"
            for i in range(start, end)
        )
        raise ValueError(
            f"JSONC parse error in {path} at line {e.lineno}, col {e.colno}: {e.msg}\n"
            f"Context (after comment stripping):\n{context}"
        ) from e


def _parse_reference(raw: str | dict[str, Any]) -> Reference | None:
    """Normalize one references[] entry into a Reference.

    Accepts either a bare BibTeX key string (shorthand for {key}) or an
    object {key, wn, measured_on, technique, laser_nm, note, tags}. key is the
    only required part; entries without one are disregarded.
    """
    if isinstance(raw, str):
        return Reference(key=raw) if raw else None
    if isinstance(raw, dict):
        key = raw.get("key")
        if not key:
            return None
        return Reference(
            key=key,
            id=raw.get("id"),
            wn=raw.get("wn"),
            measured_on=raw.get("measured_on"),
            diluent=as_list(raw.get("diluent")),
            technique=raw.get("technique"),
            laser_nm=raw.get("laser_nm"),
            scattering=raw.get("scattering"),
            medium=raw.get("medium"),
            form=raw.get("form"),
            note=raw.get("note"),
            tags=list(raw.get("tags", [])),
        )
    return None


def _parse_band(raw: dict) -> Band:
    """Convert a raw dict (from JSON) into a validated Band object."""
    # The vibration field may be a dict (new schema) or a string (legacy);
    # we only support the new schema in this codebase.
    if not isinstance(raw.get("vibration"), dict):
        raise ValueError(
            f"Band {raw.get('id', '?')!r} has legacy vibration field; "
            "expected an object with category/subtype/branch."
        )
    vib = Vibration(**raw["vibration"])

    based_on = [BasedOn(**bo) for bo in raw.get("based_on", [])]

    # Build Band with only the fields it knows about; this is more forgiving
    # than dataclass(**raw) if the JSON has extra keys we want to ignore.
    return Band(
        id=raw["id"],
        species=raw["species"],
        group=raw["group"],
        vibration=vib,
        atoms=raw["atoms"],
        wn_start=raw["wn_start"],
        wn_end=raw["wn_end"],
        short=raw.get("short", ""),
        description=raw.get("description", ""),
        based_on=based_on,
        references=[r for r in (_parse_reference(rk) for rk in raw.get("references", [])) if r is not None],
        tags=list(raw.get("tags", [])),
        intensity=raw.get("intensity"),
        width=raw.get("width"),
        confidence=raw.get("confidence"),
        fermi_partner=raw.get("fermi_partner"),
        fermi_partner_group=raw.get("fermi_partner_group"),
        branch_group=raw.get("branch_group"),
        isotopologue_of=raw.get("isotopologue_of"),
        isotope=raw.get("isotope"),
        phase=raw.get("phase"),
        topology=raw.get("topology"),
        symmetry=raw.get("symmetry"),
        vibration_modes=list(raw.get("vibration_modes", [])),
    )


def load_dataset(path: str | Path) -> Dataset:
    """Load the band dataset from a JSONC file. Nothing is validated here:
    build.py attaches the species and surfaces tables first, then calls
    validate.validate_dataset with every cross-file key in scope.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    Dataset
        The dataset as schema objects, not yet validated.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    raw = load_jsonc(path)

    metadata = raw.get("metadata", {})
    regions = {k: Region(key=k, **v) for k, v in raw.get("regions", {}).items()}
    groups = {k: Group(key=k, **v) for k, v in raw.get("groups", {}).items()}
    for g in groups.values():
        if g.of not in ("species", "specimen"):
            raise ValueError(f"group {g.key}: of={g.of!r} must be species or specimen")
    sets = {
        k: GroupSet(
            key=k,
            label=v["label"],
            groups=list(v.get("groups", [])),
            note=v.get("note", ""),
            phases=list(v.get("phases", [])),
        )
        for k, v in raw.get("sets", {}).items()
    }
    lanes = [list(lane) for lane in raw.get("lanes", [])]
    bands = [_parse_band(b) for b in raw.get("bands", [])]

    dataset = Dataset(
        metadata=metadata, regions=regions, groups=groups, sets=sets,
        lanes=lanes, bands=bands,
    )
    return dataset


def _parse_mode(raw: dict) -> VibrationMode:
    ir_active = raw.get("ir_active")
    raman_active = raw.get("raman_active")

    # Auto-tag the active case only: an "inactive" mode isn't itself a
    # notable fact worth flagging as a tag, just the absence of one.
    tags = list(raw.get("tags", []))
    if ir_active is True and "ir-active" not in tags:
        tags.append("ir-active")
    if raman_active is True and "raman-active" not in tags:
        tags.append("raman-active")

    return VibrationMode(
        id=raw["id"],
        label=raw.get("label", ""),
        note=raw.get("note", ""),
        ir_active=ir_active,
        raman_active=raman_active,
        tags=tags,
        reference=list(raw.get("reference", [])),
        # Manual fallback only: see VibrationMode's docstring.
        # link_modes_to_bands() overwrites these once a band links here.
        category=raw.get("category"),
        subtype=raw.get("subtype"),
        atoms=raw.get("atoms"),
        topology=raw.get("topology"),
        herzberg_notation=raw.get("herzberg_notation"),
        symmetry=raw.get("symmetry"),
        wn_start=raw.get("wn_start"),
        wn_end=raw.get("wn_end"),
    )


def _parse_topology(raw: dict) -> Topology:
    return Topology(id=raw["id"], short=raw["short"], long=raw["long"], point_group=raw.get("point_group"))


def _parse_molecule(raw: dict) -> Molecule:
    # `species` is deliberately not read here: the molecule/species link is
    # authored once, in species.jsonc, and back-filled onto the Molecule by
    # validate_vibrations(). Same one-place rule as Band.vibration_modes.
    return Molecule(
        id=raw["id"],
        label=raw["label"],
        shape=raw["shape"],
        band_groups=list(raw.get("band_groups", [])),
        topologies=[_parse_topology(t) for t in raw.get("topologies", [])],
        modes=[_parse_mode(m) for m in raw.get("modes", [])],
    )


def load_vibrations(path: str | Path) -> Vibrations:
    """Load the vibrations content (molecules + their named modes).

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    Vibrations
        Molecules with their topologies and modes.
    """
    raw = load_jsonc(path)
    return Vibrations(molecules=[_parse_molecule(m) for m in raw.get("molecules", [])])


def as_list(value: Any) -> list[Any]:
    """Normalize the scalar-or-array fields (measured_on, wn) to a list.

    Parameters
    ----------
    value : Any
        A scalar, a list, or None.

    Returns
    -------
    list
        The value as a list. Empty for None.
    """
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


#: Which techniques are Raman, and each technique's family: both filled from
#: data/techniques.jsonc by install_techniques(), never written here.
RAMAN_TECHNIQUES: set[str] = set()


TECHNIQUE_FAMILY: dict[str, str] = {}


VALID_TECHNIQUE_FAMILIES = {"infrared", "raman", "computational"}


def load_techniques(path: str | Path) -> dict[str, dict]:
    """Load the Technique records from data/techniques.jsonc, in file order.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        Technique records by key, in file order.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    table = dict(load_jsonc(path).get("techniques", {}))
    errors = []
    for key, rec in table.items():
        if rec.get("family") not in VALID_TECHNIQUE_FAMILIES:
            errors.append(f"Technique {key}: family {rec.get('family')!r} not in {sorted(VALID_TECHNIQUE_FAMILIES)}")
        if rec.get("spectroscopy") not in ("ir", "raman", None):
            errors.append(f"Technique {key}: spectroscopy {rec.get('spectroscopy')!r} not ir | raman | null")
        parent = rec.get("parent")
        if parent is not None and parent not in table:
            errors.append(f"Technique {key}: parent {parent!r} is not a technique")
        if not rec.get("label"):
            errors.append(f"Technique {key}: no label")
    if errors:
        raise ValueError("techniques.jsonc validation failed:\n  " + "\n  ".join(errors))
    return table


def install_techniques(table: dict[str, dict]) -> None:
    """Make the Technique table the one list the rest of the build checks against.

    Parameters
    ----------
    table : dict[str, dict]
        The Technique records, by key.
    """
    VALID_TECHNIQUES.clear()
    VALID_TECHNIQUES.update(table)
    RAMAN_TECHNIQUES.clear()
    RAMAN_TECHNIQUES.update(k for k, r in table.items() if r.get("spectroscopy") == "raman")
    TECHNIQUE_FAMILY.clear()
    TECHNIQUE_FAMILY.update({k: r["family"] for k, r in table.items()})


def load_elements(path: str | Path) -> dict[str, dict]:
    """Load the Element entity from data/elements.jsonc: symbol -> record.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        Element records by symbol.
    """
    return dict(load_jsonc(path).get("elements", {}))


def load_surfaces(path: str | Path, elements: dict | None = None) -> dict[str, Surface]:
    """Load the surfaces table from data/surfaces.jsonc and derive its closures.

    Checks the two links: every `parts` key resolves and sits on the same
    level or lower, every `refines` key resolves to one record on the same
    level, a refinement names what it adds, and neither link loops. Then
    computes each record's `all_elements` (the closure over parts and the
    refined parent) and its `lineage` (the refinement chain upward).

    Parameters
    ----------
    path : str | Path
        Path of the file to read.
    elements : dict | None
        The element table from data/elements.jsonc, by symbol.

    Returns
    -------
    dict
        Surfaces by key, with `all_elements` and `lineage` filled in.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    raw = load_jsonc(path)
    surfaces = {
        key: Surface(
            key=key,
            label=value["label"],
            level=value["level"],
            kind=value.get("kind"),
            element=value.get("element"),
            oxidation_state=value.get("oxidation_state"),
            formula=value.get("formula"),
            composition=value.get("composition"),
            elements=list(value.get("elements", [])),
            refines=value.get("refines"),
            charge=value.get("charge"),
            coordination=value.get("coordination"),
            polymorph=value.get("polymorph"),
            facet=value.get("facet"),
            form=value.get("form"),
            stoichiometry=value.get("stoichiometry"),
            parts=list(value.get("parts", [])),
            note=value.get("note", ""),
        )
        for key, value in raw.get("surfaces", {}).items()
    }

    errors: list[str] = []
    for surf in surfaces.values():
        if elements is not None:
            for e in [surf.element, *surf.elements]:
                if e is not None and e not in elements:
                    errors.append(f"Surface {surf.key}: unknown element symbol {e!r} (not in elements.jsonc)")
        for part in surf.parts:
            child = surfaces.get(part)
            if child is None:
                errors.append(f"Surface {surf.key}: part {part!r} is not a surface key")
            elif SURFACE_RANK[child.level] > SURFACE_RANK[surf.level]:
                errors.append(
                    f"Surface {surf.key} ({surf.level}) lists {part!r} ({child.level}) as a part; "
                    "parts point to the same level or lower, never up"
                )
        if surf.refines is not None:
            parent = surfaces.get(surf.refines)
            if parent is None:
                errors.append(f"Surface {surf.key}: refines {surf.refines!r}, which is not a surface key")
            elif parent.level != surf.level:
                errors.append(
                    f"Surface {surf.key} ({surf.level}) refines {surf.refines!r} ({parent.level}); "
                    "a refinement stays on its parent's level"
                )
            if not any(getattr(surf, a) is not None for a in REFINEMENT_ATTRIBUTES):
                errors.append(
                    f"Surface {surf.key} refines {surf.refines!r} without saying what it adds; "
                    f"set one of {', '.join(REFINEMENT_ATTRIBUTES)}"
                )

    # Neither link may loop: walk each from every record.
    def loops(start: str, nxt: Callable[[str], Iterable[str]]) -> bool:
        """True if following `nxt` from `start` leads back to `start`."""
        seen, stack = set(), list(nxt(start))
        while stack:
            k = stack.pop()
            if k == start:
                return True
            if k in seen or k not in surfaces:
                continue
            seen.add(k)
            stack.extend(nxt(k))
        return False
    for key in surfaces:
        if loops(key, lambda k: surfaces[k].parts if k in surfaces else []):
            errors.append(f"Surface {key}: its parts lead back to itself")
        if loops(key, lambda k: [surfaces[k].refines] if k in surfaces and surfaces[k].refines else []):
            errors.append(f"Surface {key}: its refinement chain leads back to itself")
    if errors:
        raise ValueError("surfaces.jsonc validation failed:\n  " + "\n  ".join(errors))

    cache: dict[str, set[str]] = {}
    def closure(key: str, trail: frozenset = frozenset()) -> set[str]:
        """Every element the record contains, through its parts and the record it refines."""
        if key in cache:
            return cache[key]
        s = surfaces[key]
        out = set(s.elements) | ({s.element} if s.element else set())
        for p in s.parts:
            if p not in trail:
                out |= closure(p, trail | {key})
        if s.refines and s.refines not in trail:
            out |= closure(s.refines, trail | {key})
        cache[key] = out
        return out
    for key, s in surfaces.items():
        s.all_elements = sorted(closure(key))
        chain, k = [], s.refines
        while k:
            chain.append(k)
            k = surfaces[k].refines
        s.lineage = chain

    # One compound or a composite, read off what a material is made of:
    # only ionic sites, through its parts and the record it refines.
    def made_of(key: str) -> list[Surface]:
        """The site records a material is made of, through its parts and the record it refines."""
        out, k = [], key
        while k:
            out += [surfaces[p] for p in surfaces[k].parts]
            k = surfaces[k].refines
        return out
    for s in surfaces.values():
        if s.level == "material":
            s.compound = all(
                p.level == "site" and _site_kind(p, surfaces) in IONIC_SITE_KINDS
                for p in made_of(s.key)
            )
    return surfaces


def _site_kind(s: Surface, surfaces: dict[str, Surface]) -> str | None:
    """A site's kind, inherited along `refines`."""
    while s is not None:
        if s.kind:
            return s.kind
        s = surfaces.get(s.refines) if s.refines else None
    return None


def load_species(path: str | Path) -> dict[str, Species]:
    """Load the species table from data/species.jsonc.

    `molecule` is validated against vibrations.jsonc later, in
    validate_vibrations(), which is where both files are in scope.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        Species by key.
    """
    raw = load_jsonc(path)
    return {
        key: Species(
            key=key,
            label=value["label"],
            formula=value["formula"],
            molecule=value.get("molecule"),
            note=value.get("note", ""),
        )
        for key, value in raw.get("species", {}).items()
    }


def load_tags(path: str | Path) -> dict:
    """Load the tag-tooltip lookup table: {tag: {"tip": str}}.

    Free-form by design (see tags.jsonc's own preamble): this isn't
    validated against the tags actually used in bands.jsonc/vibrations.jsonc,
    just checked for basic shape so a typo'd entry fails loudly at build time
    rather than silently rendering no tooltip.

    Parameters
    ----------
    path : str | Path
        Path of the file to read.

    Returns
    -------
    dict
        Tag tooltips: ``{tag: {"tip": str}}``.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    raw = load_jsonc(path)
    tags = raw.get("tags", {})
    for key, value in tags.items():
        if not isinstance(value, dict) or not value.get("tip"):
            raise ValueError(f"tags.jsonc: tag {key!r} is missing a non-empty 'tip'")
    return tags
