"""Build entry point: load data, validate, emit clean JSON for the frontend.

Run from repo root:
    python build.py

Outputs, all under docs/data/:
    bands.json, vibrations.json, tags.json, molecules3d.json
    references.json: parsed BibTeX as JSON
    copies of the source files, offered as downloads on the site
"""
from __future__ import annotations

import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent / "src"))

from ir_bands.layout import assign_lanes, assign_sub_lanes
from ir_bands.schema import Band
from ir_bands.loader import (
    load_dataset,
    load_surfaces,
    load_elements,
    load_techniques,
    install_techniques,
    load_species,
    load_tags,
    load_vibrations,
)
from ir_bands.references import (
    clean_bib_file,
    load_references,
)
from ir_bands.derive import (
    assign_reference_uids,
    derive_claim_elements,
    derive_band_symmetry,
    share_branch_modes,
    spread_degeneracy,
    tag_branch_groups,
    tag_calculated_only,
    tag_fermi_pairs,
    tag_fundamentals,
    tag_isotopologues,
    tag_lasers,
    tag_phases,
    tag_scattering,
    tag_techniques,
)
from ir_bands.validate import (
    surface_warnings,
    check_branches,
    check_phase,
    validate_dataset,
    validate_vibrations,
)

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
DOCS_DATA = DOCS_DIR / "data"

BANDS_SRC = DATA_DIR / "bands.jsonc"
REFS_SRC = DATA_DIR / "references.bib"
VIBRATIONS_SRC = DATA_DIR / "vibrations.jsonc"
TAGS_SRC = DATA_DIR / "tags.jsonc"
SURFACES_SRC = DATA_DIR / "surfaces.jsonc"
ELEMENTS_SRC = DATA_DIR / "elements.jsonc"
TECHNIQUES_SRC = DATA_DIR / "techniques.jsonc"
SPECIES_SRC = DATA_DIR / "species.jsonc"



def _shown(path: Path) -> str:
    """Path as the build log prints it: relative to the repo where it lies inside."""
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def _warn(warnings: list[str]) -> None:
    """Print each build warning to stderr."""
    for w in warnings:
        print(f"  ⚠ {w}", file=sys.stderr)


def _band_to_dict(b: Band) -> dict[str, Any]:
    """One band as the frontend reads it, with the computed window added."""
    d = asdict(b)
    d.pop("pair", None)       # internal lane-assignment field, not needed by frontend
    d["wn_min"] = b.wn_min    # computed properties: convenient for frontend
    d["wn_max"] = b.wn_max
    return d                  # lane and sub_lane are kept (frontend uses them)



def main(docs_data: Path = DOCS_DATA) -> int:
    """Run the data build: load, validate, derive, write the JSON files.

    Parameters
    ----------
    docs_data : Path, default DOCS_DATA
        Folder the JSON files and the copies of the sources are written to.
        The tests pass a temporary folder, so they never touch docs/data.

    Returns
    -------
    int
        Exit code, 0 on success.

    Raises
    ------
    ValueError
        If the data fails validation. Nothing has been written to
        `docs_data` at that point.
    """
    docs_data.mkdir(parents=True, exist_ok=True)
    bands_out = docs_data / "bands.json"
    refs_out = docs_data / "references.json"
    vibrations_out = docs_data / "vibrations.json"
    tags_out = docs_data / "tags.json"

    print(f"→ Loading references from {REFS_SRC.relative_to(ROOT)}")
    # A fresh Zotero paste carries local paths, private tags and abstracts;
    # strip them from the source before anything is read or copied to docs/.
    dropped = clean_bib_file(REFS_SRC)
    if dropped:
        print("  cleaned references.bib, removed: "
              + ", ".join(f"{n} {k}" for k, n in sorted(dropped.items())))
    references = load_references(REFS_SRC)
    print(f"  {len(references)} reference entries")

    print(f"→ Loading techniques from {TECHNIQUES_SRC.relative_to(ROOT)}")
    # First, so every claim's technique is checked against the table as it is read.
    techniques = load_techniques(TECHNIQUES_SRC)
    install_techniques(techniques)
    print(f"  {len(techniques)} techniques")

    print(f"→ Loading surfaces from {SURFACES_SRC.relative_to(ROOT)}")
    elements = load_elements(ELEMENTS_SRC)
    surfaces = load_surfaces(SURFACES_SRC, elements)
    _warn(surface_warnings(surfaces))
    levels = {lv: sum(1 for s in surfaces.values() if s.level == lv)
              for lv in ("site", "material")}
    print(f"  {len(surfaces)} surfaces ("
          + ", ".join(f"{n} {lv}" for lv, n in levels.items()) + ")")

    print(f"→ Loading species from {SPECIES_SRC.relative_to(ROOT)}")
    species = load_species(SPECIES_SRC)
    print(f"  {len(species)} species")

    print(f"→ Loading bands from {BANDS_SRC.relative_to(ROOT)}")
    # Validation is deferred until the species and surfaces tables are
    # attached below, so every cross-file key is checked in one pass.
    dataset = load_dataset(BANDS_SRC)
    print(f"  {len(dataset.bands)} bands, {len(dataset.groups)} groups, "
          f"{len(dataset.regions)} regions")

    # Attached before validation so every cross-file key is checked in one pass.
    dataset.surfaces = surfaces
    dataset.species = species

    validate_dataset(dataset, references=references)
    # Each claim's two element sets, from the surfaces it names.
    _warn(derive_claim_elements(dataset))

    fermi_warnings = tag_fermi_pairs(dataset)
    _warn(fermi_warnings)

    branch_warnings = tag_branch_groups(dataset)
    _warn(branch_warnings)

    # One vibration, several branches: the mode link is written once and
    # shared, rather than repeated on every letter and forgotten on some.
    _warn(share_branch_modes(dataset))

    # Degeneracy is authored on the mode and inherited by everything built on
    # it: an overtone of a degenerate bend is degenerate too.
    _warn(spread_degeneracy(dataset))

    isotopologue_warnings = tag_isotopologues(dataset)
    _warn(isotopologue_warnings)

    # Fields first, tags derived from them: technique -> "drifts"/"infrared"/
    # "computational". The phase is deliberately not one of them: a band has
    # no sample of its own, so its phase chips come from its claims (below)
    # and bubble up in the frontend. Band.phase is only checked against them.
    tag_techniques(dataset)
    # laser_nm -> the "514.5 nm" chip, coloured from the light in the frontend.
    _warn(tag_lasers(dataset))
    # scattering -> "stokes" / "anti-stokes": which side of that line.
    _warn(tag_scattering(dataset))
    # medium -> "in gas" / "in liquid" / ..., form -> "adsorbed" / "free" / ...
    # These are the only phase tags there are; a band shows the union of its
    # claims'.
    _warn(tag_phases(dataset))
    _warn(check_phase(dataset))
    # The branch letters against the evidence: P/R are infrared, O/S Raman.
    _warn(check_branches(dataset))
    # Runs after the overtone/based_on-bearing bands are known, since it is
    # defined by what a band is not.
    tag_fundamentals(dataset)
    tag_calculated_only(dataset)
    assign_reference_uids(dataset)

    assign_lanes(dataset.bands, dataset.lanes)
    skipped = assign_sub_lanes(dataset.bands)
    print(f"  {dataset.n_lanes()} lanes"
          + (f", {len(skipped)} bands skipped (>3-way overlap)" if skipped else ""))

    print(f"→ Loading vibrations from {VIBRATIONS_SRC.relative_to(ROOT)}")
    vibrations = load_vibrations(VIBRATIONS_SRC)
    n_modes = sum(len(m.modes) for m in vibrations.molecules)
    print(f"  {len(vibrations.molecules)} molecules, {n_modes} modes")
    # Before validate_vibrations, which back-fills vibration_modes onto
    # overtones and isotopologues: those must not inherit a parent's label.
    _warn(derive_band_symmetry(vibrations, dataset))
    _warn(validate_vibrations(vibrations, dataset, references=references))

    print(f"→ Loading tags from {TAGS_SRC.relative_to(ROOT)}")
    tags = load_tags(TAGS_SRC)
    print(f"  {len(tags)} tag tooltips")

    bands_payload = {
        "metadata": dataset.metadata,
        "regions": {k: asdict(v) for k, v in dataset.regions.items()},
        "groups": {k: asdict(v) for k, v in dataset.groups.items()},
        "sets": {k: asdict(v) for k, v in dataset.sets.items()},
        "lanes": dataset.lanes,
        # Small enough to ship in the same file the frontend already fetches,
        # and needed on every page that renders a band label or a site badge.
        "species": {k: asdict(v) for k, v in dataset.species.items()},
        "surfaces": {k: asdict(v) for k, v in dataset.surfaces.items()},
        # The Element entity, for the element filters' grouping by category.
        "elements": elements,
        # The Technique records, in the order the filter lists them.
        "techniques": techniques,
        "bands": [_band_to_dict(b) for b in dataset.bands],
    }
    bands_out.write_text(
        json.dumps(bands_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {_shown(bands_out)} ({bands_out.stat().st_size:,} bytes)")

    refs_out.write_text(
        json.dumps(references, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {_shown(refs_out)} ({refs_out.stat().st_size:,} bytes)")

    vibrations_payload = {
        "molecules": [asdict(m) for m in vibrations.molecules],
    }
    vibrations_out.write_text(
        json.dumps(vibrations_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {_shown(vibrations_out)} ({vibrations_out.stat().st_size:,} bytes)")

    tags_out.write_text(
        json.dumps(tags, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {_shown(tags_out)} ({tags_out.stat().st_size:,} bytes)")

    # Copy source files so the frontend can offer them as downloads.
    for src, dst in [
        (BANDS_SRC, docs_data / "bands.jsonc"),
        (VIBRATIONS_SRC, docs_data / "vibrations.jsonc"),
        (REFS_SRC, docs_data / "references.bib"),
        (TAGS_SRC, docs_data / "tags.jsonc"),
        (SURFACES_SRC, docs_data / "surfaces.jsonc"),
        (SPECIES_SRC, docs_data / "species.jsonc"),
        (ELEMENTS_SRC, docs_data / "elements.jsonc"),
        (TECHNIQUES_SRC, docs_data / "techniques.jsonc"),
    ]:
        shutil.copy(src, dst)
        print(f"✓ Copied {src.relative_to(ROOT)} → {_shown(dst)}")

    # The 3D molecules for the vibration animations (CCCBDB geometry and
    # normal modes); see data/molecules3d.jsonc. Standalone too:
    #   python src/ir_bands/molecules3d.py
    from ir_bands import molecules3d
    molecules3d.main(docs_data / "molecules3d.json")

    print("→ Run  cd frontend && npm run build  to generate docs/index.html")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as e:
        print(f"\n✗ Build failed: {e}", file=sys.stderr)
        sys.exit(1)