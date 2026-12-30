# Plan: the frontend on SvelteKit

Written on 2026-12-30. Status: a proposal, nothing is built. The data, `build.py`, the look and
the texts stay as they are.

## 1. What it does

It gives every page of the atlas an address of its own, written as finished HTML.

Today all pages are one: the page shown is a variable in `App.svelte`, and the address only
knows `?present`. So nobody can send a link to one card, one paper or one filtered chart, the
Back button leaves the atlas, and a search engine sees an empty page until the script has run.

| Feature | Who uses it | Done when |
| --- | --- | --- |
| An address per page | Everybody | Each entry of the menu opens in a new tab and can be sent. |
| An address per Knowledge card | Someone who explains a term to a student | `/knowledge/<card>/` opens the page with that card open. |
| An address per reference | A reader who comes from a paper | `/references/<key>/` leads to that entry. |
| The filters of the chart in the address | Someone who shows a selection to others | Reloading gives the same chart. |
| Back and Forward | Everybody | They go to the page and the card seen before. |
| Title, description and preview per page | A shared link | The preview names the page and not only the atlas. |

Not in this change: new content, a new look, another typeface (a change of type is decided on
its own), a server, an address per band. The last one can follow once every band has a lasting id.

## 2. What it is built on

| Area | Choice | Why |
| --- | --- | --- |
| Interface | SvelteKit 3 with the static adapter | The components are Svelte already. Those in the old syntax (`export let`, `$:`) still run in Svelte 5, so they are not rewritten in the same step. |
| Data | `build.py` as today. Small files are read while the pages are written; `bands.json` (1.4 MB) is still fetched by the chart | It would otherwise stand inside every page that needs it. |
| Output | `frontend/build/`, no longer `docs/` | One folder per address does not belong between the data files. |
| Hosting | GitHub Pages, deployed by a workflow instead of from the folder `docs/` | The build need not be committed any more, and `clean-build.mjs` can go. |
| The chart | Unchanged | Observable Plot draws in the browser. The text of a page is there as HTML, and the chart appears when the script runs. |

SvelteKit 3.7 needs TypeScript 6 and Node 22.17 or newer. The project now asks for TypeScript 5.9
and Node 20.19, so both move up in stage 1.

## 3. How it flows

| Address | Page |
| --- | --- |
| `/` | Home |
| `/knowledge/`, `/knowledge/<card>/` | Knowledge, with that card open |
| `/chart/?...` | Band chart. The filters and the axis stand in the query, only those that differ from the start. |
| `/references/`, `/references/<key>/` | References |
| `/dataset/`, `/dataset/<molecule>/` | Dataset, with the modes of that molecule |
| `/style-guide/`, `/source-guide/`, `/impressum/` | As today |

- The jumps between pages (from a band to its paper, from a card to its bands) become links.
- `?present` works on every address.
- An address that does not exist leads to a page with the menu.
- The scroll position and an open side panel stay when only a filter changes.

## 4. What changes in the code

- `App.svelte` is split: the frame (header, side panel, presentation mode) becomes
  `+layout.svelte`, and each page a route that loads its own data.
- What is chosen in the chart moves from memory to the address. `lib/state/` stays the one
  place that reads and writes it.
- `fetch('data/...')` gets the base path, because pages now lie in folders.
- Everything that touches `window` while a component is created moves into `onMount`. This is
  the part most likely to take time, since those components also run in Node when the pages are
  written.

## 5. In which order

| Stage | What it gives | How it is tested |
| --- | --- | --- |
| 1. Frame | SvelteKit beside the present build, with Home, Impressum and the two guides | Pictures before and after at 1300 and 390 px are equal. |
| 2. Chart | The band chart, with its filters in the address. The riskiest part comes early. | A filtered chart survives a reload and shows the same number of bands as today. |
| 3. Knowledge, References, Dataset | An address per card, reference and molecule | Each jump between pages lands where it does today. |
| 4. Switch | The workflow for GitHub Pages; the old build and `docs/assets` go | The old address opens Home. `npm run check` reports nothing. |

The present site stays online until stage 4.

## 6. To decide

1. Whether to do it at all. It is worth it for links to cards, papers and filtered charts. If
   nobody sends such links, the present build is enough.
2. Whether GitHub Pages may be switched from the folder `docs/` to a workflow. That is a setting
   of the repository.
