/**
 * The two transfer buttons: one page's selection copied onto the other.
 * The caller switches the page.
 */
import { get } from 'svelte/store';
import { cloneFilter, claimExcluded } from '../claimFilter';
import { dataset, overlaps } from './data';
import { chartFilter, chartHiddenBands, chartRange, chartScope, chartSelOpen, chartBands, enabledGroups } from './chart';
import { refFilter, refHiddenBands, refRange, refScope, refSelOpen } from './references';

/** Band chart → References: the claims of the bands the chart is drawing now. */
export function collectReferences() {
  const range = get(chartRange);
  const enabled = get(enabledGroups);
  refFilter.set(cloneFilter(get(chartFilter)));
  refHiddenBands.set(new Set(get(chartHiddenBands)));
  refRange.set(range);
  refScope.set(new Set(get(chartBands).filter(b => enabled.has(b.group) && overlaps(b, range)).map(b => b.id)));
  refSelOpen.set(true);
}

/** References → band chart: the bands that still have a counted claim in the list. */
export function showBands() {
  const d = get(dataset);
  if (!d) return;
  const filter = get(refFilter);
  const hidden = get(refHiddenBands);
  const range = get(refRange);
  const scope = get(refScope);
  chartFilter.set(cloneFilter(filter));
  chartHiddenBands.set(new Set(hidden));
  chartRange.set(range);
  chartScope.set(new Set(d.bands
    .filter(b => (!scope || scope.has(b.id)) && !hidden.has(b.id) && overlaps(b, range))
    .filter(b => b.references.some(r => !claimExcluded(r, filter)))
    .map(b => b.id)));
  chartSelOpen.set(true);
}
