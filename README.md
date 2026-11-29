# Presidentes de Honduras: flow map

Ranked timeline of presidential terms → era → birthplace on the map. One ribbon per term.

## Layout

```
presidentes_flowmap_v1.4.1/
├── config/config.json        settings: column names, paths, layout, colours, text
├── data/
│   ├── hnd_presidentes.xlsx  input table
│   └── boundaries/           geoBoundaries outlines (HND ADM1; GTM, NIC, SLV ADM0)
├── output/                   everything the scripts write
│   ├── presidentes_flowmap.png (+ .provenance.json)
│   ├── geocode_check.csv
│   └── web/index.html (+ index.provenance.json)
├── scripts/                  the code
├── requirements.txt
└── README.md
```

Every path in `config/config.json` is relative to the project root. Pure Python, no OS-specific dependencies: runs the same on macOS, Windows and Linux.

## Run

From the project root:

```bash
pip install -r requirements.txt
python scripts/main.py                                   # the poster
python scripts/main.py --input path/to/presidents.xlsx   # another input file
```

Output: `output/presidentes_flowmap.png` plus `output/presidentes_flowmap.provenance.json`
(script version, run time, command, library versions, SHA-256 of config, input, boundaries and output). Paths in provenance records are relative to the project root, so a published record never shows a local user name or folder.

### Interactive web version (the same poster, in HTML)

```bash
python scripts/make_web.py
```

Output: `output/web/index.html` (one self-contained page) plus `output/web/index.provenance.json`.

The page draws the same poster as SVG with the same geometry (timeline, era column, ribbons, map, nodes, legend), computed with the same rules as the PNG, so both always agree. On the page:

- tap a **name** or a **ribbon**: only that term lights up, from the timeline through its era to its birthplace; a card shows term dates, days in office, status, party and birthplace
- tap a **place** on the map: every term born there lights up, and the card lists them (tap one to open it)
- tap an **era** (its bar, the legend or the buttons; a dropdown on phones): that era lights up
- **search** a name (accents optional: "jose maria medina" finds José María Medina)
- **+ / − / Fit** zoom the poster inside its frame, so the names can be read on a phone

Safe to publish as is (e.g. GitHub Pages, `docs/flow/index.html`):

- **Security:** no outside scripts, fonts or requests. The Content-Security-Policy allows only the page's own style and script, pinned by SHA-256 hash (no `unsafe-inline`), so anything injected would not run. Every value from the spreadsheet is inserted as plain text, never as HTML; the embedded JSON is escaped so it cannot break out of its `<script>`; colours from the config must be hex codes. No referrer is sent.
- **Mobile:** toolbar wraps, eras become a dropdown, details open as a bottom sheet above the phone's home bar, 16 px search box (no iOS auto-zoom), 44 px touch targets on touch screens, zoom up to 8× on phones keeping the centre in view, pinch-zoom never disabled.

Settings in `config/config.json` under `web` (output path, intro, sources). The page version comes from `script_version`.

## Files

| File | Role |
|---|---|
| `config/config.json` | Column names, paths, layout, colors, text. Edit here, not in code. |
| `scripts/paths.py` | Project layout, config loading, project-relative paths for provenance. |
| `scripts/loader.py` | Reads xlsx/csv, repairs broken accents (`Jos√©` → `José`), parses dd-mm-yyyy dates. |
| `scripts/geography.py` | Loads boundaries, fits them in the map box with true shape, projects lon/lat. |
| `scripts/draw.py` | Timeline, era column, basemap, ribbons, birthplace nodes, legend. |
| `scripts/provenance.py` | Writes the provenance record. |
| `scripts/nodes.py` | Moves each birth to its department (or country) node. |
| `scripts/validate.py` | Geocode checks (department, country, placeholder, shared coordinates). |
| `scripts/main.py` | Wires it together; CLI flags `--config`, `--input`, `--output`. |
| `scripts/make_web.py` | The interactive web version of the same poster (`output/web/index.html`). |
| `scripts/web_template.py` | HTML, CSS and JavaScript of that page. |
| `data/` | Input table; `data/boundaries/` geoBoundaries outlines: Honduras ADM1, Guatemala/Nicaragua/El Salvador ADM0. |

## Data rules

- Column names in `config.json` match by prefix, so truncated headers like `Took offic` still work.
- `DAYS` is used for circle size; if empty, it is computed from the two dates.
- Status containing "facto" → dashed ribbon (`defacto_keywords`).
- Rows without lon/lat, or with a placeholder listed in `unknown_lonlat` (the Honduras centroid, -86.3, 15), go to an "Unknown birthplace" node (`unknown_xy`, label `text.unknown_label`).
- **Nodes are departments** (`layout.node_level: "department"`), because many towns are unknown: each Honduran birth is drawn at its department's node (a point inside the department's largest polygon), labelled with the department. If the department cell is empty but the row has coordinates, the department is taken from where the point falls. Births abroad get one node per country. When the department can't be found, the birth goes to the **centre of Honduras** (the placeholder point -86.3, 15.0), labelled `text.dept_unknown_label` ("HONDURAS (DEPARTMENT UNKNOWN)"); the geocode check does not flag the placeholder on rows without a department, since that is intentional. Set `node_level` to `"town"` to get one node per coordinate + label instead.
- Each run prints the input path and its modified time, so a stale copy is easy to spot.
- Each run checks the geocodes (`validate.py`) and writes `output/geocode_check.csv` (UTF-8 with BOM, opens cleanly in Excel): points outside their stated department or outside Honduras, points near the placeholder, and different places sharing one coordinate. Fix those rows in the spreadsheet, then rerun.
- Collective governments (names matching `layout.collective.keywords`, e.g. Council of Ministers, Provisional Government, Military Government Council) go to their own node, since they have no single birthplace.
- Map circles are sized by number of terms; labels start just outside each circle; nudge a crowded one with `layout.label_offsets` (`{"LABEL": [dx, dy]}` in figure units, or `[dx, dy, "right"]` to put it on the left of its node).
- A neighbor country is drawn only if someone in the data was born there. Add another country by adding its boundary file under `boundaries`.
- Eras appear in the order they first occur by `seq`; colors come from `era_palette`.

## Changelog

- **1.4.1 (2026-11-29):** standard layout `config/`, `scripts/`, `data/` (boundaries in `data/boundaries/`), `output/`; scripts run from the project root (`python scripts/…`); shared `paths.py`; one provenance writer for both scripts, with project-relative paths (1.4.0 recorded the absolute config path) and the output's SHA-256; web version taken from `script_version`; `geocode_check.csv` written as utf-8-sig; web page: hash-pinned CSP (no `unsafe-inline`), stricter JSON escaping, hex-colour check, larger touch targets, 16 px inputs, safe-area bottom sheet, centred zoom up to 8× on phones; `requirements.txt`.

- **1.4.0 (2026-11-28):** interactive web version of the poster (`make_web.py`, `web_template.py`): same geometry as the PNG, highlight by term, place or era, search, zoom, details card (no download button: the data lives on Zenodo); self-contained and locked down with a Content-Security-Policy; provenance for the page.
- **1.3.0 (2026-10-19):** built on 1.2.1 (placeholder coordinates, one node per coordinate + label, input timestamp). All text in English; collective governments separated from unknown birthplaces; map-circle meaning in the subtitle; configurable label offsets; new geocode check (`validate.py`, `out/geocode_check.csv`, run on the original coordinates); department-level nodes (`nodes.py`, `layout.node_level`), with unknown departments (empty, or written as "Honduras") at the centre of Honduras; labels placed outside their circles.
- **1.2.1 (2026-10-17):** Honduras-centroid placeholder treated as unknown; nodes keyed by coordinate + label; input path and timestamp printed.
