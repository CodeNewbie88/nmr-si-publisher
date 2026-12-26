# NMR SI Style Specification (`nmr-si-publisher`)

This specification encodes the exact ACS *Journal of Natural Products* Supporting Information visual standard verified on publication-grade exports.

## 1. Typography & Font Sizing Calibration

MestReNova 1D/2D canvas coordinates scale onto A4 portrait PDF (`595.28 × 841.89 pt`, `54 pt` left/right margins, `487.28 pt` content width) at approximately `0.185 pt` per Mnova font unit:

| Element | MestReNova Setting | Rendered A4 PDF Size | Color |
| :--- | :--- | :--- | :--- |
| 1H & 13C peak labels (`peaks.font`) | `Arial`, size `46`, regular | `~8.5–8.6 pt` | `#000000` (via QColor patch) |
| 1H integral labels (`integrals.label.font`) | `Arial`, size `45`, regular | `~8.3–8.5 pt` | `#000000` |
| 1D & 2D axis tick labels (`axes.font`) | `Arial`, size `32`, regular | `~5.9–6.0 pt` | `#000000` |
| Solvent annotation (`DMSO-d6`, `CDCl3`, etc.) | `Times New Roman`, `13pt` (`d` italic, `6` sub) | `~11.4 pt` | `#000000` |
| Embedded compound label (e.g. `1`, `2a`) | `Arial`, `10pt`, bold | `~8.8 pt` | `#000000` |
| SI Figure caption (`Figure S1. ...`) | `Times New Roman`, `10.5 pt` (五号) | `10.50 pt` | `#000000` |
| SI Page number (bottom center) | `Times New Roman`, `10.0 pt` | `10.00 pt` | `#000000` |

## 2. Common Spectrum Properties (All Pages)

- `title.visible = false`, `legend.show = false`, `background.opacity = 0`
- `curve.color = "#000000"`, `curve.linewidth = 1.5`, `curve.linestyle = "line"`
- All grids disabled: `grid.showhorizontal/showvertical/showover/showframe/showtracesframe = false`
- `axes.color = "#000000"`, `axes.linewidth = 1.5`
- `axes.horizontal.visible = true`, `axes.horizontal.showlabel = true`, `axes.horizontal.label = "$d$ ($u$)"`, `axes.horizontal.units = "ppm"`
- 1D only: `axes.vertical.visible = false`, `traces.horizontal.visible = false`, `traces.vertical.visible = false`, `multiplets.show = false`, `multiplets.integral.curve.show = false`, `multiplets.integral.label.show = false`
- 2D only: `axes.vertical.visible = true`, `axes.vertical.showlabel = true`, `axes.vertical.label = "$d$ ($u$)"`, `axes.vertical.units = "ppm"`, `traces.horizontal.visible = true`, `traces.vertical.visible = true`, `traces.horizontal.size = 0.20` (adaptive `0.18–0.22` per Section 3.7 below; avoid overly narrow `0.13` on high-dynamic-range spectra!), `traces.vertical.size = 0.20`, `traces.same_size = true`, `peaks.show = false`, `integrals.show = false`, `multiplets.show = false`

## 3. Signal-Focused Zoom & Margin Heuristics

Crop each spectrum tightly to regions containing genuine compound signals (avoid empty baseline deserts, while keeping key diagnostic OH/NH/CHO/carbonyl regions):

1. **1H NMR**:
   - Horizontal zoom: `[min_signal - 0.8 (floor -0.2), max_signal + 0.6]` ppm (include downfield exchangeable OH/NH peaks if present and structure-relevant; e.g., `-0.2` to `10.4` ppm when OH is at `9.72`, or `-0.2` to `8.5` ppm for typical aromatics without downfield OH). **Axis edge tick anti-clipping rule**: extend both upfield and downfield `zoom_x` limits at least `0.2 ppm` beyond the outermost major tick (e.g., use `[-0.2, 9.2]` rather than `[-0.2, 9.0]`) so the leading/trailing digit of the outermost tick label is never truncated by the spectrum clip frame.
   - Solvent label placement: use `solvent_label_align: "auto"` (default) with `solvent_label_gap_mm: 3.0–3.5`. When centered directly above the solvent peak (`|x - solvent_ppm| <= 0.12`), maintain vertical clearance above the apex; when shifted left or right to avoid adjacent compound peaks (e.g., aromatic peaks near `CDCl3` `7.26 ppm` or singlets near `DMSO-d6` `2.50 ppm`), edge-anchoring automatically grows text away from the peak, maintaining `≥ 2.5 pt` PDF vector clearance (`4–12 pt` visually comfortable whitespace).
   - Peaks: `peaks.decimals = 2`, `peaks.position = "Top"`, `peaks.pointer = "Line"`, `peaks.showtick = true`, `peaks.linewidth = 1.2`. Annotate ONLY verified compound peaks (exclude solvent, water, TMS, grease).
   - Integrals: `integrals.show = true`, `integrals.curve.show = false`, `integrals.label.show = true`, `integrals.label.position = "Segment"`, `integrals.label.decimals = 2`, calibrated against a clean resolved methyl/methine peak.
   - **Vertical anti-overlap & bracket-below-baseline standard**:
     - `axes.margin.mm = 5.5`
     - `integrals.label.margin = 2`
     - Set `toY ≈ 1.36 × realMax_compound` (via non-destructive off-screen headroom expansion) and `fromY ≈ -0.10 × toY` (e.g., `fromY = -1480, toY = 14800` when `realMax = 10886`).
     - Verify visually via zoomed crop: integral segment brackets `|---|` MUST sit strictly **below** the baseline (`y = 0`), and digits MUST sit cleanly **above** the x-axis line.

2. **13C NMR (and optional DEPT-135)**:
   - Horizontal zoom: `[min_C - 10 (floor -2), max_C + 15]` ppm (e.g., `-2` to `182` ppm for lactones/esters, `-2` to `220` ppm for ketones/aldehydes). **Axis edge tick anti-clipping rule**: extend both ends of `zoom_x` at least `5 ppm` beyond the outermost major tick (e.g., `[-5.0, 205.0]` rather than `[-5.0, 200.0]`) so multi-digit labels like `200` are never clipped to `00`.
   - Solvent label placement: when placing a 13C solvent label to the **left** (higher ppm) of a tall/clipped solvent multiplet (such as `DMSO-d6` at `39.52 ppm` or `CDCl3` at `77.16 ppm`), use right-edge anchoring (`solvent_label_align: "right"` or `"auto"`, `solvent_label_gap_mm: 3.0–3.5`) so the label grows leftward away from the solvent bar regardless of solvent name width or `zoom_x` span, guaranteeing `≥ 2.5 pt` vector clearance (recommended `4–12 pt` clean whitespace between the trailing subscript and the solvent bar).
   - Peaks: `peaks.decimals = 1`, `peaks.position = "Top"`, `peaks.pointer = "Line"`, `peaks.showtick = true`. Annotate ONLY verified compound carbons (exclude deuterated solvent multiplet).
   - Vertical headroom: `axes.margin.mm = 3.0`, expand `toY ≈ 1.25 × max(compound_or_solvent_apex)` AFTER binding 2D external 13C traces so the tall solvent peak stays cleanly below top carbon shift labels.

3. **1H–1H COSY**:
   - Symmetric square zoom covering all coupled proton spins + ~0.4–0.5 ppm padding on each side (exclude uncoupled downfield OH/NH if no cross-peaks exist there).
   - Palette: `"Red-Blue (Monochrome)"`, `contours.positivenumber = 10`, `contours.negativenumber = 0`, `contours.scaling = 1.8`, `contours.linewidth = 1.2`.
   - Threshold: set above noise floor (`~5–10× σ_noise`) while cleanly displaying the weakest real vicinal cross-peak (never over-boost diagonal noise or drop weak real cross-peaks).
   - External traces: `spc1H` on top and left.

4. **Edited HSQC**:
   - Zoom tightly to protonated-carbon F2 and F1 windows (avoids F1 spectral folding artifacts!).
   - Phase convention: **CH / CH3 = positive (Red)**, **CH2 = negative (Blue)**, `palette = "Red-Blue (Monochrome)"`, `contours.positivenumber = 10`, `contours.negativenumber = 10`, `contours.scaling = 1.3`.
   - External traces: `spc1H` on top, `spc13C` (fitted to height BEFORE `setTrace`) on left.

5. **HMBC**:
   - F2: cover all protons that give (or are checked for) long-range correlations, including key diagnostic OH/NH protons if requested.
   - F1: cover all compound carbons (including carbonyls) with ~8–10 ppm padding.
   - Palette: `"Red-Blue (Monochrome)"`, `contours.positivenumber = 12`, `contours.negativenumber = 0`, `contours.scaling = 1.6`.
   - Threshold: ~`1.3–1.5×` background noise peak so real 2J/3J (and diagnostic 4J) correlations appear crisply without noisy speckles.
   - **Mandatory `1JCH` Artifact Filter**: In magnitude-mode HMBC, intense 3H singlets/methyls often leave symmetrical residual `1JCH` breakthrough doublets at `δH ± (1JCH / 2 / SF_MHz)` (typically `±0.10–0.13 ppm` at 600 MHz) at their directly bonded carbon `δC`. Always check F2 slices for symmetrical doublets straddling intense singlets and NEVER report them as HMBC correlations!

6. **NOESY / ROESY (Optional — included when present)**:
   - Zoom to all spatially interacting proton regions (include stereocenter CH/CH2/CH3 and diagnostic OH/NH if observed).
   - Phase-sensitive `Red-Blue (Monochrome)` with positive/negative contours distinguishing diagonal vs NOE cross-peaks (`contours.positivenumber = 10`, `contours.negativenumber = 10`), external `spc1H` traces on top and left.

7. **2D External Trace Dynamic Range, Linearity Red Line & Decision Branching**:
   - **Academic Compliance Red Line**: 1D external trace y-axes MUST remain strictly linear. NEVER artificially attenuate a single strong peak, NEVER apply nonlinear vertical compression, and do NOT substitute low-resolution 2D internal projections (`Internal Max/Sum Projection`) for high-resolution external 1D spectra.
   - **MestReNova Hard-Clip Constraint**: External trace rectangles are hard-clipped strictly at `traces.horizontal.size` / `traces.vertical.size`. Enlarging page canvas or shrinking the 2D box will NOT prevent clipping.
   - **Mandatory Pre-`setPeaks` Binding**: Always bind ALL 2D `setTrace` projections using clean, un-picked (`before setPeaks`), full-width `fitToHeight()` 1D spectra (and clean raw 2D imports when available) so solvent peaks are never auto-magnified and flat-top clipped.
   - **Quantitative Dynamic-Range Branching (`Max/Min Ratio` = strongest peak incl. solvent ÷ weakest target compound peak in the 2D window)**:
     - **Moderate (`≤ 15:1`)**: Clean pre-`setPeaks` binding + widen `traces.horizontal.size` and `traces.vertical.size` to `0.18–0.21` -> achieves both zero strong-peak clipping and crisp weak peaks automatically.
     - **High (`> 20:1`)** (physical trade-off in linear display): Present exact ratio to user and request explicit choice (never silently clip or silently flatten weak peaks):
       - **Plan A (Linear Zero-Clipping Priority — Recommended Default)**: Uniformly set `traces.horizontal.size = traces.vertical.size = 0.20–0.22` across all 2D pages, and shift embedded top-left structure `(dx, dy)` right and down proportionally to the added strip width so zero overlap occurs. Boosts visual weak-peak height ~1.6–2× while keeping every strong singlet and solvent multiplet sharp and completely unclipped.
       - **Plan B (Weak-Multiplet Clarity Priority — ACS High-Dynamic-Range Convention)**: Set `traces.*.size = 0.17–0.18` and configure native `trace_c13_scale_peaks` per 2D spectrum (e.g., aliphatic carbons for HSQC, weak quaternary carbons for HMBC) so `format_nmr.qs` temporarily scales `spc13C` before `setTrace(spc13C, false)` and restores full 13C peaks in Step 5, permitting ONLY a single extreme singlet or solvent peak (e.g., DMSO-*d*6) to naturally clip at its top (acceptable because complete unclipped 1D spectra are reported in Figure S1/S2). When 1H spectra contain broad OH/NH peaks causing extreme dynamic range, also configure `trace_h1_anchor_peak` (`"auto"` or the global max peak ppm) so 1H top/left projections remain 100% sharp and unclipped.

## 4. SI Caption Format

Sequential numbering strictly matching actually available spectra (`Figure S1.` through `Figure Sn.`):
- `**Figure S1.** 1H NMR (600 MHz, DMSO-*d*6) spectrum of **<Name>**.` (`1` sup, `d` italic, `6` sub)
- `**Figure S2.** 13C NMR (150 MHz, DMSO-*d*6) spectrum of **<Name>**.` (`13` sup, `d` italic, `6` sub)
- `**Figure S3.** 1H–1H COSY spectrum of **<Name>**.` (en-dash `–`, `1` sup)
- `**Figure S4.** HSQC spectrum of **<Name>**.`
- `**Figure S5.** HMBC spectrum of **<Name>**.`
- `**Figure S6.** NOESY spectrum of **<Name>**.` (or `ROESY`, `DEPT-135`, etc., when present)
