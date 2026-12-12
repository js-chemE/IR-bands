<script lang="ts">
  /* The shell: header, sidebar frame, page routing, the width class,
     presentation mode, and the jumps from one page to another. Each page's
     own state lives in lib/state/ (chart.ts, references.ts), its sidebar
     controls in components/sidebar/. */
  import { onMount, type ComponentProps } from 'svelte';
  import type { Dataset, RefMap, Vibrations } from './lib/types';
  import { installTechniques } from './lib/claimFilter';
  import { installLookups } from './lib/labels';
  import { installTechniqueSpecs } from './lib/dataModel';
  import { widthClass, PRESENTATION, type WidthClass } from './lib/tokens';
  import { dataset, refs, vibrations, tagTips, sortedGroupKeys, toggled } from './lib/state/data';
  import { openDefaultSet, setColorDim, enabledGroups, focusBand } from './lib/state/chart';
  import {
    refGroupBy, refThenBy, refIncludeBands, refIncludeModes, refIncludeKnowledge,
    refFilter, refCounts, refHiddenBands, refRange, refScope, refOffMode,
  } from './lib/state/references';
  import { collectReferences, showBands } from './lib/state/transfer';
  import { flyOpen, openFly, closeFly } from './lib/state/rail';
  import { toggleClaim, toggleClaims } from './lib/claimFilter';
  import ReferencesPage from './components/ReferencesPage.svelte';
  import HomePage from './components/HomePage.svelte';
  import ImpressumPage from './components/ImpressumPage.svelte';
  import StyleGuidePage, { SECTIONS as SG_SECTIONS } from './components/StyleGuidePage.svelte';
  import SourceGuidePage, { SECTIONS as SRC_SECTIONS } from './components/SourceGuidePage.svelte';
  import DataModelPage, { sectionsFor, type DmView } from './components/DataModelPage.svelte';
  import KnowledgePage, { SECTIONS as KN_SECTIONS } from './components/KnowledgePage.svelte';
  import ChartView from './components/ChartView.svelte';
  import ChartTooNarrow from './components/ChartTooNarrow.svelte';
  import Dropdown from './components/Dropdown.svelte';
  import Icon from './components/Icon.svelte';
  import ChartSidebar from './components/sidebar/ChartSidebar.svelte';
  import ChartRail from './components/sidebar/ChartRail.svelte';
  import ReferencesSidebar from './components/sidebar/ReferencesSidebar.svelte';
  import TocNav from './components/sidebar/TocNav.svelte';
  import Divider from './components/sidebar/Divider.svelte';

  let loading = true;
  let error: string | null = null;
  // Four destinations plus the meta pages. There is no 'vibration' page any
  // more: a molecule's modes are part of what the dataset holds, so that view
  // lives inside the Dataset page's Contents half, and the band chart's
  // tooltip jumps there instead.
  // 'styleguide' and 'sourceguide' have no nav entry of their own; both are
  // reached from the Impressum, where the project's own documentation lives.
  type Page = 'home' | 'knowledge' | 'chart' | 'references' | 'datamodel'
            | 'impressum' | 'styleguide' | 'sourceguide';
  let page: Page = 'home';

  // A Knowledge card to open when arriving from a References-page link.
  let knOpen: string | null = null;
  $: if (page !== 'knowledge') knOpen = null;
  // Style guide table of contents: which section the reader is currently in,
  // reported by the page's own scroll spy.
  let sgActive = SG_SECTIONS[0].id;
  let srcActive = SRC_SECTIONS[0].id;
  // Same contract for the two long-form pages that own a table of contents.
  let dmView: DmView = 'structure';
  let dmActive = sectionsFor('structure')[0].id;
  let knActive = KN_SECTIONS[0].id;
  /** Which Knowledge card is open, which is not the same as where the page
      is scrolled to: the sidebar marks the two separately. */
  let knOpenKey: string | null = null;
  $: dmSections = sectionsFor(dmView);

  // Shared by the long-form pages that own a sidebar table of contents.
  // The Knowledge page opens a card when its contents entry is a card.
  let knPage: KnowledgePage | null = null;

  function scrollToSection(id: string, which: 'sg' | 'dm' | 'kn' | 'src' = 'sg') {
    if (which === 'kn' && knPage) knPage.goTo(id);
    else document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (which === 'dm') dmActive = id;
    else if (which === 'kn') knActive = id;
    else if (which === 'src') srcActive = id;
    else sgActive = id;
  }

  function setDmView(next: DmView) {
    dmView = next;
    dmActive = sectionsFor(next)[0].id;
    mainArea?.scrollTo({ top: 0 });
  }
  // The dropdown hands back a plain string; this narrows it.
  const pickDmView = (v: string) => setDmView(v as DmView);

  // Every page shares one scroll container, so opening a long page from
  // halfway down another one would start halfway down it. Reset on switch.
  let mainArea: HTMLElement | null = null;
  $: if (page) { mainArea?.scrollTo({ top: 0 }); drawerOpen = false; }

  /* ── How much room the shell has ──
     Measured off the shell itself rather than asked of the viewport, and
     stamped on <html> so every component can style off one attribute. The
     reasoning, and the thresholds, are in WIDTH_CLASSES (lib/tokens.ts).

     The scroll model does not change with the width: the header stays put and
     .main-area keeps scrolling internally at every size, because four pages
     hang their sidebar scroll spy off that element. `dvh` rather than `vh` so
     a phone's collapsing URL bar does not cut the last line off. */
  let appRoot: HTMLElement | null = null;
  let wClass: WidthClass = 'wide';
  $: narrow = wClass !== 'wide';

  onMount(() => {
    const measure = (px: number) => { wClass = widthClass(px); };
    measure(appRoot?.clientWidth || window.innerWidth);
    if (!appRoot) return;
    const ro = new ResizeObserver(e => measure(Math.floor(e[0].contentRect.width)));
    ro.observe(appRoot);
    return () => ro.disconnect();
  });

  $: if (typeof document !== 'undefined') {
    document.documentElement.dataset.w = wClass;
    // `data-narrow` is the common case (anything that is not the full desktop
    // layout), so a rule does not have to list two values of data-w.
    if (narrow) document.documentElement.dataset.narrow = '';
    else delete document.documentElement.dataset.narrow;
  }

  /* ── Presentation mode ──
     The atlas on a screen at the front of a room: one CSS zoom on the shell,
     plus the short list of subtractions in PRESENTATION (tokens.ts), which is
     also what the style guide renders. Three doors lead to the same state, so
     a lecture-hall machine can be sent straight into it and a presenter who
     has forgotten how they got there can still leave:

       · Shift+P, unless a field has the keyboard
       · ?present=1 in the URL, or ?present=1.75 to name the scale
       · the Present button in the header, which fades in on hover

     The URL and localStorage are both kept in step, so a reload lands back
     where the presenter was. */
  let presenting = false;
  let presentScale: number = PRESENTATION.defaultScale;
  const SCALE_KEY = 'bandatlas.presentation';
  /** Restored on leaving: the mode collapses the sidebar, it does not own it. */
  let sidebarBeforePresenting = true;
  let presentToast = false;
  let toastTimer: ReturnType<typeof setTimeout> | null = null;

  function nearestScale(v: number): number {
    return PRESENTATION.scales.reduce(
      (best, s) => (Math.abs(s - v) < Math.abs(best - v) ? s : best),
      PRESENTATION.scales[0] as number,
    );
  }

  function enterPresenting(scale = presentScale) {
    if (!presenting) sidebarBeforePresenting = sidebarOpen;
    presenting = true;
    presentScale = nearestScale(scale);
    sidebarOpen = false;
    showToast();
  }

  function leavePresenting() {
    presenting = false;
    sidebarOpen = sidebarBeforePresenting;
  }

  function stepScale(dir: 1 | -1) {
    const i = (PRESENTATION.scales as readonly number[]).indexOf(presentScale);
    const next = Math.min(PRESENTATION.scales.length - 1, Math.max(0, (i < 0 ? 1 : i) + dir));
    presentScale = PRESENTATION.scales[next];
  }

  function showToast() {
    presentToast = true;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (presentToast = false), 4200);
  }

  /* Reactive statements run before onMount, so the block that writes the mode
     back to the URL would wipe a ?present= before anything had read it. This
     flag holds it until the restore below has had its turn. */
  let modeReady = false;

  onMount(() => {
    // The URL wins over the remembered state: a bookmarked ?present=1 is a
    // deliberate instruction, and a stale localStorage flag should never be
    // able to surprise someone opening the atlas at a desk.
    const q = new URLSearchParams(window.location.search).get('present');
    if (q !== null) {
      const asked = parseFloat(q);
      enterPresenting(Number.isFinite(asked) && asked > 1 ? asked : PRESENTATION.defaultScale);
      modeReady = true;
      return;
    }
    try {
      const saved = localStorage.getItem(SCALE_KEY);
      if (saved) enterPresenting(parseFloat(saved));
    } catch { /* private mode: no memory, no harm */ }
    modeReady = true;
  });

  $: if (modeReady && typeof window !== 'undefined') {
    try {
      if (presenting) localStorage.setItem(SCALE_KEY, String(presentScale));
      else localStorage.removeItem(SCALE_KEY);
    } catch { /* ignore */ }
    const url = new URL(window.location.href);
    if (presenting) url.searchParams.set('present', String(presentScale));
    else url.searchParams.delete('present');
    if (url.href !== window.location.href) history.replaceState(null, '', url);
  }

  // The scale reaches CSS as one custom property. lib/zoom.ts reads the same
  // one wherever `currentCSSZoom` is missing, so the two cannot disagree.
  $: if (typeof document !== 'undefined') {
    document.documentElement.style.setProperty('--display-scale', presenting ? String(presentScale) : '1');
    if (presenting) document.documentElement.dataset.presenting = '';
    else delete document.documentElement.dataset.presenting;
  }

  /* Narrow shells get the sidebar as an overlay drawer rather than a rail.
     `sidebarOpen` below stays the wide layout's collapse and the two never
     interact: leaving a narrow window does not collapse the desktop rail. */
  let drawerOpen = false;
  /* The band chart is withheld on a narrow shell (see ChartTooNarrow). A
     reader who asks for it anyway keeps it for the session.

     Presentation mode is the exception, and it has to be: magnifying the shell
     narrows it in its own pixels, so a presenter at 1.75x on a 1920px
     projector measures as `mid` and would have the chart taken away at exactly
     the moment they meant to show it. The reason for withholding it was never
     the number: it was a phone-sized touch screen a reader cannot pan a
     1100px canvas on. Someone who has deliberately turned the magnification up
     has a big screen and a mouse, and can turn it back down. */
  let chartAnyway = false;
  $: chartWithheld = narrow && !presenting && !chartAnyway;

  function onShellKeydown(e: KeyboardEvent) {
    if (e.key === 'Escape' && drawerOpen) { drawerOpen = false; return; }

    // Never steal a key from something being typed into.
    const t = e.target as HTMLElement | null;
    const typing = !!t && (t.isContentEditable
      || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName));
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;

    if (e.key === 'P' || e.key === 'p') {
      if (!e.shiftKey) return;
      e.preventDefault();
      presenting ? leavePresenting() : enterPresenting();
    } else if (presenting && (e.key === '+' || e.key === '=')) {
      e.preventDefault();
      stepScale(1);
    } else if (presenting && (e.key === '-' || e.key === '_')) {
      e.preventDefault();
      stepScale(-1);
    } else if (presenting && e.key === 'Escape') {
      leavePresenting();
    }
  }

  let sidebarOpen = true;

  /* The main menu, written once and rendered twice: as words while the
     sidebar is open, as the home page's own symbols while it is collapsed.
     The rail is only readable because the reader has already met those
     symbols on the cards, which is why both draw the same component. */
  type NavItem = { page: Page; label: string; icon: ComponentProps<typeof Icon>['name']; accent?: string };
  const NAV: NavItem[] = [
    { page: 'home',       label: 'Home',       icon: 'home' },
    { page: 'knowledge',  label: 'Knowledge',  icon: 'knowledge',  accent: 'green' },
    { page: 'chart',      label: 'Band Chart', icon: 'chart',      accent: 'blue' },
    { page: 'references', label: 'References', icon: 'references', accent: 'amber' },
    { page: 'datamodel',  label: 'Dataset',    icon: 'dataset',    accent: 'red' },
    { page: 'impressum',  label: 'Impressum',  icon: 'impressum' },
  ];
  /* The two guides have no permanent entry; they appear while open. */
  const EXTRA_NAV: NavItem[] = [
    { page: 'styleguide',  label: 'Style Guide',  icon: 'styleguide' },
    { page: 'sourceguide', label: 'Source Guide', icon: 'sourceguide' },
  ];

  onMount(async () => {
    try {
      const [bRes, rRes, vRes, tRes] = await Promise.all([
        fetch('data/bands.json'),
        fetch('data/references.json'),
        fetch('data/vibrations.json'),
        fetch('data/tags.json'),
      ]);
      if (!bRes.ok) throw new Error(`bands.json: ${bRes.status}`);
      if (!rRes.ok) throw new Error(`references.json: ${rRes.status}`);
      const d = (await bRes.json()) as Dataset;
      // Species and surface keys resolve to labels through this; install it
      // before any component renders one.
      installLookups(d);
      // The technique lists the filter, legend and Dataset page read.
      installTechniques(d.techniques);
      installTechniqueSpecs(d.techniques);
      $refs = (await rRes.json()) as RefMap;
      // Vibrations/tag-tooltip content is supplementary: don't fail the
      // whole app if either is missing (e.g. build.py predates the feature).
      $vibrations = vRes.ok ? ((await vRes.json()) as Vibrations) : { molecules: [] };
      $tagTips = tRes.ok ? ((await tRes.json()) as Record<string, { tip: string }>) : {};
      $dataset = d;
      openDefaultSet();
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  });

  function handleHomeNavigate(e: CustomEvent<{ page: string }>) {
    page = e.detail.page as Page;
  }

  function handleNavigateKnowledge(e: CustomEvent<{ key: string }>) {
    knOpen = e.detail.key;
    page = 'knowledge';
  }

  function handleNavigateRef(e: CustomEvent<{ key: string }>) {
    const key = e.detail.key;
    // A paper no band cites (a textbook the Knowledge page draws on) only has
    // a card of its own while Knowledge citations are shown.
    if (!$dataset?.bands.some(b => b.references.some(r => r.key === key))) $refIncludeKnowledge = true;
    // The jump target only exists while a reference is one of the dimensions.
    if ($refGroupBy !== 'reference' && $refThenBy !== 'reference') $refGroupBy = 'reference';
    page = 'references';
    // Wait for the page to mount before scrolling
    setTimeout(() => {
      const el = document.getElementById(`refcard-${key}`);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      el.style.transition = 'box-shadow 0.25s ease-out, background-color 0.25s ease-out';
      el.style.boxShadow = '0 0 0 3px var(--ref-focus-ring)';
      el.style.backgroundColor = 'var(--ref-highlight)';
      setTimeout(() => {
        el.style.boxShadow = '';
        el.style.backgroundColor = '';
        setTimeout(() => { el.style.transition = ''; }, 300);
      }, 1600);
    }, 80);
  }

  let focusNonce = 0;

  function handleNavigateBand(e: CustomEvent<{ id: string }>) {
    const band = $dataset?.bands.find(b => b.id === e.detail.id);
    if (!band) return;
    setColorDim('vibration');
    // Make sure the band's own group is actually enabled: otherwise it
    // would be selected but invisible if the user had toggled that group
    // off via the sidebar at some point.
    $enabledGroups = new Set($enabledGroups).add(band.group);
    page = 'chart';
    focusNonce += 1;
    $focusBand = { id: band.id, nonce: focusNonce };
  }

  // Reverse direction: clicking a linked vibration's atoms tag in the band
  // chart's own tooltip jumps to the Vibration modes page with that exact
  // molecule/topology/mode selected and its detail panel already open.
  let focusMode: { moleculeId: string; topologyId: string; modeId: string; nonce: number } | null = null;
  let focusModeNonce = 0;

  function handleNavigateMode(e: CustomEvent<{ moleculeId: string; topologyId: string; modeId: string }>) {
    // The modes live in the Dataset page's Contents half now.
    page = 'datamodel';
    dmView = 'contents';
    dmActive = 'modes';
    focusModeNonce += 1;
    focusMode = { ...e.detail, nonce: focusModeNonce };
  }
</script>

<svelte:window on:keydown={onShellKeydown} />

<div class="app-root" bind:this={appRoot}>
<!-- ── Page header ── -->
<header class="app-header">
  <div class="header-left">
    {#if narrow}
      <button
        class="drawer-btn"
        on:click={() => (drawerOpen = !drawerOpen)}
        aria-expanded={drawerOpen}
        aria-label={drawerOpen ? 'Close menu' : 'Open menu'}
      >{drawerOpen ? '✕' : '☰'}</button>
    {/if}
    <button class="header-title-btn" on:click={() => page = 'home'}>Spectral Band Atlas</button>
    <!-- The framing, not the scope: what the atlas currently covers is stated
         on the home page, where it can be widened without touching the chrome. -->
    <span class="header-subtitle">Vibrational spectroscopy</span>
  </div>
  <!-- Hidden until the header is hovered, and plainly visible once the mode is
       on: nobody should have to remember Shift+P to get back out of it. -->
  <div class="present-ctl" class:on={presenting}>
    {#if presenting}
      <button class="pc-btn" on:click={() => stepScale(-1)}
        disabled={presentScale === PRESENTATION.scales[0]} title="Smaller (−)">−</button>
      <span class="pc-scale">{Math.round(presentScale * 100)}%</span>
      <button class="pc-btn" on:click={() => stepScale(1)}
        disabled={presentScale === PRESENTATION.scales[PRESENTATION.scales.length - 1]}
        title="Bigger (+)">+</button>
      <button class="pc-btn pc-exit" on:click={leavePresenting} title="Leave presentation mode (Shift+P)">Exit</button>
    {:else}
      <button class="pc-btn pc-enter" on:click={() => enterPresenting()}
        title="Presentation mode (Shift+P)">Present</button>
    {/if}
  </div>

  <div class="header-right">
    <div class="header-authors">Julius Sommer<sup>1</sup>, Evgeny Pidko<sup>1</sup>, Atsushi Urakawa<sup>1</sup></div>
    <div class="header-affil"><sup>1</sup>Delft University of Technology</div>
  </div>
</header>

<div class="page-body">
{#if loading}
  <div class="state-msg">Loading band data…</div>
{:else if error}
  <div class="state-msg error">Failed to load data: {error}</div>
{:else if $dataset}
    <!-- ── Sidebar (collapsible) ── -->
    {#if narrow && drawerOpen}
      <!-- svelte-ignore a11y_click_events_have_key_events a11y_no_static_element_interactions -->
      <div class="drawer-backdrop" on:click={() => (drawerOpen = false)}></div>
    {/if}

    <aside
      class="sidebar"
      class:collapsed={!sidebarOpen && !narrow}
      class:drawer-open={narrow && drawerOpen}
    >
      {#if !narrow}
        <button
          class="sidebar-toggle"
          on:click={() => sidebarOpen = !sidebarOpen}
          title={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        >{sidebarOpen ? '◀' : '▶'}</button>
      {/if}

      {#if !sidebarOpen && !narrow}
        <!-- collapsed: mini page indicator buttons -->
        <div class="collapsed-page-nav">
          {#each [...NAV, ...EXTRA_NAV.filter(e => page === e.page)] as n (n.page)}
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <div class="mini-btn-wrap"
              on:mouseenter={() => openFly('nav:' + n.page)}
              on:mouseleave={closeFly}
            >
              <button
                class="page-mini-btn acc-{n.accent ?? 'plain'}"
                class:active={page === n.page}
                on:click={() => (page = n.page)}
                aria-label={n.label}
              ><Icon name={n.icon} size={16} width={1.9} /></button>
              {#if $flyOpen === 'nav:' + n.page}
                <div class="fly"><div class="fly-title">{n.label}</div></div>
              {/if}
            </div>
          {/each}

          <!-- Where the main menu stops and the page's own controls start.
               The same cut the open sidebar makes, kept here so the rail is
               read the same way. -->
          <hr class="rail-rule" />

          {#if page === 'chart'}<ChartRail />{/if}
        </div>
      {/if}

      {#if sidebarOpen || narrow}
      <div class="sidebar-open-content">
        <!-- Page selector -->
        <nav class="page-nav">
          {#each [...NAV, ...EXTRA_NAV.filter(e => page === e.page)] as n (n.page)}
            <button class:active={page === n.page} on:click={() => (page = n.page)}>{n.label}</button>
          {/each}
        </nav>

        <!-- Where the atlas stops and this page starts. Heavier than the
             dividers inside a page's own controls, because it is a different
             kind of boundary: everything above it is the same on every page. -->
        <Divider strong />

        <!-- Page-specific sidebar controls -->
        {#if page === 'chart'}
          <ChartSidebar on:transfer={() => { collectReferences(); page = 'references'; }} />

        {:else if page === 'styleguide'}
          <h3>Contents</h3>
          <TocNav sections={SG_SECTIONS} active={sgActive} on:pick={e => scrollToSection(e.detail.id)} />

        {:else if page === 'sourceguide'}
          <h3>Contents</h3>
          <TocNav sections={SRC_SECTIONS} active={srcActive} on:pick={e => scrollToSection(e.detail.id, 'src')} />

        {:else if page === 'datamodel'}
          <section>
            <h3>View</h3>
            <Dropdown
              value={dmView}
              options={[{ value: 'structure', label: 'Structure' }, { value: 'contents', label: 'Contents' }]}
              label="View"
              on:change={e => pickDmView(e.detail.value)}
            />
          </section>

          <h3 class="toc-head">Contents</h3>
          <TocNav sections={dmSections} active={dmActive} on:pick={e => scrollToSection(e.detail.id, 'dm')} />

        {:else if page === 'knowledge'}
          <h3>Contents</h3>
          <TocNav sections={KN_SECTIONS} active={knActive} opened={knOpenKey} on:pick={e => scrollToSection(e.detail.id, 'kn')} />

        {:else if page === 'references'}
          <ReferencesSidebar on:transfer={() => { showBands(); page = 'chart'; }} />
        {/if}

      </div>
      {/if}
    </aside>

    <!-- ── Main content ── -->
    <div class="main-area" class:plot-area={page === 'chart' && !chartWithheld} bind:this={mainArea}>
      {#if page === 'home'}
        <HomePage
          bandCount={$dataset.bands.length}
          claimCount={$dataset.bands.reduce((n, b) => n + b.references.length, 0)}
          referenceCount={$refs ? Object.keys($refs).length : 0}
          on:navigate={handleHomeNavigate}
        />
      {:else if page === 'chart' && chartWithheld}
        <ChartTooNarrow {wClass} on:show={() => (chartAnyway = true)} />
      {:else if page === 'chart'}
        <ChartView {presenting} on:navigateRef={handleNavigateRef} on:navigateMode={handleNavigateMode} />
      {:else if page === 'references'}
        <ReferencesPage
          bands={$refScope ? $dataset.bands.filter(b => $refScope?.has(b.id)) : $dataset.bands}
          hiddenBands={$refHiddenBands}
          range={$refRange}
          offMode={$refOffMode}
          on:toggleClaims={e => ($refFilter = toggleClaims($refFilter, e.detail.ids))}
          on:toggleClaim={e => ($refFilter = toggleClaim($refFilter, e.detail.id))}
          on:toggleBand={e => ($refHiddenBands = toggled($refHiddenBands, e.detail.id))}
          groups={$dataset.groups}
          refs={$refs}
          vibrations={$vibrations}
          sortedGroupKeys={$sortedGroupKeys}
          groupBy={$refGroupBy}
          thenBy={$refThenBy}
          includeBands={$refIncludeBands}
          includeModes={$refIncludeModes}
          includeKnowledge={$refIncludeKnowledge}
          filter={$refFilter}
          on:counts={e => ($refCounts = e.detail)}
          on:navigateKnowledge={handleNavigateKnowledge}
        />
      {:else if page === 'knowledge'}
        <KnowledgePage
          bind:this={knPage}
          openOnMount={knOpen}
          bands={$dataset.bands}
          refs={$refs}
          vibrations={$vibrations}
          on:active={e => knActive = e.detail.id}
          on:opened={e => (knOpenKey = e.detail.key)}
          on:navigateBand={handleNavigateBand}
          on:navigateRef={handleNavigateRef}
          on:navigateMode={handleNavigateMode}
        />
      {:else if page === 'impressum'}
        <ImpressumPage on:navigate={handleHomeNavigate} />
      {:else if page === 'styleguide'}
        <StyleGuidePage on:active={e => sgActive = e.detail.id} />
      {:else if page === 'sourceguide'}
        <SourceGuidePage on:active={e => srcActive = e.detail.id} />
      {:else if page === 'datamodel'}
        <DataModelPage
          dataset={$dataset}
          refs={$refs}
          vibrations={$vibrations}
          tagTips={$tagTips}
          sortedGroupKeys={$sortedGroupKeys}
          {focusMode}
          view={dmView}
          on:active={e => dmActive = e.detail.id}
          on:navigateRef={handleNavigateRef}
          on:navigateBand={handleNavigateBand}
        />
      {/if}
    </div>
{/if}
</div><!-- page-body -->

{#if presentToast}
  <div class="present-toast" role="status">
    Presentation mode · <kbd>+</kbd> <kbd>−</kbd> to resize · <kbd>Shift</kbd>+<kbd>P</kbd> to leave
  </div>
{/if}

<!-- ── Hint banner (footer) ── -->
<div class="hint-banner">
  <strong>Tip:</strong> hard-refresh if stale:
  <kbd>Ctrl+Shift+R</kbd> (Win/Linux) or <kbd>⌘+Shift+R</kbd> (macOS).
  &ensp;Found an error, have a tip, or know an interesting paper to reference?
  Please contact <a class="contact" href="mailto:j.sommer@tudelft.nl">j.sommer@tudelft.nl</a>.
</div>
</div><!-- app-root -->

<style>
  :global(html, body) {
    margin: 0; padding: 0;
    height: 100%;
    overflow: hidden;
    font-family: var(--font-sans);
    color: var(--ink-700);
    box-sizing: border-box;
  }

  .app-root {
    display: flex;
    flex-direction: column;
    /* Presentation mode's one magnification (PRESENTATION in tokens.ts). At 1
       this is inert, which is why nothing else in the app has to know about
       it. Viewport units are not scaled by zoom, so the shell's own height has
       to be divided back down or it would stand `scale` screens tall. */
    zoom: var(--display-scale, 1);
    height: calc(100vh / var(--display-scale, 1));
    /* A phone's URL bar eats the difference between the two; dvh is the one
       that shrinks with it, so the last line of a page is never cut off. */
    height: calc(100dvh / var(--display-scale, 1));
    overflow: hidden;
  }

  .page-body {
    flex: 1 1 0;
    overflow: hidden;
    /* The drawer and its backdrop are absolute inside this box rather than
       fixed to the viewport, so both start under the header without anyone
       measuring how tall the header is, and the ✕ that closes the drawer
       stays visible while it is open. */
    position: relative;
    display: flex;
    flex-direction: row;
    align-items: stretch;
  }

  /* ── Page header ── */
  .app-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 14px 28px;
    background: var(--grad-header);
    color: var(--brand-on-dark);
  }

  .header-left {
    display: flex;
    align-items: baseline;
    gap: 14px;
  }

  .header-title-btn {
    background: none;
    border: none;
    padding: 0;
    cursor: pointer;
    font-family: inherit;
    font-size: 29px;
    font-weight: 800;
    font-style: italic;
    letter-spacing: -0.01em;
    color: var(--brand-on-dark);
  }
  .header-title-btn:hover { color: rgba(255,255,255,0.82); }

  .header-subtitle {
    font-size: 15px;
    color: rgba(255,255,255,0.55);
    font-style: italic;
  }

  .header-right { text-align: right; }

  .header-authors {
    font-size: 14.5px;
    color: rgba(255,255,255,0.88);
    line-height: 1.4;
  }
  .header-authors :global(sup) { font-size: 10px; vertical-align: super; }

  .header-affil {
    font-size: 12.5px;
    color: rgba(255,255,255,0.55);
    font-style: italic;
    margin-top: 1px;
  }
  .header-affil :global(sup) { font-size: 9px; vertical-align: super; }

  /* ── Hint banner (footer): always visible as the last flex item ── */
  .hint-banner {
    flex: 0 0 auto;
    background: var(--notice-bg);
    border-top: 1px solid var(--notice-border);
    color: var(--notice-fg);
    font-size: 14px;
    padding: 6px 18px;
  }

  .hint-banner .contact {
    color: var(--ref-accent-deep);
    font-weight: 600;
    text-decoration: underline;
  }
  .hint-banner .contact:hover { color: var(--notice-link); }

  kbd {
    background: var(--surface-hover);
    border: 1px solid var(--line-strong);
    border-radius: 3px;
    padding: 1px 5px;
    font-size: 13px;
    font-family: var(--font-mono);
  }

  /* ── Sidebar ── */
  .sidebar {
    flex: 0 0 220px;
    width: 220px;
    height: 100%;
    box-sizing: border-box;
    /* The horizontal padding is small because the reserved scrollbar gutters
       below supply most of it; together they come to the same 14px-ish inset,
       and the content column keeps its width either way. */
    padding: 10px 7px;
    border-right: 1px solid var(--line-soft);
    background: var(--surface-sunken);
    overflow-y: auto;
    overflow-x: hidden;
    /* Reserve the scrollbar's width whether or not it is showing, so
       expanding the group list does not reflow anything. `both-edges` puts
       the same reservation on the left, so the spare room reads as even
       padding rather than an empty column down one side, and the content
       never moves when the scrollbar appears. */
    scrollbar-gutter: stable both-edges;
    font-size: 14px;
    transition: width 0.18s ease, flex-basis 0.18s ease, padding 0.18s ease;
  }

  .sidebar.collapsed {
    flex-basis: 36px;
    width: 36px;
    padding: 10px 6px;
    overflow: visible;
  }

  /* ── Collapsed sidebar: mini page indicator ── */
  .collapsed-page-nav {
    display: flex;
    flex-direction: column;
    gap: 5px;
    margin-top: 8px;
    align-items: center;
  }

  .collapsed-page-nav :global(.page-mini-btn) {
    width: 26px;
    height: 26px;
    padding: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    background: none;
    border: 1px solid var(--line-strong);
    border-radius: 4px;
    font-size: 11px;
    font-weight: 700;
    color: var(--ink-200);
    cursor: pointer;
    text-align: center;
    line-height: 1;
  }
  .collapsed-page-nav :global(.page-mini-btn:hover) { background: var(--surface-hover); color: var(--ink-700); }
  .collapsed-page-nav :global(.page-mini-btn.active) {
    background: var(--brand-tint);
    border-color: var(--brand-tint-line);
    color: var(--brand-accent);
  }
  /* The four destinations keep their own colour on the rail, the way they
     have it on the home page and in the sidebar's headings. An inactive one
     is drawn in the page's ink at rest and fills in once it is the page you
     are on, so the rail says where you are without needing a label. */
  .collapsed-page-nav :global(.acc-green.active) { background: var(--accent-green-bg);  border-color: var(--accent-green-fg);  color: var(--accent-green-fg); }
  .collapsed-page-nav :global(.acc-blue.active) { background: var(--accent-blue-bg);   border-color: var(--accent-blue-fg);   color: var(--accent-blue-fg); }
  .collapsed-page-nav :global(.acc-amber.active) { background: var(--accent-amber-bg);  border-color: var(--accent-amber-fg);  color: var(--accent-amber-fg); }
  .collapsed-page-nav :global(.acc-red.active) { background: var(--accent-red-bg);    border-color: var(--accent-red-fg);    color: var(--accent-red-fg); }
  .collapsed-page-nav :global(.acc-green:hover) { color: var(--accent-green-fg); }
  .collapsed-page-nav :global(.acc-blue:hover) { color: var(--accent-blue-fg); }
  .collapsed-page-nav :global(.acc-amber:hover) { color: var(--accent-amber-fg); }
  .collapsed-page-nav :global(.acc-red:hover) { color: var(--accent-red-fg); }

  /* A control, not a destination: no page colour, and a lighter border so the
     block below the rule does not compete with the menu above it. */
  .collapsed-page-nav :global(.ctl-btn) { border-color: var(--line-soft); color: var(--ink-300); }
  .collapsed-page-nav :global(.ctl-btn:hover) { color: var(--ink-700); }
  .collapsed-page-nav :global(.ctl-btn.is-text) { font-size: 10.5px; letter-spacing: 0.02em; }

  /* The cut between the menu and the page's controls, as the rail draws it.
     Same boundary as the open sidebar's heavy divider, and it stays even
     where the page has no controls, so the rail always reads in two parts. */
  .rail-rule {
    width: 26px;
    margin: 8px 0;
    border: none;
    border-top: 2px solid var(--line-boundary);
  }

  .collapsed-page-nav :global(.mini-btn-wrap) {
    position: relative;
    width: 26px;
  }

  /* What a rail button says when the pointer rests on it: its full name
     first, then whatever it offers. A destination has only the name; a
     control has the name and its options under it. */
  .collapsed-page-nav :global(.fly) {
    position: absolute;
    left: 30px;
    top: -4px;
    background: white;
    border: 1px solid var(--line-strong);
    border-radius: 5px;
    box-shadow: var(--shadow-sm);
    z-index: 200;
    overflow: hidden;
    min-width: 132px;
    padding-bottom: 3px;
  }

  .collapsed-page-nav :global(.fly-title) {
    padding: 6px 10px 5px;
    border-bottom: 1px solid var(--line-soft);
    margin-bottom: 3px;
    font-size: 12px;
    font-weight: 700;
    color: var(--ink-700);
    white-space: nowrap;
  }

  .collapsed-page-nav :global(.fly-item) {
    display: flex;
    align-items: center;
    gap: 7px;
    width: 100%;
    padding: 5px 10px;
    background: none;
    border: none;
    font-family: inherit;
    font-size: 12.5px;
    color: var(--ink-600);
    cursor: pointer;
    text-align: left;
    white-space: nowrap;
  }
  .collapsed-page-nav :global(.fly-item:hover) { background: var(--surface-hover); }
  .collapsed-page-nav :global(.fly-item.fly-on) { color: var(--brand-accent); font-weight: 600; background: var(--brand-tint-soft); }

  /* On or off, said the way a checkbox says it and no other way: these four
     are switches, while the colour and the group filter are one-of-many. */
  .collapsed-page-nav :global(.fly-box) {
    flex: 0 0 auto;
    width: 10px;
    height: 10px;
    border: 1px solid var(--line-strong);
    border-radius: 2px;
    background: white;
  }
  .collapsed-page-nav :global(.fly-box.on) { background: var(--brand-accent); border-color: var(--brand-accent); }

  .collapsed-page-nav :global(.fly-rule) {
    height: 1px;
    background: var(--line-soft);
    margin: 4px 0;
  }

  .collapsed-page-nav :global(.fly-note) {
    padding: 3px 10px 2px;
    font-size: 11.5px;
    font-style: italic;
    color: var(--ink-300);
    white-space: nowrap;
  }

  /* ── Sidebar flex wrapper (open state) ── */
  .sidebar-open-content {
    display: flex;
    flex-direction: column;
    min-height: calc(100% - 38px); /* leaves room for toggle button */
  }

  .sidebar-toggle {
    display: block;
    width: 100%;
    background: none;
    border: 1px solid var(--line-strong);
    border-radius: 4px;
    padding: 5px 0;
    font-size: 10px;
    color: var(--ink-300);
    cursor: pointer;
    margin-bottom: 10px;
    text-align: center;
    white-space: nowrap;
  }
  .sidebar-toggle:hover { background: var(--surface-hover); color: var(--ink-700); }

  .sidebar :global(h3) {
    margin: 0 0 8px 0;
    font-size: 14px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-500);
  }

  .sidebar :global(select) {
    width: 100%;
    padding: 4px 6px;
    font-size: 13px;
    border: 1px solid var(--line-strong);
    border-radius: 4px;
    background: white;
    cursor: pointer;
    box-sizing: border-box;
    margin-bottom: 4px;
  }

  /* ── Main content ── */
  .main-area {
    flex: 1 1 auto;
    height: 100%;
    overflow-y: auto;
    overflow-x: auto;
  }

  /* Every page's own layout collapse is asked of this box, not of the window:
     `@container content (max-width: …)` in the page's stylesheet. The width a
     page has is the width of this element, which is the window less the
     sidebar, less whatever the shell is scaled by, and that is the number a
     two-column spread actually needs to know. Media queries could answer none
     of those three.

     The band chart is exempt: it runs no container queries and it is the one
     place whose flex and overflow behaviour is worth not perturbing. */
  .main-area:not(.plot-area) {
    container-type: inline-size;
    container-name: content;
  }

  .plot-area {
    min-width: 1100px;
    display: flex;
    flex-direction: column;
    padding: 0 40px;
    overflow-y: hidden; /* vertical scroll happens inside .chart-scroll instead */
  }

  .state-msg {
    padding: 40px;
    font-size: 15px;
    color: var(--ink-400);
  }
  .state-msg.error { color: var(--danger); }

  /* The Dataset page's Contents heading sits under its View dropdown. */
  .toc-head { margin-top: 14px; }

  /* ── Page navigation ── */
  .page-nav {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .page-nav button {
    display: block;
    width: 100%;
    padding: 5px 10px;
    background: white;
    border: 1px solid var(--line-strong);
    border-radius: 4px;
    font-size: 13px;
    cursor: pointer;
    color: var(--ink-600);
    text-align: left;
  }

  .page-nav button:hover { background: var(--surface-hover); }

  .page-nav button.active {
    background: var(--brand-tint);
    border-color: var(--brand-tint-line);
    color: var(--brand-accent);
    font-weight: 600;
  }

  /* ─────────────────────────────────────────────────────────────────────────
     The narrow shell

     Everything below is keyed off `data-narrow` on the document element, set
     from the measured shell width (see WIDTH_CLASSES in tokens.ts), never off
     a media query. A media query asks the viewport; this asks how much room
     the content was actually given, which is the question a layout has and
     the only one that stays right when the shell is scaled.

     Two things deliberately do NOT change with the width. The scroll model is
     one: the header stays put and .main-area scrolls internally at every
     size, because the Knowledge, Dataset and both guide pages hang their
     sidebar scroll spy off that element. The band chart is the other: it is
     withheld rather than reflowed (ChartTooNarrow).
     ───────────────────────────────────────────────────────────────────────── */

  .drawer-btn {
    flex: 0 0 auto;
    /* WCAG 2.2 SC 2.5.8 asks 24px; a header control on a phone deserves 44. */
    width: 44px;
    height: 44px;
    margin: -8px 4px -8px -8px;
    background: none;
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: var(--radius);
    color: var(--brand-on-dark);
    font-size: 17px;
    line-height: 1;
    cursor: pointer;
  }
  .drawer-btn:hover { background: rgba(255, 255, 255, 0.12); }

  .drawer-backdrop {
    position: absolute;
    inset: 0;
    z-index: 790;
    background: rgba(20, 34, 56, 0.38);
  }

  :global(html[data-narrow]) .sidebar {
    position: absolute;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 800;
    flex-basis: auto;
    width: min(320px, 86vw);
    height: auto;
    padding: 10px 12px;
    box-shadow: var(--shadow-md);
    transform: translateX(-102%);
    transition: transform 0.22s ease;
  }
  :global(html[data-narrow]) .sidebar.drawer-open { transform: translateX(0); }

  /* The rail's own controls belong to the docked layout only. */
  :global(html[data-narrow]) .sidebar-open-content { min-height: 0; }

  /* With the sidebar out of flow, the content takes the whole row. */
  :global(html[data-narrow]) .main-area { width: 100%; }

  /* The authors' line is the first thing to go: on a phone it costs a third
     of the header and it is repeated on the Impressum anyway. */
  :global(html[data-w='compact']) .app-header { padding: 10px 14px; }
  :global(html[data-w='compact']) .header-right { display: none; }
  :global(html[data-w='compact']) .header-subtitle { display: none; }

  :global(html[data-w='compact']) .hint-banner { padding: 10px 14px; }

  @media (prefers-reduced-motion: reduce) {
    :global(html[data-narrow]) .sidebar { transition: none; }
  }

  /* ─────────────────────────────────────────────────────────────────────────
     Presentation mode

     One zoom on .app-root above, and the subtractions below. The list is
     PRESENTATION.subtractions in tokens.ts, which the style guide renders;
     anything added here belongs there too, with the reason it is noise from
     the back of a room.
     ───────────────────────────────────────────────────────────────────────── */

  :global(html[data-presenting]) .hint-banner { display: none; }

  /* The magnification is for the content. The header is chrome: scaling it
     only costs the room the content was meant to gain, so it is scaled back
     out of the shell's zoom and stays exactly the size it always is. Its
     width needs no help, because a percentage resolves against the parent in
     the parent's units and the header's own zoom then undoes the difference. */
  :global(html[data-presenting]) .app-header {
    zoom: calc(1 / var(--display-scale, 1));
  }

  .present-ctl {
    flex: 0 0 auto;
    display: flex;
    align-items: center;
    gap: 4px;
    /* Left of the authors: the top right corner belongs to the names. */
    margin-left: auto;
    margin-right: 16px;
    /* Hidden until wanted: the atlas is read at a desk far more often than it
       is presented, and a control for the rare case should not sit in the
       header shouting. Focus reveals it too, so it is reachable by keyboard,
       and while it is invisible it is also untappable: a transparent button is
       still a button, and on a touch screen there is no hover to reveal it
       before the tap lands. */
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.15s ease;
  }
  .app-header:hover .present-ctl,
  .present-ctl:focus-within,
  .present-ctl.on { opacity: 1; pointer-events: auto; }

  /* No presenting from a phone. Shift+P and ?present= still work for anyone
     who means it; the header has no room to offer it. */
  :global(html[data-w='compact']) .present-ctl { display: none; }

  .pc-btn {
    min-width: 28px;
    height: 28px;
    padding: 0 8px;
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: var(--radius);
    color: var(--brand-on-dark);
    font-family: inherit;
    font-size: 13px;
    font-weight: 600;
    line-height: 1;
    cursor: pointer;
  }
  .pc-btn:hover:not(:disabled) { background: rgba(255, 255, 255, 0.22); }
  .pc-btn:disabled { opacity: 0.4; cursor: default; }
  .pc-enter { letter-spacing: 0.02em; }
  .pc-exit { margin-left: 4px; }

  .pc-scale {
    min-width: 46px;
    text-align: center;
    color: var(--brand-on-dark);
    font-size: 12.5px;
    font-variant-numeric: tabular-nums;
  }

  .present-toast {
    position: fixed;
    left: 50%;
    bottom: 26px;
    transform: translateX(-50%);
    z-index: 9000;
    padding: 9px 16px;
    background: var(--ink-800);
    color: white;
    border-radius: var(--radius-md);
    box-shadow: var(--shadow-md);
    font-size: 13.5px;
    white-space: nowrap;
  }
  .present-toast kbd {
    background: rgba(255, 255, 255, 0.16);
    border-color: rgba(255, 255, 255, 0.3);
    color: white;
  }

  @media (prefers-reduced-motion: reduce) {
    .present-ctl { transition: none; }
  }

</style>
