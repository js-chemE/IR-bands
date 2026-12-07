<script lang="ts">
  // One molecule in one binding geometry, drawn from the computed 3D model in
  // docs/data/molecules3d.json (lib/molecule3d.ts). Holds its space while the
  // data loads and draws nothing if the model is missing.
  import { molecules3d, model3dFor } from '../../lib/molecule3d';
  import MoleculeViewer3D from './MoleculeViewer3D.svelte';

  export let moleculeId: string | undefined = undefined;
  export let topologyId: string | undefined = undefined;
  /** The mode being animated, or null at rest. */
  export let modeId: string | null = null;
  export let size = 180;
  export let interactive = false;
  /** Element symbols on the atoms. */
  export let labels = true;

  const data = molecules3d();
  $: model = model3dFor($data, moleculeId, topologyId);
</script>

{#if model}
  <MoleculeViewer3D {model} {modeId} {size} {interactive} {labels} depthCue={$data?.depth_cue ?? 0.2} />
{:else}
  <svg class="placeholder" viewBox="-50 -52 100 104" style="width:{size}px; height:{size * 1.04}px;" aria-hidden="true" />
{/if}

<style>
  .placeholder { flex: 0 0 auto; }
</style>
