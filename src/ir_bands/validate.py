"""Checks on the loaded data: every rule the build fails or warns on.

These read the dataset and report; they change nothing, with one exception:
validate_vibrations links modes to bands on the way (derive.link_modes_to_bands).
"""
from __future__ import annotations

import re
from dataclasses import fields

from ir_bands.schema import (
    Band,
    Dataset,
    Surface,
    Vibrations,
    VALID_INTENSITIES,
    VALID_WIDTHS,
    VALID_CONFIDENCES,
    VALID_PHASES,
    VALID_ISOTOPES,
    VALID_TECHNIQUES,
    DESCRIPTION_MAX_WORDS,
    REFERENCE_NOTE_MAX_WORDS,
    SUBSCRIPT_CHARS,
)
from ir_bands.loader import RAMAN_TECHNIQUES, as_list
from ir_bands.derive import link_modes_to_bands


_TAG_RE = re.compile(r"<[^>]+>")


# Markup that has no business in a field written with Unicode characters: any
# tag, any HTML entity, any LaTeX math span. See MARKUP_EXEMPT_VIBRATION_FIELDS
# in schema.py for the one exception.
_MARKUP_RE = re.compile(r"<[^>]+>|&[A-Za-z]+;|&#\d+;|\$[^$]+\$")


def _markup_in(text: str | None) -> list[str]:
    """Markup fragments found in text that should be plain Unicode."""
    return [] if not text else _MARKUP_RE.findall(text)


# Words are split on whitespace and sentence punctuation, but NOT on "_" or "/":
# a band id has to survive as one token so it can be recognised, and ids are
# often written as "a/b" when two are named together.
_WORD_RE = re.compile(r"[^\s,;:()\[\]\"']+")


def _subscript_suggestion(token: str) -> str:
    """`nu_as` -> `nuₐₛ` when every character has a real subscript, else ''."""
    head, _, tail = token.partition("_")
    if not tail or "_" in tail:
        return ""
    sub = "".join(SUBSCRIPT_CHARS.get(c, "") for c in tail)
    return f"{head}{sub}" if len(sub) == len(tail) else ""


def _underscores_in(text: str | None, identifiers: set[str]) -> list[tuple[str, str]]:
    """Underscored words that are not machine identifiers, with a suggestion.

    An underscore in a text field is a subscript someone did not type. Band ids,
    group keys, enum values and schema field names are the exception: those are
    identifiers, and prose does name them.
    """
    found: list[tuple[str, str]] = []
    for word in _WORD_RE.findall(text or ""):
        for token in word.split("/"):
            token = token.strip(".,;:()[]\"'")
            if "_" not in token or token in identifiers:
                continue
            found.append((token, _subscript_suggestion(token)))
    return found


def _word_count(text: str | None) -> int:
    """Words in a description or note, ignoring any inline HTML markup."""
    if not text:
        return 0
    return len(_TAG_RE.sub(" ", text).split())


def _check_ids(dataset: Dataset, errors: list[str]) -> None:
    """Band ids are unique and every claim carries its own, never reused, number.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 1. Unique band IDs
    seen: dict[str, int] = {}
    for i, b in enumerate(dataset.bands):
        if b.id in seen:
            errors.append(f"Duplicate band id {b.id!r} (positions {seen[b.id]} and {i})")
        else:
            seen[b.id] = i


    # 1b. Every claim carries its own number, unique and never reused.
    #     The numbers are handed out from metadata.next_claim_id, which
    #     only ever goes up: a deleted claim takes its number with it, and an
    #     edited one keeps it. Anything at or above the mark was either typed
    #     by hand or the mark was not raised after handing it out, and either
    #     way the next claim added would collide with it.
    next_id = dataset.metadata.get("next_claim_id")
    if not isinstance(next_id, int) or isinstance(next_id, bool):
        errors.append("metadata.next_claim_id must be an integer: the next free claim id")
        next_id = None
    seen_aid: dict[int, str] = {}
    unnumbered: list[str] = []
    for b in dataset.bands:
        for ref in b.references:
            where = f"Band {b.id}, reference {ref.key}"
            if ref.id is None:
                unnumbered.append(where)
                continue
            if not isinstance(ref.id, int) or isinstance(ref.id, bool) or ref.id < 1:
                errors.append(f"{where}: id {ref.id!r} must be a positive integer")
                continue
            if ref.id in seen_aid:
                errors.append(f"{where}: id {ref.id} is already used by {seen_aid[ref.id]}")
            else:
                seen_aid[ref.id] = where
            if next_id is not None and ref.id >= next_id:
                errors.append(
                    f"{where}: id {ref.id} is not below metadata.next_claim_id "
                    f"({next_id}); raise the mark past every id handed out"
                )
    if unnumbered:
        start = next_id if next_id is not None else max(seen_aid, default=0) + 1
        hint = ", ".join(f"{w} -> {start + i}" for i, w in enumerate(unnumbered))
        errors.append(
            f"{len(unnumbered)} claim(s) without an id. Give them the next free "
            f"numbers and set metadata.next_claim_id to {start + len(unnumbered)}: {hint}"
        )


def _check_groups(dataset: Dataset, errors: list[str]) -> None:
    """Group keys exist, every group sits in exactly one lane, and every set names real groups.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 2. Group keys exist
    for b in dataset.bands:
        if b.group not in dataset.groups:
            errors.append(f"Band {b.id}: group {b.group!r} not in groups table")

    # 2a. Every group sits in exactly one lane. Without this the chart would
    #     silently drop a group's bands, or draw them twice.
    if dataset.lanes:
        seen_in_lane: dict[str, int] = {}
        for i, lane in enumerate(dataset.lanes):
            if not lane:
                errors.append(f"Lane {i}: names no groups")
            for gk in lane:
                if gk not in dataset.groups:
                    errors.append(f"Lane {i}: group {gk!r} not in groups table")
                elif gk in seen_in_lane:
                    errors.append(
                        f"Group {gk!r} is in two lanes ({seen_in_lane[gk]} and {i})"
                    )
                else:
                    seen_in_lane[gk] = i
        for gk in dataset.groups:
            if gk not in seen_in_lane:
                errors.append(f"Group {gk!r} is in no lane; add it to the lanes table")
        # Specimen lanes below species lanes: the chart draws one divider
        # between the two, so a lane order that interleaves them cannot be drawn.
        kinds = [dataset.groups[gk].of for lane in dataset.lanes for gk in lane if gk in dataset.groups]
        if "specimen" in kinds and "species" in kinds[kinds.index("specimen"):]:
            errors.append("Lanes: every specimen group (of: specimen) must come after every species group")
        for i, lane in enumerate(dataset.lanes):
            ofs = {dataset.groups[gk].of for gk in lane if gk in dataset.groups}
            if len(ofs) > 1:
                errors.append(f"Lane {i}: mixes species and specimen groups")

    # 2b. Every set names real groups, and says something (an empty set would
    #     render as a filter that hides everything).
    for gs in dataset.sets.values():
        for gk in gs.groups:
            if gk not in dataset.groups:
                errors.append(f"Set {gs.key}: group {gk!r} not in groups table")
        if not gs.groups:
            errors.append(f"Set {gs.key}: names no groups")
        for ph in gs.phases:
            if ph not in VALID_PHASES:
                errors.append(f"Set {gs.key}: phase {ph!r} is not one of {sorted(VALID_PHASES)}")


def _check_links_and_fields(dataset: Dataset, errors: list[str], warnings: list[str], id_set: set[str], branch_group_set: set[str]) -> None:
    """Links between bands resolve (based_on, Fermi partners, isotopologues) and field values are valid.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 3. based_on cross-references resolve (band_id or branch_group)
    for b in dataset.bands:
        for bo in b.based_on:
            if bo.band_id is not None and bo.band_id not in id_set:
                errors.append(
                    f"Band {b.id}: based_on references unknown band id {bo.band_id!r}"
                )
            if bo.branch_group is not None and bo.branch_group not in branch_group_set:
                errors.append(
                    f"Band {b.id}: based_on references unknown branch_group {bo.branch_group!r}"
                )

    # 4. Combinations SHOULD have non-empty based_on (warning only)
    for b in dataset.bands:
        if b.is_derived and not b.based_on:
            warnings.append(f"Band {b.id}: combination has no based_on entries")

    # 5. Categorical field values
    for b in dataset.bands:
        if b.intensity is not None and b.intensity not in VALID_INTENSITIES:
            errors.append(f"Band {b.id}: intensity={b.intensity!r} not in {VALID_INTENSITIES}")
        if b.width is not None and b.width not in VALID_WIDTHS:
            errors.append(f"Band {b.id}: width={b.width!r} not in {VALID_WIDTHS}")
        if b.confidence is not None and b.confidence not in VALID_CONFIDENCES:
            errors.append(f"Band {b.id}: confidence={b.confidence!r} not in {VALID_CONFIDENCES}")
        # Closed, because each value derives a tag of its own.
        if b.isotope is not None and b.isotope not in VALID_ISOTOPES:
            errors.append(f"Band {b.id}: isotope={b.isotope!r} not in {sorted(VALID_ISOTOPES)}")

    # 6. fermi_partner / fermi_partner_group cross-references resolve, aren't
    #    self-referential, and aren't both set on the same band
    for b in dataset.bands:
        if b.fermi_partner is not None and b.fermi_partner_group is not None:
            errors.append(f"Band {b.id}: cannot set both fermi_partner and fermi_partner_group")
        if b.fermi_partner is not None:
            if b.fermi_partner == b.id:
                errors.append(f"Band {b.id}: fermi_partner cannot reference itself")
            elif b.fermi_partner not in id_set:
                errors.append(
                    f"Band {b.id}: fermi_partner references unknown band id {b.fermi_partner!r}"
                )
        if b.fermi_partner_group is not None:
            if b.fermi_partner_group == b.branch_group:
                errors.append(f"Band {b.id}: fermi_partner_group cannot reference its own branch_group")
            elif b.fermi_partner_group not in branch_group_set:
                errors.append(
                    f"Band {b.id}: fermi_partner_group references unknown branch_group {b.fermi_partner_group!r}"
                )

    # 6b. isotopologue_of resolves, isn't self-referential, and travels
    #     together with `isotope` (one without the other is always a typo:
    #     an unlabeled link says nothing about WHICH substitution, and a
    #     lone label has no parent to be shifted from).
    for b in dataset.bands:
        if b.isotopologue_of is not None:
            if b.isotopologue_of == b.id:
                errors.append(f"Band {b.id}: isotopologue_of cannot reference itself")
            elif b.isotopologue_of not in id_set:
                errors.append(
                    f"Band {b.id}: isotopologue_of references unknown band id {b.isotopologue_of!r}"
                )
            if not b.isotope:
                errors.append(f"Band {b.id}: isotopologue_of is set but isotope is missing")
            # No chains: the parent must be the natural-abundance band, so
            # the vibration_modes chase below only ever has to walk one hop.
            if b.isotopologue_of in id_set and dataset.band_by_id(b.isotopologue_of).isotopologue_of:
                errors.append(
                    f"Band {b.id}: isotopologue_of points at {b.isotopologue_of!r}, which is "
                    "itself an isotopologue: link to the natural-abundance band instead"
                )
        elif b.isotope:
            errors.append(f"Band {b.id}: isotope={b.isotope!r} is set but isotopologue_of is missing")

    # 6c. An isotopologue is the same mode with a heavier nucleus. It therefore
    #     belongs to the same species, moves the same atoms and is the same kind
    #     of vibration; only the position changes. `branch` is left out of the
    #     check on purpose: a shifted band is sometimes drawn as the whole
    #     R-to-P envelope where the parent is resolved into branches.
    for b_ in dataset.bands:
        if b_.isotopologue_of is None or b_.isotopologue_of not in id_set:
            continue
        parent = dataset.band_by_id(b_.isotopologue_of)
        for field, mine, theirs in (
            ("species", b_.species, parent.species),
            ("atoms", b_.atoms, parent.atoms),
            ("vibration.category", b_.vibration.category, parent.vibration.category),
            ("vibration.subtype", b_.vibration.subtype, parent.vibration.subtype),
        ):
            if mine != theirs:
                errors.append(
                    f"Band {b_.id}: {field}={mine!r} but its parent {parent.id} has "
                    f"{theirs!r}; an isotopologue is the same mode, so these must match"
                )

    # 7. wn_start/wn_end sanity
    for b in dataset.bands:
        if b.wn_min <= 0:
            errors.append(f"Band {b.id}: non-positive wavenumber {b.wn_min}")
        if b.wn_max < b.wn_min:
            errors.append(f"Band {b.id}: wn_max < wn_min")


def _check_text(dataset: Dataset, warnings: list[str], id_set: set[str], branch_group_set: set[str]) -> None:
    """Text fields keep to the editorial rules: length, Unicode instead of markup, no stray underscores.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 8. Editorial length limits (warning only). Prose that overflows the
    #    tooltip is a content problem, not a structural one, so it never fails
    #    the build. See the Style guide page for the writing rules themselves.
    for b in dataset.bands:
        n = _word_count(b.description)
        if n > DESCRIPTION_MAX_WORDS:
            warnings.append(
                f"Band {b.id}: description is {n} words "
                f"(limit {DESCRIPTION_MAX_WORDS}); move paper-specific detail "
                f"into the relevant reference note"
            )
        for ref in b.references:
            n = _word_count(ref.note)
            if n > REFERENCE_NOTE_MAX_WORDS:
                warnings.append(
                    f"Band {b.id}, reference {ref.key}: note is {n} words "
                    f"(limit {REFERENCE_NOTE_MAX_WORDS})"
                )

    # 9. Notation (warning only): Unicode characters, not markup. The chart
    #    tooltip strips tags while the References page renders them, so markup
    #    makes the same sentence read differently in two places.
    for b in dataset.bands:
        for field, text in (
            ("short", b.short),
            ("description", b.description),
        ):
            for frag in _markup_in(text):
                warnings.append(
                    f"Band {b.id}: {field} contains markup {frag!r}; "
                    f"write the Unicode character instead"
                )
        for ref in b.references:
            for frag in _markup_in(ref.note):
                warnings.append(
                    f"Band {b.id}, reference {ref.key}: note contains markup "
                    f"{frag!r}; write the Unicode character instead"
                )

    # 10. Underscores (warning only). Machine identifiers keep theirs; prose
    #     does not, because an underscore in prose is a subscript that never
    #     got typed.
    identifiers = set(id_set) | set(dataset.groups) | VALID_WIDTHS | VALID_INTENSITIES
    identifiers |= VALID_CONFIDENCES | branch_group_set
    identifiers |= {f.name for f in fields(Band)}
    identifiers |= set(dataset.species) | set(dataset.surfaces)
    identifiers |= VALID_PHASES | VALID_TECHNIQUES
    # Only prose is checked. `species` and the surface fields used to be display
    # text and were read here; they are keys into their own tables now, checked
    # by resolution instead, and an underscore in a key is exactly right.
    for b in dataset.bands:
        checks = [
            ("short", b.short),
            ("description", b.description),
        ]
        for ref in b.references:
            checks.append((f"reference {ref.key} note", ref.note))
        for field, text in checks:
            for token, suggestion in _underscores_in(text, identifiers):
                fix = (
                    f"write {suggestion!r}"
                    if suggestion
                    else "no Unicode subscript exists for those letters, so "
                         "parenthesise instead, e.g. A(HF)"
                )
                warnings.append(
                    f"Band {b.id}: {field} contains {token!r}; an underscore in "
                    f"text is a subscript that was never typed: {fix}"
                )


def _check_cross_file(dataset: Dataset, errors: list[str], warnings: list[str]) -> None:
    """Keys into the species and surfaces tables resolve, and claims fit their band.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 11. Cross-file keys resolve: species and surfaces.
    #     Skipped when the table is empty, the same way reference-key
    #     validation is skipped without a references map, so the loader still
    #     works on a dataset loaded on its own.
    if dataset.species:
        for b in dataset.bands:
            if b.species not in dataset.species:
                errors.append(
                    f"Band {b.id}: species {b.species!r} not in species.jsonc"
                )
    for b in dataset.bands:
        if b.phase is not None and b.phase not in VALID_PHASES:
            errors.append(f"Band {b.id}: phase={b.phase!r} not in {sorted(VALID_PHASES)}")
        if b.phase == "gas" and b.topology is not None:
            errors.append(
                f"Band {b.id}: phase=gas cannot have topology={b.topology!r}; "
                "a free molecule has no binding geometry"
            )

    if dataset.surfaces:
        for b in dataset.bands:
            for ref in b.references:
                for key in as_list(ref.measured_on):
                    if key not in dataset.surfaces:
                        errors.append(
                            f"Band {b.id}, reference {ref.key}: measured_on {key!r} "
                            "not in surfaces.jsonc"
                        )

    # 11c. A claim's wavenumber falls inside the band's own window. A band's
    #      window is the envelope of credible positions for that mode, so a
    #      claim outside it means one of two things, both worth looking at:
    #      the window is too narrow, or the claim belongs on a different band.
    #      A warning rather than an error, since the honest fix is sometimes to
    #      leave it and say so in the note.
    for b_ in dataset.bands:
        for ref in b_.references:
            for w in as_list(ref.wn):
                if not (b_.wn_start <= w <= b_.wn_end):
                    warnings.append(
                        f"Band {b_.id}, reference {ref.key}: wn={w} is outside the band's "
                        f"window {b_.wn_start}-{b_.wn_end} cm-1"
                    )

    # 12. A gas-phase band sits on nothing, at any level. The molecule is in
    #     the cell, not on the catalyst, and the same gas band appears over
    #     whatever happens to be in the beam, so a surface here answers no
    #     query and quietly credits the sample with a band it did not cause.
    #     Which cell it was seen in belongs in the note.
    for b_ in dataset.bands:
        if b_.phase != "gas":
            continue
        for ref in b_.references:
            for key in as_list(ref.measured_on):
                surf = dataset.surfaces.get(key)
                level = f"{surf.level} " if surf is not None else ""
                warnings.append(
                    f"Band {b_.id}, reference {ref.key}: phase=gas but the claim "
                    f"names {level}{key!r}; a free molecule sits on nothing"
                )

    # 13. Rotational branches are one transition of one species, so siblings
    #     that disagree about what they are looking at are a real error in the
    #     data rather than a stylistic slip. Reported as a warning because
    #     resolving it needs a judgement about the chemistry.
    for key, members in branch_group_members_for(dataset).items():
        species_seen = {b.species for b in members}
        phases_seen = {b.phase for b in members if b.phase is not None}
        if len(species_seen) > 1:
            warnings.append(
                f"branch_group {key!r}: members disagree on species "
                f"({', '.join(sorted(species_seen))}); branch siblings are one "
                "transition of one species"
            )
        if len(phases_seen) > 1:
            warnings.append(
                f"branch_group {key!r}: members disagree on phase "
                f"({', '.join(sorted(phases_seen))}); rotational branches only "
                "exist for a freely rotating gas-phase molecule"
            )

    # 14. An isotopologue is the same species as its parent, just heavier.
    by_id = {b.id: b for b in dataset.bands}
    for b in dataset.bands:
        parent = by_id.get(b.isotopologue_of) if b.isotopologue_of else None
        if parent is not None and parent.species != b.species:
            errors.append(
                f"Band {b.id}: isotopologue_of points at {parent.id}, which is "
                f"species {parent.species!r} rather than {b.species!r}"
            )


def _check_reference_keys(dataset: Dataset, references: dict | None, errors: list[str]) -> None:
    """Every claim cites a key that references.bib holds.

    Problems are appended to the lists passed in; nothing is returned.
    """
    # 15. Reference keys resolve (if a references map is provided)
    if references is not None:
        for b in dataset.bands:
            for ref in b.references:
                if ref.key not in references:
                    errors.append(
                        f"Band {b.id}: reference key {ref.key!r} not found in references.bib"
                    )


def validate_dataset(dataset: Dataset, references: dict | None = None) -> None:
    """Raise ValueError on any structural problem.

    If `references` is given, also checks that every band's reference keys
    resolve. Without it, reference-key validation is skipped (used during
    early development before references.bib exists).

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset.
    references : dict | None
        Parsed references by citekey. None skips the citekey check.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    errors: list[str] = []
    warnings: list[str] = []
    # The two key sets the checks look things up in.
    id_set = {b.id for b in dataset.bands}
    branch_group_set = {b.branch_group for b in dataset.bands if b.branch_group}

    # Run in this order: it is the order the messages are printed in.
    _check_ids(dataset, errors)
    _check_groups(dataset, errors)
    _check_links_and_fields(dataset, errors, warnings, id_set, branch_group_set)
    _check_text(dataset, warnings, id_set, branch_group_set)
    _check_cross_file(dataset, errors, warnings)
    _check_reference_keys(dataset, references, errors)

    if errors:
        msg = "Dataset validation failed:\n  " + "\n  ".join(errors)
        if warnings:
            msg += "\n\nWarnings:\n  " + "\n  ".join(warnings)
        raise ValueError(msg)

    if warnings:
        # Don't fail, but make them visible
        import sys
        print("Validation warnings:", file=sys.stderr)
        for w in warnings:
            print(f"  ⚠ {w}", file=sys.stderr)


def branch_group_members_for(dataset: Dataset) -> dict[str, list[Band]]:
    """Bands grouped by their branch_group key, skipping the unbranched ones.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset.

    Returns
    -------
    dict
        Bands by branch_group key.
    """
    groups: dict[str, list[Band]] = {}
    for b in dataset.bands:
        if b.branch_group:
            groups.setdefault(b.branch_group, []).append(b)
    return groups


#: The claim forms (and, for a free molecule, media) each band phase is
#: consistent with. A gas-phase band is the free molecule in a gas, a vacuum or
#: a matrix; a solution band is free or dissolved in a liquid; a surface band is
#: a group belonging to the solid (a hydroxyl, a hydride); a solid band is a
#: lattice mode or a defect of the solid itself.
PHASE_FORMS = {
    "gas": ({"free"}, {"gas", "vacuum", "supercritical", "matrix", None}),
    "solution": ({"free", "dissolved"}, {"liquid", None}),
    "adsorbed": ({"adsorbed"}, None),
    "surface": ({"surface"}, None),
    "solid": ({"lattice"}, None),
}


def check_phase(dataset: Dataset) -> list[str]:
    """Warn where Band.phase contradicts the states of its own claims.

    The phase is not tagged on the band any more. A band has no sample of its
    own: every phase the atlas knows about was the state of some measurement,
    so the chips come from the claims (tag_phases) and bubble up to the band
    in the frontend. That leaves Band.phase as an editorial statement about
    what the species is, which the sets filter on, and it can fall out of step
    with the measurements underneath it.

    It already had: five deuterated methanol bands said "gas" while every
    claim on them was a neon matrix, and the silica overtone said "surface"
    where its claims say "solid". This prints those rather than silently
    keeping two answers to one question.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    for b in dataset.bands:
        claims = [
            ref for ref in b.references
            if ref.technique != "computational" and ref.form
        ]
        if not b.phase or not claims or b.phase not in PHASE_FORMS:
            continue
        forms, media = PHASE_FORMS[b.phase]
        fits = [
            ref for ref in claims
            if ref.form in forms and (media is None or ref.medium in media)
        ]
        if not fits:
            seen = sorted({f"{r.form} in {r.medium or '?'}" for r in claims})
            warnings.append(
                f"band {b.id!r} has phase {b.phase!r} but its claims were measured "
                + ", ".join(seen)
            )
    return warnings


#: Branch letters that only Raman can produce. The infrared absorbs one
#: photon through a rank-one operator, the dipole, so it reaches dJ = 0, +/-1
#: and no further: P, Q and R. Raman scatters through the polarizability,
#: a rank-two tensor, and the triangle rule on its irreducible components
#: (j = 0, 1, 2) admits dJ up to +/-2, which is where O and S come from
#: (Long, The Raman Effect, pp. 158-159 and p. 276).
#:
#: The converse does NOT hold, which is why only these two letters are
#: listed. P and R are not infrared-only: Raman reaches dJ = +/-1 too
#: whenever the rotor allows it. dJ = 0, +/-2 is the rule for a LINEAR
#: molecule in a non-degenerate vibration; a symmetric top, a spherical top
#: and a linear molecule in a degenerate vibration all allow dJ = 0, +/-1,
#: +/-2 (Long, Table 6.5, p. 167). Methane's triply degenerate F2 mode is
#: exactly that case, so its Raman band genuinely carries P and R branches.
#: Checking those would need the rotor type and the mode's degeneracy, which
#: live in vibrations.jsonc and are not loaded at this point.
RAMAN_ONLY_BRANCHES = {"O", "S"}


def check_branches(dataset: Dataset) -> list[str]:
    """Warn where an O or S branch rests only on infrared claims.

    O and S are dJ = +/-2 steps. One photon through the dipole cannot drive
    them, so no infrared measurement can have seen one, and a band carrying
    an O or S branch whose every claim is infrared is asserting a line those
    claims could not have produced.

    Only this direction is checked. The mirror image, a P or R branch resting
    only on Raman claims, is not an error in general: see RAMAN_ONLY_BRANCHES
    above for why, and for the rotor-dependent rule that decides it.

    Computational claims are ignored: a calculation has no technique in the
    sense that matters here and would otherwise excuse a band from the check.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    for b in dataset.bands:
        branch = b.vibration.branch or ""
        if branch not in RAMAN_ONLY_BRANCHES:
            continue
        seen = {
            "Raman" if ref.technique in RAMAN_TECHNIQUES else "infrared"
            for ref in b.references
            if ref.technique and ref.technique != "computational"
        }
        if seen and "Raman" not in seen:
            warnings.append(
                f"band {b.id!r} is branch {branch} (a dJ = +/-2 step, which "
                f"only Raman reaches) but every claim on it is infrared"
            )
    return warnings


def surface_warnings(surfaces: dict[str, Surface]) -> list[str]:
    """Authored elements the parts or the parent already supply.

    Elements are typed once: a record authors only what its parts and its
    refined parent do not give it. Anything more is a second copy that can
    drift, so it is reported (not rejected).

    Parameters
    ----------
    surfaces : dict[str, Surface]
        The surfaces table, by key.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    out: list[str] = []
    for s in surfaces.values():
        supplied: set[str] = set()
        for p in s.parts:
            supplied |= set(surfaces[p].all_elements)
        if s.refines:
            supplied |= set(surfaces[s.refines].all_elements)
        extra = sorted(set(s.elements) & supplied)
        if extra:
            out.append(f"surface {s.key!r} authors {extra}, which its parts or parent already supply")
    return out


def validate_vibrations(
    vib: Vibrations,
    dataset: Dataset,
    references: dict | None = None,
) -> list[str]:
    """Raise ValueError on any structural problem in the vibrations data.

    Tightly coupled to the real band dataset via link_modes_to_bands() (see
    its docstring): every band_groups entry must also be a real Group key,
    every topology id must be unique per molecule, and every mode.reference
    citekey resolves against references.bib if given.

    Also resolves the two links that cross into species.jsonc and bands.jsonc:
    Molecule.species is back-filled from Species.molecule, and Band.topology is
    checked against the topologies that species' molecule declares. Returns the
    warnings that are not errors.

    Parameters
    ----------
    vib : Vibrations
        The loaded vibrations data: molecules, topologies and modes.
    dataset : Dataset
        The loaded band dataset.
    references : dict | None
        Parsed references by citekey. None skips the citekey check.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.

    Raises
    ------
    ValueError
        If the data breaks a rule that the build cannot go on without.
    """
    errors = link_modes_to_bands(vib, dataset)
    warnings: list[str] = []

    molecule_ids = {m.id for m in vib.molecules}
    topologies_by_molecule = {m.id: {t.id for t in m.topologies} for m in vib.molecules}
    all_topologies: set[str] = set()
    for ids in topologies_by_molecule.values():
        all_topologies |= ids

    # Species -> Molecule is authored in species.jsonc; the reverse field on
    # Molecule is computed from it, so the two files cannot drift apart.
    species_for_molecule: dict[str, str] = {}
    for sp in dataset.species.values():
        if sp.molecule is None:
            continue
        if sp.molecule not in molecule_ids:
            errors.append(
                f"Species {sp.key}: molecule {sp.molecule!r} not in vibrations.jsonc"
            )
            continue
        if sp.molecule in species_for_molecule:
            errors.append(
                f"Molecule {sp.molecule}: claimed by two species "
                f"({species_for_molecule[sp.molecule]} and {sp.key})"
            )
            continue
        species_for_molecule[sp.molecule] = sp.key
    for mol in vib.molecules:
        mol.species = species_for_molecule.get(mol.id, "")
        if not mol.species and dataset.species:
            warnings.append(
                f"Molecule {mol.id}: no species in species.jsonc points at it, "
                "so its bands cannot be reached from the species side"
            )

    # Band.topology names a binding geometry; the molecule that draws it has to
    # know about it, or the vibration-modes page silently cannot show it.
    for b in dataset.bands:
        if b.topology is None:
            continue
        sp = dataset.species.get(b.species)
        mol_id = sp.molecule if sp else None
        declared = topologies_by_molecule.get(mol_id, set()) if mol_id else set()
        if b.topology in declared:
            continue
        if b.topology in all_topologies:
            warnings.append(
                f"Band {b.id}: topology={b.topology!r} is not declared by molecule "
                f"{mol_id!r}; the vibration-modes page cannot show it until that "
                "topology is added there"
            )
        else:
            errors.append(
                f"Band {b.id}: topology={b.topology!r} is not a topology id in "
                "vibrations.jsonc"
            )

    seen_molecules: dict[str, int] = {}
    seen_modes: dict[str, str] = {}  # mode id -> molecule id

    for mi, mol in enumerate(vib.molecules):
        if mol.id in seen_molecules:
            errors.append(f"Duplicate molecule id {mol.id!r}")
        else:
            seen_molecules[mol.id] = mi

        for g in mol.band_groups:
            if g not in dataset.groups:
                errors.append(f"Molecule {mol.id}: band_groups entry {g!r} not in groups table")

        seen_topologies: set[str] = set()
        for topo in mol.topologies:
            if topo.id in seen_topologies:
                errors.append(f"Molecule {mol.id}: duplicate topology id {topo.id!r}")
            else:
                seen_topologies.add(topo.id)

        for mode in mol.modes:
            if mode.id in seen_modes:
                errors.append(f"Duplicate mode id {mode.id!r}")
            else:
                seen_modes[mode.id] = mol.id

            if mode.topology is not None and mode.topology not in seen_topologies:
                errors.append(
                    f"Molecule {mol.id}, mode {mode.id}: topology={mode.topology!r} "
                    f"is not one of this molecule's topologies {sorted(seen_topologies)}"
                )

            if references is not None:
                for key in mode.reference:
                    if key not in references:
                        errors.append(
                            f"Molecule {mol.id}, mode {mode.id}: reference key "
                            f"{key!r} not found in references.bib"
                        )

    if errors:
        raise ValueError("Vibrations validation failed:\n  " + "\n  ".join(errors))
    return warnings
