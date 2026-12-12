<!--
  The chart's controls on the collapsed rail, at their smallest. Which
  selection rule is drawn, what the colour means, which groups are on, and
  which kinds of band are in at all. The axis unit and the shift's zero are
  not here: they are a reading of the same chart rather than a change to what
  is on it, and the zero needs a number typed.

  The rail's look (.page-mini-btn, .mini-btn-wrap, .fly…) is App.svelte's,
  shared with the menu buttons above the rule.
-->
<script lang="ts">
  import {
    countOn, toggleTechniques, onlyTechniques, togglePhase, onlyPhase, phaseExcluded,
    toggleElements, onlyElements, elementOn, TECHNIQUE_FAMILIES, PHASE_PARTS,
  } from '../../lib/claimFilter';
  import { allElements } from '../../lib/labels';
  import { dataset, claimElementList } from '../../lib/state/data';
  import {
    COLOR_DIM_OPTIONS, AXIS_OPTIONS, BAND_STATE_OPTIONS, setColorDim, setAxis, chooseSet,
    spectroscopy, colorDim, showRegions, axisProperty, axisReversed, shiftOn, chartFilter,
    showIsotopes, inactiveMode, unreferencedMode, techniqueLabel, activeSetKey,
  } from '../../lib/state/chart';
  import { flyOpen, openFly, closeFly } from '../../lib/state/rail';
  import Icon from '../Icon.svelte';
  import PeriodicPicker from '../PeriodicPicker.svelte';

  /* A native button fires click, click, then dblclick for one double-click,
     so the single click is held back long enough to be cancelled, as the tag
     legend does (TagLegend.svelte). */
  let pendingRowClick: ReturnType<typeof setTimeout> | null = null;
  function rowClick(fn: () => void) {
    if (pendingRowClick) clearTimeout(pendingRowClick);
    pendingRowClick = setTimeout(() => { pendingRowClick = null; fn(); }, 280);
  }
  function rowDblClick(fn: () => void) {
    if (pendingRowClick) { clearTimeout(pendingRowClick); pendingRowClick = null; }
    fn();
  }
</script>

{#if $dataset}
<button
  class="page-mini-btn ctl-btn is-text"
  class:active={$spectroscopy === 'raman'}
  on:click={() => ($spectroscopy = $spectroscopy === 'raman' ? 'ir' : 'raman')}
  title={$spectroscopy === 'raman'
    ? 'Raman selection rules. Click for infrared'
    : 'Infrared selection rules. Click for Raman'}
>{$spectroscopy === 'raman' ? 'R' : 'IR'}</button>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('colour')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Appearance"
  ><Icon name="color" size={15} width={1.8} /></button>
  {#if $flyOpen === 'colour'}
    <div class="fly">
      <div class="fly-title">Appearance</div>
      {#each COLOR_DIM_OPTIONS as o}
        <button class="fly-item" class:fly-on={$colorDim === o.dim}
          on:click={() => { setColorDim(o.dim); $flyOpen = null; }}
        >Colour by {o.label.toLowerCase()}</button>
      {/each}
      <div class="fly-rule"></div>
      <button class="fly-item" class:fly-on={$showRegions}
        on:click={() => ($showRegions = !$showRegions)}
      ><span class="fly-box" class:on={$showRegions}></span>spectral regions</button>
    </div>
  {/if}
</div>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('axis')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn is-text" aria-label="X axis"
  >x</button>
  {#if $flyOpen === 'axis'}
    <div class="fly">
      <div class="fly-title">X axis</div>
      {#each AXIS_OPTIONS as a}
        <button class="fly-item" class:fly-on={$axisProperty === a.property}
          on:click={() => setAxis(a.property)}
        >{a.label}</button>
      {/each}
      <!-- The two switches, kept as switches: which way the axis
           runs, and whether it is read from a zero. The unit and
           the zero itself stay in the open sidebar, one because
           every quantity opens in the unit it is usually drawn
           in, the other because it is a number to type. -->
      <div class="fly-rule"></div>
      <button class="fly-item" class:fly-on={$axisReversed}
        on:click={() => ($axisReversed = !$axisReversed)}
      ><span class="fly-box" class:on={$axisReversed}></span>inverted</button>
      <button class="fly-item" class:fly-on={$shiftOn}
        on:click={() => ($shiftOn = !$shiftOn)}
      ><span class="fly-box" class:on={$shiftOn}></span>shift from a zero</button>
    </div>
  {/if}
</div>

<!-- Techniques, Phases, Elements and Band States, each a button of
     its own in the open sidebar's order: which claims count, then
     what a band with none left does. Each flyout is its section at
     its smallest: the technique families and the calculations, the
     phase rows, the element symbols. -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('techniques')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Techniques"
  ><Icon name="technique" size={15} width={1.8} /></button>
  {#if $flyOpen === 'techniques'}
    <div class="fly">
      <div class="fly-title">Techniques</div>
      {#each TECHNIQUE_FAMILIES as fam (fam.key)}
        {@const on = countOn(fam.members, $chartFilter.techniques)}
        <button class="fly-item" class:fly-on={on > 0}
          on:click={() => rowClick(() => ($chartFilter = toggleTechniques($chartFilter, fam.members)))}
          on:dblclick={() => rowDblClick(() => ($chartFilter = onlyTechniques($chartFilter, fam.members)))}
        ><span class="fly-box" class:on={on > 0}></span>{fam.label} ({on} / {fam.members.length})</button>
      {/each}
      <button class="fly-item" class:fly-on={!$chartFilter.techniques.has('computational')}
        on:click={() => rowClick(() => ($chartFilter = toggleTechniques($chartFilter, ['computational'])))}
        on:dblclick={() => rowDblClick(() => ($chartFilter = onlyTechniques($chartFilter, ['computational'])))}
      ><span class="fly-box" class:on={!$chartFilter.techniques.has('computational')}></span>computational</button>
    </div>
  {/if}
</div>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('phases')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Species state"
  ><Icon name="phase" size={15} width={1.8} /></button>
  {#if $flyOpen === 'phases'}
    <div class="fly">
      <div class="fly-title">Species State</div>
      {#each PHASE_PARTS as part (part.key)}
        <div class="fly-note">{part.label.toLowerCase()}</div>
        {#each part.rows as ph (ph.key)}
          <button class="fly-item" class:fly-on={!phaseExcluded($chartFilter, part.key).has(ph.key)}
            title={ph.title}
            on:click={() => rowClick(() => ($chartFilter = togglePhase($chartFilter, part.key, ph.key)))}
            on:dblclick={() => rowDblClick(() => ($chartFilter = onlyPhase($chartFilter, part.key, [ph.key])))}
          ><span class="fly-box" class:on={!phaseExcluded($chartFilter, part.key).has(ph.key)}></span>{ph.label.toLowerCase()}</button>
        {/each}
      {/each}
    </div>
  {/if}
</div>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('elements')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Specimen elements"
  ><Icon name="element" size={15} width={1.8} /></button>
  {#if $flyOpen === 'elements'}
    <!-- The symbols alone, read in whichever scope the open sidebar last chose. -->
    <div class="fly">
      <div class="fly-title">Specimen Elements</div>
      <div class="fly-pse">
        <PeriodicPicker compact
          elements={allElements()}
          present={new Set($claimElementList)}
          isOn={el => elementOn($chartFilter, el)}
          isPinned={el => $chartFilter.onlyElements.has(el)}
          on:toggle={e => ($chartFilter = toggleElements($chartFilter, e.detail.els))}
          on:only={e => ($chartFilter = onlyElements($chartFilter, e.detail.els))}
        />
      </div>
    </div>
  {/if}
</div>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('endis')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Band states"
  ><Icon name="toggles" size={15} width={1.8} /></button>
  {#if $flyOpen === 'endis'}
    <div class="fly">
      <div class="fly-title">Band States</div>
      <button class="fly-item" class:fly-on={$showIsotopes}
        on:click={() => ($showIsotopes = !$showIsotopes)}
      ><span class="fly-box" class:on={$showIsotopes}></span>isotope</button>
      <div class="fly-note">{$techniqueLabel}-inactive</div>
      {#each BAND_STATE_OPTIONS as o (o.mode)}
        <button class="fly-item" class:fly-on={$inactiveMode === o.mode}
          on:click={() => ($inactiveMode = o.mode)}
        >{o.mode === 'look' ? 'hollow' : o.label}</button>
      {/each}
      <div class="fly-note">unreferenced</div>
      {#each BAND_STATE_OPTIONS as o (o.mode)}
        <button class="fly-item" class:fly-on={$unreferencedMode === o.mode}
          on:click={() => ($unreferencedMode = o.mode)}
        >{o.mode === 'look' ? 'faded' : o.label}</button>
      {/each}
    </div>
  {/if}
</div>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="mini-btn-wrap"
  on:mouseenter={() => openFly('groups')} on:mouseleave={closeFly}>
  <button class="page-mini-btn ctl-btn" aria-label="Species families"
  ><Icon name="filter" size={15} width={1.8} /></button>
  {#if $flyOpen === 'groups'}
    <div class="fly">
      <div class="fly-title">Species Families</div>
      <button class="fly-item" class:fly-on={$activeSetKey === 'all'}
        on:click={() => { chooseSet('all'); $flyOpen = null; }}
      >All groups</button>
      {#each Object.values($dataset.sets ?? {}) as st (st.key)}
        <button class="fly-item" class:fly-on={$activeSetKey === st.key}
          on:click={() => { chooseSet(st.key); $flyOpen = null; }}
        >{st.label}</button>
      {/each}
      {#if $activeSetKey === null}
        <div class="fly-note">Custom selection</div>
      {/if}
    </div>
  {/if}
</div>
{/if}

<style>
  .fly-pse { padding: 4px 8px 6px; }
</style>
