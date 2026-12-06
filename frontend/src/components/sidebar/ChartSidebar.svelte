<!--
  The band chart's controls in the open sidebar: Selection, the selection
  rule, Appearance, the x axis, which claims count, and the species families
  with the band states. All state is in lib/state/chart.ts; `transfer` asks
  the shell to carry the selection over to the References page.
-->
<script lang="ts">
  import { toggleClaim } from '../../lib/claimFilter';
  import { dataset, claimElementList, sortedGroupKeys, labels, toggled } from '../../lib/state/data';
  import {
    COLOR_DIM_OPTIONS, setColorDim, setAxis, chooseSet, toggleGroup, groupOnly,
    chartFilter, chartHiddenBands, chartRange, chartScope, chartSelOpen, chartLive,
    chartFilterCounts, chartShownCounts, spectroscopy, spectroscopyOpen,
    colorDim, appearanceOpen, showRegions, axisProperty, axisUnit, axisReversed, axisOpen,
    shiftOn, laserWn, showTechniques, showPhases, showElements, openGroups,
    enabledGroups, showIsotopes, bandStatesOpen, groupFilterOpen, inactiveMode, unreferencedMode,
  } from '../../lib/state/chart';
  import type { ColorDim } from '../../lib/types';
  import SelectionPanel from '../SelectionPanel.svelte';
  import SpectroscopySwitch from '../SpectroscopySwitch.svelte';
  import SectionHead from '../SectionHead.svelte';
  import Dropdown from '../Dropdown.svelte';
  import LookPill from '../LookPill.svelte';
  import AxisSelect from '../AxisSelect.svelte';
  import ClaimFilterPanel from '../ClaimFilterPanel.svelte';
  import Sidebar from '../Sidebar.svelte';
  import Divider from './Divider.svelte';

  // The dropdown hands back a plain string; this narrows it.
  const pickColorDim = (v: string) => setColorDim(v as ColorDim);
</script>

{#if $dataset}
<SelectionPanel
  action="Collect references"
  to="references"
  actionTitle="Open the References page with the claims of the bands this chart draws now, under the same filters"
  hiddenBands={$chartHiddenBands}
  hiddenClaims={$chartFilter.claims}
  range={$chartRange}
  scope={$chartScope}
  scopeFrom="References"
  bandLabel={$labels.band}
  claimLabel={$labels.claim}
  bind:open={$chartSelOpen}
  live={$chartLive}
  on:transfer
  on:restoreBand={e => ($chartHiddenBands = toggled($chartHiddenBands, e.detail.id))}
  on:restoreClaim={e => ($chartFilter = toggleClaim($chartFilter, e.detail.id))}
  on:restoreAll={() => { $chartHiddenBands = new Set(); $chartFilter = { ...$chartFilter, claims: new Set() }; }}
  on:clearRange={() => ($chartRange = null)}
  on:clearScope={() => ($chartScope = null)}
/>

<Divider strong />

<SpectroscopySwitch value={$spectroscopy} bind:open={$spectroscopyOpen} on:change={e => ($spectroscopy = e.detail.value)} />

<Divider />

<section>
  <!-- Appearance, not Color by: the section holds the colour
       dimension, the looks a band takes and the marking of the
       spectral regions, and only the first of those is a colour.
       The dropdown says "Color by" itself now that the heading
       no longer does. -->
  <SectionHead title="Appearance" bind:open={$appearanceOpen}
    summary={COLOR_DIM_OPTIONS.find(o => o.dim === $colorDim)?.label.toLowerCase() ?? $colorDim} />
  {#if $appearanceOpen}
  <Dropdown
    value={$colorDim}
    options={COLOR_DIM_OPTIONS.map(o => ({ value: o.dim, label: `Color by ${o.label.toLowerCase()}` }))}
    label="Color by"
    on:change={e => pickColorDim(e.detail.value)}
  />
  <!-- The one look left here is the regions'. The looks of the
       inactive and unreferenced bands moved to Band States, where
       each is one three-way choice with its filter rather than a
       pill here and a second pill there. -->
  <div class="look-pills">
    <LookPill
      look="region"
      on={$showRegions}
      title={$showRegions
        ? 'The electromagnetic regions are marked: named above the plot, with a dashed line at each border. Click to take them off'
        : 'Mark the electromagnetic regions: name them above the plot and draw a dashed line at each border'}
      on:toggle={e => ($showRegions = e.detail.on)}
    >spectral regions</LookPill>
  </div>
  {/if}
</section>

<Divider />

<AxisSelect
  axisProperty={$axisProperty}
  axisUnit={$axisUnit}
  shiftOn={$shiftOn}
  laserWn={$laserWn}
  reversed={$axisReversed}
  bind:open={$axisOpen}
  on:axisChange={e => setAxis(e.detail.property, e.detail.unit)}
  on:reverseToggle={e => ($axisReversed = e.detail.on)}
  on:shiftToggle={e => ($shiftOn = e.detail.on)}
  on:laserChange={e => ($laserWn = e.detail.wn)}
/>

<Divider strong />

<ClaimFilterPanel
  bind:filter={$chartFilter}
  counts={$chartFilterCounts}
  shown={$chartShownCounts}
  elements={$claimElementList}
  unit="bands"
  bind:showTechniques={$showTechniques}
  bind:showPhases={$showPhases}
  bind:showElements={$showElements}
  bind:openGroups={$openGroups}
/>

<Divider strong />

<Sidebar
  groups={$dataset.groups}
  sets={$dataset.sets}
  sortedKeys={$sortedGroupKeys}
  enabledGroups={$enabledGroups}
  showIsotopes={$showIsotopes}
  bind:bandStatesOpen={$bandStatesOpen}
  bind:groupFilterOpen={$groupFilterOpen}
  inactiveMode={$inactiveMode}
  unreferencedMode={$unreferencedMode}
  spectroscopy={$spectroscopy}
  on:groupToggle={e => toggleGroup(e.detail.key, e.detail.enabled)}
  on:groupOnly={e => groupOnly(e.detail.key)}
  on:setSelect={e => chooseSet(e.detail.key)}
  on:isotopeToggle={e => ($showIsotopes = e.detail.enabled)}
  on:inactiveMode={e => ($inactiveMode = e.detail.mode)}
  on:unreferencedMode={e => ($unreferencedMode = e.detail.mode)}
/>
{/if}

<style>
  /* One look to a line. Side by side they read as part of the colour choice
     above rather than as three separate cuts, and the pill shapes, which are
     what say what each switch does to a band, get lost in the wrap. */
  .look-pills {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 5px;
    margin-top: 4px;
  }
</style>
