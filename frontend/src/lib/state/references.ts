/**
 * The References page's state: how it groups, what it lists, which claims count.
 *
 * Its filter is its own, separate from the chart's, so narrowing one page
 * never quietly narrows the other; the transfer buttons (transfer.ts) copy
 * one onto the other on purpose.
 */
import { writable, derived } from 'svelte/store';
import { emptyFilter, countClaims, claimExcluded, type ClaimFilter } from '../claimFilter';
import { GROUP_DIMS, type GroupDim } from '../refGrouping';
import type { RefCounts } from '../../components/ReferencesPage.svelte';
import { dataset, overlaps } from './data';

// The two grouping dimensions, outer then inner. Every pair is legal except
// the same dimension twice, which the guard below resolves by moving the
// inner one along.
export const refGroupBy = writable<GroupDim>('reference');
export const refThenBy = writable<GroupDim>('group');
derived([refGroupBy, refThenBy], x => x).subscribe(([by, then]) => {
  if (then === by) refThenBy.set(GROUP_DIMS.find(d => d.key !== by)!.key);
});

// What lists its citations on the page: bands, modes, Knowledge.
export const refIncludeBands = writable(true);
export const refIncludeModes = writable(false);
export const refIncludeKnowledge = writable(false);
export const refIncludeOpen = writable(false);

// Which claims are listed: the same Techniques, Phases and Elements
// sections as the band chart.
export const refFilter = writable<ClaimFilter>(emptyFilter());
export const refShowTechniques = writable(false);
export const refShowPhases = writable(false);
export const refShowElements = writable(false);
export const refOpenGroups = writable<ReadonlySet<string>>(new Set());

// Reported by the page whenever it rebuilds, so the sidebar can say how much
// of each kind the current filters actually leave on screen.
export const refCounts = writable<RefCounts | null>(null);

// The rest of the selection: bands switched off by hand, a wavenumber range,
// and a band scope carried over from the chart.
export const refHiddenBands = writable<ReadonlySet<string>>(new Set());
export const refRange = writable<[number, number] | null>(null);
export const refScope = writable<ReadonlySet<string> | null>(null);
export const refSelOpen = writable(true);

/* How the page lists a claim that does not count (filtered out, or switched
   off by hand): faint, plain, or not at all. The page's own Band States: it
   never changes what counts, only how it is shown. */
export type ClaimOffMode = 'faint' | 'plain' | 'hidden';
export const refOffMode = writable<ClaimOffMode>('faint');
export const refOffOpen = writable(true);
export const OFF_MODES = [
  { value: 'faint', label: 'faint', look: 'faded' as const, title: 'Listed, faint, with the switch that brings it back' },
  { value: 'plain', label: 'plain', title: 'Listed like any other claim; it still does not count' },
  { value: 'hidden', label: 'hidden', title: 'Not listed at all; restore it under Selection' },
];

/** Claims per value, over every claim: each claim is its own unit here. */
export const refFilterCounts = derived([dataset, refFilter], ([d, filter]) =>
  countClaims((d?.bands ?? []).flatMap(b => b.references.map(r => [r])), filter.elementScope),
);

const refListed = derived([dataset, refScope, refHiddenBands, refRange], ([d, scope, hidden, range]) =>
  (d?.bands ?? []).filter(b => (!scope || scope.has(b.id)) && !hidden.has(b.id) && overlaps(b, range)),
);
export const refShownCounts = derived([refListed, refFilter], ([listed, filter]) =>
  countClaims(listed.flatMap(b => b.references.filter(r => !claimExcluded(r, filter)).map(r => [r])), filter.elementScope),
);
export const refLive = derived(refCounts, c => (c ? `${c.claimsShown} claims · ${c.papersShown} sources` : ''));
