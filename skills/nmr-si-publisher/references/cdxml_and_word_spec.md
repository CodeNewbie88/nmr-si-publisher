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

### Geometry Normalization & Hard Drawing Rules
- Extract atom coordinates from the user's input `.cdx` / `.cdxml` and rescale uniformly so the median C–C/ring bond length equals exact `14.40 pt`.
- Optionally de-tilt small accidental hand-drawing rotations (`< 2°`) so horizontal/vertical core bonds snap dead-straight while preserving the user's exact ring orientation and stereochemistry (wedged/hashed bonds!).
- **Ring Double Bonds MUST Omit `DoublePosition` (`Auto`)**: ChemDraw CDXML defines `DoublePosition="Left"/"Right"` in Cartesian y-up coordinates (exact opposite of screen y-down!). Writing screen-based `DoublePosition="Right"` onto a 3–6 membered ring double bond causes ChemDraw 14/18/20/22+ to draw the pi-bond **outside** the ring. Always omit `DoublePosition` on all 3–6 membered ring double bonds so ChemDraw's native ring engine draws them cleanly inside; PyMuPDF vector rendering computes the ring centroid `(rcx, rcy)` and orients the offset line strictly inward (`cross = dx*(rcy - y1) - dy*(rcx - x1)`).
- **Heteroatom Double-Bond Dual-Line Trimming**: On every double bond connected to an explicit heteroatom (`N`, `O`, `S`, `P`, etc., e.g. ring `C=N` or `C=O`), trim **both** the primary bond (`t = 5.6 pt`) and the offset secondary pi-bond (`st = max(t + 0.6, 2.0 * scale)`) across both normal rendering and `corr_2d` COSY bold-bond overlay branches so the secondary line never pierces the heteroatom letter.
- **Strict Ring-Interior Label Exclusion (Panels 2, 3, and 5)**: Never place carbon numbers or chemical shift text inside 5- or 6-membered rings where they overlap ring double bonds. Place ring carbon numbers in exterior open corners or spacious inter-ring bays (e.g., central bay between fused/linked pyrone rings). Enforced automatically by `audit_label_placements()` (`label_clearance_audit.json`, requiring `>= 1.0 pt` label-to-bond clearance and `>= 0.8 pt` label-to-label/heteroatom clearance) and `audit_cdxml_geometry()` in `qa_verify_outputs.py`.
- **Panel 5 Shift Avoidance Around Exterior Numbers**: Whenever ring carbon numbers are positioned outside the ring, verify that neighboring `13C`/`1H` shift annotations maintain `>= 0.8 pt` separation from both carbon numbers and bond lines with zero crowding.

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
4. **Row 2 Right (Panel 4)**: 2D key correlation diagram (black-bold heteroatoms, red bold `COSY` bonds, blue curved `HMBC` arrows pointing `H -> C`, plus optional magenta dashed double-headed `NOESY`/`ROESY` arrows if available — if NOESY/ROESY is present and cluttered, place a dedicated side-by-side 3D/NOESY panel with explicit stereocenter `H` atoms) + clean vertical legend (`COSY`, `HMBC`, optional `NOESY`/`ROESY`). Note: encode the red bold `COSY` legend bar as a non-chemical `<arrow LineType="Bold" color="4"/>` (no arrowhead) rather than an isolated `<fragment>` bond so ChemDraw never draws a red chemistry-warning squiggle around the legend. Supports optional uniform scaling via `structure.panel4_scale` (default `1.0`; use `1.15–1.35` when a compact or densely substituted skeleton cannot route arrows cleanly at `14.40 pt`).
5. **Row 3 Left (Panel 5 — Independently Enlarged `panel5_scale = 1.50`)**: Pure black carbon-numbered structure **with verified chemical shift annotations** placed cleanly next to each corresponding atom:
   - **Independent Scaling (`panel5_scale`, default `1.50`)**: Because a 5-character `13C` shift (e.g., `165.8`, `174.9`) is ~18 pt wide — wider than a single `14.40 pt` bond — Panel 5 scales ONLY its own skeleton coordinates by `panel5_scale` (`1.50` -> `21.60 pt` bonds, 2.25× area per atom) while Panels 1–4 remain strictly at ACS 1996 `14.40 pt` for direct publication reuse. Double-bond spacing in the PyMuPDF preview scales proportionally (`L × 0.17`) to match ChemDraw native rendering.
   - **Typography Hierarchy on Panel 5**: Atom labels stay `Arial 10 pt`, carbon numbers use `Arial 6.5 pt` anchored tightly to their nearest carbon vertex (`~1.125×` local offset so they never drift away from the skeleton), and shift values use default `Arial 7.0 pt` (`panel5_shift_size`, with optional `panel5_shift_annotations` override).
   - **13C chemical shifts**: Black (`color="0"`, `#000000`), default `Arial 7.0 pt`, 1 decimal place (e.g., `165.8`, `59.8`).
   - **1H chemical shifts**: Blue (`color="8"`, `#0000FF`), default `Arial 7.0 pt`, 2 decimal places (e.g., `7.64`, `4.20`; diastereotopic `CH2` formatted as `1.81 / 1.63`; exchangeable `OH`/`NH2` placed cleanly next to their heteroatoms).
   - Every shift text node MUST carry `InterpretChemically="no"` and be anchored immediately adjacent to its **own** atom vertex (NEVER place a carbonyl `13C` shift above the carbonyl `=O` oxygen or a ring-carbon `13C` shift under a substituent heteroatom like `NH2`/`OH` where it visually appears assigned to the heteroatom; only exchangeable `1H` shifts such as `OH`/`NH`/`NH2` sit next to their heteroatoms), offset cleanly from both bond lines and the `6.5 pt` carbon number with zero overlap.
   - Place a compact pure-ASCII color key (`13C shift (ppm)` in black, `1H shift (ppm)` in blue) neatly to the right of Panel 5, with Row 3 origin, legend x-coordinate, and CDXML page bounds auto-computed from the scaled Panel 5 bounding box.

### 2D Correlation Diagram (Panel 4) Arrow Routing, Clearance & Scaling Rules
1. **Open-Bay Concave Routing First**:
   - On any 120° `A–B–C` zig-zag fragment (aliphatic chains such as `n`-propyl/butyl, ester/ether `C–O–C`, etc.), route three-bond `A -> C` HMBC arrows through the **concave open-bay side** (route below an upward `^` peak; route above a downward `v` trough). NEVER jump across the exterior peak of `B` or a heteroatom label with a shallow arc (at `14.40 pt` bond length, a 120° peak rises `7.20 pt` + `1.0 pt` COSY half-width = `8.20 pt`, which a `|α| ≈ 74°` arc inevitably slices through!).
   - Exterior bypass is permitted ONLY when the concave bay is occupied by another ring/substituent, and MUST use a steep arc (`|α| ≥ 130°`) clearing the intermediate bond/heteroatom edge by `≥ 2.5 pt`.
2. **Target Fidelity**:
   - Keep `tail` close to the donor H atom vertex (`1.5–3.5 pt` offset) and `head` clearly pointing at the target C atom vertex (`2.0–4.0 pt` offset). Never push endpoints `> 5.5 × panel4_scale pt` away from their anchor vertices.
3. **Four Zero-Tolerance Visual Defects**:
   - Zero crossing, overlap, or grazing contact between any arrow arc and any chemical bond (single, double, or red bold `COSY` bond).
   - Zero overlap between any arrow arc/arrowhead and heteroatom letters (`O`, `N`, `OH`, `NH2`, etc.).
   - Zero arrow-to-arrow crossing or arrowhead collision.
   - Zero ambiguous target pointing or cramped layout (when `14.40 pt` is too tight, set `structure.panel4_scale = 1.15–1.35`; arrow endpoint local offsets remain tight in pt while the skeleton expands proportionally, and CDXML Row 2/3 & legend positions auto-adjust).
4. **Automated Geometric Pre-Check (`build_cdxml_and_figs.py` -> `panel4_clearance_audit.json`)**:
   - Every Panel 4 build samples `N = 40` points per arc and enforces `d_bond ≥ 1.8 pt` (single), `d_bond ≥ 2.4 pt` (`COSY` red bold & double/triple bonds), `d_label ≥ 1.8 pt` (heteroatom text boxes), `d_arrow ≥ 1.5 pt` (no crossings), and endpoint drift `≤ 5.5 × scale pt`. Any collision blocks `qa_verify_outputs.py` (`ok: false`).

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
- **Figure Row 2 (Centered)**: 600 dpi 2D key correlation diagram + legend, rendered at coordinated physical scale (`assignment_table.figure_scale`, or optional independent `assignment_table.figure_scale_2d` when `panel4_scale > 1.0`, auto-capped at `15.2 cm` printable width).
- **Table Caption (Centered, Normal paragraph — NEVER a Heading style)**:
  - Table 1 (New compound): `**Table 1.** 1D and 2D NMR (<Solvent>) data for **<Name>**.`
  - Table 2 (Optional known compound): `**Table 2.** Comparison of 1H and 13C NMR (<Solvent>) data for **<Name>** with literature report.` Supports cross-solvent comparison via optional `literature_solvent`, `literature_h1_mhz`, and `literature_c13_mhz` (rendering each group header and footnote accurately with its own solvent and field strength).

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
- **JNP Spectroscopic Reporting Conventions (Unobserved Exchangeable Protons & Exchange-Broadened Multiplets)**:
  - **Unobserved exchangeable OH / NH protons** (e.g., 4-hydroxy-2-pyrone dimers in DMSO-*d*6 with trace water): Do NOT speculate in the table footnote that the group was "inferred from prior structure/MW". Instead, explicitly append a table row (`Pos. = 4/4'-OH | δC = — | δH = not observed^b | COSY = — | HMBC = —`) with an objective footnote (`^bExchangeable proton signal broadened into the baseline due to rapid chemical exchange in DMSO-d6.`), keeping the proton count consistent with the molecular formula while presenting HRESIMS, diagnostic quaternary carbon shifts, and monomer comparison evidence in the manuscript text.
  - **Exchange-broadened multiplets with resolvable shoulders** (e.g., broadened `CH2` triplets): Verify shoulder spacing via second derivative / deconvolution of the raw Bruker `1r` spectrum before assigning multiplicity; when symmetrical shoulders match the adjacent proton coupling constant (e.g., `~7.3 Hz`), report `br t (7.3)` rather than flattening the signal to `br s`.

### Strict Word XML Hygiene (All `.docx` Outputs)
- Fonts: English/numbers = `Times New Roman`, Chinese = `宋体` (`w:eastAsia="宋体"`).
- Font sizes: Chinese standard equivalents (五号 = `10.5 pt`, 小五 = `9.0 pt`, 小四 = `12.0 pt`).
- **Zero outline levels**: Never use Heading styles or `<w:outlineLvl/>`.
- **Zero soft line breaks**: Never insert `<w:br/>` (only explicit `<w:br w:type="page"/>` allowed for pagination); use separate `<w:p>` paragraphs for multi-line content.
- **Zero paragraph black squares**: Explicitly write `w:val="0"` on `keepNext`, `keepLines`, `pageBreakBefore`, and `suppressLineNumbers` in the `Normal` style AND on every paragraph (body, headers, footers, and every table cell).
- Automated XML audit MUST report `0` on all six counters before delivery.
