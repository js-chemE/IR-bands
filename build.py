"""Build entry point: load data, validate, emit clean JSON, render Plotly HTML.

Run from repo root:
    python build.py

Outputs:
    docs/index.html         — Plotly band map with sidebar group filter
    docs/data/bands.json    — clean JSON for the JS frontend
    docs/data/references.json — parsed BibTeX as JSON
"""
from __future__ import annotations

import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from ir_bands.layout import assign_lanes, assign_sub_lanes
from ir_bands.loader import (
    assign_reference_uids,
    load_dataset,
    clean_bib_file,
    load_references,
    load_surfaces,
    load_elements,
    load_techniques,
    install_techniques,
    surface_warnings,
    derive_claim_elements,
    derive_band_symmetry,
    load_species,
    load_tags,
    load_vibrations,
    share_branch_modes,
    spread_degeneracy,
    tag_branch_groups,
    tag_calculated_only,
    tag_fermi_pairs,
    tag_fundamentals,
    tag_isotopologues,
    tag_lasers,
    tag_phases,
    tag_scattering,
    check_branches,
    check_phase,
    tag_techniques,
    validate_dataset,
    validate_vibrations,
)

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
DOCS_DATA = DOCS_DIR / "data"

BANDS_SRC = DATA_DIR / "bands.jsonc"
REFS_SRC = DATA_DIR / "references.bib"
VIBRATIONS_SRC = DATA_DIR / "vibrations.jsonc"
TAGS_SRC = DATA_DIR / "tags.jsonc"
SURFACES_SRC = DATA_DIR / "surfaces.jsonc"
ELEMENTS_SRC = DATA_DIR / "elements.jsonc"
TECHNIQUES_SRC = DATA_DIR / "techniques.jsonc"
SPECIES_SRC = DATA_DIR / "species.jsonc"

BANDS_OUT = DOCS_DATA / "bands.json"
REFS_OUT = DOCS_DATA / "references.json"
VIBRATIONS_OUT = DOCS_DATA / "vibrations.json"
TAGS_OUT = DOCS_DATA / "tags.json"
HTML_OUT = DOCS_DIR / "index.html"


SIDEBAR_WIDTH_PX = 220
MIN_PLOT_WIDTH_PX = 1100   # plot itself, not counting sidebar


# ---------------------------------------------------------------------------
# CSS for the page layout
# ---------------------------------------------------------------------------
PAGE_CSS = f"""
html, body {{
    margin: 0; padding: 0;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    color: #2A2A2A;
}}

#hint-banner {{
    background: #FFF8E1;
    border-bottom: 1px solid #F0DDA0;
    color: #3A3A3A;
    font-size: 13px;
    padding: 6px 18px;
}}

#layout {{
    display: flex;
    flex-direction: row;
    align-items: flex-start;
    width: 100%;
    box-sizing: border-box;
}}

#sidebar {{
    flex: 0 0 {SIDEBAR_WIDTH_PX}px;
    width: {SIDEBAR_WIDTH_PX}px;
    box-sizing: border-box;
    padding: 16px 14px;
    border-right: 1px solid #E5E5E5;
    background: #FAFAFA;
    position: sticky;
    top: 0;
    max-height: 100vh;
    overflow-y: auto;
    font-size: 13px;
}}

#sidebar h3 {{
    margin: 0 0 10px 0;
    font-size: 13px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #555;
}}

#sidebar .actions {{
    display: flex;
    gap: 6px;
    margin-bottom: 14px;
}}

#sidebar .actions button {{
    flex: 1;
    background: white;
    border: 1px solid #D0D0D0;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
    cursor: pointer;
    color: #333;
}}

#sidebar .actions button:hover {{
    background: #F0F0F0;
}}

#sidebar label.group-row {{
    display: flex;
    align-items: center;
    padding: 4px 4px;
    border-radius: 4px;
    cursor: pointer;
    user-select: none;
    line-height: 1.3;
}}

#sidebar label.group-row:hover {{
    background: #F0F0F0;
}}

#sidebar label.group-row input {{
    margin: 0 8px 0 0;
    flex: 0 0 auto;
}}

#sidebar label.group-row .swatch {{
    flex: 0 0 12px;
    width: 12px;
    height: 12px;
    border-radius: 3px;
    border: 1px solid rgba(0, 0, 0, 0.2);
    margin-right: 8px;
}}

#sidebar label.group-row .glabel {{
    flex: 1 1 auto;
}}

#sidebar label.group-row .gcount {{
    flex: 0 0 auto;
    color: #888;
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    margin-left: 6px;
}}

#sidebar label.group-row.off .glabel,
#sidebar label.group-row.off .gcount {{
    color: #B0B0B0;
    text-decoration: line-through;
}}

#plot-container {{
    flex: 1 1 auto;
    min-width: {MIN_PLOT_WIDTH_PX}px;
    box-sizing: border-box;
    overflow-x: auto;
}}

kbd {{
    background: #F4F4F4;
    border: 1px solid #D0D0D0;
    border-radius: 3px;
    padding: 1px 5px;
    font-size: 12px;
    font-family: ui-monospace, monospace;
}}

#sidebar select {{
    width: 100%;
    padding: 4px 6px;
    font-size: 12px;
    border: 1px solid #D0D0D0;
    border-radius: 4px;
    background: white;
    color: #333;
    cursor: pointer;
    margin-bottom: 6px;
    box-sizing: border-box;
}}

#sidebar select:hover {{
    border-color: #A0A0A0;
}}

.axis-row {{
    display: flex;
    gap: 6px;
}}

.axis-row select {{
    flex: 1;
}}

.sidebar-divider {{
    border: none;
    border-top: 1px solid #E5E5E5;
    margin: 12px 0;
}}
"""


HEADER_HINT_HTML = """
<div id="hint-banner">
  <strong>Tip:</strong> if the page looks stale after an update, hard-refresh:
  <kbd>Ctrl + Shift + R</kbd> (Windows / Linux) or
  <kbd>⌘ + Shift + R</kbd> (macOS).
  <br>
  <strong>Sidebar</strong> = which groups exist (toggling collapses lanes).
  <strong>Legend</strong> = highlight/hide bands within the visible groups
  (no lane collapse).
</div>
"""


# ---------------------------------------------------------------------------
# JavaScript: clean separation of two interaction layers.
#
# Sidebar (structural):
#   - Owns enabledGroups[g] : boolean per group
#   - Toggling a group hides/shows its bands AND collapses empty lanes
#   - Source of truth for which lanes are visible
#
# Legend (cosmetic):
#   - Plotly's built-in toggle behavior, untouched
#   - Hides individual color-categories for visual focus
#   - Does NOT trigger lane collapse
#
# To keep these independent, we track sidebar-hidden bands in our own shadow
# state (sidebarHidden[i]). When the sidebar re-enables a group, we only
# restore bands that *we* hid; bands the legend hid stay hidden.
# ---------------------------------------------------------------------------
SIDEBAR_AND_COLLAPSE_JS = r"""
<script>
(function () {
  const PLOT_DIV_ID = "drifts-plot";
  const SIDEBAR_ID = "sidebar-groups";

  // These groups start toggled off in the sidebar.
  const DEFAULT_OFF_GROUPS = new Set(["hydride", "support"]);

  function ready(fn) {
    const div = document.getElementById(PLOT_DIV_ID);
    if (div && div.data && div.layout) { fn(div); return; }
    setTimeout(() => ready(fn), 50);
  }

  ready(function (gd) {
    const meta = gd.layout.meta || {};
    if (!meta.n_lanes || !meta.groups_for_sidebar) {
      console.warn("[sidebar] missing layout.meta data; skipping");
      return;
    }

    const ORIG = {
      n_lanes: meta.n_lanes,
      lane_height: meta.lane_height,
      bar_fraction: meta.bar_fraction,
      sub_offset_frac: meta.sub_lane_offset_frac,
      n_bar: meta.n_bar_traces,
      band_lanes: meta.band_lanes,
      band_sub_lanes: meta.band_sub_lanes,
      band_groups: meta.band_groups,
      groups: meta.groups_for_sidebar,  // [{key,label,color,count}, ...]
      legend_trace_info: meta.legend_trace_info || [],   // [{dim, cat}, ...]
      legend_trace_groups: meta.legend_trace_groups || [], // [[groupKey,...], ...]
    };

    // Sidebar state: which groups are currently enabled (true = shown).
    const enabledGroups = {};
    ORIG.groups.forEach(function (g) {
      enabledGroups[g.key] = !DEFAULT_OFF_GROUPS.has(g.key);
    });

    // Shadow state: bands the sidebar has hidden (so legend clicks can't restore them).
    const sidebarHidden = new Array(ORIG.n_bar).fill(false);

    // ----- Build the sidebar UI -----
    const sidebar = document.getElementById(SIDEBAR_ID);
    if (!sidebar) {
      console.warn("[sidebar] container #" + SIDEBAR_ID + " not found");
      return;
    }

    const heading = document.createElement("h3");
    heading.textContent = "Filter groups";
    sidebar.appendChild(heading);

    const actions = document.createElement("div");
    actions.className = "actions";
    const btnAll = document.createElement("button");
    btnAll.textContent = "Select all";
    const btnNone = document.createElement("button");
    btnNone.textContent = "Clear all";
    actions.appendChild(btnAll);
    actions.appendChild(btnNone);
    sidebar.appendChild(actions);

    const rowsByKey = {};
    ORIG.groups.forEach(function (g) {
      const row = document.createElement("label");
      row.className = "group-row";
      row.setAttribute("data-group", g.key);

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = enabledGroups[g.key];

      const sw = document.createElement("span");
      sw.className = "swatch";
      sw.style.background = g.color;

      const lbl = document.createElement("span");
      lbl.className = "glabel";
      lbl.textContent = g.label;

      const cnt = document.createElement("span");
      cnt.className = "gcount";
      cnt.textContent = g.count;

      row.appendChild(cb);
      row.appendChild(sw);
      row.appendChild(lbl);
      row.appendChild(cnt);
      if (!enabledGroups[g.key]) row.classList.add("off");
      sidebar.appendChild(row);
      rowsByKey[g.key] = { row: row, checkbox: cb };

      cb.addEventListener("change", function () {
        enabledGroups[g.key] = cb.checked;
        row.classList.toggle("off", !cb.checked);
        applySidebarChange();
      });
    });

    btnAll.addEventListener("click", function () {
      ORIG.groups.forEach(function (g) {
        enabledGroups[g.key] = true;
        rowsByKey[g.key].checkbox.checked = true;
        rowsByKey[g.key].row.classList.remove("off");
      });
      applySidebarChange();
    });
    btnNone.addEventListener("click", function () {
      ORIG.groups.forEach(function (g) {
        enabledGroups[g.key] = false;
        rowsByKey[g.key].checkbox.checked = false;
        rowsByKey[g.key].row.classList.add("off");
      });
      applySidebarChange();
    });

    // ----- Legend entry visibility: hide entries whose groups are all disabled -----
    // Called after any sidebar toggle or color-dim change.
    function applyLegendVisibility() {
      var currentDim = colorDimSel ? colorDimSel.value : "group";
      var showVals = [];
      var traceIdxs = [];
      for (var i = 0; i < ORIG.legend_trace_info.length; i++) {
        var info = ORIG.legend_trace_info[i];
        var grps = ORIG.legend_trace_groups[i];
        var dimMatch = info.dim === currentDim;
        var anyEnabled = grps.some(function (g) { return enabledGroups[g]; });
        showVals.push(dimMatch && anyEnabled);
        traceIdxs.push(ORIG.n_bar + i);
      }
      if (traceIdxs.length > 0) {
        return Plotly.restyle(gd, { showlegend: showVals }, traceIdxs);
      }
      return Promise.resolve();
    }

    // ----- Sidebar-driven visibility + lane collapse -----
    let busy = false;

    function applySidebarChange() {
      if (busy) return;
      busy = true;

      const indices = [];
      const values = [];
      const data = gd.data;

      for (let i = 0; i < ORIG.n_bar; i++) {
        const g = ORIG.band_groups[i];
        const groupOn = enabledGroups[g];
        const wasSidebarHidden = sidebarHidden[i];

        if (!groupOn) {
          if (data[i].visible !== "legendonly" && data[i].visible !== false) {
            indices.push(i);
            values.push("legendonly");
          }
          sidebarHidden[i] = true;
        } else if (groupOn && wasSidebarHidden) {
          indices.push(i);
          values.push(true);
          sidebarHidden[i] = false;
        }
      }

      const restylePromise = (indices.length > 0)
        ? Plotly.restyle(gd, { visible: values }, indices)
        : Promise.resolve();

      restylePromise.then(function () {
        applyCollapse();
        applyLegendVisibility();
        busy = false;
      });
    }

    // Lane-collapse based on SIDEBAR state only — legend state is ignored.
    function applyCollapse() {
      const laneEnabled = new Array(ORIG.n_lanes).fill(false);
      for (let i = 0; i < ORIG.n_bar; i++) {
        if (enabledGroups[ORIG.band_groups[i]]) {
          laneEnabled[ORIG.band_lanes[i]] = true;
        }
      }

      const newLaneIdx = new Array(ORIG.n_lanes).fill(-1);
      let next = 0;
      for (let lane = 0; lane < ORIG.n_lanes; lane++) {
        if (laneEnabled[lane]) newLaneIdx[lane] = next++;
      }
      const newNLanes = next;

      // Update y-coordinates for ALL bar traces in still-enabled lanes.
      // Includes legend-hidden traces so unhiding them via legend gives correct position.
      const newYs = [];
      const traceIndices = [];
      for (let i = 0; i < ORIG.n_bar; i++) {
        const origLane = ORIG.band_lanes[i];
        const compactLane = newLaneIdx[origLane];
        if (compactLane < 0) continue;
        const subLane = ORIG.band_sub_lanes[i];
        const laneY = (newNLanes > 0)
          ? (newNLanes - 1 - compactLane) * ORIG.lane_height
          : 0;
        const y0 = laneY + subLane * (ORIG.lane_height * ORIG.sub_offset_frac * ORIG.bar_fraction);
        const y1 = y0 + ORIG.lane_height * ORIG.bar_fraction;
        newYs.push([y0, y0, y1, y1, y0]);
        traceIndices.push(i);
      }

      const annotations = (gd.layout.annotations || []).map(function (a) {
        const m = a && a.name && a.name.match(/^lane_label_(\d+)$/);
        if (!m) return a;
        const origLane = parseInt(m[1], 10);
        const compactLane = newLaneIdx[origLane];
        if (compactLane < 0) {
          return Object.assign({}, a, { visible: false });
        }
        const laneY = (newNLanes > 0)
          ? (newNLanes - 1 - compactLane) * ORIG.lane_height : 0;
        const yCenter = laneY + ORIG.lane_height * ORIG.bar_fraction / 2;
        return Object.assign({}, a, { y: yCenter, visible: true });
      });

      const yMax = (newNLanes > 0 ? newNLanes : 1) * ORIG.lane_height;
      const newHeight = Math.max(550, Math.round(newNLanes * ORIG.lane_height * 55)) + 80;

      if (traceIndices.length > 0) {
        Plotly.restyle(gd, { y: newYs }, traceIndices);
      }
      Plotly.relayout(gd, {
        annotations: annotations,
        "yaxis.range": [-0.3, yMax + 0.3],
        height: newHeight,
      });
    }

    // ----- Guard legend clicks against restoring sidebar-hidden bands -----
    // When a legendgroup contains both sidebar-hidden and user-visible bands,
    // clicking the legend entry would normally toggle ALL of them — including
    // sidebar-hidden ones, which would snap to incorrect (collapsed) positions.
    // Instead we manually toggle only the non-sidebar-hidden bands.
    gd.on("plotly_legendclick", function (data) {
      var clickedIdx = data.curveNumber;
      var lgName = gd.data[clickedIdx].legendgroup;

      // Collect band traces in this legendgroup, split by sidebar state.
      var freeIndices = [];   // not sidebar-hidden → user may toggle
      var hasSbHidden = false;
      for (var i = 0; i < ORIG.n_bar; i++) {
        if (gd.data[i].legendgroup !== lgName) continue;
        if (sidebarHidden[i]) { hasSbHidden = true; }
        else { freeIndices.push(i); }
      }

      if (!hasSbHidden) return; // no conflict — let Plotly handle it normally

      // Manual toggle: only the free bands + the legend marker trace itself.
      var allHidden = freeIndices.every(function (i) {
        var v = gd.data[i].visible;
        return v === "legendonly" || v === false;
      });
      var newVis = allHidden ? true : "legendonly";
      var toUpdate = freeIndices.concat([clickedIdx]);
      Plotly.restyle(gd, { visible: newVis }, toUpdate);
      return false; // prevent Plotly's default toggle
    });

    // Disable double-click "toggleothers" when sidebar has hidden bands,
    // since it would restore sidebar-hidden traces via a Plotly internal path.
    gd.on("plotly_legenddoubleclick", function () {
      if (sidebarHidden.some(function (h) { return h; })) return false;
    });

    // ----- Color dimension selector -----
    const colorDimSel = document.getElementById("color-dim-select");
    if (colorDimSel && meta.color_dim_data) {
      colorDimSel.addEventListener("change", function () {
        const d = meta.color_dim_data[colorDimSel.value];
        Plotly.restyle(gd, {
          fillcolor: d.fillcolors,
          legendgroup: d.legendgroups,
        }).then(function () {
          applyLegendVisibility();
        });
      });
    }

    // ----- Axis property + unit selectors -----
    const axisPropSel = document.getElementById("axis-property-select");
    const axisUnitSel = document.getElementById("axis-unit-select");
    if (axisPropSel && axisUnitSel && meta.axis_data) {
      function populateUnits(property) {
        const propData = meta.axis_data[property];
        axisUnitSel.innerHTML = "";
        Object.keys(propData.units).forEach(function (unit) {
          const opt = document.createElement("option");
          opt.value = unit;
          opt.textContent = unit;
          if (unit === propData.default_unit) opt.selected = true;
          axisUnitSel.appendChild(opt);
        });
      }

      function applyAxisChange() {
        const d = meta.axis_data[axisPropSel.value].units[axisUnitSel.value];
        Plotly.update(gd,
          { x: d.xs },
          { "xaxis.range": d.range, "xaxis.title.text": d.title }
        );
      }

      populateUnits(axisPropSel.value);
      axisPropSel.addEventListener("change", function () {
        populateUnits(axisPropSel.value);
        applyAxisChange();
      });
      axisUnitSel.addEventListener("change", applyAxisChange);
    }

    // Apply initial defaults: hide DEFAULT_OFF_GROUPS and sync legend entries.
    applySidebarChange();
  });
})();
</script>
"""


def _band_to_dict(b) -> dict:
    d = asdict(b)
    d.pop("pair", None)       # internal lane-assignment field, not needed by frontend
    d["wn_min"] = b.wn_min    # computed properties — convenient for frontend
    d["wn_max"] = b.wn_max
    return d                  # lane and sub_lane are kept (frontend uses them)



def main() -> int:
    DOCS_DATA.mkdir(parents=True, exist_ok=True)

    print(f"→ Loading references from {REFS_SRC.relative_to(ROOT)}")
    # A fresh Zotero paste carries local paths, private tags and abstracts;
    # strip them from the source before anything is read or copied to docs/.
    dropped = clean_bib_file(REFS_SRC)
    if dropped:
        print("  cleaned references.bib, removed: "
              + ", ".join(f"{n} {k}" for k, n in sorted(dropped.items())))
    references = load_references(REFS_SRC)
    print(f"  {len(references)} reference entries")

    print(f"→ Loading techniques from {TECHNIQUES_SRC.relative_to(ROOT)}")
    # First, so every claim's technique is checked against the table as it is read.
    techniques = load_techniques(TECHNIQUES_SRC)
    install_techniques(techniques)
    print(f"  {len(techniques)} techniques")

    print(f"→ Loading surfaces from {SURFACES_SRC.relative_to(ROOT)}")
    elements = load_elements(ELEMENTS_SRC)
    surfaces = load_surfaces(SURFACES_SRC, elements)
    for w in surface_warnings(surfaces):
        print(f"  ⚠ {w}", file=sys.stderr)
    levels = {lv: sum(1 for s in surfaces.values() if s.level == lv)
              for lv in ("site", "material")}
    print(f"  {len(surfaces)} surfaces ("
          + ", ".join(f"{n} {lv}" for lv, n in levels.items()) + ")")

    print(f"→ Loading species from {SPECIES_SRC.relative_to(ROOT)}")
    species = load_species(SPECIES_SRC)
    print(f"  {len(species)} species")

    print(f"→ Loading bands from {BANDS_SRC.relative_to(ROOT)}")
    # Validation is deferred until the species and surfaces tables are
    # attached below, so every cross-file key is checked in one pass.
    dataset = load_dataset(BANDS_SRC, validate=False)
    print(f"  {len(dataset.bands)} bands, {len(dataset.groups)} groups, "
          f"{len(dataset.regions)} regions")

    # Attached before validation so every cross-file key is checked in one pass.
    dataset.surfaces = surfaces
    dataset.species = species

    validate_dataset(dataset, references=references)
    # Each claim's two element sets, from the surfaces it names.
    for w in derive_claim_elements(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)

    fermi_warnings = tag_fermi_pairs(dataset)
    for w in fermi_warnings:
        print(f"  ⚠ {w}", file=sys.stderr)

    branch_warnings = tag_branch_groups(dataset)
    for w in branch_warnings:
        print(f"  ⚠ {w}", file=sys.stderr)

    # One vibration, several branches: the mode link is written once and
    # shared, rather than repeated on every letter and forgotten on some.
    for w in share_branch_modes(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)

    # Degeneracy is authored on the mode and inherited by everything built on
    # it: an overtone of a degenerate bend is degenerate too.
    for w in spread_degeneracy(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)

    isotopologue_warnings = tag_isotopologues(dataset)
    for w in isotopologue_warnings:
        print(f"  ⚠ {w}", file=sys.stderr)

    # Fields first, tags derived from them: technique -> "drifts"/"infrared"/
    # "computational". The phase is deliberately not one of them: a band has
    # no sample of its own, so its phase chips come from its claims (below)
    # and bubble up in the frontend. Band.phase is only checked against them.
    tag_techniques(dataset)
    # laser_nm -> the "514.5 nm" chip, coloured from the light in the frontend.
    for w in tag_lasers(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    # scattering -> "stokes" / "anti-stokes": which side of that line.
    for w in tag_scattering(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    # medium -> "in gas" / "in liquid" / ..., form -> "adsorbed" / "free" / ...
    # These are the only phase tags there are; a band shows the union of its
    # claims'.
    for w in tag_phases(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    for w in check_phase(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    # The branch letters against the evidence: P/R are infrared, O/S Raman.
    for w in check_branches(dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    # Runs after the overtone/based_on-bearing bands are known, since it is
    # defined by what a band is not.
    tag_fundamentals(dataset)
    tag_calculated_only(dataset)
    assign_reference_uids(dataset)

    assign_lanes(dataset.bands, dataset.lanes)
    skipped = assign_sub_lanes(dataset.bands)
    print(f"  {dataset.n_lanes()} lanes"
          + (f", {len(skipped)} bands skipped (>3-way overlap)" if skipped else ""))

    print(f"→ Loading vibrations from {VIBRATIONS_SRC.relative_to(ROOT)}")
    vibrations = load_vibrations(VIBRATIONS_SRC)
    n_modes = sum(len(m.modes) for m in vibrations.molecules)
    print(f"  {len(vibrations.molecules)} molecules, {n_modes} modes")
    # Before validate_vibrations, which back-fills vibration_modes onto
    # overtones and isotopologues: those must not inherit a parent's label.
    for w in derive_band_symmetry(vibrations, dataset):
        print(f"  ⚠ {w}", file=sys.stderr)
    for w in validate_vibrations(vibrations, dataset, references=references):
        print(f"  ⚠ {w}", file=sys.stderr)

    print(f"→ Loading tags from {TAGS_SRC.relative_to(ROOT)}")
    tags = load_tags(TAGS_SRC)
    print(f"  {len(tags)} tag tooltips")

    bands_payload = {
        "metadata": dataset.metadata,
        "regions": {k: asdict(v) for k, v in dataset.regions.items()},
        "groups": {k: asdict(v) for k, v in dataset.groups.items()},
        "sets": {k: asdict(v) for k, v in dataset.sets.items()},
        "lanes": dataset.lanes,
        # Small enough to ship in the same file the frontend already fetches,
        # and needed on every page that renders a band label or a site badge.
        "species": {k: asdict(v) for k, v in dataset.species.items()},
        "surfaces": {k: asdict(v) for k, v in dataset.surfaces.items()},
        # The Element entity, for the element filters' grouping by category.
        "elements": elements,
        # The Technique records, in the order the filter lists them.
        "techniques": techniques,
        "bands": [_band_to_dict(b) for b in dataset.bands],
    }
    BANDS_OUT.write_text(
        json.dumps(bands_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {BANDS_OUT.relative_to(ROOT)} ({BANDS_OUT.stat().st_size:,} bytes)")

    REFS_OUT.write_text(
        json.dumps(references, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {REFS_OUT.relative_to(ROOT)} ({REFS_OUT.stat().st_size:,} bytes)")

    vibrations_payload = {
        "molecules": [asdict(m) for m in vibrations.molecules],
    }
    VIBRATIONS_OUT.write_text(
        json.dumps(vibrations_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {VIBRATIONS_OUT.relative_to(ROOT)} ({VIBRATIONS_OUT.stat().st_size:,} bytes)")

    TAGS_OUT.write_text(
        json.dumps(tags, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✓ Wrote {TAGS_OUT.relative_to(ROOT)} ({TAGS_OUT.stat().st_size:,} bytes)")

    # Copy source files so the frontend can offer them as downloads.
    for src, dst in [
        (BANDS_SRC, DOCS_DATA / "bands.jsonc"),
        (VIBRATIONS_SRC, DOCS_DATA / "vibrations.jsonc"),
        (REFS_SRC, DOCS_DATA / "references.bib"),
        (TAGS_SRC, DOCS_DATA / "tags.jsonc"),
        (SURFACES_SRC, DOCS_DATA / "surfaces.jsonc"),
        (SPECIES_SRC, DOCS_DATA / "species.jsonc"),
        (ELEMENTS_SRC, DOCS_DATA / "elements.jsonc"),
        (TECHNIQUES_SRC, DOCS_DATA / "techniques.jsonc"),
    ]:
        shutil.copy(src, dst)
        print(f"✓ Copied {src.relative_to(ROOT)} → {dst.relative_to(ROOT)}")

    # The 3D molecules for the vibration animations (CCCBDB geometry and
    # normal modes); see data/molecules3d.jsonc. Standalone too:
    #   python src/ir_bands/molecules3d.py
    from ir_bands import molecules3d
    molecules3d.main()

    print("→ Run  cd frontend && npm run build  to generate docs/index.html")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as e:
        print(f"\n✗ Build failed: {e}", file=sys.stderr)
        sys.exit(1)