import * as Plot from '@observablehq/plot';
import type { Band, GroupMap, ColorDim, AxisProperty, LegendCategory, RefMap, Spectroscopy, Technique } from './types';
import { PHASE_PART, TECHNIQUES, TAG_ROLES } from './dataModel';
import { getCat, getCatLabel, getCatColor, getColor, fadeColor, tagStyle, EVIDENCE_ORDER } from './colors';
import { wnToValue, valueToWn, axisRange, axisLabel, shiftNeedsZero } from './units';
import { C, FONTS, CHART_LAYOUT, EM_REGION_LOOK } from './tokens';
import { emSpans, emRegionsSplit, emMainOf, type EmRegion } from './emSpectrum';
// Notation lives in its own module: the same maps back the Style guide's
// character inventory, so the rule and the code cannot disagree.
import { htmlToUnicode } from './notation';
import { refHref } from './citations';
import { branchSuffix, branchLabel, speciesLabel, claimSurfaces, diluentBadges, type SurfaceBadge, type ClaimBadge } from './labels';
import {
  TAG_ROLE_LABEL,
  isUmbrellaTag,
  TECHNIQUE_FAMILY,
  TECHNIQUE_FAMILY_ORDER,
  laserFamily,
  laserFamilyNm,
  laserTagNm,
  tagRole,
  tagRoleRank,
  type TagRole,
} from './dataModel';

// Geometry lives in tokens.ts with the rest of the design system; these are
// re-exported so existing importers of './chart' keep working.
export const LANE_HEIGHT = CHART_LAYOUT.laneHeight;
export const BAR_FRACTION = CHART_LAYOUT.barFraction;
export const SUB_LANE_OFFSET_FRAC = CHART_LAYOUT.subLaneOffsetFrac;

// The default x domain in cm⁻¹, used by both the chart and the axis strip.
// The floor sits below the lowest band the atlas holds rather than at a round
// number: a band whose window falls outside the domain is not hidden, it is
// drawn clipped against the edge, which reads as a band that stops there. The
// Ga₂O₃ lattice lines start at 200, so the floor has to clear them.
// Exported because BandChart's zoom reset needs the same pair, and a second
// copy of the numbers there drifted once already.
export const WN_LO = 150;
export const WN_HI = 4050;

// ---------------------------------------------------------------------------
// Lane metrics (used by lib/state/chart.ts via getLegendCategories and by buildChart)
// ---------------------------------------------------------------------------

export interface LaneMetrics {
  newLaneIdx: Map<number, number>;
  newNLanes: number;
}

export function computeLaneMetrics(bands: Band[], enabledGroups: ReadonlySet<string>): LaneMetrics {
  const laneEnabled = new Set<number>();
  for (const b of bands) {
    if (enabledGroups.has(b.group)) laneEnabled.add(b.lane);
  }
  const allLanes = [...new Set(bands.map(b => b.lane))].sort((a, b) => a - b);
  const newLaneIdx = new Map<number, number>();
  let next = 0;
  for (const lane of allLanes) {
    if (laneEnabled.has(lane)) newLaneIdx.set(lane, next++);
  }
  return { newLaneIdx, newNLanes: next };
}

// Sub-lane stagger is computed at build time in Python over
// ALL bands in a lane (src/ir_bands/layout.py's assign_sub_lanes), so a band
// hidden by a disabled group can still hold a sub-lane slot hostage — e.g.
// two bands that visually look unrelated once a third, group-hidden one is
// toggled off. Recomputing it here, over only the currently-enabled bands,
// re-centers/re-compacts the stagger to match what's actually on screen —
// the exact same algorithm, just re-run client-side on a filtered set
// instead of once over the full dataset.
//
// "The exact same algorithm" is load-bearing: this is a second implementation
// of assign_sub_lanes, and it is the one the chart actually renders from. A
// change to the Python side that is not mirrored here has no visible effect
// at all. Both sides place a branch_group as ONE unit, so the branches of a
// transition share a sub-lane unless the family's ΔJ = ±1 and ±2 branches
// actually run over each other.
//
// Centred first, then up, then down, then further out either way. The outer
// two slots exist because real overlaps needed them: four carbonyl C=O
// stretches genuinely share 1700-1750 cm⁻¹ (see layout.py, which mirrors
// this list).
const SUB_LANE_PRIORITY = [0, 1, -1, 2, -2] as const;

interface PlacementUnit {
  bands: Band[];
  /** Sort key, mirroring layout.py: group first, then position. */
  group: string;
  min: number;
  max: number;
}

/**
 * Group a lane's bands into the units that get staggered as one.
 *
 * The branches of one vibrational transition are views of the same feature
 * and read as one band with satellites, so they belong on the same sub-lane
 * whether or not the packing needs them there. The one exception is a family
 * whose ΔJ = ±1 and ±2 branches genuinely overlap, which is split below.
 * Everything else is a unit of one. Mirrors _placement_units() in layout.py.
 */
/** A ΔJ = ±2 branch, which reaches about twice as far out as ±1 does. */
const isFarBranch = (b: Band) => b.vibration?.branch === 'O' || b.vibration?.branch === 'S';

/**
 * How much two spans may touch before they count as colliding, in cm⁻¹.
 *
 * N₂'s O branch ends 3 cm⁻¹ inside its Q branch. That is a rounding of the
 * window, not a collision worth splitting a family over, so a brush this
 * small is ignored.
 */
const TOUCH_TOLERANCE = 10;

const toUnit = (bands: Band[]): PlacementUnit => ({
  bands,
  group: bands.reduce((lowest, b) => (b.group < lowest ? b.group : lowest), bands[0].group),
  min: Math.min(...bands.map(b => b.wn_min)),
  max: Math.max(...bands.map(b => b.wn_max)),
});

function placementUnits(laneBands: Band[]): PlacementUnit[] {
  const families = new Map<string, Band[]>();
  const units: PlacementUnit[] = [];
  for (const b of laneBands) {
    if (!b.branch_group) {
      units.push(toUnit([b]));
      continue;
    }
    const existing = families.get(b.branch_group);
    if (existing) existing.push(b);
    else families.set(b.branch_group, [b]);
  }

  for (const members of families.values()) {
    /* A branch family is one unit, so its members share a sub-lane and the
       transition reads as one feature. The exception is a family whose ΔJ =
       ±1 and ±2 branches actually run over each other: a spherical top can
       carry all five of O, P, Q, R and S, and there the two sets overlap in
       wavenumber and would draw on top of one another. Only then is the
       family split in two, and only on that boundary.

       Testing the real overlap rather than splitting on principle matters:
       H₂'s O lines sit far below its centre and its S lines far above, so a
       blind split would bundle them into one unit spanning everything and
       push the Q branch off its own sub-lane for no reason. */
    const far = members.filter(isFarBranch);
    const near = members.filter(b => !isFarBranch(b));
    if (far.length > 0 && near.length > 0) {
      /* Band against band, not envelope against envelope. H₂'s O lines sit
         far below its centre and its S lines far above, so the two sets
         straddle the Q branch and their envelopes appear to overlap while no
         actual band touches another. Comparing the real spans keeps that
         family whole and still splits methane, where O really does run over
         P and S over R. */
      const collides = far.some(f =>
        near.some(n => Math.min(f.wn_max, n.wn_max) - Math.max(f.wn_min, n.wn_min) > TOUCH_TOLERANCE),
      );
      if (collides) {
        units.push(toUnit(near), toUnit(far));
        continue;
      }
    }
    units.push(toUnit(members));
  }
  return units;
}

function computeSubLanes(bands: Band[], enabledGroups: ReadonlySet<string>): Map<string, number> {
  const byLane = new Map<number, Band[]>();
  for (const b of bands) {
    if (!enabledGroups.has(b.group)) continue;
    if (!byLane.has(b.lane)) byLane.set(b.lane, []);
    byLane.get(b.lane)!.push(b);
  }

  const subLane = new Map<string, number>();
  for (const laneBands of byLane.values()) {
    // Two-step sort: group first (so one group's units consistently claim
    // the same sub-lane priority before a second group sharing this lane is
    // considered), then by wavenumber within that group — matches
    // layout.py's own assign_sub_lanes() ordering.
    const units = placementUnits(laneBands).sort((a, b) =>
      a.group !== b.group ? a.group.localeCompare(b.group) : a.min - b.min
    );
    const subLaneEnds = new Map<number, number>(SUB_LANE_PRIORITY.map(sl => [sl, -Infinity]));
    for (const u of units) {
      for (const sl of SUB_LANE_PRIORITY) {
        if (subLaneEnds.get(sl)! < u.min) {
          for (const b of u.bands) subLane.set(b.id, sl);
          subLaneEnds.set(sl, u.max);
          break;
        }
      }
      // Units that don't fit any of the 3 sub-lanes (4-way+ overlap) are
      // left unset — the caller falls back to 0, same as the dataclass
      // default for a band layout.py itself couldn't place. A branch group
      // is skipped whole rather than split, since keeping its members
      // together is the point of treating it as a unit.
    }
  }
  return subLane;
}

// ---------------------------------------------------------------------------
// Legend category list (consumed by ColorLegend via lib/state/chart.ts)
// ---------------------------------------------------------------------------

const ATOMS_ORDER: Record<string, number> = {
  // Homonuclear diatomics (blues). First, to match the chart's own rows: the
  // two free gases that carry no dipole lead the lanes now.
  'H-H': 0, 'N-N': 1,
  // C–O family (reds/oranges)
  'O=C=O': 2, 'O-C-O': 3, 'C-O': 4, 'C-O-H': 5,
  // O–H family (teals), each deuterated twin right after its parent
  'O-H': 6, 'O-D': 7, 'H-O-H': 8,
  // C–H family (greens), same convention
  'C-H': 9, 'C-D': 10, 'H-C-H': 11, 'D-C-D': 12, 'O-C-H': 13,
  // Metal (greys/golds)
  'M-H': 14, 'M-O': 15,
  // Carbon skeleton (brown)
  'C-C': 16,
  // Diverse always last
  'diverse': 99,
};

const VIBRATION_ORDER: Record<string, number> = {
  'stretch': 0, 'stretch.symmetric': 1, 'stretch.asymmetric': 2,
  'bend': 3, 'bend.symmetric': 4, 'bend.asymmetric': 5,
  'bend.scissoring': 6, 'bend.rocking': 7, 'bend.wagging': 8, 'bend.twisting': 9,
  'combination': 10, 'lattice': 11,
  // The two that are not normal modes, last.
  'electronic': 12, 'rotational': 13,
};

export function getLegendCategories(
  bands: Band[],
  groups: GroupMap,
  enabledGroups: ReadonlySet<string>,
  colorDim: ColorDim,
): LegendCategory[] {
  const cats = new Map<string, { label: string; color: string; count: number }>();
  for (const b of bands) {
    if (!enabledGroups.has(b.group)) continue;
    const cat = getCat(b, colorDim);
    if (!cats.has(cat)) {
      cats.set(cat, { label: getCatLabel(cat, colorDim, groups), color: getCatColor(cat, colorDim, groups), count: 0 });
    }
    cats.get(cat)!.count++;
  }
  // For group/references: order by first lane appearance. For atoms/vibration: explicit order.
  const laneOrder = new Map<string, number>();
  if (colorDim === 'group' || colorDim === 'references') {
    for (const b of bands) {
      if (!enabledGroups.has(b.group)) continue;
      const cat = getCat(b, colorDim);
      const cur = laneOrder.get(cat) ?? Infinity;
      if (b.lane < cur) laneOrder.set(cat, b.lane);
    }
  }
  return [...cats.entries()]
    .sort(([a], [b]) => {
      if (colorDim === 'atoms')     return (ATOMS_ORDER[a] ?? 50) - (ATOMS_ORDER[b] ?? 50);
      if (colorDim === 'vibration') return (VIBRATION_ORDER[a] ?? 50) - (VIBRATION_ORDER[b] ?? 50);
      // The evidence ladder reads weakest first, so it has an order of its
      // own; lane order would scatter the rungs by where they happen to sit.
      if (colorDim === 'technique') return (EVIDENCE_ORDER[a] ?? 50) - (EVIDENCE_ORDER[b] ?? 50);
      return (laneOrder.get(a) ?? Infinity) - (laneOrder.get(b) ?? Infinity);
    })
    .map(([key, v]) => ({ key, ...v }));
}

// ---------------------------------------------------------------------------
// Structured tooltip data — consumed by BandChart.svelte's HTML overlay
// ---------------------------------------------------------------------------

export interface TipRef {
  /** Publication year from the BibTeX date, 0 where none: the card sorts on it. */
  year: number;
  /** The claim's number, shown beside the claim's links. */
  id: number | null;
  key: string;
  short: string;       // "Fehr & Krossing, 2020"
  /** The paper itself, DOI first and `url` otherwise; null when it has neither. */
  href: string | null;
  wn: number | number[] | null;
  // Already resolved to label, level and role in the claim: filled where the
  // paper placed the species, hollow for the specimen (see claimSurfaces).
  surfaces: ClaimBadge[];
  note: string | null;
  tags: string[];
  /**
   * Greyed out and folded: 'unknown' when the claim records no technique at
   * all, 'excluded' when its technique is one the sidebar's Techniques
   * section has switched off, 'excluded-phase' when its form or its medium
   * is one the Phases section has switched off, 'excluded-element' when the
   * Elements section has; null when it stands as usual.
   */
  off: OffReason | null;
  /** What the sample was diluted in, drawn apart from the surfaces. */
  diluents: SurfaceBadge[];
}

/** Which band looks the chart draws: hollow for inactive, faded for unreferenced. */
export interface BandLooks {
  inactive: boolean;
  unreferenced: boolean;
}

/**
 * What the sidebar does with a band in one of the two conditions (silent in
 * the chosen spectroscopy, or with no claim standing): draw it in its own look
 * (hollow, faded), draw it like any other band, or take it out of the chart.
 * One three-way choice per condition, so the look and the filter cannot
 * contradict each other the way two separate pills could.
 */
export type BandStateMode = 'look' | 'plain' | 'hidden';

export { UNRECORDED, NO_FILTER, refOff, type ClaimFilter } from './claimFilter';
import { NO_FILTER, refOff, type ClaimFilter, type OffReason } from './claimFilter';

/** Technique → IR or Raman, from the Technique records (filled after load). */
const techniqueSpectroscopy = (key: string | null | undefined) => TECHNIQUES.find(t => t.key === key)?.spectroscopy;

/**
 * Unreferenced: not one of the band's claims stands (see `refOff`). Drawn
 * faded, drawn plain or taken out, as the sidebar's Band States section says.
 *
 * `excluded` must be the same set the tooltip greys its claims with, or a band
 * whose only claim is switched off draws solid while every claim inside it
 * shows grey.
 */
export function isReferenced(
  b: Band,
  filter: ClaimFilter = NO_FILTER,
): boolean {
  return b.references.some(r => !refOff(r, filter));
}

/**
 * Calculated only: the band has claims and every one of them is a
 * calculation.
 *
 * Deliberately separate from unreferenced. A calculation is evidence of a
 * kind, so the band is not unsupported; it is just not measured, and a
 * reader who wants only what came off an instrument needs to be able to say
 * so. No spectroscopy argument: a calculation has no sampling geometry, so
 * it is unmeasured in the infrared and the Raman view alike.
 */
export function isCalculatedOnly(b: Band): boolean {
  const refs = b.references ?? [];
  return refs.length > 0 && refs.every(r => r.technique === 'computational');
}

/**
 * A band's tags, auto-derived ones first. With a spectroscopy, the other
 * technique's inactive tag is left out: in the IR view "raman-inactive" says
 * nothing about what is drawn, and the reverse. Without one (the Dataset
 * page), both stay.
 */
/**
 * Does this band carry a claim made with the spectroscopy currently shown?
 *
 * A calculation counts for neither: it has no geometry and belongs to both
 * views equally, so it never makes a caveat relevant on its own.
 */
function hasClaimIn(b: Band, spectroscopy: Spectroscopy): boolean {
  return (b.references ?? []).some(
    r => techniqueSpectroscopy(r.technique) === spectroscopy,
  );
}

export function getBandTags(b: Band, spectroscopy: Spectroscopy | null = null): string[] {
  const other = spectroscopy === 'ir' ? 'raman-inactive' : spectroscopy === 'raman' ? 'ir-inactive' : null;
  /* A misassignment warning is about what somebody published from a
     particular kind of measurement. Every one of them in the atlas today
     comes from an infrared claim, so carrying it over into the Raman view
     would be warning about a mistake nobody could make there. Shown only
     where the band actually has a claim in the spectroscopy on screen. */
  const explicit = (b.tags ?? []).filter(
    t =>
      t !== other &&
      !(t === 'misassignment-warning' && spectroscopy && !hasClaimIn(b, spectroscopy)),
  );
  const auto: string[] = [];
  if (b.vibration.category === 'combination') auto.push('combination');
  if (b.based_on?.some(bo => bo.multiplier > 1)) auto.push('overtone');
  /* Two claim-level facts the legend carries, so the chart can be asked what
     a band actually rests on rather than only what it is.

     The technique goes on whole, since there are nine of them and each is
     already a name. The laser goes on as a colour family only: the exact
     lines stay on the claims, because a legend listing 515 and 532 as
     separate switches would split one question into two. */
  for (const r of b.references ?? []) {
    if (r.technique && !auto.includes(r.technique)) auto.push(r.technique);
    /* The family beside the value: "infrared" for any sampling geometry,
       "raman" for the scattering ones. It is a legend switch, not a label,
       and getBandChipTags below is what keeps it off the band itself. Read
       from the technique rather than from r.tags, so the chart does not
       depend on any derivation having run. */
    const family = r.technique ? TECHNIQUE_FAMILY[r.technique] : undefined;
    if (family && !auto.includes(family)) auto.push(family);
    /* The phase, which a band no longer carries of its own. Nothing was ever
       measured on "a band": every phase the atlas knows is the state some
       sample was held in, so the chip belongs to the claim and the band shows
       the union of them. A band measured both as a vapour and on a surface
       says so, instead of having to pick one. */
    if (r.form && !auto.includes(r.form)) auto.push(r.form);
    const inMedium = r.medium ? `in ${r.medium}` : null;
    if (inMedium && !auto.includes(inMedium)) auto.push(inMedium);
    // The excitation line only means anything in the Raman view: in the
    // infrared one it labels a claim that is greyed out anyway. Kept for the
    // Dataset page (no spectroscopy), which inventories everything.
    if (spectroscopy === 'ir') continue;
    // Which side of the line it was read on, beside the laser: every Raman
    // claim has one (the build fills in "stokes" where nothing is said).
    if (r.scattering && !auto.includes(r.scattering)) auto.push(r.scattering);
    for (const t of r.tags ?? []) {
      const nm = laserTagNm(t);
      if (nm === null) continue;
      // Both levels, so the legend can switch a whole colour of light or one
      // line of it: the family is the coarse handle, the wavelength the fine
      // one, and they sort together (see withinRoleRank).
      const family = laserFamily(nm).key;
      if (!auto.includes(family)) auto.push(family);
      if (!auto.includes(t)) auto.push(t);
    }
  }
  // Mirrors derive.py's tag_isotopologues() — the child of an
  // isotopologue_of link, never its natural-abundance parent.
  if (b.isotopologue_of) auto.push('isotope');
  // auto-tags first, then explicit tags (deduped)
  return [...auto, ...explicit.filter(t => !auto.includes(t))];
}

/**
 * The chips a band wears, as against the switches the legend offers.
 *
 * An umbrella tag is a way to ask a question of the whole chart, not a label
 * for one band. Beside the specific chip it says the same thing again and
 * more vaguely: "deuterium" already implies "isotope", "transmission" already
 * implies "infrared". On a legend that is one click instead of seven; on a
 * band it is a second chip earning nothing.
 *
 * So the umbrella stays on the band's real tag list, which is what the legend
 * counts and what hiding a chip filters against, and only the display drops
 * it. The one exception is a technique umbrella a paper actually named: a
 * claim that says nothing finer than "Raman" HAS named its technique, and
 * that chip is a label like any other.
 */
export function getBandChipTags(b: Band, spectroscopy: Spectroscopy | null = null): string[] {
  const all = getBandTags(b, spectroscopy);
  const named = new Set(
    (b.references ?? []).map(r => r.technique).filter(Boolean) as string[],
  );
  return all.filter(tag => {
    const role = TAG_ROLES[tag];
    if (!role || !isUmbrellaTag(tag, role)) return true;
    if (role === 'technique') return named.has(tag);
    // Every other umbrella is derived, so it is redundant exactly when the
    // specific tag it covers is there to say it better.
    return !all.some(o => o !== tag && TAG_ROLES[o] === role && !isUmbrellaTag(o, role));
  });
}

export const UNTAGGED_KEY = '__untagged__';

/**
 * Order inside the technique role: the infrared geometries first and in the
 * spec's own order, then Raman, then the excitation lines that qualify it,
 * and the calculations last because they are not measurements.
 *
 * Without this the role sorts by count, which scatters the geometries through
 * the row by how often each happens to appear and loses the one thing the
 * group is trying to say. Every other role is unaffected: they all tie here
 * and fall through to the count as before.
 */
const TECHNIQUE_SEQUENCE = [
  'infrared', 'drifts', 'transmission', 'atr', 'irras', 'pm_irras', 'seiras', 'emission', 'mioirs',
  'raman', 'srs',
];

/**
 * Order inside a role. Roles are sorted first, so the technique numbers and
 * the laser numbers below never meet and need no common scale.
 *
 * In the laser role each family is followed by its own lines: the family
 * takes its midpoint wavelength scaled up, and a line takes the same scaled
 * midpoint plus its own wavelength, which lands it after its family and
 * before the next one.
 */
/** The phase tags in a fixed order, form then medium, rather than by count. */
const PHASE_SEQUENCE = [
  'free', 'dissolved', 'adsorbed', 'surface', 'lattice',
  'in vacuum', 'in gas', 'in liquid', 'in supercritical', 'in matrix',
];

function withinRoleRank(key: string): number {
  const i = TECHNIQUE_SEQUENCE.indexOf(key);
  if (i >= 0) return i;
  const p = PHASE_SEQUENCE.indexOf(key);
  if (p >= 0) return p;
  if (key === 'computational') return 90;

  const family = laserFamilyNm(key);
  if (family !== null) return family * 1000;
  const nm = laserTagNm(key);
  if (nm !== null) return laserFamily(nm).nm * 1000 + nm;

  return Number.MAX_SAFE_INTEGER;
}

export interface LegendTag {
  key: string;
  label: string;
  /** Bands carrying this tag within the enabled groups. */
  count: number;
  /** How many of those survive the filters currently applied to the chart. */
  visibleCount: number;
  /** What kind of statement the tag makes. Drives the order of the legend. */
  role: TagRole;
  roleLabel: string;
  /**
   * A division inside the role, where one exists, so the legend can put a
   * gap at each change of it. Only the technique role has any: the infrared
   * geometries, the Raman ones, and the calculations that are not a
   * measurement at all. Empty string everywhere else.
   */
  subgroup: string;
  background: string;
  border: string;
  color: string;
}

/**
 * Tag chips for the legend, with both a total and a currently-visible count.
 *
 * The visible count exists so the legend can say what is actually on screen:
 * hiding "gas" also empties "rotational-branches", because every band
 * carrying one carries the other, and a chip that can no longer bring
 * anything back should not look clickable-and-live. `filters` mirrors the
 * display filter in buildChart exactly; leave it out and every band counts as
 * visible.
 */
export function getLegendTags(
  bands: Band[],
  enabledGroups: ReadonlySet<string>,
  filters: {
    hiddenCats?: ReadonlySet<string>;
    colorDim?: ColorDim;
    hiddenTags?: ReadonlySet<string>;
    tagIsolate?: string | null;
    spectroscopy?: Spectroscopy;
  } = {},
): LegendTag[] {
  const { hiddenCats, colorDim, hiddenTags, tagIsolate, spectroscopy = 'ir' } = filters;
  const counts = new Map<string, number>();
  const visible = new Map<string, number>();
  let untaggedCount = 0;
  let untaggedVisible = 0;

  for (const b of bands) {
    if (!enabledGroups.has(b.group)) continue;
    const tags = getBandTags(b, spectroscopy);

    // Same order and the same rules as buildChart's own filter, so
    // "visible" here means "drawn there".
    let shown = true;
    if (hiddenCats && colorDim && hiddenCats.has(getCat(b, colorDim))) {
      shown = false;
    } else if (tagIsolate) {
      shown = tags.length === 0
        ? tagIsolate === UNTAGGED_KEY
        : tags.includes(tagIsolate);
    } else if (hiddenTags && hiddenTags.size > 0) {
      shown = tags.length === 0
        ? !hiddenTags.has(UNTAGGED_KEY)
        : !tags.some(t => hiddenTags.has(t));
    }

    if (tags.length === 0) {
      untaggedCount++;
      if (shown) untaggedVisible++;
    } else {
      for (const t of tags) {
        counts.set(t, (counts.get(t) ?? 0) + 1);
        if (shown) visible.set(t, (visible.get(t) ?? 0) + 1);
      }
    }
  }

  const result: LegendTag[] = [...counts.entries()].map(([key, count]) => {
    // tagStyle, not a bare TAG_STYLES lookup: a laser chip is coloured from
    // its own light and has no entry in the table.
    const style = tagStyle(key);
    const role = tagRole(key);
    // The family chip stays the bare colour name now that each line has a
    // chip of its own sitting right after it.
    return {
      key, label: key, count, visibleCount: visible.get(key) ?? 0,
      role, roleLabel: TAG_ROLE_LABEL[role],
      subgroup: role === 'technique' ? (TECHNIQUE_FAMILY[key] ?? '')
        : role === 'phase' ? (PHASE_PART[key] ?? '') : '',
      ...style,
    };
  });

  // Role order first, so the legend reads the way the model is written: what
  // the band is, then what it is doing, then the rule, the measurement, and
  // the caveat last. Within a role the commonest tag leads, which keeps the
  // long tail of one-band tags out of the way.
  const subRank = (t: LegendTag) =>
    !t.subgroup ? 0
      : t.role === 'phase' ? (t.subgroup === 'form' ? 1 : 2)
      : (TECHNIQUE_FAMILY_ORDER[t.subgroup] ?? 99);
  result.sort((a, b) =>
    tagRoleRank(a.role) - tagRoleRank(b.role) ||
    // Family before umbrella: a family leader leads ITS OWN family, not the
    // whole role. Without this "raman" and "computational" sort to the front
    // of the technique row and the infrared geometries trail behind them.
    subRank(a) - subRank(b) ||
    Number(isUmbrellaTag(b.key, b.role)) - Number(isUmbrellaTag(a.key, a.role)) ||
    withinRoleRank(a.key) - withinRoleRank(b.key) ||
    b.count - a.count ||
    a.key.localeCompare(b.key));

  if (untaggedCount > 0) {
    // Not a tag and not a role: the bands with nothing to say, so they trail
    // everything, after the 'other' role rather than inside it.
    result.push({
      key: UNTAGGED_KEY,
      label: 'others',
      count: untaggedCount,
      visibleCount: untaggedVisible,
      role: 'other',
      roleLabel: 'Untagged',
      subgroup: '',
      background: C['pill-muted-bg'],
      border: C['pill-muted-border'],
      color: C['ink-050'],
    });
  }
  return result;
}

// A connection kind drives only the connector's visual style (BandChart.svelte);
// the highlight/connector mechanism itself doesn't care which kind it is.
export type PartnerKind = 'fermi' | 'branch' | 'based_on' | 'isotopologue';

export interface TipPartner {
  id: string;
  kind: PartnerKind;
}

export interface TipData {
  id: string;
  name: string;
  vib: string;
  /** Mulliken label with <sub>/<sup>, rendered with {@html} after `vib`. */
  symmetry: string | null;
  wnRange: string;
  group: string;
  color: string;
  noteLines: string[];
  tags: string[];
  description: string;
  refs: TipRef[];
  // Other bands to highlight/connect when this one is hovered or selected.
  // General over connection kind — Fermi resonance, rotational branches, and
  // based_on (parent/child) links; a future kind just appends more entries.
  partners: TipPartner[];
  // This band's own branch_group, if any — lets BandChart.svelte collapse a
  // whole group of branch siblings to one "center" anchor point when drawing
  // based_on arcs, rather than fanning out to every individual branch.
  branchGroup: string | null;
  // VibrationMode ids this band documents (Band.vibration_modes, verbatim) —
  // lets BandChart.svelte look up and render each linked mode's own mini
  // animated diagram alongside the tooltip.
  vibrationModeIds: string[];
}

export interface PlotBandHit {
  px1: number; px2: number;
  py1: number; py2: number;
  tipData: TipData;
  color: string;
  /** Drawn hatched, and stays hatched under the hover highlight. */
  isotopologue: boolean;
  /** Drawn hollow, and stays hollow under the hover highlight. */
  inactive: boolean;
  /** Drawn faded, and stays faded under the hover highlight. */
  unreferenced: boolean;
}

export interface ChartResult {
  svg: SVGElement;
  hitBands: PlotBandHit[];
  chartHeight: number;
  // One lane's pixel height at the current zoom/lane-count — lets
  // BandChart.svelte size the based_on arc's bow relative to lane spacing.
  laneHeightPx: number;
  // Pixel center for every band whose group is enabled and has a lane, even
  // if the band itself is currently hidden by a category/tag filter or
  // panned/zoomed out of the visible domain — lets connectors still reach
  // a partner that isn't actually drawn right now.
  allPositions: Record<string, { px: number; py: number }>;
  // The electromagnetic regions the window runs through, left to right, for
  // the strip of names BandChart.svelte draws above the plot.
  regions: PlotRegion[];
}

/** One electromagnetic region as far as the chart's window shows it, in px. */
export interface PlotRegion {
  region: EmRegion;
  px1: number;
  px2: number;
  /** Whether each end is the region's own border, or only the edge of the plot. */
  borderLeft: boolean;
  borderRight: boolean;
}

/**
 * A border between two regions as the chart draws it: where it is, and the
 * region fading away from it on each side with how far its tint reaches.
 */
interface PlotBorder {
  px: number;
  left: { key: string; reach: number };
  right: { key: string; reach: number };
}

/**
 * The electromagnetic regions on the axis as drawn: the cells the strip above
 * the plot names, and the borders the plot marks.
 *
 * The regions are those of whatever the axis reads. A plain axis reads the
 * band's own position, so its regions are the infrared ones. A shift axis in
 * wavenumber or energy still reads a vibrational energy, the distance from
 * the zero, so it keeps the same regions, mirrored on the anti-Stokes side
 * where the shift is negative. Only a shift axis in wavelength reads the
 * scattered light itself (see lib/units.ts), and there the regions are those
 * of that light: visible under a 532 nm laser, crossing into the
 * near-infrared under a 785 nm one. Naming the light on an axis that does not
 * show it put "Visible" over numbers that ran from 400 to 4000 cm⁻¹.
 *
 * A region is split into its parts (Far-, Mid-, Near-Infrared) unless one of
 * those parts shows only as a sliver narrower than EM_REGION_LOOK.minPart,
 * and then it is drawn whole (Infrared). It is decided by what the window
 * shows, not by how far it is zoomed: at the chart's full range the
 * near-infrared is 50 cm⁻¹ at the edge, no name fits in it and a border there
 * would cut the chart's own edge off, so the infrared is whole; pan that
 * sliver out, or zoom until it is wide enough to name, and the parts are
 * back. Each region decides on its own, and each side of a shift axis too.
 *
 * The cells are cut to the window, because a name is centred in what shows.
 * The borders are not: one that has just left the plot is still returned, as
 * far out as its tint reaches, so the fade slides out of view after the line
 * instead of vanishing with it.
 */
function layoutRegions(
  xDomain: [number, number],
  axisProperty: AxisProperty,
  axisUnit: string,
  shiftZero: number | null,
  tX: (value: number) => number,
  frame: [number, number],
): { cells: PlotRegion[]; borders: PlotBorder[] } {
  const a = valueToWn(xDomain[0], axisProperty, axisUnit, shiftZero);
  const b = valueToWn(xDomain[1], axisProperty, axisUnit, shiftZero);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return { cells: [], borders: [] };
  const bandLo = Math.min(a, b), bandHi = Math.max(a, b);

  // A side is one run of the axis along which the classified wavenumber
  // rises or falls steadily: `band` takes that wavenumber to the band
  // wavenumber the axis places.
  interface Side { lo: number; hi: number; band: (wn: number) => number }
  const sides: Side[] = [];
  if (shiftZero !== null && shiftNeedsZero(axisProperty)) {
    sides.push({ lo: shiftZero - bandHi, hi: shiftZero - bandLo, band: wn => shiftZero - wn });
  } else {
    if (bandHi > 0) sides.push({ lo: Math.max(bandLo, 0), hi: bandHi, band: wn => wn });
    // Anti-Stokes: a negative shift is the same energy, given up rather than taken.
    if (bandLo < 0) sides.push({ lo: Math.max(-bandHi, 0), hi: -bandLo, band: wn => -wn });
  }
  const px = (s: Side, wn: number) => tX(wnToValue(s.band(wn), axisProperty, axisUnit, shiftZero));

  const cells: PlotRegion[] = [];
  const borders: PlotBorder[] = [];
  const width = (s: Side, lo: number, hi: number) => {
    const w = Math.abs(px(s, hi) - px(s, lo));
    return Number.isFinite(w) ? w : Infinity;
  };
  for (const s of sides) {
    // The regions to draw whole on this side: any with a part in view that
    // is too narrow to be worth a border of its own.
    const whole = new Set<string>();
    for (const span of emSpans(s.lo, s.hi, 'sub')) {
      const main = emMainOf(span.region);
      if (main.parts.length && width(s, span.wnLo, span.wnHi) < EM_REGION_LOOK.minPart) whole.add(main.key);
    }
    const all = emRegionsSplit(whole);
    for (const span of emSpans(s.lo, s.hi, all)) {
      const p1 = px(s, span.wnLo), p2 = px(s, span.wnHi);
      if (!Number.isFinite(p1) || !Number.isFinite(p2)) continue;
      cells.push(p1 <= p2
        ? { region: span.region, px1: p1, px2: p2, borderLeft: span.borderLo, borderRight: span.borderHi }
        : { region: span.region, px1: p2, px2: p1, borderLeft: span.borderHi, borderRight: span.borderLo });
    }
    for (let i = 1; i < all.length; i++) {
      const above = all[i], below = all[i - 1];
      const at = above.wnMin;
      const x = px(s, at);
      if (!Number.isFinite(x)) continue;
      if (x < frame[0] - EM_REGION_LOOK.fade || x > frame[1] + EM_REGION_LOOK.fade) continue;
      // How far a region's tint runs from this border: never past the middle
      // of the region, or the fade from its other border would run over it.
      const reach = (other: number) => {
        const xo = px(s, other);
        return Number.isFinite(xo) ? Math.min(EM_REGION_LOOK.fade, Math.abs(xo - x) / 2) : EM_REGION_LOOK.fade;
      };
      const hi = { key: above.key, reach: reach(above.wnMax) };
      const lo = { key: below.key, reach: reach(below.wnMin) };
      // Which of the two is on the right depends on the way the axis runs.
      const rising = px(s, at * 1.0005) > px(s, at * 0.9995);
      borders.push(rising ? { px: x, left: lo, right: hi } : { px: x, left: hi, right: lo });
    }
  }
  cells.sort((c, d) => c.px1 - d.px1);
  return { cells, borders };
}


function formatShortRef(ref: Record<string, string | undefined>, key: string): string {
  const author = ref['author'] ?? '';
  const year = (ref['year'] ?? ref['date'] ?? '').slice(0, 4);
  if (!author) return year ? `${key}, ${year}` : key;
  const parts = author.split(/\s+and\s+/i);
  const first = parts[0].trim();
  const lastName = first.includes(',') ? first.split(',')[0].trim() : (first.split(' ').pop() ?? first);
  const suffix = parts.length > 2 ? ' et al.' : parts.length === 2 ? ` & ${parts[1].split(',')[0].trim()}` : '';
  return year ? `${lastName}${suffix}, ${year}` : `${lastName}${suffix}`;
}

// ---------------------------------------------------------------------------
// HTML sub/sup → Unicode conversion (short/description fields use <sub> tags)
// ---------------------------------------------------------------------------

function bandName(b: Band): string {
  // The branch is appended from vibration.branch, never read out of `short`.
  if (b.short) return htmlToUnicode(b.short) + branchSuffix(b);
  const sub = b.vibration.subtype ? ` ${b.vibration.subtype}` : '';
  return `${speciesLabel(b.species)}${sub} ${b.vibration.category}${branchSuffix(b)}`;
}

// ---------------------------------------------------------------------------
// Chart builder — the only function BandChart.svelte calls
// ---------------------------------------------------------------------------

interface PlotBand {
  x1: number; x2: number;
  y0: number; y1: number;
  cx: number; cy: number;
  color: string;
  /** Silent in the chosen spectroscopy: drawn hollow. */
  inactive: boolean;
  /** No claim stands in the chosen spectroscopy: drawn faded. */
  unreferenced: boolean;
  isotopologue: boolean;
  tipData: TipData;
}

// Isotopologue bands get a diagonal hatch laid over their normal coloured
// fill, so they read at a glance as "same mode, heavier molecule" without
// spending a colour on it. One neutral white-line pattern works over every
// group colour, which is why it's an overlay rect rather than a per-colour
// patterned fill.
/**
 * The isotopologue hatch, in one place.
 *
 * It is drawn twice: into the chart SVG here, and again into the hover
 * highlight overlay in BandChart.svelte, which paints a solid rect over the
 * band and would otherwise wipe the pattern off exactly the bands whose
 * pattern is the point. Same geometry both times, so the band does not change
 * appearance under the cursor.
 */
export const HATCH = {
  id: 'iso-hatch',
  size: 5,
  angle: 45,
  stroke: C['surface'],
  strokeOpacity: 0.9,
  strokeWidth: 2,
  /** Opacity of the hatch layer over the band's own fill. */
  fillOpacity: 0.85,
} as const;

const HATCH_ID = HATCH.id;

/**
 * A faded (unreferenced) band's colours, from its own: an opaque washed-out
 * fill, and an edge (also its outline when hollow, and its hatch lines when
 * an isotopologue) a step less washed out, so it still reads on the fill.
 */
export const fadedFill = (colour: string) => fadeColor(colour, 1);
export const fadedEdge = (colour: string) => fadeColor(colour, 0.6);
/** Outline of a hollow (inactive) band. */
export const HOLLOW_STROKE = 1;

/**
 * The hatch for a hollow or faded isotopologue: the same lines in the band's
 * own colour. White lines would vanish on a hollow band's white inside and
 * barely show on a faded one's pale fill.
 */
function appendColourHatch(svg: SVGElement, id: string, colour: string): void {
  appendHatchPattern(svg, id, colour, 1);
}

function appendHatchPattern(
  svg: SVGElement,
  id: string = HATCH_ID,
  stroke: string = HATCH.stroke,
  strokeOpacity: number = HATCH.strokeOpacity,
): void {
  const ns = 'http://www.w3.org/2000/svg';
  let defs = svg.querySelector('defs');
  if (!defs) {
    defs = document.createElementNS(ns, 'defs');
    svg.insertBefore(defs, svg.firstChild);
  }
  const pattern = document.createElementNS(ns, 'pattern');
  pattern.setAttribute('id', id);
  pattern.setAttribute('width', String(HATCH.size));
  pattern.setAttribute('height', String(HATCH.size));
  pattern.setAttribute('patternUnits', 'userSpaceOnUse');
  pattern.setAttribute('patternTransform', `rotate(${HATCH.angle})`);
  const line = document.createElementNS(ns, 'line');
  line.setAttribute('x1', '0');
  line.setAttribute('y1', '0');
  line.setAttribute('x2', '0');
  line.setAttribute('y2', String(HATCH.size));
  line.setAttribute('stroke', stroke);
  line.setAttribute('stroke-opacity', String(strokeOpacity));
  line.setAttribute('stroke-width', String(HATCH.strokeWidth));
  pattern.appendChild(line);
  defs.appendChild(pattern);
}


/**
 * The borders between electromagnetic regions: a dashed line at each, and the
 * tint of the region on either side fading away from it.
 *
 * A border is where two regions meet, so it is drawn as both: the region on
 * the left rises from nothing to its tint at the line, and the region on the
 * right falls from its tint back to nothing. Away from a border the plot is
 * white. A wash over the whole height was tried first; it tinted the inside
 * of every hollow band and carried no information wherever the window held a
 * single region, which at the chart's full range is everywhere.
 *
 * Clipped to the plot rather than cut to it: a border panned past the edge
 * leaves its fade behind for as long as any of it is inside.
 *
 * Put in by hand because Plot has no gradient fill, and before the first
 * mark, so the grid and the bands paint over it.
 */
function appendRegionBorders(
  svg: SVGElement,
  borders: PlotBorder[],
  frame: [number, number],
  top: number,
  height: number,
): void {
  if (borders.length === 0) return;
  const ns = 'http://www.w3.org/2000/svg';
  let defs = svg.querySelector('defs');
  if (!defs) {
    defs = document.createElementNS(ns, 'defs');
    svg.insertBefore(defs, svg.firstChild);
  }
  const clip = document.createElementNS(ns, 'clipPath');
  clip.setAttribute('id', 'em-clip');
  const box = document.createElementNS(ns, 'rect');
  box.setAttribute('x', String(frame[0]));
  box.setAttribute('y', String(top));
  box.setAttribute('width', String(Math.max(0, frame[1] - frame[0])));
  box.setAttribute('height', String(height));
  clip.appendChild(box);
  defs.appendChild(clip);

  const layer = document.createElementNS(ns, 'g');
  layer.setAttribute('aria-hidden', 'true');
  layer.setAttribute('clip-path', 'url(#em-clip)');
  // One gradient per region and direction: it spans its rect, so every
  // border of that region can share it.
  const gradient = (key: string, darkAt: 'start' | 'end'): string => {
    const id = `em-fade-${key}-${darkAt}`;
    if (!defs!.querySelector(`#${id}`)) {
      const g = document.createElementNS(ns, 'linearGradient');
      g.setAttribute('id', id);
      const colour = C[`em-${key}`] ?? C['ink-050'];
      for (const [offset, opacity] of darkAt === 'start'
        ? [[0, EM_REGION_LOOK.edge], [1, 0]]
        : [[0, 0], [1, EM_REGION_LOOK.edge]]) {
        const stop = document.createElementNS(ns, 'stop');
        stop.setAttribute('offset', String(offset));
        stop.setAttribute('stop-color', colour);
        stop.setAttribute('stop-opacity', String(opacity));
        g.appendChild(stop);
      }
      defs!.appendChild(g);
    }
    return id;
  };
  const fade = (x: number, w: number, key: string, darkAt: 'start' | 'end') => {
    if (w <= 0) return;
    const rect = document.createElementNS(ns, 'rect');
    rect.setAttribute('x', String(x));
    rect.setAttribute('y', String(top));
    rect.setAttribute('width', String(w));
    rect.setAttribute('height', String(height));
    rect.setAttribute('fill', `url(#${gradient(key, darkAt)})`);
    layer.appendChild(rect);
  };
  for (const b of borders) {
    fade(b.px - b.left.reach, b.left.reach, b.left.key, 'end');
    fade(b.px, b.right.reach, b.right.key, 'start');
  }
  // The lines last, over both fades.
  for (const b of borders) {
    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', String(b.px));
    line.setAttribute('x2', String(b.px));
    line.setAttribute('y1', String(top));
    line.setAttribute('y2', String(top + height));
    line.setAttribute('stroke', C['ink-050']);
    line.setAttribute('stroke-width', String(EM_REGION_LOOK.borderWidth));
    line.setAttribute('stroke-dasharray', EM_REGION_LOOK.borderDash);
    layer.appendChild(line);
  }
  svg.insertBefore(layer, svg.querySelector(':scope > g'));
}

// A small, mark-free plot containing only the x-axis — kept visually pinned
// (via sticky CSS in BandChart.svelte) above the scrolling lane stack, since
// the main chart's own axis sits at the bottom of a potentially very tall
// SVG and would otherwise scroll out of view while inspecting earlier lanes.
// Must share width/marginLeft/marginRight with buildChart's own Plot.plot
// call below so its ticks line up with the real chart underneath it.
export function buildAxisStrip(
  axisProperty: AxisProperty,
  axisUnit: string,
  width = CHART_LAYOUT.width,
  xDomainOverride?: [number, number],
  // With a zero (absolute wavenumber, cm⁻¹) the axis is a shift from it.
  shiftZero: number | null = null,
  // Large values on the left, as an IR spectrum in cm⁻¹ is drawn.
  reversed = false,
): SVGElement {
  const xDomain = (xDomainOverride ?? axisRange(WN_LO, WN_HI, axisProperty, axisUnit, shiftZero, reversed)) as [number, number];
  return Plot.plot({
    width,
    height: 50,
    marginLeft: CHART_LAYOUT.marginLeft,
    marginRight: CHART_LAYOUT.marginRight,
    marginTop: 4,
    marginBottom: 34,
    style: {
      background: C['surface'],
      overflow: 'visible',
      fontFamily: FONTS.sans,
      fontSize: '13px',
    },
    x: {
      domain: xDomain,
      label: axisLabel(axisProperty, axisUnit, shiftZero),
      labelArrow: 'none',
    },
    y: { domain: [0, 1], axis: null },
    marks: [],
  }) as unknown as SVGElement;
}

export function buildChart(
  bands: Band[],
  groups: GroupMap,
  enabledGroups: ReadonlySet<string>,
  hiddenCats: ReadonlySet<string>,
  hiddenTags: ReadonlySet<string>,
  colorDim: ColorDim,
  axisProperty: AxisProperty,
  axisUnit: string,
  refs: RefMap,
  width = CHART_LAYOUT.width,
  xDomainOverride?: [number, number],
  // Tag "isolate" (double-click): show ONLY bands carrying this one tag,
  // bypassing hiddenTags entirely. A real, separate filter rather than
  // "hide every other tag" — unlike the category legend, a band can carry
  // several tags at once, so "hide every tag except T" combined with the
  // hide-if-ANY-hidden-tag rule below would also hide T's own bands
  // whenever they carry a second tag too (in practice, often ALL of them).
  tagIsolate: string | null = null,
  // With a zero (absolute wavenumber, cm⁻¹) the axis is a shift from it.
  shiftZero: number | null = null,
  reversed = false,
  // Which technique's selection rule to draw: its inactive bands are hollow.
  spectroscopy: Spectroscopy = 'ir',
  // Whether those looks are drawn at all (the sidebar's Band States).
  looks: BandLooks = { inactive: true, unreferenced: true },
  // Whether the electromagnetic regions are marked at all (an Appearance pill).
  showRegions = true,
  // The techniques and phases whose claims do not count (the sidebar's
  // Techniques and Phases).
  filter: ClaimFilter = NO_FILTER,
): ChartResult {
  const { newLaneIdx, newNLanes } = computeLaneMetrics(bands, enabledGroups);
  const dynamicSubLane = computeSubLanes(bands, enabledGroups);

  const xDomain = (xDomainOverride ?? axisRange(WN_LO, WN_HI, axisProperty, axisUnit, shiftZero, reversed)) as [number, number];
  const xMin = Math.min(xDomain[0], xDomain[1]);
  const xMax = Math.max(xDomain[0], xDomain[1]);

  // branch_group -> sibling ids, for the rotational-branches partner kind.
  const branchGroupMembers = new Map<string, string[]>();
  for (const b of bands) {
    if (!b.branch_group) continue;
    if (!branchGroupMembers.has(b.branch_group)) branchGroupMembers.set(b.branch_group, []);
    branchGroupMembers.get(b.branch_group)!.push(b.id);
  }

  // based_on -> resolved parent band ids (a branch_group reference expands
  // to all of that vibration's branches, not just one arbitrarily-cited one).
  // Forward only: hovering a combination shows its parents, not the reverse
  // (hovering a fundamental does not show every combination built from it).
  function resolveBasedOnParents(b: Band): string[] {
    const parents: string[] = [];
    for (const bo of b.based_on) {
      if (bo.band_id) parents.push(bo.band_id);
      else if (bo.branch_group) parents.push(...(branchGroupMembers.get(bo.branch_group) ?? []));
      // both null (label-only, e.g. IR-inactive external mode) -> nothing to link to
    }
    return parents;
  }

  function getPartners(b: Band): TipPartner[] {
    const partners: TipPartner[] = [];
    if (b.fermi_partner) partners.push({ id: b.fermi_partner, kind: 'fermi' });
    if (b.fermi_partner_group) {
      for (const id of branchGroupMembers.get(b.fermi_partner_group) ?? []) {
        partners.push({ id, kind: 'fermi' });
      }
    }
    if (b.branch_group) {
      for (const siblingId of branchGroupMembers.get(b.branch_group) ?? []) {
        if (siblingId !== b.id) partners.push({ id: siblingId, kind: 'branch' });
      }
    }
    for (const parentId of resolveBasedOnParents(b)) {
      if (parentId !== b.id) partners.push({ id: parentId, kind: 'based_on' });
    }
    // Child -> parent only, matching the one-directional link itself:
    // hovering ν(C-D) points back at ν(C-H), not the reverse.
    if (b.isotopologue_of && b.isotopologue_of !== b.id) {
      partners.push({ id: b.isotopologue_of, kind: 'isotopologue' });
    }
    return partners;
  }

  const plotBands: PlotBand[] = [];
  const allPositionsData = new Map<string, { x: number; y: number }>();
  for (const b of bands) {
    if (!enabledGroups.has(b.group)) continue;
    const compactLane = newLaneIdx.get(b.lane);
    if (compactLane === undefined) continue;

    const xa = wnToValue(b.wn_min, axisProperty, axisUnit, shiftZero);
    const xb = wnToValue(b.wn_max, axisProperty, axisUnit, shiftZero);
    const x1 = Math.min(xa, xb), x2 = Math.max(xa, xb);

    const laneY = (newNLanes - 1 - compactLane) * LANE_HEIGHT;
    const subLane = dynamicSubLane.get(b.id) ?? 0;
    const y0 = laneY + subLane * (LANE_HEIGHT * SUB_LANE_OFFSET_FRAC * BAR_FRACTION);
    const y1 = y0 + LANE_HEIGHT * BAR_FRACTION;
    // Recorded for every enabled-group band before the display-only filters
    // below, so a hidden/off-screen partner can still anchor a connector.
    allPositionsData.set(b.id, { x: (x1 + x2) / 2, y: (y0 + y1) / 2 });

    if (hiddenCats.has(getCat(b, colorDim))) continue;
    if (tagIsolate) {
      const bt = getBandTags(b, spectroscopy);
      if (bt.length === 0 ? tagIsolate !== UNTAGGED_KEY : !bt.includes(tagIsolate)) continue;
    } else if (hiddenTags.size > 0) {
      const bt = getBandTags(b, spectroscopy);
      if (bt.length === 0 ? hiddenTags.has(UNTAGGED_KEY) : bt.some(t => hiddenTags.has(t))) continue;
    }

    /* What kind of motion this is, and nothing else. The bracket holds the
       subtype, which for a stretch can only be symmetric or asymmetric.

       The branch gets a slot of its own rather than being appended to this
       one. Written bare after the category it read as a subtype, and for a
       stretch the only subtypes there are are symmetric and asymmetric, so
       N₂'s Raman stretch announced itself as "stretch S". Named and
       separated, it says what it is. */
    const vib = b.vibration.subtype
      ? `${b.vibration.category} (${b.vibration.subtype})`
      : b.vibration.category;
    const branch = b.vibration.branch ? ` | branch ${branchLabel(b)}` : '';

    const color = getColor(b, groups, colorDim);

    const firstSeen = new Map<string, number>();
    b.references.forEach((r, i) => { if (!firstSeen.has(r.key)) firstSeen.set(r.key, i); });
    const tipRefs: TipRef[] = b.references.length > 0 && refs
      ? b.references.map(ref => {
          const r = refs[ref.key];
          const short = r ? formatShortRef(r as Record<string, string>, ref.key) : ref.key;
          const off = refOff(ref, filter);
          const year = parseInt(String(r?.year || r?.date || '').slice(0, 4), 10) || 0;
          return {
            year,
            id: ref.id ?? null, key: ref.key, short, wn: ref.wn, note: ref.note, tags: ref.tags,
            href: (r && refHref(r as Record<string, string>)) || null,
            surfaces: claimSurfaces(ref),
            diluents: diluentBadges(ref),
            off,
          };
        })
        // The claims that count first, the greyed ones after, and within each
        // the newest paper on top. Papers of the same year stay in the order
        // they first appear on the band, so one paper's claims sit together;
        // the sort is stable, so those keep the order they are written in.
        .sort((a, b) => Number(!!a.off) - Number(!!b.off) || b.year - a.year
          || firstSeen.get(a.key)! - firstSeen.get(b.key)!)
      : [];

    /* Where the band is drawn: at its shift, and on a shift axis also at the
       negative shift where an anti-Stokes claim that counts reads it. Both
       sides are the same mode, so the mirror is the same band, with the same
       card, the same highlight and the same selection. */
    const spans: [number, number][] = [[x1, x2]];
    if (shiftZero !== null && b.references.some(r => r.scattering === 'anti-stokes' && !refOff(r, filter))) {
      const ma = wnToValue(-b.wn_min, axisProperty, axisUnit, shiftZero);
      const mb = wnToValue(-b.wn_max, axisProperty, axisUnit, shiftZero);
      if (Number.isFinite(ma) && Number.isFinite(mb)) spans.push([Math.min(ma, mb), Math.max(ma, mb)]);
    }
    const visible = spans.filter(([s1, s2]) => !(s2 < xMin || s1 > xMax));
    if (!visible.length) continue; // outside visible domain

    const bandTags = getBandChipTags(b, spectroscopy);

    for (const [sx1, sx2] of visible) plotBands.push({
      x1: sx1, x2: sx2,
      y0, y1,
      cx: (sx1 + sx2) / 2,
      cy: (y0 + y1) / 2,
      color,
      inactive: looks.inactive && bandTags.includes(spectroscopy === 'raman' ? 'raman-inactive' : 'ir-inactive'),
      unreferenced: looks.unreferenced && !isReferenced(b, filter),
      isotopologue: !!b.isotopologue_of,
      tipData: {
        id:        b.id,
        name:      bandName(b),
        vib:       `${vib}${branch} | ${b.atoms}`,
        symmetry:  b.symmetry ?? null,
        wnRange:   `${b.wn_min}–${b.wn_max} cm⁻¹`,
        group:     groups[b.group]?.label ?? b.group,
        color,
        noteLines: [
          !isReferenced(b)
            ? 'unreferenced: no claim records a technique'
            : !isReferenced(b, filter) && 'unreferenced: its techniques or phases are switched off',
          isCalculatedOnly(b) && 'calculated only: no measurement behind it',
          b.intensity  && `intensity: ${b.intensity}`,
          b.confidence && `confidence: ${b.confidence}`,
          b.width      && `width: ${b.width}`,
        ].filter(Boolean) as string[],
        tags: bandTags,
        description: b.description ? htmlToUnicode(b.description) : '',
        refs: tipRefs,
        partners: getPartners(b),
        branchGroup: b.branch_group ?? null,
        vibrationModeIds: b.vibration_modes,
      },
    });
  }

  // One label per lane — multiple groups are joined "A / B" each in its own color
  const laneGroupMap = new Map<number, string[]>();
  for (const b of bands) {
    if (!laneGroupMap.has(b.lane)) laneGroupMap.set(b.lane, []);
    const lg = laneGroupMap.get(b.lane)!;
    if (!lg.includes(b.group)) lg.push(b.group);
  }
  interface LaneLabelSegment { text: string; color: string; }
  interface LaneLabel { yCenter: number; segments: LaneLabelSegment[]; }
  const laneLabels: LaneLabel[] = [];
  for (const [origLane, groupKeys] of laneGroupMap) {
    const compactLane = newLaneIdx.get(origLane);
    if (compactLane === undefined) continue;
    const activeKeys = groupKeys.filter(k => enabledGroups.has(k));
    if (activeKeys.length === 0) continue;
    const laneY = (newNLanes - 1 - compactLane) * LANE_HEIGHT;
    const yCenter = laneY + LANE_HEIGHT * BAR_FRACTION / 2;
    const segments: LaneLabelSegment[] = [];
    activeKeys.forEach((k, i) => {
      if (i > 0) segments.push({ text: ' / ', color: C['ink-100'] });
      segments.push({ text: groups[k]?.label ?? k, color: groups[k]?.color ?? C['ink-600'] });
    });
    laneLabels.push({ yCenter, segments });
  }

  /* Where the species lanes end and the specimen lanes begin. Specimen lanes
     are the solid itself (its hydroxyls, its lattice) and sit below every
     species lane, which build.py guarantees, so one rule separates the two. */
  let lastSpecies = -1, firstSpecimen = Infinity;
  for (const [origLane, groupKeys] of laneGroupMap) {
    const compactLane = newLaneIdx.get(origLane);
    if (compactLane === undefined || !groupKeys.some(k => enabledGroups.has(k))) continue;
    const isSpecimen = groupKeys.every(k => groups[k]?.of === 'specimen');
    if (isSpecimen) firstSpecimen = Math.min(firstSpecimen, compactLane);
    else lastSpecies = Math.max(lastSpecies, compactLane);
  }
  const laneCenter = (k: number) => (newNLanes - 1 - k) * LANE_HEIGHT + LANE_HEIGHT * BAR_FRACTION / 2;
  const specimenDividerY = lastSpecies >= 0 && Number.isFinite(firstSpecimen)
    ? (laneCenter(lastSpecies) + laneCenter(firstSpecimen)) / 2
    : null;

  // Vertical extent: exactly the bars, plus half a lane pitch of air at each
  // end. The domain used to run to a whole lane height above the top bar and
  // pad a fixed amount below, which left a visibly empty strip at both ends.
  const subLaneOffset = LANE_HEIGHT * SUB_LANE_OFFSET_FRAC * BAR_FRACTION;
  /* Measured from the sub-lanes actually in use, not from an assumed ±1.
     The outer slots at ±2 sit a whole offset beyond what a hardcoded ±1
     bound allows, and those bands would be clipped off the edge of the plot.
     Read from the same map the bars themselves are drawn from, over the same
     enabled-group filter, so the extent cannot disagree with what is drawn. */
  let subHi = 0;
  let subLo = 0;
  for (const b of bands) {
    if (!enabledGroups.has(b.group)) continue;
    if (newLaneIdx.get(b.lane) === undefined) continue;
    const sl = dynamicSubLane.get(b.id) ?? 0;
    if (sl > subHi) subHi = sl;
    if (sl < subLo) subLo = sl;
  }
  const laneCount = newNLanes > 0 ? newNLanes : 1;
  const barTop =
    (laneCount - 1) * LANE_HEIGHT + LANE_HEIGHT * BAR_FRACTION + subHi * subLaneOffset;
  const yPad = LANE_HEIGHT / 2;
  const yLo = subLo * subLaneOffset - yPad;
  const yHi = barTop + yPad;
  const yDataSpan = yHi - yLo;
  const height = Math.max(
    300,
    Math.round(yDataSpan * CHART_LAYOUT.pxPerYUnit)
      + CHART_LAYOUT.marginTop
      + CHART_LAYOUT.marginBottom,
  );

  const svg = Plot.plot({
    width,
    height,
    marginLeft: CHART_LAYOUT.marginLeft,
    marginRight: CHART_LAYOUT.marginRight,
    marginTop: CHART_LAYOUT.marginTop,
    marginBottom: CHART_LAYOUT.marginBottom,
    style: {
      background: C['surface'],
      overflow: 'visible',
      fontFamily: FONTS.sans,
      fontSize: '13px',
    },
    x: {
      domain: xDomain,
      // Axis itself is drawn by the separate, always-visible buildAxisStrip()
      // instead (pinned via sticky CSS in BandChart.svelte) — rendering it
      // here too would just duplicate it once both are on screen at once.
      axis: null,
    },
    y: {
      domain: [yLo, yHi],
      axis: null,
    },
    marks: [
      Plot.gridX({ stroke: C['ink-025'], strokeWidth: 0.75, strokeDasharray: '1,3', strokeOpacity: 0.8 }),
      /* Four looks, one mark each, since Plot takes fill and opacity per
         mark here. Later marks paint over earlier ones, so the order IS the
         stacking order, and it runs from the least evidence to the most:

           hollow + faded   the chosen spectroscopy cannot see it AND
                            nothing stands behind it: furthest back
           hollow           inactive: silent in this view
           faded            unreferenced, or resting on a calculation alone
           solid            actually demonstrated experimentally: on top

         Where two bands overlap, the one somebody measured is the one the
         reader sees. Faded used to be drawn last and so covered the solid
         bands, which said the opposite. */
      Plot.rect(plotBands.filter(d => d.inactive && d.unreferenced), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: C['surface'],
        stroke: (d: PlotBand) => fadedEdge(d.color),
        strokeWidth: HOLLOW_STROKE,
        clip: true,
      }),
      Plot.rect(plotBands.filter(d => d.inactive && !d.unreferenced), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: C['surface'],
        stroke: (d: PlotBand) => d.color,
        strokeWidth: HOLLOW_STROKE,
        clip: true,
      }),
      // Faded: washed-out colour, opaque, so overlapping faded bands keep
      // one flat colour and nothing shows through them.
      Plot.rect(plotBands.filter(d => !d.inactive && d.unreferenced), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: (d: PlotBand) => fadedFill(d.color),
        stroke: (d: PlotBand) => fadedEdge(d.color),
        strokeWidth: 0.5,
        clip: true,
      }),
      /* The hatch that marks an isotopologue has to sit above its OWN band,
         but a faded or hollow band's hatch must still stay under anything
         measured. So it goes here, between the faded marks and the solid
         one, rather than after everything: appended at the end it painted
         over the experimental bands it happened to overlap, which is the
         same fault as drawing faded last.

         Plot has no way to emit a paint-server fill, so these go out with a
         marker opacity the post-processing below swaps for the pattern
         reference: 0.998 is lines in the band's own colour, washed out with
         it when faded. */
      Plot.rect(plotBands.filter(d => d.isotopologue && (d.inactive || d.unreferenced)), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: (d: PlotBand) => d.unreferenced ? fadedEdge(d.color) : d.color,
        stroke: 'none',
        opacity: 0.998,
        clip: true,
      }),
      Plot.rect(plotBands.filter(d => !d.inactive && !d.unreferenced), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: (d: PlotBand) => d.color,
        stroke: 'rgba(0,0,0,0.35)',
        strokeWidth: 0.5,
        // Fully opaque on purpose: at 0.85 a faded band underneath showed
        // through a real one, which reads as a stacking fault even though the
        // paint order is right. An experimentally demonstrated band covers
        // what is beneath it.
        opacity: 1,
        clip: true,
      }),
      // The solid band's own hatch, white lines (0.999), last of all: it
      // belongs to the topmost band and nothing should cover it.
      Plot.rect(plotBands.filter(d => d.isotopologue && !d.inactive && !d.unreferenced), {
        x1: 'x1', x2: 'x2',
        y1: 'y0', y2: 'y1',
        fill: '#000',
        stroke: 'none',
        opacity: 0.999,
        clip: true,
      }),
    ],
  }) as unknown as SVGElement;

  // The isotopologue hatch: swap the marker opacity for the pattern fill.
  // Only add a <pattern> when something actually uses it.
  const hatchRects = svg.querySelectorAll('rect[opacity="0.999"]');
  if (hatchRects.length > 0) {
    appendHatchPattern(svg);
    hatchRects.forEach(el => {
      el.setAttribute('fill', `url(#${HATCH_ID})`);
      el.setAttribute('opacity', String(HATCH.fillOpacity));
    });
  }
  // The coloured hatch, one pattern per band colour.
  const colourHatches = new Map<string, string>();
  svg.querySelectorAll('rect[opacity="0.998"]').forEach(el => {
    const colour = el.getAttribute('fill') ?? C['ink-400'];
    let id = colourHatches.get(colour);
    if (!id) {
      id = `${HATCH_ID}-${colourHatches.size}`;
      colourHatches.set(colour, id);
      appendColourHatch(svg, id, colour);
    }
    el.setAttribute('fill', `url(#${id})`);
    el.setAttribute('opacity', '1');
  });

  // Observable Plot's text mark only supports a single fill per element.
  // Append lane labels manually as <text>/<tspan> so each group segment gets its own color.
  const MARGIN_LEFT  = CHART_LAYOUT.marginLeft;
  const MARGIN_RIGHT = CHART_LAYOUT.marginRight;
  const MARGIN_TOP   = CHART_LAYOUT.marginTop;
  const MARGIN_BOT   = CHART_LAYOUT.marginBottom;
  const innerW = width - MARGIN_LEFT - MARGIN_RIGHT;
  const innerH = height - MARGIN_TOP - MARGIN_BOT;
  const xRange = xDomain[1] - xDomain[0];
  const ns = 'http://www.w3.org/2000/svg';
  for (const d of laneLabels) {
    const yPx = MARGIN_TOP + innerH * (1 - (d.yCenter - yLo) / yDataSpan);
    const text = document.createElementNS(ns, 'text');
    text.setAttribute('text-anchor', 'end');
    text.setAttribute('dominant-baseline', 'middle');
    text.setAttribute('x', String(MARGIN_LEFT - 8));
    text.setAttribute('y', String(yPx));
    text.setAttribute('font-size', '19');
    text.setAttribute('font-family', 'system-ui,-apple-system,"Segoe UI",sans-serif');
    for (const seg of d.segments) {
      const tspan = document.createElementNS(ns, 'tspan');
      tspan.setAttribute('fill', seg.color);
      tspan.textContent = seg.text;
      text.appendChild(tspan);
    }
    svg.appendChild(text);
  }

  // The species / specimen divider: a dashed rule across the plot and the
  // two words in the label margin, the one thing on the chart that says
  // which lanes are molecules and which are the solid they sit on.
  if (specimenDividerY !== null) {
    const yPx = MARGIN_TOP + innerH * (1 - (specimenDividerY - yLo) / yDataSpan);
    const rule = document.createElementNS(ns, 'line');
    rule.setAttribute('x1', String(8));
    rule.setAttribute('x2', String(MARGIN_LEFT + innerW));
    rule.setAttribute('y1', String(yPx));
    rule.setAttribute('y2', String(yPx));
    rule.setAttribute('stroke', C['line-boundary']);
    rule.setAttribute('stroke-width', '1.5');
    rule.setAttribute('stroke-dasharray', '6 4');
    svg.appendChild(rule);
    for (const [word, dy, base] of [['SPECIES', -6, 'auto'], ['SPECIMEN', 6, 'hanging']] as const) {
      const t = document.createElementNS(ns, 'text');
      t.setAttribute('x', '8');
      // Plot sets text-anchor: end on its svg for the lane labels; without
      // this the words end at x = 8 and run off the left edge.
      t.setAttribute('text-anchor', 'start');
      t.setAttribute('y', String(yPx + dy));
      t.setAttribute('dominant-baseline', base);
      t.setAttribute('font-size', '11');
      t.setAttribute('letter-spacing', '0.08em');
      t.setAttribute('font-family', 'system-ui,-apple-system,"Segoe UI",sans-serif');
      t.setAttribute('fill', C['ink-200']);
      t.textContent = word;
      svg.appendChild(t);
    }
  }

  // Pixel-space hit rectangles for each visible band (used by BandChart.svelte for hover/select)
  const tX = (v: number) => MARGIN_LEFT + (v - xDomain[0]) / xRange * innerW;
  const tY = (v: number) => MARGIN_TOP + innerH * (1 - (v - yLo) / yDataSpan);
  const clampX = (v: number) => Math.max(MARGIN_LEFT, Math.min(MARGIN_LEFT + innerW, v));
  const HIT_PAD = 3; // extra px top/bottom so thin bands are easier to hover
  const hitBands: PlotBandHit[] = plotBands.map(b => ({
    px1: clampX(Math.min(tX(b.x1), tX(b.x2))),
    px2: clampX(Math.max(tX(b.x1), tX(b.x2))),
    py1: Math.min(tY(b.y1), tY(b.y0)) - HIT_PAD,
    py2: Math.max(tY(b.y1), tY(b.y0)) + HIT_PAD,
    tipData: b.tipData,
    color: b.color,
    isotopologue: b.isotopologue,
    inactive: b.inactive,
    unreferenced: b.unreferenced,
  }))
    // In drawing order, inactive (hollow, beneath) first: the hit test takes
    // the last match, so where bands overlap it finds the one on top.
    .sort((a, b) => Number(b.inactive) - Number(a.inactive));

  const laneHeightPx = innerH * (LANE_HEIGHT / yDataSpan);

  // Unclamped, unconditional pixel position for every enabled-group band —
  // deliberately not run through clampX/HIT_PAD, so a connector can reach a
  // partner that's currently hidden by a filter or panned out of view.
  const allPositions: Record<string, { px: number; py: number }> = {};
  for (const [id, pos] of allPositionsData) {
    allPositions[id] = { px: tX(pos.x), py: tY(pos.y) };
  }

  // The electromagnetic regions: the cells the strip above the plot names,
  // and the borders. Over the full height of the SVG, margins included, so a
  // border runs unbroken from that strip to the axis below the plot.
  const frame: [number, number] = [MARGIN_LEFT, MARGIN_LEFT + innerW];
  const { cells: regions, borders } = showRegions
    ? layoutRegions(xDomain, axisProperty, axisUnit, shiftZero, tX, frame)
    : { cells: [], borders: [] };
  appendRegionBorders(svg, borders, frame, 0, height);

  return { svg, hitBands, chartHeight: height, laneHeightPx, allPositions, regions };
}
