<!--
  A rule between sidebar sections. `strong` is the one that separates two
  kinds of thing rather than two controls: above it the atlas, below it this
  page, or one block of a page's controls from the next.
-->
<script lang="ts">
  export let strong = false;
</script>

<hr class="divider" class:strong />

<style>
  .divider {
    border: none;
    border-top: 1px solid var(--line-soft);
    margin: 12px 0;
  }
  .divider.strong {
    border-top: 2px solid var(--line-boundary);
    margin: 14px 0;
  }
</style>
