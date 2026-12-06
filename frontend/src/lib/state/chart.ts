/**
 * The band chart's state: what it draws, how, and which claims count.
 *
 * Kept here rather than in a component so it survives leaving the chart page,
 * and so the open sidebar, the collapsed rail and the chart itself read one
 * copy. The sidebar sections' open/closed flags live here for the same reason:
 * a section stays as it was left when the reader goes to another page and
 * comes back.
 */
import { writable, derived, get } from 'svelte/store';
import type { ColorDim, AxisProperty, Spectroscopy } from '../types';
import { AXES, DEFAULT_LASER_WN } from '../units';
import { getLegendCategories, getLegendTags, isReferenced, type BandStateMode, type TipData } from '../chart';
import {
  emptyFilter, countClaims, claimExcluded, techniqueWithRefinements,
  setTechniques, onlyTechniques, setPhase, onlyPhase, phaseExcluded,
  PHASE_PARTS, type ClaimFilter, type PhasePart,
} from '../claimFilter';
import { tagRole } from '../dataModel';
import { IR_TECHNIQUES, RAMAN_TECHNIQUES } from '../refGrouping';
import { linkedModesFor } from '../vibrationLinks';
import { dataset, vibrations, overlaps } from './data';

// Which set the chart opens on. A set is authored in bands.jsonc; this
// names the one that answers the question the atlas is about.
const DEFAULT_SET = 'co2_hydrogenation';

export const COLOR_DIM_OPTIONS: { dim: ColorDim; label: string }[] = [
  { dim: 'group',      label: 'Group' },
  // "Mode", not "Vibration": the category now includes `rotational` and
  // `electronic`, neither of which is a vibration.
  { dim: 'vibration',  label: 'Mode' },
  { dim: 'atoms',      label: 'Atoms' },
  { dim: 'technique',  label: 'Evidence' },
];

/* The quantity the x axis carries, for the collapsed rail. The unit is not
   offered there: a new quantity opens in the unit it is usually drawn in,
   which is the only one most readers ever want. */
export const AXIS_OPTIONS: { property: AxisProperty; label: string }[] = [
  { property: 'wavenumber', label: 'Wavenumber' },
  { property: 'wavelength', label: 'Wavelength' },
  { property: 'energy',     label: 'Energy' },
];

/* The three answers of a Band State, for the rail; the open sidebar names the look itself. */
export const BAND_STATE_OPTIONS: { mode: BandStateMode; label: string }[] = [
  { mode: 'look', label: 'own look' },
  { mode: 'plain', label: 'plain' },
  { mode: 'hidden', label: 'hidden' },
];

/* ── What is drawn and how ── */
export const enabledGroups = writable<ReadonlySet<string>>(new Set());
export const colorDim = writable<ColorDim>('group');
export const hiddenCats = writable<ReadonlySet<string>>(new Set());
export const hiddenTags = writable<ReadonlySet<string>>(new Set());
export const tagIsolate = writable<string | null>(null);
export const legendHoveredCat = writable<string | null>(null);
export const legendHoveredTag = writable<string | null>(null);
export const axisProperty = writable<AxisProperty>('wavenumber');
export const axisUnit = writable(AXES.wavenumber.defaultUnit);
export const axisReversed = writable(AXES.wavenumber.reversed);
// IR or Raman: which technique's silent bands the chart fades.
export const spectroscopy = writable<Spectroscopy>('ir');
// The shift: any x axis read from a zero (a laser, say) instead of from
// nothing. The zero is an absolute wavenumber in cm⁻¹, or null while none
// is entered (then 532 nm is assumed).
export const shiftOn = writable(false);
export const laserWn = writable<number | null>(null);
// The electromagnetic regions marked on the chart: the strip of names above
// the plot, the dashed borders and the tint fading from them. One switch for
// all three, since a border with no name says nothing.
export const showRegions = writable(true);

// Isotopologue bands are in or out of the chart entirely, rather than
// hidden where they stand: with them out, the lanes and the sub-lane
// stagger are recomputed without them. That is the difference from the
// legend's own isotope chip, which only hides the bars.
//
// Off by default. A labelled twin is a control experiment rather than a
// band anyone is trying to identify, and switching them all on doubles the
// crowding in whichever region a deuteration study covered.
export const showIsotopes = writable(false);

// Which claims count, and what happens to a band once none of its own do.
//
// The first is a set of techniques switched off (the sidebar's
// Techniques): a claim made with one greys and folds in the card, and stops
// counting as a reference. A set of the excluded rather than of the
// accepted, so a technique the filter does not list (mioirs) is never
// silently dropped. Empty by default, in either view: the IR | Raman switch
// picks the selection rule, not the evidence, so a Raman claim counts for a
// band in the infrared view until the Raman family is switched off here.
//
// Computational is one of them, and counted by default too. A calculation is
// evidence, and a band whose only evidence is one is a band the atlas is
// reporting, not a band it doubts; greying it before anybody asked reads as
// a caveat about the chemistry rather than an answer to a question about
// method.
export const chartFilter = writable<ClaimFilter>(emptyFilter());
/* The rest of the chart's selection, beyond its filter: bands switched off by
   hand, the wavenumber range, and a band scope carried over from the
   References page. That page has its own; the transfer buttons copy one
   page's selection onto the other. Single claims switched off by hand live
   in the filter itself (filter.claims), since they decide whether a claim
   counts exactly as a technique does. */
export const chartHiddenBands = writable<ReadonlySet<string>>(new Set());
export const chartRange = writable<[number, number] | null>(null);
export const chartScope = writable<ReadonlySet<string> | null>(null);
// The second is one three-way choice per condition (the sidebar's Band
// States): the band's own look (hollow, faded), drawn plain, or out of the
// chart with the lanes re-laid without it.
export const inactiveMode = writable<BandStateMode>('look');
export const unreferencedMode = writable<BandStateMode>('look');

/* ── Which sidebar sections are open ── */
export const chartSelOpen = writable(true);
export const spectroscopyOpen = writable(true);
export const appearanceOpen = writable(true);
export const axisOpen = writable(false);
export const bandStatesOpen = writable(true);
export const groupFilterOpen = writable(true);
export const showTechniques = writable(false);
export const showPhases = writable(false);
export const showElements = writable(false);
/* Which families (IR, Raman) and phase parts (Form, Medium) are open.
   Closed to begin with: opening a section shows its groups, and a group
   shows its rows only when asked. */
export const openGroups = writable<ReadonlySet<string>>(new Set());

/* ── The selected band ──
   Reported by the chart, drawn by the sidebar. The chart keeps owning the
   selection, because the highlight and the arcs to the band's partners belong
   to it; this is the copy the side column reads. */
export const selectedHit = writable<{ tipData: TipData; color: string } | null>(null);
/* Opened by the first band clicked, and closed only on purpose. Dismissing
   a band leaves the column standing and empty rather than shutting it: the
   chart would otherwise jump a third of its width wider every time somebody
   clicked past a band, which is worse than an empty column. */
export const sideOpen = writable(false);
export const bandClearNonce = writable(0);
export const bandPlayNonce = writable(0);
/** A band to scroll to and select, sent from another page. */
export const focusBand = writable<{ id: string; nonce: number } | null>(null);

/* ── Derived ── */
export const shiftZero = derived([shiftOn, laserWn], ([on, wn]) => (on ? (wn ?? DEFAULT_LASER_WN) : null));
export const techniqueLabel = derived(spectroscopy, s => (s === 'raman' ? 'Raman' : 'IR'));
const inactiveTag = derived(spectroscopy, s => (s === 'raman' ? 'raman-inactive' : 'ir-inactive'));

const isExactly = (groups: readonly string[], enabled: ReadonlySet<string>) =>
  groups.length === enabled.size && groups.every(g => enabled.has(g));

/** Which set the current selection is, or null when it matches none. */
export const activeSetKey = derived([dataset, enabledGroups], ([d, enabled]) => {
  if (!d) return null;
  if (enabled.size === Object.keys(d.groups).length) return 'all';
  for (const st of Object.values(d.sets ?? {})) if (isExactly(st.groups, enabled)) return st.key;
  return null;
});

// A set can also restrict phases (the gas-only one drops the adsorbed
// bands of CO₂ and methanol). It applies while the selection is exactly
// that set, the same match the filter uses to show the set as chosen.
const activePhases = derived([dataset, enabledGroups], ([d, enabled]) => {
  if (!d?.sets) return null;
  for (const s of Object.values(d.sets)) {
    if (s.phases?.length && isExactly(s.groups, enabled)) return s.phases;
  }
  return null;
});

const baseBands = derived([dataset, showIsotopes, activePhases], ([d, iso, phases]) =>
  d
    ? (iso ? d.bands : d.bands.filter(b => !b.isotopologue_of))
        .filter(b => !phases || !b.phase || phases.includes(b.phase))
    : [],
);

// The bands the chart is handed: the two Band States that say "hidden" take
// theirs out here. Unreferenced is read against the same excluded
// techniques the card greys its claims with, so switching off the only
// technique a band was measured with moves it into this state like any
// band without a claim in the chosen spectroscopy.
export const chartBands = derived(
  [baseBands, chartHiddenBands, chartScope, inactiveMode, inactiveTag, unreferencedMode, chartFilter],
  ([base, hidden, scope, inMode, inTag, unMode, filter]) => base
    .filter(b => !hidden.has(b.id) && (!scope || scope.has(b.id)))
    .filter(b => inMode !== 'hidden' || !b.tags.includes(inTag))
    .filter(b => unMode !== 'hidden' || isReferenced(b, filter)),
);

/** How many bands in the enabled groups carry each technique, form, medium
 *  and element in at least one claim: the chart sections' row counts. */
export const chartFilterCounts = derived([baseBands, enabledGroups, chartFilter], ([base, enabled, filter]) =>
  countClaims(base.filter(b => enabled.has(b.group)).map(b => b.references), filter.elementScope),
);

/* What the chart shows right now, for the Selection header: the drawn bands
   and the claims that count on them. */
export const chartShown = derived([chartBands, enabledGroups, chartRange], ([bands, enabled, range]) =>
  bands.filter(b => enabled.has(b.group) && overlaps(b, range)),
);
/* The first number of every filter row: the same count, over what is shown
   now and only the claims that count. */
export const chartShownCounts = derived([chartShown, chartFilter], ([shown, filter]) =>
  countClaims(shown.map(b => b.references.filter(r => !claimExcluded(r, filter))), filter.elementScope),
);
export const chartLive = derived([chartShown, chartFilter], ([shown, filter]) =>
  `${shown.length} bands · ${shown.reduce((n, b) => n + b.references.filter(r => !claimExcluded(r, filter)).length, 0)} claims`,
);

export const legendCats = derived([dataset, chartBands, enabledGroups, colorDim], ([d, bands, enabled, dim]) =>
  d ? getLegendCategories(bands, d.groups, enabled, dim) : [],
);

// Passed the live filters so a tag whose bands are all hidden by another
// filter greys out too, rather than looking available when it is not.
export const legendTags = derived(
  [dataset, chartBands, enabledGroups, hiddenCats, colorDim, hiddenTags, tagIsolate, spectroscopy],
  ([d, bands, enabled, cats, dim, tags, isolate, spec]) =>
    d ? getLegendTags(bands, enabled, { hiddenCats: cats, colorDim: dim, hiddenTags: tags, tagIsolate: isolate, spectroscopy: spec }) : [],
);

/* The legend's technique chips are the Techniques section by another way
   in, not a band filter. Hiding "transmission" used to take out every band
   with any transmission claim, which answered a different question from
   the sidebar's and contradicted it; now a click stops those claims
   counting, exactly as the sidebar row does. An umbrella chip switches its
   family. The one exception to "matching uses the full tag list": a hover
   still asks whether the band carries the tag, which is still true. */
function techniqueMembers(tag: string): string[] | null {
  if (tagRole(tag) !== 'technique') return null;
  if (tag === 'infrared') return [...IR_TECHNIQUES];
  if (tag === 'raman') return [...RAMAN_TECHNIQUES];
  // A technique takes its refinements along: the ATR chip is ATR-SEIRAS too.
  return techniqueWithRefinements(tag);
}
/* The phase chips the same way: a form chip (free, dissolved, adsorbed,
   surface, lattice) or a medium chip (in vacuum, in gas, in liquid, in
   matrix) is the Phases section by another way in, so a click stops those
   claims counting rather than hiding every band that has one. The other
   phase-role tags (undissociated, frustrated-mode) describe the band, not
   a claim, and stay ordinary band filters. */
function phaseOfTag(tag: string): { part: PhasePart; key: string } | null {
  for (const part of PHASE_PARTS) {
    const row = part.rows.find(r => r.tag === tag);
    if (row) return { part: part.key, key: row.key };
  }
  return null;
}

/* What the legend draws as off: the band filter's own hidden tags, plus
   every technique chip whose techniques are all switched off and every
   form or medium chip that is. */
export const legendHiddenTags = derived([hiddenTags, legendTags, chartFilter], ([hidden, tags, filter]) => {
  const off = new Set(hidden);
  for (const t of tags) {
    const members = techniqueMembers(t.key);
    if (members?.every(m => filter.techniques.has(m))) off.add(t.key);
    const ph = phaseOfTag(t.key);
    if (ph && phaseExcluded(filter, ph.part).has(ph.key)) off.add(t.key);
  }
  return off;
});

export const sideModes = derived([selectedHit, vibrations], ([hit, vib]) =>
  hit ? linkedModesFor(vib, hit.tipData.vibrationModeIds) : [],
);

// The other technique's tag is not shown, so an isolate on it would leave
// an empty chart with no chip to undo it from.
derived([tagIsolate, spectroscopy], x => x).subscribe(([isolate, spec]) => {
  if (isolate === (spec === 'raman' ? 'ir-inactive' : 'raman-inactive')) tagIsolate.set(null);
});

/* ── Actions ── */

/** On load: the chart opens on DEFAULT_SET's groups. */
export function openDefaultSet() {
  const d = get(dataset);
  if (!d) return;
  const start = d.sets?.[DEFAULT_SET];
  enabledGroups.set(new Set(start ? start.groups : Object.keys(d.groups)));
}

/** Pick a set by key; 'all', or a key no set has, enables every group. */
export function chooseSet(key: string) {
  const d = get(dataset);
  if (!d) return;
  // "custom" is only ever shown, never chosen: it means the selection
  // matches no set, so picking it should leave things alone.
  if (key === 'custom') return;
  const chosen = d.sets?.[key];
  enabledGroups.set(new Set(chosen ? chosen.groups : Object.keys(d.groups)));
}

export function toggleGroup(key: string, enabled: boolean) {
  enabledGroups.update(g => {
    const next = new Set(g);
    if (enabled) next.add(key); else next.delete(key);
    return next;
  });
}

/** Double-click a family: only that one; asked again, every family. */
export function groupOnly(key: string) {
  const d = get(dataset);
  if (!d) return;
  enabledGroups.update(g => (g.size === 1 && g.has(key) ? new Set(Object.keys(d.groups)) : new Set([key])));
}

export function setColorDim(dim: ColorDim) {
  colorDim.set(dim);
  hiddenCats.set(new Set());
}

/** A new quantity opens the way it is usually drawn: wavenumber reversed. */
export function setAxis(property: AxisProperty, unit = AXES[property].defaultUnit) {
  if (property !== get(axisProperty)) axisReversed.set(AXES[property].reversed);
  axisProperty.set(property);
  axisUnit.set(unit);
}

export function toggleCat(cat: string, visible: boolean) {
  hiddenCats.update(h => {
    const next = new Set(h);
    if (!visible) next.add(cat); else next.delete(cat);
    return next;
  });
}

export function isolateCat(cat: string) {
  // Checked directly against current hiddenCats rather than trusting a
  // "was it visible" flag carried on the event — same fix as the tag
  // legend's debounce, just inspecting live state instead since
  // categories are single-valued and don't need a separate isolate var.
  const allKeys = get(legendCats).map(c => c.key);
  const h = get(hiddenCats);
  const isolatedToThis = h.size === allKeys.length - 1 && !h.has(cat);
  hiddenCats.set(isolatedToThis ? new Set() : new Set(allKeys.filter(k => k !== cat)));
}

export function toggleTag(tag: string, visible: boolean) {
  const members = techniqueMembers(tag);
  if (members) {
    chartFilter.update(f => setTechniques(f, members, visible));
    return;
  }
  const ph = phaseOfTag(tag);
  if (ph) {
    chartFilter.update(f => setPhase(f, ph.part, ph.key, visible));
    return;
  }
  // A single click always exits isolate mode first and applies the
  // toggle from a clean (all-visible) slate, rather than against
  // whatever hiddenTags isolate left behind — guarantees the individual
  // toggle is never left stuck in an inconsistent state.
  if (get(tagIsolate)) {
    tagIsolate.set(null);
    hiddenTags.set(new Set([tag]));
    return;
  }
  hiddenTags.update(h => {
    const next = new Set(h);
    if (!visible) next.add(tag); else next.delete(tag);
    return next;
  });
}

// Isolate: show ONLY bands carrying this one tag. Unlike the category
// legend (isolateCat), a band can carry several tags at once, so
// "hide every tag except this one" doesn't work here — combined with the
// hide-if-ANY-hidden-tag rule the chart otherwise uses, that would also
// hide this tag's own bands whenever they carry a second tag too (often
// all of them). tagIsolate is a separate filter the chart applies
// instead of hiddenTags entirely while it's set — see chart.ts.
export function isolateTag(tag: string) {
  const members = techniqueMembers(tag);
  if (members) {
    chartFilter.update(f => onlyTechniques(f, members));
    return;
  }
  const ph = phaseOfTag(tag);
  if (ph) {
    chartFilter.update(f => onlyPhase(f, ph.part, [ph.key]));
    return;
  }
  tagIsolate.update(t => (t === tag ? null : tag));
  hiddenTags.set(new Set());
}

export function selectBand(hit: { tipData: TipData; color: string } | null) {
  selectedHit.set(hit);
  if (hit) sideOpen.set(true);
  bandPlayNonce.update(n => n + 1);
}

export function closeBandSide() {
  sideOpen.set(false);
  // Let the chart go of the band too, or clicking it again would not reopen
  // the column: the same band selected twice is not a change.
  bandClearNonce.update(n => n + 1);
}
