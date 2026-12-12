"""Everything the build works out from the authored data and writes back
onto it: the derived tags, the shared branch modes, claim elements, band
symmetry, reference ids. Each pass mutates the dataset in place.
"""
from __future__ import annotations

import math

from ir_bands.schema import (
    Band,
    Dataset,
    Surface,
    Vibrations,
    MEDIUM_TAGS,
    ISOTOPE_TAGS,
)
from ir_bands.loader import RAMAN_TECHNIQUES, as_list


def tag_fermi_pairs(dataset: Dataset) -> list[str]:
    """Auto-assign the "fermi-resonance" tag to bands whose Fermi link is
    reciprocated, handling both kinds of link and any mix of them:
      - fermi_partner: one band <-> one specific band.
      - fermi_partner_group: one band <-> an entire branch_group, used when
        the resonance partner vibration is itself split into branches (e.g.
        two multi-branch combination bands resonating with each other).

    Must run after validate_dataset(), which guarantees any set fermi_partner
    resolves to a real band id, fermi_partner_group resolves to a real
    branch_group, and a band never sets both. One-sided links are left
    untagged and reported as warnings: returned here rather than printed,
    so the caller controls how build output looks.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    branch_group_members: dict[str, list[str]] = {}
    for b in dataset.bands:
        if b.branch_group:
            branch_group_members.setdefault(b.branch_group, []).append(b.id)

    def fermi_targets(b: Band) -> set[str]:
        """Ids of the bands this band names as its Fermi partner, directly or through a group."""
        if b.fermi_partner:
            return {b.fermi_partner}
        if b.fermi_partner_group:
            return set(branch_group_members.get(b.fermi_partner_group, []))
        return set()

    warnings: list[str] = []
    for b in dataset.bands:
        targets = fermi_targets(b)
        if not targets:
            continue
        # My own "identity" for reciprocity purposes: my whole branch_group
        # if I'm in one (any sibling pointing back counts), else just me.
        my_set = set(branch_group_members.get(b.branch_group, [])) if b.branch_group else {b.id}
        reciprocated = any(my_set & fermi_targets(dataset.band_by_id(t)) for t in targets)
        if reciprocated:
            if "fermi-resonance" not in b.tags:
                b.tags.append("fermi-resonance")
        else:
            target_desc = b.fermi_partner or b.fermi_partner_group
            warnings.append(
                f"Band {b.id}: fermi link to {target_desc!r} is not reciprocated"
            )
    return warnings


def tag_branch_groups(dataset: Dataset) -> list[str]:
    """Auto-assign the "rotational-branches" tag to every band that shares a
    non-null branch_group with at least one other band (the branch siblings
    of one vibrational transition).

    Unlike fermi_partner this is a shared group key rather than a pairwise
    link, since a transition can have 2 or 3 branches, and which letters
    depends on the technique: P/R or P/Q/R in the infrared, where one photon
    turns the molecule by dJ = +/-1, and O/S or O/Q/S in Raman, where two
    photons turn it by dJ = +/-2. A key used by only one band is most likely
    a typo or a forgotten sibling, reported as a warning rather than tagged.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    groups: dict[str, list[Band]] = {}
    for b in dataset.bands:
        if b.branch_group:
            groups.setdefault(b.branch_group, []).append(b)

    warnings: list[str] = []
    for key, members in groups.items():
        if len(members) < 2:
            warnings.append(
                f"Band {members[0].id}: branch_group={key!r} has only one member "
                "(expected >= 2 branch siblings: P/Q/R in the infrared, "
                "O/Q/S in Raman)"
            )
            continue
        for b in members:
            # Which word is honest depends on what the siblings are. For a
            # vibrational band they are different BRANCHES of one transition,
            # P against R against Q. A pure rotational spectrum has only ever
            # one branch, S, so its siblings are the individual LINES of that
            # branch, one per starting level. Calling those "branches" would
            # promise a P and an R that cannot exist.
            tag = ("rotational" if b.vibration.category == "rotational"
                   else "rotational-branches")
            if tag not in b.tags:
                b.tags.append(tag)
    return warnings


def share_branch_modes(dataset: Dataset) -> list[str]:
    """Give every branch of one transition the same `vibration_modes`.

    The branches are one vibration seen from different rotational levels: the
    letter is only how far J moved, so O, P, Q, R and S of a branch_group all
    document the same normal mode. Authoring the link five times invites four
    of them to be forgotten, which is exactly what happened to methane: its
    Raman O and S branches carried no mode and so drew no diagram while the
    P, Q and R of the same transition did.

    Derived rather than authored, then, and for the usual reason: nobody
    writes it, so it cannot drift. A branch that names a mode of its own keeps
    it; the rest are filled from whichever sibling has one. Two siblings
    naming DIFFERENT modes is a real authoring error and is reported, since it
    means one of the two is in the wrong branch_group.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    groups: dict[str, list[Band]] = {}
    for b in dataset.bands:
        if b.branch_group:
            groups.setdefault(b.branch_group, []).append(b)

    warnings: list[str] = []
    for key, members in groups.items():
        named = [b for b in members if b.vibration_modes]
        if not named:
            continue
        distinct = {tuple(b.vibration_modes) for b in named}
        if len(distinct) > 1:
            listed = "; ".join(
                f"{b.id}={list(b.vibration_modes)}" for b in named
            )
            warnings.append(
                f"branch_group={key!r}: siblings name different vibration_modes "
                f"({listed}). The branches of one transition are one mode, so "
                f"one of these is in the wrong group"
            )
            continue
        modes = list(named[0].vibration_modes)
        for b in members:
            if not b.vibration_modes:
                b.vibration_modes = list(modes)
    return warnings


def spread_degeneracy(dataset: Dataset) -> list[str]:
    """A band built on a degenerate mode is degenerate too.

    Degeneracy is a fact about the mode: CO2's bend is doubly degenerate
    because the molecule can bend in two equivalent planes, and methane's
    triply degenerate stretch for the same kind of reason. An overtone or a
    combination built on such a mode inherits it, because the level it reaches
    is still built out of those equivalent components: 2v2 of CO2 is not one
    level but a set, and that is exactly why its Fermi resonance with v1
    works at all.

    So the tag is authored once, on the mode itself, and carried down every
    based_on link from there rather than repeated on each descendant, where it
    would be forgotten on some. Transitive, because a combination built on a
    combination is no less degenerate, and a fixed point rather than one pass
    for the same reason.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    TAG = "degenerated"
    by_id = {b.id: b for b in dataset.bands}
    by_group: dict[str, list[Band]] = {}
    for b in dataset.bands:
        if b.branch_group:
            by_group.setdefault(b.branch_group, []).append(b)

    changed = True
    while changed:
        changed = False
        for b in dataset.bands:
            if TAG in b.tags:
                continue
            for bo in b.based_on:
                parents: list[Band] = []
                if bo.band_id and bo.band_id in by_id:
                    parents.append(by_id[bo.band_id])
                if bo.branch_group:
                    parents.extend(by_group.get(bo.branch_group, []))
                if any(TAG in p.tags for p in parents):
                    b.tags.append(TAG)
                    changed = True
                    break
    return []


def tag_fundamentals(dataset: Dataset) -> None:
    """Auto-assign the "fundamental" tag: v = 0 -> 1 of a normal mode.

    Derived rather than authored, like every other tag here, because the
    fields already say it. A band is a fundamental unless it is one of the
    things a fundamental is not:

      - a combination, which is two modes at once (its own category);
      - an overtone, which is more than one step of one mode (the tag);
      - built on anything at all, which is the general form of both;
      - electronic, which is not a normal mode and so has no fundamental;
      - rotational, for the same reason: nothing vibrates, so there is no
        v = 0 -> 1 step to be the first of.

    A branch of a VIBRATIONAL band is a fundamental: P, Q, R, O and S are the
    same v = 0 -> 1 transition seen from different rotational levels, which is
    why the branch letter alone never disqualifies a band. A pure rotational
    band is the case where that reasoning stops, because v does not change at
    all: H2's rotational S(3) sits at 1035 cm-1, nowhere near its 4160 cm-1
    fundamental, precisely because it is not one. An IR-inactive mode is a
    fundamental too: being forbidden does not stop it being the first step.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.
    """
    for b in dataset.bands:
        if b.vibration.category in ("combination", "electronic", "rotational"):
            continue
        if "overtone" in b.tags or b.based_on:
            continue
        if "fundamental" not in b.tags:
            b.tags.append("fundamental")


def tag_calculated_only(dataset: Dataset) -> None:
    """Auto-assign "computational": every claim on this band is a calculation.

    The same word the per-claim technique tag uses, and deliberately so: on a
    claim it says that claim is a calculation, on a band that every claim
    behind it is. They never meet in the chart legend, which counts band tags
    only.

    Not the same thing as having no references. A band with no claim at all
    is one nobody has written down; this one has a source, it is just not a
    measurement. The chart keeps the two apart for that reason: both can be
    faded, but from separate switches, so "show me only what somebody put a
    spectrometer in front of" is a question the reader can actually ask.

    Spectroscopy does not enter into it. A calculation has no sampling
    geometry, so it is neither an infrared nor a Raman claim, and a band
    resting on one alone is unmeasured in both views equally.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.
    """
    for b in dataset.bands:
        if not b.references:
            continue
        if all(r.technique == "computational" for r in b.references):
            if "computational" not in b.tags:
                b.tags.append("computational")


def tag_isotopologues(dataset: Dataset) -> list[str]:
    """Auto-assign the substitution tag to every band that declares an
    isotopologue_of link, and only to those.

    The tag names the substitution ("deuterium", "carbon-13", "oxygen-18")
    rather than the fact of being one, so a deuteration experiment can be
    filtered apart from an 18-O one. ISOTOPE_TAGS in schema.py is the mapping,
    and the isotope field is validated against its keys.

    Unlike tag_fermi_pairs/tag_branch_groups this link is deliberately
    one-directional (see Band.isotopologue_of): the natural-abundance parent
    is NOT tagged, so the tag reads unambiguously as "this band is the
    isotope-substituted twin of another one". Evidence-by-substitution on an
    ordinary band is a different claim entirely and lives as the per-citation
    "isotope-labeling" reference tag instead.

    Must run after validate_dataset(), which guarantees isotopologue_of
    resolves and never chains. Always returns an empty warning list, there
    is no reciprocity or group cardinality left to check by this point, but
    keeps the same signature as the other two taggers so build.py can treat
    all three identically.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    for b in dataset.bands:
        if not b.isotopologue_of or not b.isotope:
            continue
        # The umbrella first, then the substitution: one answers "is this a
        # labelled band at all", the other "which label".
        for tag in ("isotope", ISOTOPE_TAGS[b.isotope]):
            if tag not in b.tags:
                b.tags.append(tag)
    return []


def tag_techniques(dataset: Dataset) -> list[str]:
    """Derive each citation's technique tag from Reference.technique.

    The technique is a field now, but the tag chips in the chart legend and on
    the references page keep working because the tag is regenerated here. The
    tag is simply the technique's own name.

    One tag, not two. A claim used to get its family alongside the value,
    "infrared" beside "transmission", so the legend could ask "seen in the
    infrared at all" with one chip. In practice it doubled the technique
    chips on every claim and every band for a question the chart already
    answers better: its Techniques filter switches a whole family off at
    once, which is that question asked of the whole chart rather than of one
    band.

    The family itself is not gone, only the tag: TECHNIQUE_FAMILY still
    orders the legend and still groups the filter. "infrared", "raman" and
    "computational" still appear as chips because they are technique values
    in their own right, not because they are families.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    for b in dataset.bands:
        for ref in b.references:
            if not ref.technique:
                continue
            if ref.technique not in ref.tags:
                ref.tags.append(ref.technique)
    return []


def tag_phases(dataset: Dataset) -> list[str]:
    """Derive each claim's two phase tags from Reference.medium and .form.

    The medium becomes "in vacuum" / "in gas" / "in liquid" / "in matrix", the
    form its own name ("free", "dissolved", "adsorbed", "surface", "lattice").
    Two tags because one word could not say both: CO adsorbed on a metal in
    UHV, under a gas and at an electrode is three experiments that the old
    single "adsorbed" made look like one.

    Returns summary warnings rather than one per claim: the claims missing a
    field are a backlog, not a fault worth printing hundreds of times. A
    "dissolved" claim outside a liquid is reported, since a solute needs a
    solvent.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    no_medium = no_form = total = 0
    for b in dataset.bands:
        for ref in b.references:
            # A calculation records what its model contains (a slab in vacuum,
            # a free molecule), so it carries the two fields like any claim.
            total += 1
            # A lattice line belongs to the solid itself: what surrounded it
            # rarely moves the band, and an ex-situ spectrum of a bare oxide
            # seldom says. So a lattice claim is not counted as missing a
            # medium; it still records one wherever the paper states it.
            if ref.medium is None:
                if ref.form != "lattice":
                    no_medium += 1
            elif MEDIUM_TAGS[ref.medium] not in ref.tags:
                ref.tags.append(MEDIUM_TAGS[ref.medium])
            if ref.form is None:
                no_form += 1
            elif ref.form not in ref.tags:
                ref.tags.append(ref.form)
            if ref.form == "dissolved" and ref.medium not in (None, "liquid"):
                warnings.append(f"Band {b.id}, claim {ref.id}: form dissolved in medium {ref.medium}")
    if no_medium:
        warnings.append(f"{no_medium} of {total} claims record no medium (vacuum | gas | liquid | supercritical | matrix); lattice claims are not counted")
    if no_form:
        warnings.append(f"{no_form} of {total} claims record no form (free | dissolved | adsorbed | surface | lattice)")
    return warnings


def tag_lasers(dataset: Dataset) -> list[str]:
    """Derive each Raman claim's excitation-wavelength tag from laser_nm.

    The tag is the wavelength written the way a paper writes it, "515 nm",
    and the frontend colours that one chip with the colour of the light
    (lib/lightColor.ts) rather than from a fixed table: the wavelength is a
    number, not a member of a vocabulary, so no static tag map could hold it.

    Warns where the field is set on a claim that is not Raman. A wavelength
    means the excitation line, and an infrared claim has no such thing.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    for b in dataset.bands:
        for ref in b.references:
            if ref.laser_nm is None:
                continue
            if ref.technique not in RAMAN_TECHNIQUES:
                warnings.append(
                    f"Band {b.id}, reference {ref.key}: laser_nm is set but "
                    f"technique={ref.technique!r}; a wavelength is the Raman "
                    f"excitation line and means nothing on an infrared claim"
                )
            # Rounded to the nearest nanometre: the chip is a label, not the
            # measurement. laser_nm keeps the exact figure the paper printed,
            # so 514.5 stays 514.5 in the data and reads "515 nm" on screen.
            # Not round(), whose half-to-even rule turns 514.5 into 514.
            tag = f"{math.floor(float(ref.laser_nm) + 0.5)} nm"
            if tag not in ref.tags:
                ref.tags.append(tag)
    return warnings


def tag_scattering(dataset: Dataset) -> list[str]:
    """Derive each Raman claim's side-of-the-line tag from scattering.

    The tag is the value itself, "stokes" or "anti-stokes". Both sides are the
    same mode, so the claim stays on the same band and wn is the magnitude;
    the tag is what lets a reader see that a row was read off the blue side.

    Every Raman claim gets one, so the vocabulary is uniform: a claim that
    names no side is a positive shift, which is the Stokes side, and is
    filled in as "stokes" here. Only an anti-Stokes reading is authored.

    Warns where the field is set on a claim that is not Raman: an absorption
    has no laser line to be on either side of.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    for b in dataset.bands:
        for ref in b.references:
            if ref.scattering is None and ref.technique in RAMAN_TECHNIQUES:
                ref.scattering = "stokes"
            if ref.scattering is None:
                continue
            if ref.technique not in RAMAN_TECHNIQUES:
                warnings.append(
                    f"Band {b.id}, reference {ref.key}: scattering is set but "
                    f"technique={ref.technique!r}; Stokes and anti-Stokes are "
                    f"the two sides of a Raman laser line"
                )
            if ref.scattering not in ref.tags:
                ref.tags.append(ref.scattering)
    return warnings


def assign_reference_uids(dataset: Dataset) -> list[str]:
    """Give every citation a stable handle: "<band id>::<citekey>".

    A citation is a claim about one band by one paper, and it is the row a
    site or technique query actually returns, so it needs to be addressable.
    Derived rather than authored: nothing in the data file has to change, and
    an ordinal is appended only where one paper makes several claims about the
    same band (which happens three times today, all of them a second site or
    a second reported position).

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    for b in dataset.bands:
        seen: dict[str, int] = {}
        for ref in b.references:
            n = seen.get(ref.key, 0) + 1
            seen[ref.key] = n
            ref.uid = f"{b.id}::{ref.key}" + (f"::{n}" if n > 1 else "")
    return []


def surface_contents(key: str, surfaces: dict[str, Surface]) -> set[str]:
    """Every record `key` is made of, through parts and through the records
    it and its parts refine: what makes Al2O3 a part of Ru/Al2O3 when the
    specimen lists only gamma-Al2O3.

    Parameters
    ----------
    key : str
        Key of the surface record to expand.
    surfaces : dict[str, Surface]
        The surfaces table, by key.

    Returns
    -------
    set of str
        Keys of every record the surface is made of.
    """
    out: set[str] = set()
    stack = [key]
    while stack:
        k = stack.pop()
        chain = [k] + list(surfaces[k].lineage)
        for a in chain:
            for p in surfaces[a].parts:
                for q in [p] + list(surfaces[p].lineage):
                    if q not in out:
                        out.add(q)
                        stack.append(q)
    return out


def derive_claim_elements(dataset: Dataset) -> list[str]:
    """Give every claim its two element sets, and check its diluents.

    `specimens`: the materials it names that no other material it names
    contains, so the hierarchy of the keys decides the role and no record has
    to. `placement`: how far it places the species, "site" if it names a site,
    "material" if it names a material inside the specimen or the specimen is
    one compound, "specimen" if it names only a composite. `site_elements`:
    the closure of that placement. `specimen_elements`: the closure of every
    key it names. A diluent is validated (it must be a surface key and not
    also a measured_on key) and counted in neither.

    Warns where one claim names two specimens: one row is one measurement on
    one solid, and two unrelated materials in it are two claims in one.

    Parameters
    ----------
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    surf = dataset.surfaces
    contents = {k: surface_contents(k, surf) for k in surf}
    for b in dataset.bands:
        for ref in b.references:
            keys = [k for k in as_list(ref.measured_on) if k in surf]
            sites = [k for k in keys if surf[k].level == "site"]
            materials = [k for k in keys if surf[k].level == "material"]
            ref.specimens = [
                k for k in materials
                if not any(o != k and k in contents[o] for o in materials)
            ]
            parts = [k for k in materials if k not in ref.specimens]
            placed = sites + parts + [k for k in ref.specimens if surf[k].compound]
            if sites:
                ref.placement = "site"
            elif parts or any(surf[k].compound for k in ref.specimens):
                ref.placement = "material"
            elif ref.specimens:
                ref.placement = "specimen"
            else:
                ref.placement = None
            ref.site_elements = sorted({e for k in placed for e in surf[k].all_elements})
            ref.specimen_elements = sorted({e for k in keys for e in surf[k].all_elements})
            if len(ref.specimens) > 1:
                warnings.append(
                    f"Band {b.id}, claim {ref.id}: names {len(ref.specimens)} specimens "
                    f"({', '.join(ref.specimens)}), none part of another; one row is one "
                    "measurement on one solid"
                )
            for d in ref.diluent:
                if d not in surf:
                    warnings.append(f"Band {b.id}, claim {ref.id}: diluent {d!r} is not a surface key")
                elif d in keys:
                    warnings.append(f"Band {b.id}, claim {ref.id}: {d!r} is both measured_on and a diluent")
    return warnings


def derive_band_symmetry(vib: Vibrations, dataset: Dataset) -> list[str]:
    """Fill Band.symmetry from the band's own vibration_modes.

    Must run before link_modes_to_bands(), which back-fills vibration_modes
    onto overtones, combinations and isotopologues. None of those inherits
    the label: an overtone or a combination transforms as a product of its
    parents, and substituting one atom can lower the point group (¹⁶O¹²C¹⁸O
    is not D∞h), so a parent's label is not theirs.

    Only the modes valid for the band's own topology count (a mode with no
    topology, or the band's). The label is filled only where those modes
    agree on one value; a band whose modes disagree, a degenerate pair of
    different species say, is left without one rather than given a guess.
    An authored value wins, and a disagreement with the modes is reported.

    Parameters
    ----------
    vib : Vibrations
        The loaded vibrations data: molecules, topologies and modes.
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Warnings to print. Empty when there is nothing to report.
    """
    warnings: list[str] = []
    modes = {m.id: m for mol in vib.molecules for m in mol.modes}
    for b in dataset.bands:
        labels = {
            modes[mid].symmetry
            for mid in b.vibration_modes
            if mid in modes and modes[mid].symmetry
            and modes[mid].topology in (None, b.topology)
        }
        if b.symmetry is not None:
            if labels and labels != {b.symmetry}:
                warnings.append(
                    f"Band {b.id}: symmetry {b.symmetry!r} disagrees with its "
                    f"vibration_modes ({', '.join(sorted(labels))})"
                )
        elif len(labels) == 1:
            b.symmetry = next(iter(labels))
    return warnings


def link_modes_to_bands(vib: Vibrations, dataset: Dataset) -> list[str]:
    """Resolve Band.vibration_modes (bands.jsonc) into each mode's computed
    `bands` list, and derive category/subtype/atoms from the linked bands.

    Two kinds of link, combined:
      - direct: a band whose own vibration_modes list names this mode.
      - derived: a band with NO vibration_modes of its own, whose based_on
        entries (band_id or branch_group) or isotopologue_of link resolve,
        one level, to a band that directly links to this mode. This is how
        an overtone/combination band, or an isotope-substituted twin,
        automatically shows up under its parent fundamental's mode without
        needing its own link. As a side effect, this function also
        back-fills that band's own Band.vibration_modes in place with the
        resolved parent mode id(s): so the band's *own* field reflects the
        inherited link too, not just the mode's computed `bands` list.

    category/atoms are always overwritten from the direct bands (erroring if
    they disagree with each other): both are real properties of the band
    itself, so they can never legitimately differ from what a linked band
    says. subtype is only overwritten when every direct band links to ONLY
    this one mode; a band shared by more than one mode (a real degenerate
    pair) keeps each mode's manually-authored subtype, since the band itself
    can't supply a single correct answer for both. derived bands never
    contribute to category/subtype/atoms (a combination's own category is
    legitimately different from its parent's).

    Returns a list of error strings (doesn't raise) so the caller can fold
    them into one combined validation error alongside its own checks.

    Parameters
    ----------
    vib : Vibrations
        The loaded vibrations data: molecules, topologies and modes.
    dataset : Dataset
        The loaded band dataset. Changed in place.

    Returns
    -------
    list of str
        Errors found while linking. Empty when every link resolves.
    """
    errors: list[str] = []

    all_mode_ids = {m.id for mol in vib.molecules for m in mol.modes}
    band_ids = {b.id for b in dataset.bands}
    branch_group_members: dict[str, list[Band]] = {}
    for b in dataset.bands:
        if b.branch_group:
            branch_group_members.setdefault(b.branch_group, []).append(b)

    for b in dataset.bands:
        for mid in b.vibration_modes:
            if mid not in all_mode_ids:
                errors.append(f"Band {b.id}: vibration_modes entry {mid!r} is not a known mode id")

    def parent_bands(b: Band) -> list[Band]:
        """The bands this band is built on, one level up."""
        parents: list[Band] = []
        for bo in b.based_on:
            if bo.band_id is not None and bo.band_id in band_ids:
                parents.append(dataset.band_by_id(bo.band_id))
            elif bo.branch_group is not None:
                parents.extend(branch_group_members.get(bo.branch_group, []))
        # An isotopologue is literally the same normal mode on a heavier
        # molecule, so it inherits its parent's vibration_modes the same way
        # a combination inherits its fundamentals': see Band.isotopologue_of.
        if b.isotopologue_of is not None and b.isotopologue_of in band_ids:
            parents.append(dataset.band_by_id(b.isotopologue_of))
        return parents

    direct_members: dict[str, list[Band]] = {mid: [] for mid in all_mode_ids}
    for b in dataset.bands:
        for mid in b.vibration_modes:
            if mid in direct_members:
                direct_members[mid].append(b)

    derived_members: dict[str, list[Band]] = {mid: [] for mid in all_mode_ids}
    for b in dataset.bands:
        if b.vibration_modes:
            continue
        parent_modes = {mid for parent in parent_bands(b) for mid in parent.vibration_modes}
        if parent_modes:
            # Inherit in place: a combination/overtone band never authors its
            # own vibration_modes (see Band.vibration_modes' docstring), but
            # the frontend's band-chart tooltip reads this field directly, so
            # it needs the real, resolved list here rather than staying empty:
            # sorted for a deterministic emitted order.
            b.vibration_modes = sorted(parent_modes)
        for mid in parent_modes:
            if mid in derived_members:
                derived_members[mid].append(b)

    for mol in vib.molecules:
        for mode in mol.modes:
            direct = direct_members.get(mode.id, [])
            derived = derived_members.get(mode.id, [])
            mode.bands = [b.id for b in direct] + [b.id for b in derived]

            if direct:
                categories = {b.vibration.category for b in direct}
                if len(categories) > 1:
                    errors.append(f"Mode {mode.id}: linked bands disagree on category: {sorted(categories)}")
                else:
                    mode.category = next(iter(categories))

                atoms_vals = {b.atoms for b in direct}
                if len(atoms_vals) > 1:
                    errors.append(f"Mode {mode.id}: linked bands disagree on atoms: {sorted(atoms_vals)}")
                else:
                    mode.atoms = next(iter(atoms_vals))

                # Only safe to auto-derive subtype when none of the direct
                # bands are shared with a sibling mode (see docstring).
                if all(len(b.vibration_modes) == 1 for b in direct):
                    subtypes = {b.vibration.subtype for b in direct}
                    if len(subtypes) > 1:
                        errors.append(f"Mode {mode.id}: linked bands disagree on subtype: {sorted(subtypes)}")
                    else:
                        mode.subtype = next(iter(subtypes))

            if mode.category is None:
                errors.append(f"Mode {mode.id}: no linked bands and no manual category given")
            if not mode.atoms:
                errors.append(f"Mode {mode.id}: no linked bands and no manual atoms given")

    return errors
