<!--
  The References page's controls in the open sidebar: Selection, grouping,
  what lists its papers, which claims count and how switched-off claims are
  shown. All state is in lib/state/references.ts; `transfer` asks the shell to
  carry the selection over to the band chart.
-->
<script lang="ts">
  import { toggleClaim } from '../../lib/claimFilter';
  import { GROUP_DIMS, type GroupDim } from '../../lib/refGrouping';
  import { claimElementList, labels, toggled } from '../../lib/state/data';
  import {
    OFF_MODES, type ClaimOffMode,
    refGroupBy, refThenBy, refIncludeBands, refIncludeModes, refIncludeKnowledge, refIncludeOpen,
    refFilter, refShowTechniques, refShowPhases, refShowElements, refOpenGroups, refCounts,
    refHiddenBands, refRange, refScope, refSelOpen, refOffMode, refOffOpen,
    refFilterCounts, refShownCounts, refLive,
  } from '../../lib/state/references';
  import SelectionPanel from '../SelectionPanel.svelte';
  import SectionHead from '../SectionHead.svelte';
  import Dropdown from '../Dropdown.svelte';
  import ClaimFilterPanel from '../ClaimFilterPanel.svelte';
  import ModeSwitch from '../ModeSwitch.svelte';
  import Divider from './Divider.svelte';

  // The dropdowns hand back plain strings; these narrow them.
  const asGroupDim = (v: string) => v as GroupDim;
  const setOffMode = (v: string) => { $refOffMode = v as ClaimOffMode; };
</script>

<SelectionPanel
  action="Show bands"
  to="chart"
  actionTitle="Open the band chart with the bands that still have a counted claim here, under the same filters"
  hiddenBands={$refHiddenBands}
  hiddenClaims={$refFilter.claims}
  range={$refRange}
  scope={$refScope}
  scopeFrom="the band chart"
  bandLabel={$labels.band}
  claimLabel={$labels.claim}
  bind:open={$refSelOpen}
  live={$refLive}
  on:transfer
  on:restoreBand={e => ($refHiddenBands = toggled($refHiddenBands, e.detail.id))}
  on:restoreClaim={e => ($refFilter = toggleClaim($refFilter, e.detail.id))}
  on:restoreAll={() => { $refHiddenBands = new Set(); $refFilter = { ...$refFilter, claims: new Set() }; }}
  on:clearRange={() => ($refRange = null)}
  on:clearScope={() => ($refScope = null)}
/>

<Divider strong />

<section>
  <h3>Group by</h3>
  <Dropdown
    value={$refGroupBy}
    options={GROUP_DIMS.map(d => ({ value: d.key, label: d.label, title: d.hint }))}
    label="Group by"
    on:change={e => ($refGroupBy = asGroupDim(e.detail.value))}
  />
</section>

<section>
  <h3>Then by</h3>
  <Dropdown
    value={$refThenBy}
    options={GROUP_DIMS.filter(d => d.key !== $refGroupBy).map(d => ({ value: d.key, label: d.label, title: d.hint }))}
    label="Then by"
    on:change={e => ($refThenBy = asGroupDim(e.detail.value))}
  />
</section>

<Divider />

<!-- What lists its papers here: the bands, the modes, the Knowledge cards. -->
<section>
  <!-- A disclosure like Techniques and Phases, with how many of the
       three are on beside it, so a closed section still says it. -->
  <SectionHead title="Include" bind:open={$refIncludeOpen}
    summary={`${[$refIncludeBands, $refIncludeModes, $refIncludeKnowledge].filter(Boolean).length} / 3`} />
  {#if $refIncludeOpen}
  <button
    class="include-row"
    class:off={!$refIncludeBands}
    aria-pressed={$refIncludeBands}
    title="Every band that cites the paper, with its wavenumber and surface"
    on:click={() => ($refIncludeBands = !$refIncludeBands)}
  >
    <span class="inc-label">Claims</span>
    {#if $refCounts}
      <span class="count" title="{$refCounts.claimsShown} claims listed and counted now, of {$refCounts.claimsTotal} in the atlas">{$refCounts.claimsShown} / {$refCounts.claimsTotal}</span>
    {/if}
  </button>
  <button
    class="include-row"
    class:off={!$refIncludeModes}
    aria-pressed={$refIncludeModes}
    title="Normal modes that cite a paper without a band attached"
    on:click={() => ($refIncludeModes = !$refIncludeModes)}
  >
    <span class="inc-label">Normal modes</span>
    {#if $refCounts}
      <span class="count" title="{$refCounts.modesShown} cited normal modes listed now, of {$refCounts.modesTotal} that cite a paper">{$refCounts.modesShown} / {$refCounts.modesTotal}</span>
    {/if}
  </button>
  <button
    class="include-row"
    class:off={!$refIncludeKnowledge}
    aria-pressed={$refIncludeKnowledge}
    title="Knowledge cards that cite a paper, with the chapter and page"
    on:click={() => ($refIncludeKnowledge = !$refIncludeKnowledge)}
  >
    <span class="inc-label">Knowledge</span>
    {#if $refCounts}
      <span class="count" title="{$refCounts.knowledgeShown} Knowledge-card citations listed now, of {$refCounts.knowledgeTotal}">{$refCounts.knowledgeShown} / {$refCounts.knowledgeTotal}</span>
    {/if}
  </button>
  <p class="include-hint">Modes and Knowledge show under each reference when grouping by reference first.</p>
  {/if}
</section>

<!-- Which claims are listed: the band chart's three sections,
     behaving the same way, with a filter of the page's own. -->
{#if $refIncludeBands}
  <Divider strong />
  <ClaimFilterPanel
    bind:filter={$refFilter}
    counts={$refFilterCounts}
    shown={$refShownCounts}
    elements={$claimElementList}
    unit="claims"
    bind:showTechniques={$refShowTechniques}
    bind:showPhases={$refShowPhases}
    bind:showElements={$refShowElements}
    bind:openGroups={$refOpenGroups}
  />

  <Divider strong />

  <section>
    <SectionHead title="Switched-off Claims" bind:open={$refOffOpen} summary={$refOffMode}
      hint="How this list shows a claim that does not count, because a filter above excludes it or you switched it off by hand: faint, plain, or not at all. It changes only the look; such a claim never counts." />
    {#if $refOffOpen}
      <ModeSwitch value={$refOffMode} options={OFF_MODES} label="Switched-off claims"
        on:change={e => setOffMode(e.detail.value)} />
    {/if}
  </section>
{/if}

<style>
  /* What else lists its citations. Which claims are listed is
     ClaimFilterPanel's, the same three sections as the band chart.
     No checkboxes anywhere: a row is on when it reads normally and off when
     it is greyed and struck through, the same idiom the chart sidebar uses
     for a switched-off group. The state IS the styling. */
  .include-row {
    display: flex;
    align-items: center;
    gap: 7px;
    width: 100%;
    padding: 2px 4px;
    background: none;
    border: none;
    border-radius: var(--radius);
    font: inherit;
    font-size: var(--t-nav-size);
    color: var(--t-nav-color);
    text-align: left;
    cursor: pointer;
    user-select: none;
  }
  .include-row:hover { background: var(--surface-hover); }

  /* Only the label is struck, never the count beside it: a strike through a
     ratio reads as a deleted number rather than a switched-off row. */
  .include-row.off .inc-label {
    color: var(--ink-025);
    text-decoration: line-through;
  }
  .include-hint {
    margin: 6px 0 0;
    font-size: var(--t-code-size);
    line-height: 1.4;
    color: var(--ink-050);
  }

  /* The counts sit hard right and never wrap: a ratio broken across two lines
     stops reading as one number, and in a sidebar this narrow that is exactly
     what "319 / 319" does if you let it. */
  .count {
    margin-left: auto;
    padding-left: 6px;
    font-family: var(--font-mono);
    color: var(--ink-200);
    white-space: nowrap;
  }
  .inc-label { min-width: 0; }
</style>
