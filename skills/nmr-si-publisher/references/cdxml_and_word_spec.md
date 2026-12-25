# ChemDraw (`.cdxml`) & Signal-Assignment Word (`.docx`) Specification

## 1. ChemDraw ACS Document 1996 Standard

All structures in `<Name>-结构式.cdxml` must use exact ACS Document 1996 parameters:

| Parameter | Value |
| :--- | :--- |
| `BondLength` | `14.40` pt |
| `LineWidth` | `0.60` pt |
| `BoldWidth` | `2` pt |
| `BondSpacing` | `18` (% of bond length = `2.59` pt) |
| `HashSpacing` | `2.50` pt |
| `MarginWidth` | `1.60` pt |
| `ChainAngle` | `120` deg |
| `LabelFont` / `CaptionFont` | `Arial` (`font id="3"`) |
| `LabelSize` / `CaptionSize` | `10` pt (`face="96"` normal formula, `face="97"` bold formula) |
| Carbon numbers (Panels 2 & 3) | `Arial` `6` pt, black (`color="0"`), `InterpretChemically="no"` |
| Panel 5 independent scale (`panel5_scale`) | Default `1.50` (`21.60 pt` bonds, 2.25× local space around each atom); Panels 1–4 strictly stay at `14.40 pt` |
| Panel 5 carbon numbers | `Arial` `6.5` pt, black (`color="0"`), anchored to nearest carbon vertex with compact `~1.125×` local offset |
| Chemical shift annotations (Panel 5) | Default `Arial` `7.0` pt (`InterpretChemically="no"`); **13C shifts in black** (`color="0"`, 1 decimal); **1H shifts in blue** (`color="8"`, 2 decimals); supports optional `panel5_shift_annotations` override |
| Compound label (`1`, `2a`, etc.) | `Arial` `10` pt, bold (`face="1"`), centered underneath |
| `ShowTerminalCarbonLabels` | `no` (never draw explicit terminal `CH3` unless stereochemically required) |

### Geometry Normalization
- Extract atom coordinates from the user's input `.cdx` / `.cdxml` and rescale uniformly so the median C–C/ring bond length equals exact `14.40 pt`.
- Optionally de-tilt small accidental hand-drawing rotations (`< 2°`) so horizontal/vertical core bonds snap dead-straight while preserving the user's exact ring orientation and stereochemistry (wedged/hashed bonds!).

## 2. Multi-Heteroatom Bold Color Table (Panel 3)

Standard ChemDraw `<colortable>` indices `2–9` plus publication-legible custom colors (avoiding pale yellow/neon green that wash out on white paper):

| Element / Role | CDXML `color` Index | RGB (`0..1`) | Hex | Style |
| :--- | :---: | :--- | :--- | :--- |
| Background | `1` (implicit) / `2` | `1, 1, 1` | `#FFFFFF` | — |
| Carbon / Black default | `0` / `3` | `0, 0, 0` | `#000000` | Regular / Bold |
| **O** (`O`, `OH`, `OR`) & **COSY bold bond** | `4` | `1, 0, 0` | `#FF0000` | Bold (`face="97"`) |
| Standard yellow (reserved slot) | `5` | `1, 1, 0` | `#FFFF00` | (Do not use for text) |
| Standard green (reserved slot) | `6` | `0, 1, 0` | `#00FF00` | (Do not use for text) |
| Standard cyan (reserved slot) | `7` | `0, 1, 1` | `#00FFFF` | (Do not use for text) |
| **N** (`N`, `NH`, `NH2`) & **HMBC curved arrow** | `8` | `0, 0, 1` | `#0000FF` | Bold (`face="97"`) |
| **NOESY / ROESY dashed double-arrow** | `9` | `1, 0, 1` | `#FF00FF` | Dashed double-head |
| **S** (`S`, `SH`) | `10` | `0.78, 0.50, 0.00` | `#C78000` | Dark amber bold |
| **F / Cl** | `11` | `0.00, 0.50, 0.00` | `#008000` | Forest green bold |
| **Br** | `12` | `0.55, 0.15, 0.00` | `#8C2600` | Maroon-brown bold |
| **I** | `13` | `0.42, 0.05, 0.68` | `#6B0DAD` | Deep purple bold |
| **P** | `14` | `0.85, 0.37, 0.01` | `#D95E03` | Deep orange bold |

## 3. Five-Panel Layout Inside `<Name>-结构式.cdxml`

All 5 panels live cleanly spaced in a **2-column × 3-row** layout on Page 1 (`540 × 720 pt`) of the single delivered `.cdxml`:
1. **Row 1 Left (Panel 1)**: Pure black unnumbered structure (for SI spectra).
2. **Row 1 Right (Panel 2)**: Pure black carbon-numbered structure (continuous natural-product numbering, backup).
3. **Row 2 Left (Panel 3)**: Heteroatom colored-bold carbon-numbered structure (for Word assignment document).
4. **Row 2 Right (Panel 4)**: 2D key correlation diagram (black-bold heteroatoms, red bold `COSY` bonds, blue curved `HMBC` arrows pointing `H -> C`, plus optional magenta dashed double-headed `NOESY`/`ROESY` arrows if available — if NOESY/ROESY is present and cluttered, place a dedicated side-by-side 3D/NOESY panel with explicit stereocenter `H` atoms) + clean vertical legend (`COSY`, `HMBC`, optional `NOESY`/`ROESY`). Note: encode the red bold `COSY` legend bar as a non-chemical `<arrow LineType="Bold" color="4"/>` (no arrowhead) rather than an isolated `<fragment>` bond so ChemDraw never draws a red chemistry-warning squiggle around the legend.
5. **Row 3 Left (Panel 5 — Independently Enlarged `panel5_scale = 1.50`)**: Pure black carbon-numbered structure **with verified chemical shift annotations** placed cleanly next to each corresponding atom:
   - **Independent Scaling (`panel5_scale`, default `1.50`)**: Because a 5-character `13C` shift (e.g., `165.8`, `174.9`) is ~18 pt wide — wider than a single `14.40 pt` bond — Panel 5 scales ONLY its own skeleton coordinates by `panel5_scale` (`1.50` -> `21.60 pt` bonds, 2.25× area per atom) while Panels 1–4 remain strictly at ACS 1996 `14.40 pt` for direct publication reuse. Double-bond spacing in the PyMuPDF preview scales proportionally (`L × 0.17`) to match ChemDraw native rendering.
   - **Typography Hierarchy on Panel 5**: Atom labels stay `Arial 10 pt`, carbon numbers use `Arial 6.5 pt` anchored tightly to their nearest carbon vertex (`~1.125×` local offset so they never drift away from the skeleton), and shift values use default `Arial 7.0 pt` (`panel5_shift_size`, with optional `panel5_shift_annotations` override).
   - **13C chemical shifts**: Black (`color="0"`, `#000000`), default `Arial 7.0 pt`, 1 decimal place (e.g., `165.8`, `59.8`).
   - **1H chemical shifts**: Blue (`color="8"`, `#0000FF`), default `Arial 7.0 pt`, 2 decimal places (e.g., `7.64`, `4.20`; diastereotopic `CH2` formatted as `1.81 / 1.63`; exchangeable `OH`/`NH2` placed cleanly next to their heteroatoms).
   - Every shift text node MUST carry `InterpretChemically="no"` and be anchored immediately adjacent to its **own** atom vertex (NEVER place a carbonyl `13C` shift above the carbonyl `=O` oxygen or a ring-carbon `13C` shift under a substituent heteroatom like `NH2`/`OH` where it visually appears assigned to the heteroatom; only exchangeable `1H` shifts such as `OH`/`NH`/`NH2` sit next to their heteroatoms), offset cleanly from both bond lines and the `6.5 pt` carbon number with zero overlap.
   - Place a compact pure-ASCII color key (`13C shift (ppm)` in black, `1H shift (ppm)` in blue) neatly to the right of Panel 5, with Row 3 origin, legend x-coordinate, and CDXML page bounds auto-computed from the scaled Panel 5 bounding box.

### Curved Arrow Sign Convention in CDXML
Given `Tail = (tx, ty)`, `Head = (hx, hy)`, chord length `L`, midpoint `M`, and right unit normal `n_right = (-dy/L, dx/L)` in screen y-down coordinates:
- `AngularSize < 0` curves **clockwise** in screen coordinates (bulges to the LEFT of `Tail -> Head`): `Center = M + d * n_right`.
- `AngularSize > 0` curves **counter-clockwise** in screen coordinates (bulges to the RIGHT of `Tail -> Head`): `Center = M - d * n_right`.
- Where `R = (L / 2) / sin(|α| / 2)` and `d = (L / 2) / tan(|α| / 2)`.
- Route every arrow so it never crosses atom letters (`O`, `OH`, `NH2`) or collides with neighboring arrowheads.

## 4. Signal-Assignment Word Document (`<Name>-信号归属.docx`)

### Page Layout & Visual Hierarchy
- A4 portrait (`21.0 × 29.7 cm`), `2.54 cm` margins on all sides (`15.92 cm` printable width).
- **Figure Row 1 (Centered)**: 600 dpi colored-bold numbered structure.
- **Figure Row 2 (Centered)**: 600 dpi 2D key correlation diagram + legend, rendered at the **exact same physical bond scale** (e.g., `1.20×–1.25×` of 14.40 pt) as Row 1 so both structures match identically.
- **Table Caption (Centered, Normal paragraph — NEVER a Heading style)**:
  - Table 1 (New compound): `**Table 1.** 1D and 2D NMR (<Solvent>) data for **<Name>**.`
  - Table 2 (Optional known compound): `**Table 2.** Comparison of 1H and 13C NMR (<Solvent>) data for **<Name>** with literature report.`

### Academic Three-Line Table (三线表) Styling
- **Top rule**: `1.5 pt` (`w:sz="12"`, solid `#000000`) on header row top.
- **Mid rule**: `0.75 pt` (`w:sz="6"`, solid `#000000`) on header row bottom (and under group-header row in Table 2).
- **Bottom rule**: `1.5 pt` (`w:sz="12"`, solid `#000000`) on last row bottom.
- **Zero vertical lines** (`left/right/insideV = none`) and **zero inner body horizontal lines** (`insideH = none`).
- **Fixed column widths** (`tblLayout="fixed"` + explicit `tblGrid` + `tcW`) sized so EVERY column header (`δH, mult. (J in Hz)`) fits strictly on **ONE single line**.
- **Dynamic Column Degradation for Table 1**:
  - Full (with NOESY/ROESY): 6 columns (`Pos.`, `δC, type`, `δH, mult. (J in Hz)`, `COSY`, `HMBC`, `NOESY` or `ROESY`)
  - Without NOESY/ROESY (most common): 5 columns (`Pos.`, `δC, type`, `δH, mult. (J in Hz)`, `COSY`, `HMBC`)
  - Without COSY & NOESY: 4 columns (`Pos.`, `δC, type`, `δH, mult. (J in Hz)`, `HMBC`)
- **Table Footnote** (小五 `9.0 pt`, left-aligned below bottom rule): e.g., `Recorded at 600 MHz for 1H NMR and 150 MHz for 13C NMR in DMSO-d6.` (plus `a–b overlapping signals.` if superscript overlap letters are used).

### Strict Word XML Hygiene (All `.docx` Outputs)
- Fonts: English/numbers = `Times New Roman`, Chinese = `宋体` (`w:eastAsia="宋体"`).
- Font sizes: Chinese standard equivalents (五号 = `10.5 pt`, 小五 = `9.0 pt`, 小四 = `12.0 pt`).
- **Zero outline levels**: Never use Heading styles or `<w:outlineLvl/>`.
- **Zero soft line breaks**: Never insert `<w:br/>` (only explicit `<w:br w:type="page"/>` allowed for pagination); use separate `<w:p>` paragraphs for multi-line content.
- **Zero paragraph black squares**: Explicitly write `w:val="0"` on `keepNext`, `keepLines`, `pageBreakBefore`, and `suppressLineNumbers` in the `Normal` style AND on every paragraph (body, headers, footers, and every table cell).
- Automated XML audit MUST report `0` on all six counters before delivery.
