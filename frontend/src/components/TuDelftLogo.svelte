<!--
  The TU Delft logo, as an affiliation mark. The file is the official
  standard variant from TU Delft's logo pack, unmodified; its own canvas
  already carries the minimum white space the brand guide asks for (20 % of
  the logo's width on every side), so nothing may be cropped off it and
  nothing needs to be added around it. Rules: DESIGN.md, section Logo.
-->
<script lang="ts">
  import logo from '../assets/tudelft-logo.svg';
  /** Height of the whole file, white space included, in px. */
  export let height = 72;
</script>

<a class="tud" href="https://www.tudelft.nl/en/" target="_blank" rel="noopener noreferrer">
  <img src={logo} alt="TU Delft" style="height:{height}px" />
</a>

<style>
  .tud { display: inline-block; line-height: 0; }
  .tud img { display: block; width: auto; }
</style>
