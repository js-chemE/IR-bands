# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

An IR spectroscopy band map for CO₂ hydrogenation. It reads a JSONC data file and a BibTeX references file, validates them, then emits clean JSON consumed by a Svelte/Observable Plot frontend.

## Commands

```sh
# Install Python dependencies (uses uv)
uv sync

# Build JSON data files
python build.py

# Build the frontend (outputs docs/index.html + docs/assets/)
cd frontend && npm run build
# (postbuild runs scripts/clean-build.mjs: cuts KaTeX's font lists to woff2,
#  deletes everything in docs/assets that index.html no longer reaches (old
#  hashed bundles, the woff/ttf fallbacks), and removes dev leftovers from
#  frontend/ (*.png screenshots, test-results/); --dry-run to only list.
#  Screenshots taken while working go outside the repo, never into frontend/.)

# Outputs:
#   docs/data/bands.json      — clean JSON for the frontend
#   docs/data/references.json — parsed BibTeX as JSON
#   docs/index.html           — frontend entry point (built by Vite)
```

There are no tests and no linter configured.

## Architecture

```
data/bands.jsonc          ← source of truth for all band data (JSONC with comments)
data/species.jsonc        ← chemical identities; band.species points here
data/surfaces.jsonc       ← materials and sites in one table;
                            references[].measured_on and .diluent point here
data/elements.jsonc       ← the elements as an entity; surfaces validate against it
data/techniques.jsonc     ← the techniques as records: label, family, spectroscopy,
                            parent, tip, note; references[].technique points here
data/vibrations.jsonc     ← source of truth for the vibration-modes page (JSONC with comments)
data/references.bib       ← BibTeX references
data/molecules3d.jsonc    ← 3D molecules for the vibration animations: frame, view and
                            the mode mapping vibrations.jsonc → NIST CCCBDB normal mode
data/molecules3d/cccbdb/  ← raw CCCBDB tables (geometry, modes, eigenvectors), verbatim
build.py                  ← data build: validates, assigns lanes, emits JSON
src/ir_bands/
  schema.py               ← dataclasses: Band, Vibration, BasedOn, Region, Group, Dataset,
                              Species, Surface, Molecule, VibrationMode, Vibrations
  loader.py               ← JSONC comment stripping, loading the data files into schema objects
  validate.py             ← the checks: validate_dataset, validate_vibrations, check_phase,
                              check_branches, surface_warnings
  derive.py               ← what the build works out and writes back: the tag_* passes,
                              share_branch_modes, spread_degeneracy, derive_claim_elements,
                              derive_band_symmetry, assign_reference_uids
  references.py           ← clean_bib_file (strips private Zotero fields), load_references
  layout.py               ← lane assignment (assign_lanes) and sub-lane staggering (assign_sub_lanes)
frontend/src/
  App.svelte              ← the shell: header, sidebar frame, page routing, width class,
                            presentation mode, and the jumps between pages
  lib/state/              ← state that outlives a page, as Svelte stores:
    data.ts                  the loaded data and the lookups every page reads
    chart.ts                 the band chart: what is drawn, how, which claims count,
                             the open sections, the selected band; its actions
    references.ts            the References page: grouping, includes, its own filter
    transfer.ts              the two transfer buttons (chart ↔ References)
    rail.ts                  which flyout is open on the collapsed rail
  components/ChartView.svelte ← the chart page's content: chart, legend, band column
  components/sidebar/      ← each page's sidebar controls: ChartSidebar (open),
                             ChartRail (collapsed), ReferencesSidebar, TocNav (the
                             long pages' contents), Divider
                            Four destinations: Knowledge, Band chart, References, Dataset
  components/
    BandChart.svelte         ← Observable Plot chart with zoom/pan; floats a quiet
                              BandCard on hover and reports the selection out
    BandCard.svelte          ← what a band is, in the one rendering both hosts use:
                              the chart's floating card and the sidebar's column
    Sidebar.svelte           ← the chart's filter: a set, then the groups
    ClaimFilterPanel.svelte  ← Techniques, Phases, Elements: which claims count,
                              one panel for the band chart and the References page
    Icon.svelte              ← the atlas's symbols by name, one source: the four
                              destinations as the home page draws them, the two
                              guides, the rail's three control glyphs, and the
                              chain that marks a link out to a paper
    ColorLegend.svelte       ← legend swatches for the active color dimension
    AxisSelect.svelte        ← x-axis property and unit selectors, reverse and shift switches
    SpectroscopySwitch.svelte← IR | Raman: which selection rule the chart draws. Bands tagged
                              `ir-inactive` or `raman-inactive` (authored, like any tag) are
                              drawn hollow for the chosen technique; positions never change
    Dropdown.svelte / ZeroField.svelte ← the sidebar's selects and the shift's zero input
    ChartTooNarrow.svelte    ← the band chart's stand-in on a shell too narrow to draw
                              it, with a "Show it anyway" escape hatch
    LookPill.svelte          ← an on/off pill drawn in the look it switches; today only
                              `region`, the Appearance switch for the spectral regions.
                              The inactive and unreferenced looks are three-way choices
                              under Band States in Sidebar.svelte
    KnowledgePage.svelte     ← cards in rows: Molecular motion, Light–matter interaction,
                              Spectroscopy (fundamentals.ts), then Band patterns
                              (phenomena.ts) in three rows (more bands than modes, fewer,
                              bands that move), then Notation
    knowledge/               ← one diagram per card (PhenomenonDiagram draws the Band
                              patterns ones without a diagram of their own,
                              NotationDiagram both notation cards),
                              MiniMolecule (a moleculeGeometry.ts molecule posed along
                              a mode), Group3D (a CH₂/CH₃ group as a perspective 3D
                              model, for the group-frequency motions), view3d.ts +
                              Axes3D (the x, y, z axes and turn arrows of the
                              Translation and Rotation Modes cards), EmSpectrumDiagram
                              (the whole spectrum on a logarithmic axis, drawn from
                              lib/emSpectrum.ts), AtlasExamples (the "in the atlas" box), ModeCensus
                              (Normal modes → the Vibration modes view), PointGroupDiagram and
                              MullikenDiagram (the two symmetry cards; the operations they
                              carry out live in view3d.ts), PointGroupFinder (the decision
                              chart beside every binding geometry by its point group, read
                              live from vibrations.json), CiteText, Subbed, SvgSubbed (the
                              same lowering inside an SVG <text>)
    ReferencesPage.svelte    ← cited bands, grouped by any two of
                              reference / group / site / specimen / element
    StyleGuidePage.svelte    ← style guide, rendered live from lib/tokens.ts (linked from Impressum)
    DrawingExample.svelte    ← the style guide's specimen plate: a diagram about nothing,
                              drawn and animated the way the Knowledge cards are, with
                              every rung of the line/ink ladder on it exactly once
    SourceGuidePage.svelte   ← source guide, rendered live from lib/sourceGuide.ts
                              (linked from Impressum): how a paper becomes data
    DataModelPage.svelte     ← the Dataset page, in two views: Structure (entity map,
                              relations, checks) and Contents (vibration modes, species,
                              surfaces, techniques, tags, references)
    VibrationModesPage.svelte← molecule selector + mode list/detail panel; no longer a
                              page of its own, embedded in Dataset → Contents
    vibration/               ← MoleculeViewer, MoleculeSelector, ModeList, ModeDetailPanel
                              MoleculeView picks MoleculeViewer3D (computed, CCCBDB) where
                              molecules3d.json has the molecule, else MoleculeViewer
  lib/
    tokens.ts             ← DESIGN TOKENS: every color, type role, radius, shadow,
                              chart dimension, shell width step, presentation
                              scale and editorial limit, in one place
    zoom.ts               ← viewport pixels ↔ shell pixels while presentation
                              mode's zoom is on (the band chart and floating.ts)
    vibrationLinks.ts     ← a band's vibration_modes ids → the modes and the
                              geometry each is drawn with (chart and card both ask)
    dataModel.ts          ← DATA MODEL: entities, relations, band-to-band links, tag
                              roles, plus analyse() which counts the live JSON
    labels.ts             ← species/surface key → label resolution (installed once)
    sourceGuide.ts        ← SOURCE GUIDE: what to extract from a paper, which field
                              each fact belongs in, and what to re-check on a second pass
    refGrouping.ts        ← the References page's two-level grouping dimensions
    phenomena.ts          ← the Knowledge page's phenomena: prose slots (empty for now,
                              or a written `body` in the fundamentals' format, as for
                              Rotational branches, Coverage Shift and Vibrational
                              Coupling) plus resolvers that find the bands
                              showing each one. `group`
                              puts one in a Band patterns row; `into` hosts it inside a
                              fundamentals card instead (IR-inactive → Selection rules)
    fundamentals.ts       ← the Knowledge page's fundamentals cards: teaser, full text (paragraphs
                              and formula boxes), links to the phenomena; diagrams in
                              components/knowledge/. Most of the text rests on three works,
                              named at the top of the page itself: the Springer Handbook of
                              Advanced Catalyst Characterization (cited per chapter) for the
                              infrared, Long's The Raman Effect for the theory of Raman
                              scattering, and Davydov's Molecular Spectroscopy of Oxide
                              Catalyst Surfaces for adsorbates on oxides
    cite.ts               ← `[@alias, locator]` citation markers → numbered superscripts and
                              the reference list under each card; SOURCES maps aliases to
                              citekeys and chapters
    notation.ts           ← sub/superscript character maps + htmlToUnicode(); splitSubscripts()
                              lowers the bracketed letter subscripts (μ(ind), Σ(g)⁺, C(2v),
                              C(s), O(h), σ(d)) on the Knowledge page. Each extra letter is
                              allowed only after its own symbol, so O(g) and A(i) stay as written
    pointGroups.ts        ← the point groups the atlas uses (operations, order, Hermann–Mauguin)
                              and the Point Group card's decision chart; a group the data names
                              but this file lacks is listed as missing on the card
    chart.ts              ← buildChart() and lane metric helpers
    colors.ts             ← color-dimension helpers; palettes re-exported from tokens.ts
    citations.ts           ← shared IEEE-style citation formatting (chart tooltip + both pages)
    moleculeGeometry.ts    ← pixel atom geometry/displacement vectors for the vibration diagrams
                              (now the fallback, and the original of the adsorbate motions)
    molecule3d.ts          ← loads molecules3d.json; projection, painter order, bond
                              trimming, depth cue for MoleculeViewer3D
    claimFilter.ts        ← CLAIM FILTER: the technique vocabulary (with
                              TECHNIQUE_PARENT refinements), the phase rows,
                              the element scopes, claimExcluded/refOff and
                              the immutable edits both pages' panels make
    units.ts              ← wavenumber ↔ wavelength ↔ energy conversions, and the
                              band chart's shift switch: any axis read from a zero (a
                              laser), negative below it, the zero typed in a unit of its own.
                              Only a wavelength shift depends on the zero. Also
                              toWavenumber(): any spectral unit, MHz to MeV, as cm⁻¹
    emSpectrum.ts         ← the electromagnetic regions (radio to gamma, with the parts
                              of the infrared, ultraviolet and X-rays), their borders and
                              the names each goes by; emRegion(value, unit) says which
                              region a photon is in. Read by the band chart and by the
                              Electromagnetic Spectrum card
    types.ts              ← shared TypeScript types
docs/
  index.html              ← generated by Vite; do not edit by hand
  assets/                 ← generated by Vite
  data/bands.json         ← generated by build.py
  data/vibrations.json    ← generated by build.py
  data/references.json    ← generated by build.py
```

**Species and surfaces:** `band.species` is a key into `data/species.jsonc`,
and `references[].measured_on` holds one or more keys into
`data/surfaces.jsonc`. Neither is display text any more: labels are resolved
through `frontend/src/lib/labels.ts`, which App.svelte installs once from the
dataset. Both tables ride along in `bands.json`, so the frontend still fetches
one file.

**Surfaces: one table, two levels, two links.** "Where was this measured"
has a scale, not a single answer, so every entry carries a `level`:

- `material`: a piece of solid that exists physically, from one compound (a
  phase in XRD, a support: `tio2`, `zno`, `al2o3_gamma`, `sapphire`, `kbr`,
  `zsm5`) to a whole catalyst, electrode or model (`cu_zno`, `cuga_sio2`,
  `cu_au` "Cu/Au on Si"). Not the gas or liquid around it. One built on
  silicon says so in its name. **A metal is never a material**: Ru, Cu, Au and
  the rest are only their atom, so a catalyst names Ru⁰ directly, or an
  oxidised site where a paper says so. An oxide written only to express a
  composition is not one either
- `site`: the atom-scale spot a molecule binds to, or an ion or atom a
  material is made of (`cu_1p`, `al_3p`, `o_2m`, `zn_ovac_hf`, `sioh`)

There used to be three levels, specimen and component above the site. They
were merged because the role is not the record's: GaZrOₓ was a specimen and a
part of Cu-GaZrOₓ, sapphire a component and the whole specimen.

**One compound or a composite, read off the parts.** The build derives
`compound` on every material: true where it is made only of ionic sites
(`IONIC_SITE_KINDS`: cation, anion, defect, hydroxyl, bronsted), through its
parts and the record it refines; false where a metal atom, a zero-valent
non-metal, an interface or another material is among them. TiO₂, ZSM-5 and
GaZrOₓ are compounds, Cu/ZnO, Cu-ZSM-5 and Ag/Au on Si composites.

**The claim decides the role, by the hierarchy of what it names.** The build
writes two things onto every claim. `specimens`: the materials it names that
no other material it names contains, so `["tio2", "pt_moox_tio2"]` has the
catalyst as specimen and `["tio2"]` alone has titania. `placement`: how far
the claim places the species, `site` (it names a site), `material` (it names
a material inside the specimen, or the specimen is one compound) or
`specimen` (it names only a composite: seen on that catalyst, location not
stated). A row naming two materials neither of which contains the other is
warned about: one row is one measurement on one solid, so two catalysts
compared are two claims. The References page groups by both (Specimen, and
Placed on with a "Location not stated" bucket) and the Dataset page counts
"as specimen" and "not located" from them.

**The placement is drawn by the fill, not by words.** In a claim's badges
(`claimSurfaces` in `labels.ts`) a **filled** badge is where the paper put the
species and a **hollow** one is the specimen as context, placed first and
specimen last: `Cu⁺ ZnO` filled then `Cu/ZnO` hollow reads "on Cu⁺ and ZnO of
Cu/ZnO"; a hollow catalyst on its own is "seen there, location not stated"; a
compound named alone (bare TiO₂) is filled, being the placement itself. The
title of each badge says its role and its level. Words between the badges
were tried ("of", "location not stated") and dropped: they changed the length
and height of every row, so the positions beside them no longer lined up.

Two links, and only two:

- `parts`, "is made of", points to records on the **same level or lower,
  never up**. A composite lists the materials it contains, and a site
  directly only where that site belongs to no material it lists: an isolated cation made by
  surface organometallic chemistry (the Zn²⁺, Ga³⁺ and In³⁺ of the
  Phongprueksathat CuM/SiO₂ catalysts, which have no ZnO, Ga₂O₃ or In₂O₃
  phase), an exchanged cation, a dopant (La³⁺ in La-Al₂O₃), an interface, and
  every zero-valent metal atom. A compound lists its ions: Al₂O₃ is Al³⁺ +
  O²⁻, KBr is K⁺ + Br⁻. Pd/Al₂O₃ is Pd⁰ + Al₂O₃. A composite site lists the
  simpler sites it is built from. A material may be a part of another (GaZrOₓ
  inside Cu-GaZrOₓ, H-ZSM-5 inside Cu-ZSM-5). **Elements flow up** it. A
  zeolite is the framework (ZSM-5: Al³⁺, Si⁴⁺, O²⁻) refined by its
  counter-cation (H-ZSM-5 adds H⁺, Na-ZSM-5 Na⁺), never Al₂O₃ + SiO₂.
- `refines`, "is a more specific version of", points to exactly one record on
  the **same level** and must set at least one refinement attribute:
  `oxidation_state`, `charge`, `coordination`, `polymorph`, `facet`, `form`,
  `stoichiometry`. γ-Al₂O₃ refines Al₂O₃, Fe₃O₄(001) refines Fe₃O₄, Ag⁰(111)
  refines Ag⁰, Ga³⁺(t) refines Ga³⁺, Vₒ⁺ refines Vₒ, ZnO₁₋ₓ refines ZnO, the film electrode refines
  Ag/Au on Si. **Searches flow down** it: asking for Al₂O₃ finds γ-Al₂O₃,
  asking for γ finds only γ (`refinementsOf` in `labels.ts`). A refinement
  inherits its parent's parts, elements, `element` and `oxidation_state`, and
  may add parts of its own.

**A polymorph only where the paper names it, and in the parts, not the
label.** A catalyst built on γ-alumina names `al2o3_gamma` in its parts only
where the paper states γ, and its note says where (Proaño: SBA-150;
Paredes-Nunez: 85 m² g⁻¹; Rajput: SASOL). Its label stays the composition as
written (`Ru/Al₂O₃`, not `Ru/γ-Al₂O₃`): the γ is in *made of*, and only the
γ-Al₂O₃ record itself carries it in its name. A paper that says only alumina
gets plain `al2o3`, even though a catalyst support usually is γ (Elgayyar's
Pd/Al₂O₃, Co/Siralox). A search for Al₂O₃ finds both.

**Kinds subdivide a level.** A compound is an `oxide`, a `mixed oxide` (the
NiAl₂O₄ spinel), a `halide` (KBr) or a `nitride` (Mo₂N); a site is a `metal` (a zero-valent metal
atom), an `atom` (a zero-valent non-metal: Si⁰), a `cation`, an `anion`, a
`bronsted` proton, a `hydroxyl`, a `defect` or an `interface`. A composite has
none, and the Dataset page marks it "Composite" instead. A refinement authors no kind and inherits its parent's, so γ-Al₂O₃
is an oxide. `KINDS_BY_LEVEL` in `schema.py` says which kinds each level may
carry, and the Dataset page draws one row of kind chips per level that has
them.

**No bare-element sites.** A site starts at its charge (Ga³⁺, Ce⁴⁺, O²⁻);
"any gallium" is the Element entity's job, through each site's `element` and
the Elements filter, so there is no element → oxidation-state layer to repeat
for every element. Refinements go below the charged site only for something
extra, such as a coordination, and carry the charge in their label
(`Ga³⁺(t)`). The one cation without an integer charge is Moᵟ⁺, because δ+ is
itself what the MoOₓ literature states (partly reduced, below Mo⁴⁺). MoOₓ
refines MoO₃ (Mo⁶⁺ and O²⁻) by stoichiometry, as ZnO₁₋ₓ refines ZnO, and adds
Mo⁵⁺, Mo⁴⁺, Moᵟ⁺ and Vₒ: a reduced oxide, not a mixture of MoO₃ and MoO₂ phases. Where a paper states no charge (the Ga-H papers), the record's
note says whose reading the charge is.

`build.py` rejects a part at a coarser level, a refinement on another level or
without an attribute, and a loop in either link. Name the most specific record
the paper supports.

**Elements are an entity** (`data/elements.jsonc`: symbol, name, z, group,
period, block, category), and every symbol in surfaces.jsonc is validated
against it. Elements come from the sites' `element` and flow up; `elements` is
authored only for an element a record does not model as a part (the Si, O and
H of a silanol, which is a group rather than a set of ions), and
`surface_warnings` flags a redundant one. `all_elements` is the build's closure
over both links, and `lineage` the refinement chain up. Each claim then gets
two derived sets: `site_elements` from its placement (its sites, the
materials inside its specimen, and the specimen itself only where it is one
compound: what the molecule could be bonded to) and `specimen_elements` from
everything it names.

**A diluent is not part of the specimen.** `references[].diluent` names what
the specimen was mixed with (`kbr`, an `al2o3_alpha` bed), validated like
`measured_on` but kept out of it and out of both element sets. It is drawn as a
dashed badge reading "in KBr".

**The scale is visible, not just stored.** Where a surface is drawn as a
record (the Dataset page, the claim filter) a site is **filled** and a
material **hollow**. Where it is drawn inside a claim (the band card, the
References page) the fill says the role instead, as above: filled is where
the paper put the species, hollow the specimen around it. Either way a claim
about Cu⁺ never reads like a claim about Cu/ZnO. Keep the distinction in any
new place a surface is drawn.

`composition` is written only where the label and *made of* cannot say it, as
ZSM-5's MₙAlₙSi₉₆₋ₙO₁₉₂; the Dataset page shows it under the name rather than
in a column of its own, and no formula that restates the label at all.

**The Dataset page's Surfaces** lists the table as two blocks, Materials and
Sites, each a tree with refinements under their parent; a composite carries a
"Composite" tag in the Kind column, and the Claims column says how often a
material was the specimen and how many of those claims did not locate the
species in it. *Made of*
shows the parts a record names, solid, and after them the parts it has only
through another part or through the record it refines, pale and dashed, with
that record on hover (Au-Ag/silicalite-1 names SiO₂, so Si⁴⁺ and O²⁻ follow). Every
claim reaches a record by exactly one route, direct, via refinement (it names
a more specific record) or via parts (it names something the record is part
of, or the parent of such a part), in that order of precedence, so **Claims +
Via parts + Via refinement = Total** and nothing is counted twice. The element
picker above the blocks is a periodic table laid out from elements.jsonc:
several elements at once, a whole period or group from the faint handles left
of a row and above a column, an "in site" or "anywhere in specimen" scope that
keeps the selection when switched ("in site" leaves the composites out),
and elements no surface contains drawn barely visible and not clickable. It
filters the two blocks two ways. Built
up from nothing it keeps the records containing **any** picked element;
started from **Select all** it keeps the records made **only** of picked
elements, so taking a few away hides exactly what contains them. Clear, or an
empty selection, shows everything again.

What the old free-text `species` label used to carry alongside the identity now
has its own field: `phase` (gas | adsorbed | surface | solution | solid, omitted when the band
covers both), `topology` (a Topology id from the species' molecule), and the
`isotope` / `isotopologue_of` pair that already existed.

**Claim, never assignment.** A reference's statement about a band is a
**claim**, everywhere: in the interface, the docs, the data model
(`Claim` entity, `metadata.next_claim_id`) and code. It says what the record
is, a paper claiming something. Where prose needs the spectroscopic act of
saying which mode a band belongs to, write **attribution**. `misassignment-warning`
is the one survivor, a tag name and a different idea (a band probably
attributed wrongly).

**Fields first, tags derived.** `build.py` writes the phase chips (`free`,
`adsorbed`, `in gas`, `in liquid`, …) from `references[].form` and `.medium` and
the technique chip from `references[].technique`, the way it already wrote
`fermi-resonance`, `rotational-branches` and the substitution tag (`deuterium`, `carbon-13`, `oxygen-18`, from `band.isotope`) from the link
fields. Never author a derived tag by hand; the list is in `DERIVED_TAGS` in
`frontend/src/lib/dataModel.ts`.

**Degeneracy is authored once and inherited.** `degenerated` goes on the mode
itself, and `spread_degeneracy` in `derive.py` carries it down every `based_on`
link, transitively: an overtone or a combination of a degenerate mode reaches a
set of levels too, which is exactly why CO₂'s 2ν₂ can resonate with ν₁. Eight
modes are authored; thirty-four bands end up carrying the tag. The Degeneracy
card lists six rows, not thirty-four: its `find()` shows only the modes that
stand on nothing (built on no band, and nobody's isotopologue), folds their
branches into one row, and hangs everything that descends from them
underneath, by either link. CD₄'s bend is methane's bend on heavier hydrogens,
so it belongs inside that entry rather than beside it as a second discovery.

**One vibration, several branches.** O, P, Q, R and S of a `branch_group` are
the same transition seen from different rotational levels, so they document the
same normal mode. `vibration_modes` is therefore written on one of them and
shared out by `share_branch_modes` in `derive.py`; authoring it five times is
how methane's Raman O and S branches ended up with no mode and no diagram while
its P, Q and R had one. Two siblings naming *different* modes is an error and
is reported: it means one is in the wrong `branch_group`.

**Every tag has a role**, in `TAG_ROLES`, and the roles have one declared
order, `TAG_ROLE_ORDER`: structure, phase, activity, technique, evidence,
caveat. It runs from what the band is, through how it was measured, to how far
to trust it. Everything that renders tags in sequence sorts by it, so the chart
legend and the Dataset page agree; the legend puts a small gap at each change
of role rather than a heading. A new tag gets an entry in `TAG_ROLES` and a tip
in `data/tags.jsonc` in the same change.

**Every "In the Atlas" row ends with the position**, as a wavenumber pill in
the tooltip's own blue (`--badge-wn-*`), so the lists are read down one column.
A branch family is one row with its letters beside it, never one row per
branch. Anything else a row has to say goes to the left of the pill, and if it
is a number rather than a label it goes in a pill of its own **carrying that
number**, with the detail on hover: the isotope list's `est. 2140` is where
the harmonic ratio put the band, in the isotope colours because that is the
list it belongs to, and the size of the miss is the hover. A pill that only
says a comparison exists makes the column unreadable down the page, which is
the whole reason it sits beside the position.

**A computed row carries two kinds of pill, and they are different colours
on purpose.** The isotope list's `est. 2104` is the harmonic estimate, in the
isotope blue-grey. Beside it, where the two-body model does not describe the
mode, sits a pill naming why: `mode mixing` where the substituted atom is not
in the bond at all (the shift arrived through intramolecular mechanical
coupling, which is NOT the through-space dipole coupling between neighbouring
adsorbates that the Vibrational Coupling card is about), `delocalised` for a
bend, `generic metal` where the partner is the `M` placeholder. The word is
the phenomenon, not a warning label, so a reader learns from the column rather
than only being warned off it.

`mode mixing` takes the caveat red (`CAVEAT_STYLE`), because there the number
is not merely inapplicable but wrong by a quarter: putting formate's C–H ratio
on its OCO stretches predicts 1162 and 989 cm⁻¹ against 1590 and 1340.
Everything else takes `MODEL_LIMIT_STYLE`, a dusty rose, because the row is
sound and only the model is out of scope; red there would say the data is
doubtful, which it is not. **This is a Knowledge-page rendering, not a tag**:
nothing is derived into `bands.json` and the chart knows nothing about it.

**A row's tags are taken by role, never named one at a time.**
`TAG_ROLE_ORDER` already splits the vocabulary into what the band is
(structure, isotope, activity, caveat) and how it was measured; a list whose
subject is a phenomenon shows the first four and nothing else, umbrellas
dropped. Naming the tags individually meant a new one was invisible in every
list until somebody remembered `AtlasExamples.svelte`, which is how hydrogen's
pure rotation came to show `ir-inactive` alone while carrying a perfectly good
`rotational` tag. `combination` is the one exception, read off
`vibration.category` because the build does not write it.

**A list marks exactly one subject, and it is hand-declared.** A phenomenon's
key and the tag that records it are often spelled differently (`fermi` against
`fermi-resonance`, `degeneracy` against `degenerated`), so `KEY_TAG` in
`AtlasExamples.svelte` names the tag for each; there are ten cards and the map
is the honest way to say it. Without it those lists marked nothing at all.

**A subject is one tag, not one role.** Only `isotope` and `activity` expand,
because each really is one subject spread over several tags: all three
substitutions are the isotope card's subject, and Selection Rules is about
both silences, so `ir-inactive` and `raman-inactive` are marked alike.
`structure` must never expand: it holds `fundamental`, `overtone`,
`degenerated`, `rotational-branches` and `combination` at once, and the
Combination card briefly marked all five.

**A phenomenon list groups by what the phenomenon is about**, not one row per
band: the isotope card by substitution, the degeneracy card by degenerate mode
with everything built on it or labelled from it folded in, the selection-rules
list by molecule. Branch families are always one row, with the letters in ΔJ
order and counted rather than repeated (`S ×10`, not ten S's), and rows run low
to high in wavenumber.

**Above that sits the chart's own grouping**, by band group, in the order the
`lanes` table gives and with the group's colour down the side of each block.
There is one order for the families in the atlas and it is the chart's, so a
reader who knows where formate sits finds it in the same place in a list. A
list holding one family is left flat: a heading that never changes is not a
heading. `groupLabel` / `groupColor` / `groupRank` in `lib/labels.ts` are
installed from the dataset alongside the species and surfaces.

**An entry is one transition, and the each key must be unique by
construction.** Two entries can legitimately resolve to the same bands, since
a branched transition is reached once per labelled line: CD₄'s bend arrived
five times over, as five identical entries with five identical keys. A
duplicate key is not a dropped row, it throws and leaves the box rendered as
its header and nothing else, and only the dev build checks for it, so the
production build hides the fault. Fold to one entry per transition **and** key
by position as well as content.

**An umbrella tag is a legend switch, not a band label.** `infrared` over the
seven sampling geometries, `raman` over the scattering ones, `isotope` over the
three substitutions: each is one click instead of seven on the legend, and on a
band it is a second chip saying more vaguely what the specific one already
said. So the umbrella stays on the band's real tag list, which is what the
legend counts and what hiding a chip filters against, and `getBandChipTags`
in `chart.ts` drops it from what is drawn. The one exception is a technique
umbrella a paper actually named: a claim that says nothing finer than "Raman"
has named its technique, and that chip is a label like any other. Claims never
carry the family at all (`tag_techniques` in `derive.py` writes the value
only).

**Anything that MATCHES a tag must use the full list, not the chips.** The
legend's hover highlight, the hide filter and the isolate all ask "does this
band carry this tag", and an umbrella is exactly the tag that is on the band
but not drawn on it. Matching on the chips silently breaks the chips whose
whole purpose is to select a family at once.

Tag pills are coloured per tag in `TAG_STYLES`, sparingly, and only where the
tag deserves to stand out; anything without an entry falls back to the neutral
grey pill. The one exception is the caveat role, which is red for being a
caveat rather than for what the individual tag means: a warning has to read as
one at a glance.

**Data flow:** `bands.jsonc` → `build.py` → `docs/data/bands.json` → loaded by frontend at runtime → Observable Plot chart. `vibrations.jsonc` follows the same path to `docs/data/vibrations.json`, validated against the *already-loaded* `bands.jsonc` dataset (see `validate_vibrations` in `loader.py`) so the two never drift apart silently.

## 3D molecules (vibration animations)

The gas-phase molecules on the Normal modes page and in the band cards' mini
cards are drawn from real 3D data, not hand-placed points:

- **Source.** NIST CCCBDB (SRD 101), B3LYP/aug-cc-pVTZ geometry and harmonic
  normal modes, copied verbatim into `data/molecules3d/cccbdb/<formula>.json`
  with the retrieval date. Diatomics: CCCBDB experimental r_e
  (`diatomics.json`, with CCCBDB's own source key per value); their stretch
  vector comes from the masses (centre of mass fixed).
- **Config.** `data/molecules3d.jsonc` orients each molecule (`frame`,
  `view`) and maps each `VibrationMode.id` to a CCCBDB mode index. Its
  preamble documents the conventions and how to add a molecule.
- **Build.** `python src/ir_bands/molecules3d.py` (stdlib only; build.py
  calls it too) writes `docs/data/molecules3d.json` and prints the mapping
  with calculated vs listed wavenumbers. It refuses a symmetry mismatch
  and lists unmapped gas-phase modes.
- **Frontend.** `lib/molecule3d.ts` does one frame: orthographic
  projection, depth cue normalised by the molecule's reach, painter order
  (each bond drawn just before its nearer atom), bonds starting at the far
  atom's 3D surface and ending under the near atom, element symbol drawn
  with its atom. `MoleculeViewer3D.svelte` animates (same period and
  amplitude as the old viewer; amplitude capped at a fifth of the shortest
  bond) and, on the Normal modes page, turns on drag (double-click
  resets). `MoleculeView.svelte` chooses between it and the hand-drawn
  `MoleculeViewer`.
- **Same rules as phd_ui.structure**, re-implemented here on purpose:
  IR-bands does not depend on phd_ui.
- **Motion is linear** along the normal-mode vector, as the harmonic
  picture is, so bends stretch bonds slightly at the turning points.
  Degenerate modes draw one component, chosen in the config.
- **Adsorbed species** (formate, carbonate, bicarbonate, methoxy, CO on
  sites) are built by `src/ir_bands/adsorbates.py` from bond lengths and
  angles in the config, each with its literature source in a comment, or
  marked ASSUMED where none was found. Their modes are the old hand-drawn
  animations translated into per-atom operations (along/across a bond,
  toward an atom, a fixed direction, or a rotation about a pivot), so they
  follow the real geometry. The viewer draws a surface slab and dotted
  surface bonds, and on drag turns them about the surface normal only.
  `moleculeGeometry.ts` is now the fallback and the original of those
  motions.
- **Default view is straight from the front** (adsorbates and CO₂; only
  methanol, CH₄ and NH₃ are turned, because face-on some H would hide behind
  C or N). Motion toward the viewer also scales the atom, up to ±35% at full
  travel, the same cue the hand-drawn diagrams used for out-of-plane motion.

## Editing the JSONC data files

`data/bands.jsonc` and `data/vibrations.jsonc` both open with a commented schema preamble documenting every key. **Keep it in sync**: whenever a key is added, removed, renamed, or its meaning changes — in `schema.py`, `loader.py`, or the JSONC file itself — update that file's preamble in the same change. A stale preamble is actively misleading, worse than no preamble at all.

## Design system

`frontend/src/lib/tokens.ts` is the single source of truth for every color, font
size, font weight, radius, shadow, chart dimension and editorial limit.
`installTokens()` (called from `main.ts`) injects them into `:root` as CSS
custom properties before anything renders, and `StyleGuidePage.svelte` renders
itself out of the same objects, so the guide cannot drift from the app.

Rules when touching the frontend:

- **Never hard-code a color, font size or font weight in a component.** Use
  `var(--token)` in CSS, or import `C` / `TAG_STYLES` / `CHART_LAYOUT` from
  `tokens.ts` where a value has to reach JavaScript (SVG presentation
  attributes cannot read CSS variables).
- **Headers are written in Title Case**: card titles, part and row headings,
  box headings and the titles inside diagrams capitalise every major word
  and keep articles and short prepositions small (`Band Patterns`,
  `More Bands than Modes`, `Where the Lines Sit`). Formula, symbol and unit
  case is never touched (`CO₂`, `ν₁`, `kT`). `lib/titleCase.ts` applies the
  rule where a header is rendered from text written for another purpose.
- **Fractions**: in a Knowledge formula box, a slash with spaces round it
  (`hc / λ`) is set as a stacked fraction by `FormulaLine.svelte`; a slash
  without spaces (`kJ/mol`, `log(1/R)`) stays on the line. Running text keeps
  the one-line form.
- **Axis labels** in charts and diagrams read `quantity / unit`
  (`wavenumber / cm⁻¹`, `speed / m s⁻¹`, `absorbance / –` for a dimensionless
  one); running text says "in cm⁻¹" instead.
- Text styling goes through **type roles**: `--t-<role>-size`, `-weight`,
  `-color`, `-ff`, `-lh`, `-ls`, `-tt`, `-fs`. Add a role to `TYPE_GROUPS`
  rather than inventing a one-off size.
- New tokens are added in `tokens.ts` **with a `usage` note**; that note is the
  text shown next to the swatch on the style guide page.
- Group colors are the deliberate exception: they belong to the dataset and
  stay in `data/bands.jsonc`. Element (CPK) colors stay in `elementColors.ts`,
  since they follow chemistry convention.
- The style guide is reachable from the Impressum page (`page = 'styleguide'`);
  it has no permanent sidebar entry. While it is open, the sidebar shows its
  table of contents, built from the `SECTIONS` array the page exports from its
  `<script context="module">` block; the page's own scroll spy reports the
  active section back to `App.svelte`, which hands it to `TocNav`. Adding a section means adding an entry
  there plus a matching `data-sg-section` anchor.
- The guide is laid out in three parts (general, band chart, content rules),
  each a stack of "spreads": explanation left, the artefact being explained
  right, the visual sticky where one spans several subsections. A spread never
  crosses a part boundary, so the cut between parts stays clean.

**To do (noted 2026-10-21): typography.** `FONTS` in `tokens.ts` is still the
system stack (system-ui, ui-monospace, Cambria Math). Consider switching to the
families used everywhere else (phd_ui's figures, the Box 2 control GUI):
**Source Sans 3** for all text, **Source Serif 4** for formulas (the role the
maths face plays now), and **Source Code Pro** for wavenumbers, ids and code,
all three open (OFL) and bundled as web fonts so no CDN is needed. Check after
the switch: the half-pixel sizes of the tooltip roles, line heights, and the
first-measure-after-web-font layout note further down. Not decided yet.

### The shell adapts, the chart does not

The shell measures itself and stamps the step on the document element:
`<html data-w="compact|mid|wide">`, plus `data-narrow` for anything that is not
`wide`. The thresholds and the reasoning are `WIDTH_CLASSES` in `tokens.ts`.

- **Key a responsive rule off `data-w` / `data-narrow`, never off
  `@media (max-width: …)`.** A media query asks the viewport; the question a
  layout actually has is how much room the content was given. The two part
  company the moment anything scales the shell, and then the layout stays wide
  while the content is narrow.
- **The scroll model does not change with the width.** The header stays put and
  `.main-area` scrolls internally at every size, because Knowledge, Dataset and
  both guides hang their sidebar scroll spy off that element.
- Below `wide` the sidebar becomes an overlay drawer (absolute inside
  `.page-body`, so it starts under the header) and the band chart is
  **withheld**, not reflowed: `ChartTooNarrow.svelte` stands in for it, with a
  "Show it anyway" that hands over the real chart in a horizontal scroller.
  Everything else in the atlas is expected to read in one column.
- A touch target is at least 24px (WCAG 2.2 SC 2.5.8) and 44px where a thumb
  is the likely pointer.

A page's own collapse (a two-column spread going to one, a card grid dropping
to 2-up) is not a shell step and does not use `data-w`. It asks the content box
instead: `.main-area` is a named container (`container-name: content`) and the
page writes `@container content (max-width: N)`. The band chart's `.plot-area`
is deliberately not a container, being the one place whose flex and overflow
behaviour is worth not perturbing.

### The sidebar, open and collapsed

One menu, `NAV` in `App.svelte`, rendered twice: as words while the sidebar is
open, as symbols on the 36px rail while it is collapsed. The rail is legible
only because the reader has already met those symbols on the home page cards,
so both draw `Icon.svelte` and neither keeps a copy of the paths.

- **The heavy rule is a boundary, not a divider.** Above it the atlas (the same
  six entries on every page), below it whatever this page offers. It is 2px of
  `--line-slate-strong` against the 1px `--line-soft` that separates one
  control from the next, and the rail draws the same cut so it reads the same
  way collapsed. It stays even where the page has no controls.
- **A rail button says its name on hover**, as a flyout: the title first, then
  the options where it has any. A destination has only the title; a control has
  the title and its options under it.
- **The rail carries the chart's controls in miniature**, in the order the open
  sidebar puts them: which selection rule is drawn (`IR` / `R`, a toggle, not a
  menu), Appearance, X axis, Techniques, State, Elements (the compact periodic
  table), Band States (a
  button each, with a symbol of its own in `Icon.svelte`: a reflected beam, a
  drop on a surface, a periodic-table cell), and Group filter. Each is the
  minimal form of the full control: the group filter offers the sets and not
  the per-group toggles, Techniques offers the family and the calculations
  but not each geometry, and the axis offers the quantity and the two switches
  but neither the unit (every quantity opens in the unit it is usually drawn
  in) nor the shift zero (a number to type).
- **A chart section's heading is its disclosure, with no arrow**
  (`SectionHead.svelte`): Appearance, X Axis, Techniques, Phases, Band States
  and Group Filter. Open, the heading is in full ink; closed, it steps back to
  a lighter one, and a short summary of the setting sits at its right ("group",
  "cm⁻¹", "11 / 11"), so a closed section still says what it is set to. The
  open states live in `lib/state/chart.ts`, so a section stays as it was left across
  pages. Inside a section, a group (IR, Raman, Form, Medium) opens with its own
  small caret.
- **The boundary rule is grey (`--line-boundary`), never blue.** Blue in the
  sidebar means "you are here", and nothing else may borrow it.

### Presentation mode

The atlas on a screen at the front of a room, specified in `PRESENTATION`
(`tokens.ts`) and rendered on the style guide. One CSS `zoom` on `.app-root`
plus a short list of subtractions. Reached three ways, all the same state:
`Shift+P`, `?present=1` (or `?present=1.75` to name the scale), and the Present
button that fades in when the header is hovered. `+` / `−` step the scale,
`Escape` or `Shift+P` leaves.

- **Zoom, not a second stylesheet.** Zoom reflows, where a `transform` would
  only paint bigger, and it reaches the font sizes still written as literal px
  in components. It composes with the width steps for nothing: the shell
  measures itself from inside the zoom, so 1.75× on a 1920px projector reports
  a `mid` shell and lays out for the room it actually has.
- **Adding a subtraction means adding it to `PRESENTATION.subtractions`** with
  the reason it is noise from the back of a room, in the same change as the
  CSS. Subtract what cannot be read at that distance, not what the presenter
  happens not to be pointing at.
- **The chart is exempt from the narrow-shell block while presenting.**
  Magnifying narrows the shell in its own pixels, so a presenter would
  otherwise have the chart taken away at the moment they meant to show it. The
  block was always about a phone-sized touch screen, not about the number.
- **Viewport pixels and shell pixels differ by the scale while the mode is on.**
  `lib/zoom.ts` converts between them. Two things do pixel arithmetic against
  the viewport, the band chart and `lib/floating.ts` (which places every
  sidebar dropdown and the laser menu in a fixed layer from the field's rect),
  and both take anything arriving from the browser (`clientX`, a bounding
  rect, `window.innerHeight`) into shell space before comparing it with or
  writing it back as a length. A new `position: fixed` element placed from a
  rect must do the same, or it opens off screen while presenting: that is how
  the laser list came to be unreachable, leaving only typing.

### Editorial limits

- `description` on a band: **at most 120 words**, and shorter is better. There is no minimum: say what is general about the band and stop.
- `note` on a band reference: **at most 150 words**.

`build.py` counts words (HTML stripped) and prints a warning per over-long
entry; it never fails the build. The numbers live in `DESCRIPTION_MAX_WORDS` /
`REFERENCE_NOTE_MAX_WORDS` in `schema.py` and in `CONTENT_LIMITS` in
`tokens.ts`. Change one, change the other.

### Notation: Unicode, not markup

Text in the data files is written with **real Unicode characters**: `CO₂`,
`cm⁻¹`, `Cu²⁺`, `¹³CO`, `κ²-HCOO*`, `νₐₛ(OCO)`, `μ₂`. Never `<sub>`/`<sup>`,
never `<em>`/`<strong>`, never HTML entities, never LaTeX, never bare `CO2`.

The reason is that the same string is rendered two ways: the chart tooltip is
plain text and runs fields through `htmlToUnicode()` (in
`frontend/src/lib/notation.ts`), which converts sub/sup tags and **strips
everything else**, while `ReferencesPage.svelte` and `ModeDetailPanel.svelte`
render the same fields with `{@html}`. Markup therefore reads differently in
two places; Unicode survives both.

**The exception in the data**: `topologies[].point_group` and
`modes[].symmetry` in `data/vibrations.jsonc` carry literal `<sub>`/`<sup>`
tags, because point-group and Mulliken labels need letter subscripts (g, u, v,
d) that Unicode has no characters for. So does a band's own `symmetry` in
`bands.jsonc`, the same label, derived from those modes or authored where no
mode carries it (a lattice phonon). Those three fields, and nothing else in the
data. The two in vibrations.jsonc are listed in `MARKUP_EXEMPT_VIBRATION_FIELDS`
in `schema.py`; the band field is simply not among the fields the markup
check reads.

**Symmetry is a band property, derived where it can be.** `derive_band_symmetry`
in `derive.py` fills `band.symmetry` from the band's own `vibration_modes`
(only those valid for its topology) where they agree on one label, and runs
before the modes are back-filled onto overtones, combinations and
isotopologues, none of which inherits it: an overtone transforms as a product,
and a substitution can lower the point group. An authored value wins and a
disagreement is warned about. The band card shows it after the mode line,
with `{@html}`.

**The exception in the frontend**: the `lines` of a Knowledge formula box
(`Formula` in `lib/fundamentals.ts`, also used by `lib/phenomena.ts`) are
**LaTeX**, typeset by KaTeX in `components/knowledge/FormulaLine.svelte`,
because a radical has to span its argument and a fraction has to stack.
Nothing else in the frontend is: a box's `label` and `note` are prose, and so
is every paragraph. The slant carries meaning and the rule is fixed, stated
for readers by the **Mathematical Notation** card:

- a quantity symbol and a running index stay italic: `E`, `\nu`, `m_i`, `E(J)`
- an index that names a thing is upright: `\mu_\mathrm{ind}`, `R_\mathrm{catalyst}`
- a unit is upright, through `\unit{cm^{-1}}` or `\qty{2349}{cm^{-1}}`
- a chemical formula goes through mhchem: `\ce{CO2}`
- a named operator uses its own command: `\log`, `\exp`, `\ln`
- a word or a phrase goes in `\text{…}`

`\unit` and `\qty` are defined in `FormulaLine` under siunitx's names, since
KaTeX has no siunitx; they take the unit written out, not `\per\centi\metre`.

**Symmetry species follow the 1955 report's axes, with one exception.** A
planar C₂ᵥ species lies in the yz plane, x perpendicular to it (Mulliken 1955,
REC. 5a), so its in-plane antisymmetric modes are B₂ and its out-of-plane ones
B₁ (water, carbonate, geminal CO), as in Nakamoto. Herzberg and Cotton put the
molecule in xz and swap the two. Formate keeps Ito and Bernstein's labels,
which follow Herzberg (in-plane B₁), because the formate literature numbers
its modes their way. The Mulliken Symmetry card says so;
change both together. Herzberg numbers follow the species order, then falling
wavenumber, so a corrected species can renumber its neighbours.

**Naming a mode**: a band's `short` names the motion, never a rank or a
database code. `ν` stretch, `δ` bend, `ρ` rock, `γ` out of plane, `τ` torsion,
`θ` pure rotation (nothing vibrates; the molecule only turns faster). That last
one is the atlas's own choice, not a convention: the standard set is entirely
vibrational and every obvious candidate is taken, ρ by rocking, ω by wagging,
τ by twisting, so `θ` was picked as the angle a rigid rotor turns through, and
it collides with none of the branch letters O/P/Q/R/S. The literature writes
this `rot-H₂` instead (Kojima and Nguyen do), which is worth knowing when
reading a source,
with `ₛ` / `ₐₛ`; then the moving atoms in brackets, then the species with a
trailing `*` when adsorbed, then the rotational branch: `νₐₛ(OCO) HCOO*`,
`ν(CO) MeOH (Q)`, `νₛ+δ(OCO) CO₂ (P)`. Where the binding geometry is what
distinguishes the band, it replaces the species: `ν(CO) linear (μ₁)`. Where a
molecule has two modes of one kind, name what separates them: methanol's two
symmetric-species methyl stretches are `ν(CH) in-plane MeOH` and
`νₛ(CH₃) MeOH`, because one rides on the hydrogen in the C-O-H plane and the
other on the out-of-plane pair. Borrow the spectroscopist index only where the
two motions genuinely share a description, and never an invented letter. One
notation per species, and
`11101←00001` or `q₁₂` belongs in the note, not the label. The full rule is the
Naming a band section of `lib/sourceGuide.ts`.

**Underscores**: an underscore in text is a subscript nobody typed. Write the
character (`ν_as` → `νₐₛ`, `V_O` → `Vₒ`, `H_2O` → `H₂O`); where the subscript is
a letter Unicode has none for, parenthesise instead (`A_HF/A_LF` → `A(HF)/A(LF)`,
`TOF_MeOH` → `TOF(MeOH)`). The only underscores that belong in text are machine
identifiers: band ids, group keys, enum values, field names. Prose may name one
verbatim.

`build.py` warns when markup turns up in a band's `short`, `description`,
`species` or a reference `note`, and when an underscored word in any of those
(or in a reference `site`) is not a known identifier. The underscore warning
carries the corrected spelling.

## Pages

Four destinations, plus the Impressum and the two guides behind it (style
guide, source guide):

- **Knowledge** (green): what the spectra mean, as cards that open in place.
  Three parts of fundamentals (Molecular Motion: Normal Modes as the
  collection, then Vibration, Rotation and Translation Modes, and Frustrated
  Motion on a line of its own via `continues`; Light–Matter Interaction,
  which opens with the Electromagnetic Spectrum card;
  Spectroscopy, whose Spectral Units and Spectral Representations cards are
  the two axes of a spectrum, each diagram lighting its own axis), then Band patterns, one card per phenomenon (Selection rules
  sits in the "fewer" row, as a fundamentals card with `section: 'fewer'`),
  and the "moved" row ends with the two halves of a coverage effect:
  **Coverage Shift**, the chemical change in the bond as neighbouring sites
  compete for back-donation, and **Vibrational Coupling**, the through-space
  coupling of neighbouring transition dipoles that moves the observed band
  without moving the underlying frequency. The two link to each other, and
  isotope dilution, which separates them, is what the `mioirs` technique
  value is for. The page states at the top which three works most of it
  rests on (`PAGE_SOURCES` in `KnowledgePage.svelte`, kept in step with
  `SOURCES` in `lib/cite.ts`),
  then Notation, one card per notation the atlas uses. Cards planned but not
  written are listed at the end ("Still to come") from `PLANNED` in
  `lib/fundamentals.ts`; move an entry out of it when its card is written. The phenomenon explanations in
  `lib/phenomena.ts` are **deliberately empty for now** (Rotational branches is
  the first written out, as a `body`), while the "in the
  atlas" box under each is resolved live from the link fields, so every card
  already points at real bands and the papers behind them. Fill in `what` and
  `spotting` to finish a card. In the sidebar a part heading scrolls to the
  part; a card name scrolls to that card and opens it. The sidebar marks two
  different things and marks them differently: the filled highlight follows
  the scroll spy (`active`, where the reader is), while an unfilled box marks
  the card that is open (`opened`, from the page's `opened` event). They are
  usually the same card, and then the box simply frames the highlight.

  **A closed card is always the same three parts**, in this order and at one
  size (`CARD_LAYOUT`), so a row of them lines up: the diagram bled to the
  card's edges (`.card-visual`, the diagram's small 220 × 100 layout, playing
  on hover), then `.card-title` with the `wip` chip where the card is
  unfinished, `.card-desc` as a two- to five-line teaser, and `.card-cta`, the
  arrow at the foot. A longer teaser grows the card rather than clipping, and
  **the row equalises to its own tallest card, row by row** (`equalizeCards`),
  with `CARD_LAYOUT.height` as the floor. Two rows are independent: one height
  for the whole page would let the two longest teasers on it make every other
  card a fifth taller than its content. The grouping reads `offsetTop` /
  `offsetHeight` and never a bounding rect, because a card carries a hover lift
  and a FLIP glide, and a rect reports where a card is being animated to rather
  than where the layout put it.

  **An opened card has two required sections and is otherwise free**
  (`KnowledgePage.svelte`, the `.kn-sec` classes). Only these two, and only
  their place is fixed:

  - `.kn-related` — where the card leads, as blocks linking to other cards.
    Second from last.
  - `.card-refs` — the references, behind a divider. Always last.

  Everything above them is whatever the card needs, in whatever order reads
  best: a flow of prose and floats, a full-width list, a three-column
  comparison, a table before any prose. The usual opening is a two-column
  flow (`.kn-flow`: the diagram floated left, the prose running past it, and
  closed, the wrapper is `display: contents` so the card stacks as it always
  did), but that is a habit rather than a rule.

  **Measure a float only after it has stopped growing.** `tidyWrap` clears a
  paragraph that a float edge would cut into a stub, and the clear is sticky.
  A callout's height is not known on the frame the card opens: KaTeX typesets
  after layout and the web font lands later still, so a first measurement sees
  a box a third of its final height, finds the edge one line into the
  paragraph below, and pushes it down for good. That is where the white holes
  beside the callouts came from. `floatTidy` therefore re-runs on
  `document.fonts.ready` and on a `ResizeObserver` over the floats themselves.
  Watching the floats is safe where watching the paragraphs would not be:
  clearing a paragraph moves a box but never resizes one, so the observer
  cannot be woken by its own effect.

  **Where a card uses the flow, it is a flow and not a grid.** The diagram
  and every callout `float: left; clear: left` into a column of their own,
  and the prose runs past them and takes the full width the moment the floats
  run out. That is deliberate, and it is why floats rather than grid or
  columns:

  - **No holes.** A short callout beside a long paragraph, or a long tail of
    prose after the last callout, both close up by themselves. A grid row
    would hold the gap open.
  - **It collapses correctly.** Under 860px the floats are turned off and
    every box is back inline exactly where it was authored, which is the
    order a phone wants. Nothing is measured, so there is nothing to
    recompute.

  Placement is a guideline rather than a law: a float should sit **near the
  text that calls it**, and running a little ahead of its paragraph is fine,
  the way a figure in a paper often arrives before the sentence pointing at
  it. What to avoid is a float stranded far from what it illustrates.

  **A callout goes wherever the card wants it**: a column beside the prose in
  the flow, the full width with `wide` on its `Formula` (which is what a
  callout that is really a table, or whose lines are too long for half a
  card, should do), a section of its own, or several sharing a section with
  the prose that needs them. **Keep the collapse property when adding
  anything.**

  **Where a citation marker goes** (stated in full at the top of
  `lib/fundamentals.ts`): on the sentence it supports while the source or
  the locator keeps changing; once, at the end of the paragraph, where the
  whole paragraph rests on one source at one locator; never on the first
  sentence alone with the rest of that source's material left bare. An
  unmarked sentence is the author's own reasoning or a cross-reference.

  **The diagrams are technical drawings, and the hierarchy is saturation
  before weight.** Every stroke sits in one narrow band (about 0.6-2px), so
  what separates a guideline from a bond is how strongly it is inked. The
  ladder, faintest first: construction (`--ink-025`, 1px dashed: a plane, a
  guideline, an axis) → rule (`--line-faint`) → dimension (`--ink-050`, 1px
  capped) → structure (`--line-slate-strong`, 1px: a drawn axis or baseline)
  → content (`--ink-slate-400`, 2px bond, 0.6px atom outline) → subject
  (`--brand-700`, `--diagram-photon`, `--accent-green-fg`, 1.3-2px), of which
  there is at most one per plate. Reach for a lighter colour before a thinner
  line and never for a thicker one. Labels are one family at one size
  (`--t-code-ff` at `--t-code-size`, never below `--t-diagram-note-size`) with
  four fills: `--ink-050` faint, `--ink-slate-500` plain, `--ink-slate-900`
  strong, and strong plus `--t-label-weight` where the label names the
  subject. A spectrum is drawn as an absorption: baseline near the top, band
  hanging down. The drawn and revised cards to match are all of Molecular
  Motion, Light-Matter Interaction except the Lambert-Beer Law, and
  Spectroscopy through Selection Rules; a `wip` card is not a model. The full
  version is the **Drawing molecules & atoms** section of the style guide.

  A diagram that does not animate is listed in `STATIC_CARD` / `STATIC_OPEN`
  in `KnowledgePage.svelte`, which stops the hover and strikes the "hover"
  hint through, rather than promising motion the diagram does not have.

  A part and the lines it continues onto (`continues`) share **one** flex
  container, `GROUPS` in the module script: while nothing is open a spacer
  puts the line break back, and once a card opens the spacer goes and the
  remaining cards pack up to a full row instead of leaving a continuation
  line stranded alone underneath.
- **Band chart** (blue) — the spectral map.
- **References** (amber) — the literature.
- **Dataset** (red) — everything the atlas holds *and* how it is put together,
  in two views chosen from the sidebar: **Structure** (entity map, entities,
  relations, band-to-band links, what nothing checks yet) and **Contents**
  (vibration modes, species, surfaces, technique, tags, references).
  Vibration modes used to be a top-level page; a molecule's modes are one of the
  things the dataset holds, so that view is embedded there now, and the chart
  tooltip's jump-to-mode opens Dataset → Contents.

## Data model page

`frontend/src/lib/dataModel.ts` is to the data what `tokens.ts` is to the
design: a written-down specification of every entity (Band, Claim,
Reference, Site, Species, Tag, Molecule, VibrationMode, …), how they link and
with what cardinality, which links are enforced and which only hold because
two strings match. `DataModelPage.svelte` renders itself out of it, plus an
`analyse()` pass over the shipped JSON, so every count, every distinct site and
every unmatched species on the page is the real current state rather than a
snapshot somebody has to remember to update.

Rules:

- **Change a field in `schema.py` or `types.ts`, change it in `dataModel.ts`
  too**, the same obligation as the JSONC preambles. A stale entity spec is
  worse than none.
- Entity `status` is the page's spine: `record` (own file, key validated),
  `lookup`, `inline`, `enum`, `string` (nothing validates it), `derived`. Two
  bare strings are left in the model: Author and Atoms.
- A relation can be `weak` (nothing enforces it) or `derived` (nobody authors
  it, so it cannot drift). Band/Region and Species/Group are derived; do not
  add an authored copy of either.
- The page is reached from the Impressum (`page = 'datamodel'`), like the style
  guide, and shows its own table of contents in the sidebar from the `SECTIONS`
  array it exports.
- The inventories read the real tables rather than guessing: a site's kind
  comes from its record, and the "via parts" column counts the claims that
  reach a surface only through a coarser one's `parts` list.

## Key design decisions

**Schema (`schema.py`):** `Band` objects are the single source of truth. The loader always returns `Band` instances; nothing downstream touches raw dicts. `Band.lane` and `Band.sub_lane` are computed fields set in-place by the layout step.

**Lanes and sets (`bands.jsonc`):** `lanes` is the chart's row order, each entry
naming the groups that share a row; it replaced a per-band `pair` integer that
said the same thing 92 times and left the order falling out of the numbering.

**Sets (`bands.jsonc` → `sets`):** a named selection of groups, e.g.
`co2_hydrogenation` (everything except the generic carbonyl and hydroxyl
families). Which families belong to one question is an editorial judgement
about the dataset, the same kind of statement as a group's colour, so it lives
in the data. Nothing points at a set: it is a view over the groups that drives
the chart's filter. "All groups" is built into the filter rather than authored,
and a hand-picked selection that matches no set shows as "Custom". The chart
opens on `DEFAULT_SET` in `lib/state/chart.ts`. A set may also carry `phases`: while it
is the active selection, only bands of those phases show (a band with no phase
applies to both forms and stays). `fluids` (Gases + Fluids) uses it to
drop the adsorbed bands that share a group with the free molecule, and
`adsorbed` (Adsorbed & surface species) is its mirror: every group that carries
an adsorbed or surface band at all, restricted to those two phases, so the
free-molecule families drop out and a phase-less band (true of both forms)
stays in both sets.

**Lane layout (`layout.py`):** Two-level layout. `assign_lanes()` is a lookup, not a packing problem: it reads the `lanes` table in `bands.jsonc` (the chart's rows, in order, each naming the groups that share it) and gives every band the index of its group's row. Every group must sit in exactly one lane; `build.py` fails otherwise. `assign_sub_lanes()` then staggers overlapping bands within a lane into five sub-lanes (0, +1, −1, +2, −2), placing each `branch_group` as one unit so the branches of a transition share a sub-lane. The one exception is a family whose ΔJ = ±1 and ±2 branches actually run over each other, as methane's Raman bands do: only then is it split, and only on that boundary. Units that still do not fit fall back to the centre line and are logged. Treat that log line as a signal about the data rather than about the layout: it usually means one mode has been split into more bands than it needs.

**A band's detail: one card, two hosts** (`BandCard.svelte`). A hover floats it
beside the pointer, quiet: name, range, tags, the mode diagrams beside it, and
the bare citations. A click puts the same card in the sidebar right of the
chart, with the mode diagrams in its header, the band's own description and
every reference with its note.

`BandCard` is one component on purpose, with `full` saying how much of it to
show. The card is the densest thing in the atlas and the two readings differ
only in how much is drawn, so two implementations would drift within a month.
What differs is the box around it, which is the host's business.

**The sidebar is a sibling of the plot *and* the legend** (`.chart-row` in
`ChartView.svelte`), not a child of the chart's scroller. That is what keeps the
plot's vertical scrollbar on the plot, to the sidebar's left, and lets the
column run the full height of the page rather than scrolling away with the
lanes. `fill` on the card then gives the leftover height to the reference
list, which is the one part that scrolls: the identity, the tags and the
description stay put, and the hint line sits directly after the last
reference rather than pinned to the floor.

**The sidebar takes three steps, in order: which claims count, what a band
with none left does, which chemistry is on screen.**

- **Techniques, Phases and Elements** decide which claims count, as one
  `ClaimFilter` (`lib/claimFilter.ts`) drawn by one component,
  `ClaimFilterPanel.svelte`. The band chart and the References page each keep
  their own filter and bind it to the same panel, so the two look and behave
  alike without narrowing each other. Every part is a set of the *excluded*,
  so a value the filter does not list is never dropped and nothing is
  excluded by default. `claimExcluded` is the one place that decides whether
  a claim passes; the chart's `refOff` adds `'unknown'` for a claim with no
  technique, and the References page drops what `claimExcluded` rejects
  (keeping untyped claims, a gap rather than a measurement switched off).
  - **Techniques**: both families in both views, each under a family switch,
    then `computational`. A technique that refines another (`TECHNIQUE_PARENT`:
    ATR-SEIRAS under ATR, PM-IRRAS under IRRAS) sits indented under it, and
    switching or isolating the parent takes the refinement along, in the
    sidebar and from the legend chip alike. The claim keeps its own value. The
    IR | Raman switch picks the selection rule (the hollow bands), not the
    evidence, and calculations count by default.
  - **Phases**: **Form** (free, dissolved, adsorbed, surface group, lattice)
    and **Medium** (vacuum, gas, liquid, supercritical, matrix), each with a
    "not recorded" row. Leaving only Adsorbed and Liquid on is the
    electrochemistry. Greyed claims show `off: 'excluded-phase'`.
  - **Elements**: element rows grouped by category, read in one of two scopes,
    **in site** (`site_elements`) or **in specimen** (`specimen_elements`). A
    claim names several elements, so the part has two sets: a click excludes
    every claim containing that element, and a double-click fills
    `onlyElements`, keeping only claims that contain it; with an only-set
    standing a click edits that set instead. A claim naming no surface is the
    "No surface named" row. Greyed claims show `off: 'excluded-element'`.
  A click switches one row (or group), a double-click counts only that, a
  second double-click counts everything again, the same gesture as isolating a
  legend tag; the row tooltips say what each item is, in one sentence. A claim
  greyed by any part moves a band into the unreferenced state exactly as an
  excluded technique does.
- **Band States** decides what an inactive band and an unreferenced band do,
  each as one three-way choice (`BandStateMode`: `look`, `plain`, `hidden`).
  It replaced a look pill under Appearance plus a filter pill under Enable &
  Disable for each condition, which said one thing twice and could contradict
  itself. Unreferenced is `isReferenced` against the same excluded set the
  card greys with, so switching off the only technique a band was measured
  with moves it into that state. Both default to their look.
- **The legend's technique and state chips are the Techniques and Phases
  sections by another way in**, not band filters: a click stops those claims
  counting, a technique umbrella switches its family, a double-click counts
  only that one. The phase-role tags that are not states (`undissociated`,
  `frustrated-mode`) stay ordinary band filters. This is the one
  exception to
  "anything that matches a tag uses the full list": the hover highlight still
  matches the tag, but hiding no longer does.

**Two kinds of object, two blocks of sidebar.** A **band** is what vibrates
(its species, its species family, its mode); a **claim** is one paper's
evidence for it (its specimen, technique, species state). The chart sidebar
keeps them in two blocks between heavy rules, with no block headings (small
headings read as noise): Techniques, **Species State** and **Specimen** decide
which claims count and grey single claims; Band States and **Species Families**
decide which bands are drawn. They meet only in the unreferenced state. Every
section header carries a hover text (`hint` on `SectionHead`) saying what it
describes and what it changes, and Species State and Specimen say outright
that one is about the molecule and the other about the solid. The old names
are gone on purpose: "Phases" (phase also means an XRD phase), "Surfaces",
"Group filter".

**Filter counts follow the selection.** Every filter row reads
**shown / total**: how many of the bands drawn now (on References, claims
listed now) have a counted claim with that value, against how many have one at
all. An excluded technique reads 0 / n; narrowing anything else lowers the
first number. The IR and Raman family rows count the same way (`family` in
`FilterCounts`). The
Dataset page opens its Structure view with a **Terms** card setting the words
side by side.

**Species lanes above, specimen lanes below.** A group carries `of: species`
(the default, a hydride included) or `of: specimen` (the solid itself:
Support OH, Oxide). `build.py` fails on a lanes table that puts a specimen lane
above a species lane or mixes the two in one lane, and the chart draws a dashed
rule with SPECIES / SPECIMEN between the blocks (`buildChart` in `chart.ts`).
Oxide Raman bands, when they arrive, go below that rule.

**The selection, and handing it to the other page.** Each page (band chart,
References) keeps its own selection: its `ClaimFilter`, the bands switched off
by hand, the chart's wavenumber range and a band scope. Single claims switched
off by hand live in the filter (`filter.claims`, off reason `hidden`) because
they decide whether a claim counts exactly as a technique does.
`SelectionPanel.svelte` sits first under the heavy rule on both pages, with a
heavy rule after it: a **Selection** header whose summary is a live count of
what the page shows ("106 bands · 368 claims"), the transfer button under it
(**Collect references** on the chart, **Show bands** on References: two sides
of one coin, in the same place), and, open, the scope, the range and every
hidden band and claim with a restore each.

- Collect references hands over the chart's filter, hidden lists and range,
  and as the band scope the bands the chart draws now (groups, Band States,
  hidden bands, range). Show bands hands back the bands that still have a
  counted claim in the list. Copies, so the pages never narrow each other.
- Hiding: the docked band card has an eye on the band and on each claim, plus
  one per paper where a paper makes several claims on the band
  (`toggleClaims`). The References rows have a claim eye and a band switch;
  switched-off rows stay listed, faint, so they can be switched back.
- There is no IR | Raman switch on References: it would only change a look,
  and whether an inactive band is drawn at all is the chart's Band States,
  which the band scope already carries.

**The chart's range selection** (`BandChart.svelte`): right-click (or **R**)
sets the first limit, the second follows the pointer, left-click places it, a
second right-click cancels, a double right-click clears a placed range, and
Escape cancels or clears. Each limit has a handle in the middle of its dashed
line; the dragged limit is fixed when the drag starts, so it can pass the other
and the two swap on release. Outside the range the plot is greyed. Dragging the
background still pans and double-click still resets the zoom. The range is
kept in cm⁻¹, so it survives a pan, a zoom or a change of unit.

**Surfaces: elements and materials.** The claim filter's third section has two
tabs. **Elements** is `PeriodicPicker.svelte`, the one periodic table of the
atlas (also the Dataset page's and, `compact`, the rail flyout's): click an
element, double-click for only that, the faint numbers left of a row and above
a column for a whole period or group; elements no surface contains are barely
visible. **Materials** lists the composites, single compounds and sites some
claim reaches, in that order, refinements under their parent, searchable. A claim counts against a
material if it reaches it (`claimReach` in `claimFilter.ts`: the records it
names, their parts, and every parent along `refines`), the same routes as the
Dataset page's Total column, so picking Al₂O₃ keeps the claims on γ-Al₂O₃ and
on Ru/Al₂O₃.

**The sidebar section is Appearance, not Color by.** It holds the colour
dimension and the marking of the spectral regions, and only the first of
those is a colour. The dropdown says "Color by group" itself,
since the heading no longer does.

**Spectral regions** (`lib/emSpectrum.ts`, drawn by `layoutRegions` and
`appendRegionBorders` in `chart.ts`, named by the strip in `BandChart.svelte`).
The electromagnetic regions the window runs through, switched on and off as a
whole by the `spectral regions` pill under Appearance.

- **Three parts, one switch.** A tinted strip of names pinned above the plot
  (its bottom rule is the top line of the plot), a dashed line at each border,
  and the tint of the region on either side fading away from that line. The
  plot itself stays white: a wash over the whole height tinted every hollow
  band and said nothing where the window held one region.
- **A name sits halfway between the two ends its cell shows**, whether an end
  is the region's border or only the edge of the plot, in the longest spelling
  that fits (`Mid-Infrared`, `Mid-IR`, `MIR`), or none.
- **Parts wherever they show, whole where one is a sliver.** Each region is
  split into its parts (Far-, Mid-, Near-Infrared) unless one of them shows
  only as a sliver narrower than `EM_REGION_LOOK.minPart`, and then it is
  drawn whole (`Infrared`). The window decides, not the zoom level: at the
  full range the near-infrared is a 50 cm⁻¹ sliver at the edge, so the chart
  reads `Infrared`; pan the sliver out and the parts are back. A region is
  never drawn whole and split at once.
- **The regions are those of what the axis reads.** A plain axis and a shift
  axis in wavenumber or energy read a vibrational energy, so both show the
  infrared regions (mirrored on the anti-Stokes side). Only a shift axis in
  wavelength reads the scattered light itself, and there the regions are that
  light's and move with the laser. Naming the light on an axis that did not
  show it put `Visible` over numbers running from 400 to 4000 cm⁻¹.
- **Cells are cut to the window, borders are not.** A border panned out of the
  plot is still drawn, clipped, as far out as its fade reaches, so the fade
  slides out after the line instead of vanishing with it.
- **The borders are the handbook's** (Wachs and Bañares): 10, 400, 4000 cm⁻¹
  from Ch. 1; 800 and 200 nm from Ch. 11; 380 nm from Ch. 12 (Ch. 11 says
  400, and 380 is the author's pick); 0.1, 5, 200 keV from Ch. 28. The one
  that is not is microwave against radio, 1 GHz, chosen so that EPR stays
  in the microwaves and NMR in the radio waves. Change a border in
  `emSpectrum.ts` and the box on the Electromagnetic Spectrum card with it.

**The mode line is `category (subtype) | branch X | atoms | symmetry`.** The bracket holds
only the subtype, which for a stretch can only be symmetric or asymmetric, so
the branch gets a named slot of its own: appended bare it read as a subtype and
N₂'s Raman stretch announced itself as "stretch S". The letter is on the title
too, through `branchSuffix`, bracketed there; `branchLabel` is the same
spelling without the brackets, for the slot.

**The hovered band is painted last.** The highlight overlay paints its glows
in list order and SVG paints later on top, so the list ends with whatever the
pointer is on. A band shares its lane with its branch siblings and is
staggered into a sub-lane that overlaps them, so painting the active band
first (as it once did) drew every sibling over the top of it: the band you
asked about was the one you could not see.

**Connector rules** (`BandChart.svelte`), all three learned the hard way:

- **Clipped to the plot.** Every arc is drawn inside `clipPath#plot-clip`,
  which is the box from `marginLeft` to the last tick. A connector that leaves
  it is a line over the lane labels. Clipped, not shortened: shortening would
  move endpoints that mean something.
- **An isotopologue link anchors band to band where the child names a branch.**
  CD₄'s δₛ O branch names CH₄'s δₛ O branch, P names P; collapsing the parent
  to its branch group (which is right for fermi and based_on) landed the arc on
  the family's midpoint, a position no band occupies and four times out of five
  not even the right sibling. A child with no branch is the whole transition
  and keeps the family anchor.
- **Its bridge height comes from the lane, not from the two bands**
  (`laneTopY`). Measured off whichever band sat higher, the horizontal hopped
  up and down with the sub-lane stagger as you stepped through a family, as if
  the links differed. They do not.

**The floating card never takes the pointer** (`pointer-events: none`, on it
and on the mode cards beside it). It used to, back when a click pinned it and
its references had to be clickable. With the sidebar holding that job, leaving
it on cost a dead zone the size of the card wherever it happened to sit, which
is always over the bands next to the one being read: they simply could not be
hovered.

**A hover still shows while a band is selected.** The hovered band glows on top
of the selection's highlight, and its quiet card floats as usual, but the arcs
stay the selected band's: they say what the band being *read* is built from,
and a second set chasing the pointer would turn one readable statement into two
competing ones.

**The chart owns the selection; the sidebar only reads it.** The highlight and
the arcs to a band's partners belong to the chart, so it keeps `selected` and
reports it through a `select` event. Closing the sidebar has to clear that
selection (`clearNonce`), or the same band could not be selected again:
clicking it a second time is not a change, so nothing would reopen.

**Once open it stays open.** Dismissing a band leaves the column standing with
a grey line saying nothing is selected, and that line carries the only way to
close it. The chart would otherwise jump a third of its width every time
somebody clicked past a band. There is deliberately no ✕ over the card: a
band's detail is what the column is for, and a close button sitting on it all
day is chrome competing with content.

Why docked at all: a pinned card is 300px of dense text over the neighbouring
lanes, which is exactly where the arcs to a selected band's partners are drawn.
The column leaves those visible, gives the chart a stable width, and stops the
detail moving with the pointer, which is what makes the chart followable from
the back of a room.

**Frontend rendering (`chart.ts`):** `buildChart()` builds a fresh Observable Plot SVG on every reactive update. Color dimension, axis property/unit, enabled groups, and hidden legend categories are all passed in as props; the chart is fully recomputed rather than mutated.

**The sub-lane stagger exists twice.** `layout.py` runs it once over the whole
dataset and stores `sub_lane` in the JSON; `computeSubLanes()` in `chart.ts`
re-runs the same algorithm over only the currently-visible bands, because a
band hidden by a disabled group must not keep holding a slot. The chart renders
from the TypeScript one, so **a change to `layout.py` alone has no visible
effect** and the two must be edited together.

**JSONC (`loader.py`):** Comments are stripped with a hand-rolled regex that correctly skips string literals (so URLs inside strings survive). **BibTeX (`references.py`):** it is read by a minimal hand-rolled parser (`_parse_bibtex_minimal`), and only the fields in `BIB_FIELDS` are kept; `build.py` first cleans `data/references.bib` in place (`clean_bib_file`), so a raw Zotero paste never reaches `docs/`.

## Reading a paper into the atlas

**`frontend/src/lib/sourceGuide.ts` is the procedure. Read it before extracting a
paper and before going over one again.** It is the third specification module,
alongside `tokens.ts` (what the interface looks like) and `dataModel.ts` (what
the entities are): this one covers how to get from a PDF to a correct entry, and
`SourceGuidePage.svelte` renders it for human readers, reachable from the
Impressum.

The parts it settles, which are the ones that go wrong otherwise: one row per
(band, paper) claim and never an average; which field each fact belongs in;
choosing the surface level from the sentence that makes the claim; what a
`note` carries and in what order (source, sample state, conditions, argument,
caveat); the fork between an isotopologue band and the `isotope-labeling` tag;
and the second-pass list. Change a rule there in the same commit as the code or
schema change that caused it.

## Adding bands

Edit `data/bands.jsonc`. Required fields per band: `id`, `species` (a key in `data/species.jsonc`), `group`, `vibration` (object with `category`, optionally `subtype`/`branch`), `atoms`, `wn_start`, `wn_end`. Optional but usually wanted: `phase`, `topology`. Run `python build.py` — validation errors are printed before any files are written, and an unresolved species, surface or topology key is an error rather than a warning.

The `region` a band belongs to is derived at runtime via `Band.region_for(dataset.regions)` — it finds the `Region` whose `wn_min`/`wn_max` range contains the band's center. Do not add `region` back to individual band entries.

Valid enum values:
- `vibration.category`: `stretch | bend | combination | lattice | electronic | rotational`.
  `rotational` is the second one that is not a normal mode: the molecule turns and does
  not vibrate at all, so there is no stretch or bend to name. Raman sees pure rotation
  directly through the polarizability, as a spectrum of its own. Such a band still takes
  a `branch`, since the letter is only ΔJ and means the same thing; for pure rotation only
  ΔJ = +2 arises, so the branch is always `S`. It takes no `vibration_modes`, there being
  no normal mode involved. H₂'s rotational S branch is the worked example: ten lines about
  180 cm⁻¹ apart, carried individually because hydrogen resolves them.
  `electronic` is not a normal mode: it is a defect or charge-transfer transition that
  absorbs across the infrared (the Vo+ photoionization band of reduced ZnO). It takes
  `atoms: "diverse"`, since nothing moves
- `vibration.subtype`: `symmetric | asymmetric | scissoring | rocking | wagging | twisting`
- `vibration.branch`: `O | P | Q | R | S`, the rotational branch as ΔJ counted from the band centre: O = −2, P = −1, Q = 0, R = +1, S = +2. Q is the centre in both, where symmetry allows it. The rule is **one-directional**. The infrared absorbs through the dipole, a rank-one operator, so it reaches ΔJ = 0, ±1 and no further: an O or S band resting only on infrared claims is a contradiction, and `check_branches` in `validate.py` warns about it. Raman scatters through the polarizability, a rank-two tensor, so it reaches ΔJ up to ±2, but **which** of the five it shows depends on the rotor: O, Q, S only for a linear molecule in a non-degenerate vibration (N₂, H₂), and all five for a symmetric top, a spherical top, or a linear molecule in a degenerate vibration. So P and R on a Raman-only band are **not** an error in general, which is why nothing checks them: methane's triply degenerate F₂ band genuinely carries them
- `vibration.j`: optional non-negative integer, the rotational level the transition starts from. Set it only where a source resolves one line instead of a branch envelope; the band is then labelled `S(3)` rather than `(S)`. Worth doing where the lines are genuinely apart, as for H₂ whose rotational constant is about 59 cm⁻¹, and not where they blur into a tail, as for N₂ at about 2 cm⁻¹. Requires `branch`
- `intensity`: `vs | s | m | w | vw` (very strong → very weak; omit if unknown)
- `width`: `sharp | medium | broad | very_broad` (omit if unknown)
- `confidence`: `confirmed | likely | tentative | speculative` (omit if unknown)
- `phase`: `gas | adsorbed | surface | solution | solid` (omit when the band covers both the free molecule and its adsorbed form). `solution` is a species in a liquid, dissolved in it or the liquid itself: CO₂(aq) consumed at an electrode, the interfacial water an electrochemical measurement sees. `check_phase` in `validate.py` compares each band phase with its claims' form and medium (`PHASE_FORMS`): gas wants free in a gas, vacuum or matrix; solution free or dissolved in a liquid; adsorbed wants adsorbed; surface wants surface; solid wants lattice. `solid` is the solid itself rather than anything on it: a lattice phonon, a framework overtone, a bulk defect's electronic transition. Matrix isolation counts as `gas`: a molecule in solid neon is the free molecule with its rotation quenched, not an adsorbed one
- `topology`: a Topology id from the species' molecule in `vibrations.jsonc` (`monodentate | bidentate`, or CO's `linear | bridged | hollow | geminal | isocarbonyl`)
- `technique` in a reference object: `drifts | transmission | atr | irras | pm_irras | seiras | emission | mioirs | infrared | raman | srs | computational`. `seiras` is surface-enhanced IR on a metal-film electrode, nearly always through an ATR prism (Kretschmann geometry). It is not plain `atr`: as for IRRAS the surface selection rule applies, and the spectra are differences against a reference potential, so a band pointing down is a species consumed (interfacial CO₂). The film is the electrode, so it is recorded as a specimen: the layers as the specimen (`ag_au`, "Ag/Au on Si": Ag⁰, Au⁰ and Si⁰) and the film electrode as its refinement by form (`ag_au_film`), which is the key the claims name. `mioirs` is Mixed Isotope Operando Infrared Spectroscopy, the odd value of the infrared family: it names what was fed to the cell rather than how the beam reached the sample. A deliberately mixed isotopic stream (a little ¹³CO in ¹²CO) stops neighbouring adsorbates sharing a frequency and detunes the dipole coupling between them, so the spectrum is of a decoupled adlayer whichever geometry recorded it, which is why it is a value and not a tag. Monai proposed it in 2024 and nothing in the atlas carries it yet. `srs` is spontaneous Raman scattering named as such by the source, the specific value under `raman` the way the geometries sit under the infrared: one laser in, scattering out by itself, as against the coherent techniques (CARS, stimulated Raman) where a second beam drives it. Use it only where the paper says spontaneous; `raman` stays the value for one that does not. The build derives **two** tags from this one field, the way the isotope role works: the value itself, and its family (`infrared` for any of the sampling geometries, `raman` for the scattering ones, `computational` for a calculation); for the placeholders the two are the same tag. The family is what lets the legend ask "seen in the infrared at all" without ticking seven chips, and the legend puts a gap at each change of family. Never author either tag by hand. `raman` is a Raman shift whatever the geometry. Which claims count is the chart's Techniques filter, not the IR | Raman switch: a claim is greyed out and folded in the tooltip when its technique is switched off there, and a claim with no technique always is. A band none of whose claims stands (`isReferenced` in `chart.ts`) is unreferenced, and Band States decides whether it is drawn faded, plain or taken out. An isotopologue that is hollow or faded gets its hatch in the band's own colour, since the usual white lines vanish there. `infrared` is the placeholder for a source that says IR or FTIR but names no sampling geometry (FTIR names the interferometer, which nearly every one of these uses), the way `raman` is for one that says only Raman; the value and the family umbrella are then one chip. Leave the field out only when the paper says nothing at all. The reflection geometries are separate values because on a flat conducting sample the surface selection rule makes IRRAS a different experiment: only dipole components along the surface normal absorb, so a missing band can mean a mode lying flat rather than an absent species. **Techniques are records** in `data/techniques.jsonc`, not an enum: each carries a label, a family, a spectroscopy, an optional `parent` (ATR-SEIRAS under ATR), a one-sentence `tip` and a `note`. They used to live in four places (`schema.py`, `loader.py`, `claimFilter.ts`, `dataModel.ts`), which drifted: `mioirs` was valid in the build and missing from the chart's filter. Now `install_techniques` in `loader.py` fills the build's sets from the file before any claim is read, the table ships in `bands.json`, and `installTechniques` / `installTechniqueSpecs` fill the frontend's lists in place when it loads. A new technique is one record in that file and nothing else. build.py derives a tag of the same name, so never write one by hand
- `medium` and `form` in a reference object: how the sample was held for that one claim, on two axes, because one word cannot say both. `medium` is what surrounded it: `vacuum` (evacuated or UHV, no gas let in) | `gas` (any gas atmosphere, a fraction of a mbar of dosed CO included) | `liquid` (a liquid or an electrolyte) | `supercritical` (a dense fluid above its critical point, as a CO₂/H₂ feed at hundreds of bar and 230 °C is) | `matrix` (a frozen noble gas). A calculation records what its model contains: a slab or cluster in vacuum, unless the model adds a solvent, and a free molecule as free. `form` is where the species was: `free` (on its own: a gas, the liquid itself, matrix-isolated) | `dissolved` (a solute) | `adsorbed` | `surface` (a group of the solid: a hydroxyl, a hydride) | `lattice` (a mode or a defect of the solid itself). CO adsorbed in UHV, under a gas and at an electrode are then three different rows, as they are three different numbers, and methanol's O-H stretch at 3687 (vapour), ~3300 (liquid) and 3690 cm⁻¹ (neon) reads as three experiments rather than a disagreement. Not the band's own `phase`, which says what the band *is* wherever it appears. Leave `medium` out where the paper does not say; `build.py` prints a count of the claims missing either field. A `lattice` claim is not counted as missing a medium: the band belongs to the solid itself, what surrounded it rarely moves it, and an ex-situ spectrum of a bare oxide seldom says; it still records one wherever the paper states it. Each derives a tag, the medium as "in gas" / "in liquid" / … (spelled so an adsorbed band measured under a gas does not wear a chip reading "gas") and the form under its own name, so never write one by hand
- `laser_nm` in a reference object: the Raman excitation wavelength in nm, as a plain number (`"laser_nm": 515`). Only meaningful where `technique` is `raman`; `build.py` warns otherwise, since an infrared measurement has no excitation line. It derives a per-claim tag chip of its own (`515 nm`) which is coloured from the colour of that light (`frontend/src/lib/lightColor.ts`) rather than from `TAG_STYLES`, because a wavelength is a number and no fixed tag vocabulary can hold one. That is why anything rendering a tag from the data must go through `tagStyle()` in `lib/colors.ts` rather than indexing `TAG_STYLES` directly. Record it only where the paper names the line: "argon ion laser" with no wavelength is not a wavelength
- `scattering` in a reference object: `stokes | anti-stokes`, which side of the laser line a Raman claim was read on. Both sides are the same mode at the same distance from the line, so an anti-Stokes line is a claim on the same band with `wn` as the magnitude (a paper's −418 cm⁻¹ is `"wn": 418, "scattering": "anti-stokes"`), never a band of its own and never a negative `wn`. An anti-Stokes claim only where the source prints an anti-Stokes position (Thapa's Table 1 prints one, −418); a source that merely saw the anti-Stokes lines says so in the Stokes claim's note. Leave the field out on a plain positive shift: `tag_scattering` fills in `stokes` on every Raman claim that names no side, so every Raman claim carries exactly one of the two tags, uniformly. Both are legend tags in the Raman view (cosmetic, like every legend tag), and a band with a counted anti-Stokes claim is also drawn mirrored at the negative shift. Raman only (`tag_scattering` warns otherwise); derives a tag of the same name, in the `laser` role beside the wavelength
- `id` in a reference object: the claim's own number, a positive integer unique across `bands.jsonc`. A new claim takes `metadata.next_claim_id` and that mark goes up by one. It never goes down: a deleted claim's number is retired, never handed out again, and an edited claim keeps its own. Band + paper does not identify a claim (one paper can make several on one band, at a second site or position), so every row has its own number. `build.py` fails on a missing, repeated or out-of-range id and names the next free ones. The band card shows it small beside the claim's two links, and the band id the same way: at the foot of the hover card, above the molecule and references in the docked one
- `measured_on` in a reference object: one or more keys from `data/surfaces.jsonc`, naming where that source measured the band at whatever scale it stated (`"cu_1p"`, `"tio2"`, `"cu_zno"`). Name the catalyst measured and whatever the paper placed the species on (a site, a support, or both), one catalyst per row, and the most specific record it supports (`al2o3_gamma`, not `al2o3`). The build reads the specimen and the placement off the hierarchy of the keys. No reaction conditions: put those in `note`. Use a JSON array for several surfaces: `["zr_4p", "cugazrox"]`
- `diluent` in a reference object: keys from `data/surfaces.jsonc` for what the sample was mixed with but is not made of (`["kbr"]`). Never in `measured_on`, never in the element sets. `site_elements`, `specimen_elements`, `specimens` and `placement` are derived by build.py; never author them
- Combinations may not have a `subtype`
- Overtone bands are **not** a separate category — use the parent's category (e.g. `stretch`) and add `"overtone"` to `tags`; keep `based_on` pointing to the parent mode
- Isotopologues (ν(C–D) of DCOO*, ν(¹³CO), ν(OD) of CH₃OD, …) get their **own band entry** with `isotopologue_of` pointing at the natural-abundance band plus an `isotope` label (`"D"`, `"¹³C"`). Never bury an isotopologue's wavenumber in the parent band's `references[].wn`. The link is one-directional (child → parent, no chains); `build.py` auto-adds the substitution tag to the child only (`deuterium`, `carbon-13` or `oxygen-18`, named after `isotope`, whose vocabulary is closed in `VALID_ISOTOPES`), and the frontend draws those bands hatched. A source that merely *used* isotope substitution as evidence for an ordinary band gets the per-citation `isotope-labeling` tag instead — the two are different claims

Atoms value `"diverse"` is used for combination bands whose two parent modes involve different atom groups; it renders in neutral grey.

**Band IDs never contain a wavenumber.** The position is data and it gets
refined; an id that encodes it forces a rename every time the number moves. An
id is built from what the band is: species, mode, then whatever qualifier
separates it from its siblings (`co2_asym_r`, `methoxy_bend_sym`,
`carbonate_bidentate_asym_overtone`). Where two siblings would otherwise
collide, name the difference rather than the position.

Treat IDs as append-only anyway: renaming one means chasing every `based_on`,
`fermi_partner` and `isotopologue_of` reference plus any description that names
it verbatim. `build.py` fails on a dangling reference, so a rename is
survivable, just not free.

Writing rules (the full version is on the style guide page):

- `description` covers what is true of the band in general: what the mode is,
  where it sits, what moves it, what it is confused with. At most 120 words and
  as few as the general part needs, short sentences, numbers rather than
  adjectives. Nothing that is true of only one paper, one catalyst or one
  experiment: that belongs in that reference's note.
- Anything true of only one paper goes in that reference's `note` instead
  (max 150 words). Wavenumbers go in `wn`, the surface goes in `site`,
  conditions go in `note`.
- `short` is a label, not a sentence: a few words, no full stop.

## Commit attribution

No `Co-Authored-By: Claude` trailer, `Claude-Session` link or "Generated with Claude Code" line in commit messages or pull request descriptions. Julius credits AI use in acknowledgements and READMEs, not in the GitHub contributor list.
