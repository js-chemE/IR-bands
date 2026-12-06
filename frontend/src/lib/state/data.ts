/**
 * The atlas's data as loaded, and what every page reads off it.
 *
 * App.svelte fills the four writables once on mount; nothing else writes them.
 * The derived stores are the lookups more than one page needs.
 */
import { writable, derived } from 'svelte/store';
import type { Dataset, RefMap, Vibrations } from '../types';
import { shortCite } from '../citations';

export const dataset = writable<Dataset | null>(null);
export const refs = writable<RefMap>(null);
export const vibrations = writable<Vibrations>({ molecules: [] });
export const tagTips = writable<Record<string, { tip: string }>>({});

/** Every element any claim names: the Elements section's rows. */
export const claimElementList = derived(dataset, d =>
  d ? [...new Set(d.bands.flatMap(b => b.references.flatMap(r => r.specimen_elements ?? [])))] : [],
);

/** Group keys in the order their first lane appears on the chart. */
export const sortedGroupKeys = derived(dataset, d => {
  if (!d) return [];
  const minLane = new Map<string, number>();
  for (const b of d.bands) {
    const cur = minLane.get(b.group) ?? Infinity;
    if (b.lane < cur) minLane.set(b.group, b.lane);
  }
  return Object.keys(d.groups).sort(
    (a, b) => (minLane.get(a) ?? Infinity) - (minLane.get(b) ?? Infinity),
  );
});

const bandById = derived(dataset, d => new Map((d?.bands ?? []).map(b => [b.id, b])));
const claimById = derived(dataset, d => new Map((d?.bands ?? []).flatMap(b =>
  b.references.filter(r => r.id != null).map(r => [r.id as number, { band: b, ref: r }] as const))));

/** How the Selection panels name a band switched off by hand, and a claim. */
export const labels = derived([bandById, claimById, refs], ([bands, claims, r]) => ({
  band: (id: string) => bands.get(id)?.short ?? id,
  claim: (id: number) => {
    const c = claims.get(id);
    return c ? `#${id} ${c.band.short} · ${shortCite(r?.[c.ref.key] ?? {}, c.ref.key)}` : `#${id}`;
  },
}));

/** A set with one key flipped, as a new set so a store sees the change. */
export const toggled = <T,>(set: ReadonlySet<T>, key: T): ReadonlySet<T> => {
  const next = new Set(set);
  if (next.has(key)) next.delete(key); else next.add(key);
  return next;
};

/** Whether a band reaches into a wavenumber range; no range means everywhere. */
export const overlaps = (b: { wn_min: number; wn_max: number }, r: [number, number] | null) =>
  !r || (b.wn_max >= r[0] && b.wn_min <= r[1]);
