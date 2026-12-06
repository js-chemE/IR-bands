<!--
  A long page's table of contents in the sidebar: one row per section, the
  part headings flush left. `active` is where the page is scrolled to;
  `opened` (the Knowledge page only) is the card that is open.
-->
<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  export let sections: readonly { id: string; label: string; part?: boolean }[];
  export let active: string;
  export let opened: string | null = null;
  const dispatch = createEventDispatcher<{ pick: { id: string } }>();
</script>

<nav class="sg-toc">
  {#each sections as s}
    <button
      class="sg-toc-item"
      class:sg-part={s.part}
      class:active={active === s.id}
      class:opened={opened === s.id}
      on:click={() => dispatch('pick', { id: s.id })}
    >{s.label}</button>
  {/each}
</nav>

<style>
  .sg-toc {
    display: flex;
    flex-direction: column;
    gap: 1px;
  }

  .sg-toc-item {
    display: block;
    width: 100%;
    padding: 4px 8px 4px 18px;
    background: none;
    border: none;
    border-left: 2px solid transparent;
    border-radius: 3px;
    font-family: inherit;
    font-size: 12.5px;
    color: var(--ink-500);
    text-align: left;
    cursor: pointer;
    line-height: 1.35;
  }
  .sg-toc-item:hover { background: var(--surface-hover); color: var(--ink-700); }

  /* Part headings sit flush left and anchor the list; subsections indent. */
  .sg-toc-item.sg-part {
    padding-left: 8px;
    margin-top: 8px;
    font-weight: 700;
    color: var(--brand-900);
  }
  .sg-toc-item.sg-part:first-child { margin-top: 0; }

  .sg-toc-item.active {
    background: var(--brand-tint);
    border-left-color: var(--brand-tint-line);
    color: var(--brand-accent);
    font-weight: 600;
  }

  /* The card that is open. An outline rather than a fill, so it can sit on
     top of the scroll highlight without either one being hidden: where the
     reader is and what they have opened are usually the same card, and then
     the box simply frames the highlight. Drawn as an inset shadow so it
     costs no layout and the row does not shift when it appears. */
  .sg-toc-item.opened {
    box-shadow: inset 0 0 0 1px var(--brand-tint-line);
    color: var(--brand-accent);
  }
</style>
