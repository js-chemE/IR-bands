<!--
  The band chart page's content: the chart and its legend on the left, the
  selected band's column on the right. All state is in lib/state/chart.ts;
  navigateRef and navigateMode go up to the shell, which owns the pages.
-->
<script lang="ts">
  import { toggleClaim, toggleClaims } from '../lib/claimFilter';
  import { dataset, refs, vibrations, tagTips, toggled } from '../lib/state/data';
  import {
    chartBands, chartRange, enabledGroups, colorDim, hiddenCats, hiddenTags, tagIsolate,
    axisProperty, axisUnit, shiftZero, axisReversed, spectroscopy, inactiveMode, unreferencedMode,
    chartFilter, chartHiddenBands, showRegions, legendHoveredCat, legendHoveredTag, focusBand,
    legendCats, legendTags, legendHiddenTags, selectedHit, sideOpen, sideModes,
    bandClearNonce, bandPlayNonce,
    selectBand, closeBandSide, toggleCat, isolateCat, toggleTag, isolateTag,
  } from '../lib/state/chart';
  import BandChart from './BandChart.svelte';
  import ColorLegend from './ColorLegend.svelte';
  import TagLegend from './TagLegend.svelte';
  import BandCard from './BandCard.svelte';

  export let presenting = false;
</script>

{#if $dataset}
<!-- A row, so the sidebar is a sibling of the plot AND the legend and
     the vertical scrollbar stays on the plot, to the sidebar's left.
     Inside the scroller it would have scrolled away with the lanes and
     pushed the scrollbar out to the window's edge. -->
<div class="chart-row">
<div class="chart-main">
<div class="chart-scroll">
  <BandChart
    range={$chartRange}
    on:range={e => ($chartRange = e.detail.range)}
    on:select={e => selectBand(e.detail.hit)}
    clearNonce={$bandClearNonce}
    {presenting}
    bands={$chartBands}
    groups={$dataset.groups}
    refs={$refs}
    vibrations={$vibrations}
    enabledGroups={$enabledGroups}
    colorDim={$colorDim}
    hiddenCats={$hiddenCats}
    hiddenTags={$hiddenTags}
    tagIsolate={$tagIsolate}
    axisProperty={$axisProperty}
    axisUnit={$axisUnit}
    shiftZero={$shiftZero}
    reversed={$axisReversed}
    spectroscopy={$spectroscopy}
    looks={{ inactive: $inactiveMode === 'look', unreferenced: $unreferencedMode === 'look' }}
    claimFilter={$chartFilter}
    showRegions={$showRegions}
    hoveredCat={$legendHoveredCat}
    hoveredTag={$legendHoveredTag}
    focusBand={$focusBand}
    on:navigateRef
    on:navigateMode
  />
</div>
<div class="legend-box">
  <ColorLegend
    categories={$legendCats}
    hiddenCats={$hiddenCats}
    on:catToggle={e => toggleCat(e.detail.cat, e.detail.visible)}
    on:catDblClick={e => isolateCat(e.detail.cat)}
    on:catHover={e => ($legendHoveredCat = e.detail.cat)}
  />
  {#if $legendTags.length > 0}
    <hr class="legend-divider" />
    <TagLegend
      tags={$legendTags}
      hiddenTags={$legendHiddenTags}
      tagIsolate={$tagIsolate}
      tagTips={$tagTips}
      on:tagToggle={e => toggleTag(e.detail.tag, e.detail.visible)}
      on:tagDblClick={e => isolateTag(e.detail.tag)}
      on:tagHover={e => ($legendHoveredTag = e.detail.tag)}
    />
  {/if}
</div>
</div><!-- chart-main -->

{#if $sideOpen}
  <aside class="band-side">
    {#if $selectedHit}
      <BandCard
        td={$selectedHit.tipData}
        color={$selectedHit.color}
        full
        fill
        linkedModes={$sideModes}
        playNonce={$bandPlayNonce}
        hideable
        on:hideBand={e => ($chartHiddenBands = toggled($chartHiddenBands, e.detail.id))}
        on:toggleClaim={e => ($chartFilter = toggleClaim($chartFilter, e.detail.id))}
        on:toggleClaims={e => ($chartFilter = toggleClaims($chartFilter, e.detail.ids))}
        on:navigateRef
        on:navigateMode
      />
    {:else}
      <p class="side-empty">
        No band selected. Click one in the chart to read it here, or
        <button class="side-empty-link" on:click={closeBandSide}>close the panel</button>.
      </p>
    {/if}
  </aside>
{/if}
</div><!-- chart-row -->
{/if}

<style>
  /* The chart page is a row: everything the chart owns on the left, the
     selected band's sidebar on the right. Both stretch, so the sidebar is a
     column the full height of the page rather than a card at the top of one. */
  .chart-row {
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    align-items: stretch;
    gap: 12px;
  }

  .chart-main {
    flex: 1 1 auto;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }

  .band-side {
    flex: 0 0 var(--band-panel-w);
    min-height: 0;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    padding: 10px 12px 12px;
    background: var(--surface);
    border-left: 1px solid var(--line-panel);
    /* The page's own padding would otherwise leave the sidebar floating off
       the right edge; it runs to it instead, the way a sidebar does. */
    margin-right: -40px;
  }

  /* The empty column says what it is waiting for, in the same quiet grey the
     card's own hint line uses, and carries the only way to close the column.
     There is no ✕ over the card: a band's detail is what the column is for,
     and a close button sitting on top of it all day is chrome competing with
     content. Clearing the band (a click on empty chart) is the step before
     closing anyway, and that is where the offer belongs. */
  .side-empty {
    margin: 10px 2px 0;
    font-size: var(--t-tip-hint-size);
    color: var(--t-tip-hint-color);
    line-height: 1.6;
  }

  .side-empty-link {
    padding: 0;
    background: none;
    border: none;
    font: inherit;
    color: var(--brand-700);
    text-decoration: underline;
    cursor: pointer;
  }

  /* Chart itself scrolls internally so the legend below stays pinned in
     view regardless of how tall the lane stack gets. flex-grow:0 keeps it
     sized to its own content (no leftover blank space above the legend
     when there are few enough lanes to fit); flex-shrink:1 still lets it
     shrink down to the available space (enabling internal scroll) once the
     lane stack grows past that. */
  .chart-scroll {
    flex: 0 1 auto;
    min-height: 0;
    overflow-y: auto;
    overflow-x: hidden;
  }

  .legend-box {
    flex: 0 0 auto;
    border: 1px solid var(--line-panel);
    border-radius: 6px;
    margin: 4px 0 8px;
    background: white;
  }

  .legend-divider {
    border: none;
    border-top: 1px solid var(--surface-hover);
    margin: 0;
  }
</style>
