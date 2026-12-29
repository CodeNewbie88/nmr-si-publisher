---
name: nmr-si-publisher
description: >-
  Publication-grade NMR Supporting Information (SI) and structure-assignment workflow
  using headless MestReNova (-nogui), standardized ACS 1996 ChemDraw (.cdxml), vector
  PDF, and three-line Word (.docx) tables. Use when the user provides raw NMR data, a
  preliminary MestReNova (.mnova) file, and a shift-annotated ChemDraw structure
  (.cdx/.cdxml) and asks to format NMR spectra to journal SI style, generate clean
  multi-version ChemDraw structures (unnumbered, numbered, heteroatom colored-bold,
  2D COSY/HMBC/NOESY correlation diagram, and numbered shift-annotated structure with
  black 13C / blue 1H shifts), or compile an NMR signal assignment table.
---

# NMR SI Publisher (`nmr-si-publisher`)

End-to-end, silent-mode workflow that transforms raw NMR data + a preliminary `.mnova` file + a shift-annotated ChemDraw structure into a completely self-contained, journal-ready Supporting Information and signal-assignment package.

## Hard Invariants (NEVER Violate)

1. **Silent Headless Execution Only**: Always invoke MestReNova with `-nogui ... -w` and a hidden process window (`SW_HIDE`), ending every `.qs` script with `if (!Application.mainWindow.hasGui) Application.quit();`. Never steal foreground focus or open GUI windows. Never call `mainWindow.doAction(...)` (unsupported in `-nogui` mode).
2. **Strict Original-File Protection**: Never modify or overwrite the user's original `.mnova`, `.cdx`, `.cdxml`, or raw Bruker/NMR folders. Copy working files to a temporary scratch folder, and verify original SHA-256 hashes remain identical at delivery.
3. **Self-Contained Delivery Directory**: Put ALL final deliverables inside a single newly created subfolder next to the input `.mnova`, named `<OriginalMnovaBasename>-SI样式/`. Leave the original parent directory completely clean with zero extra loose files.
4. **Single Structure File Rule**: Deliver exactly ONE consolidated `.cdxml` file inside `<Name>-SI样式/` containing all required structure versions (no duplicate `.cdx` files in the delivery folder).
5. **Scientific Zero-Fabrication Gate**: If chemical shifts, integrations, carbon counts, or 2D correlations conflict between the structure and raw spectra, **STOP immediately** and report the exact discrepancies to the user. Never fabricate shifts or silently alter chemical assignments.
6. **Mandatory Visual QA Before Delivery**: Never declare completion based solely on exit codes. Render and visually inspect every SI PDF page, a zoomed crop of the 1H baseline/integral zone, **300-dpi 1D solvent-label close-ups (`qa_p1_solvent_zoom.png`, `qa_p2_solvent_zoom.png`, etc.)**, 250-dpi 2D top/left trace strips, the 5-panel ChemDraw preview, standalone **600 dpi close-ups `fig_2d_corr.png` and `fig_numbered_colored.png` at high resolution**, and the rendered assignment Word document.

---

## Six-Stage Gated Workflow

### Stage 0 — Silent Environment & Dependency Check (Hard Gate)

Run [scripts/check_env.py](./scripts/check_env.py) silently before doing anything else:

```powershell
python "<skill_dir>/scripts/check_env.py"
```

Checks performed automatically:
- MestReNova installation path (`MNOVA_EXE`, Windows registry, `PATH`, or common Windows install locations) and `-nogui` availability.
- Python packages: `fitz` (PyMuPDF), `docx` (`python-docx`), `lxml`, `PIL` (Pillow), `numpy`.
- System fonts: `Arial` (`arial.ttf`, `arialbd.ttf`), `Times New Roman` (`times.ttf`, `timesbd.ttf`, `timesi.ttf`), and `SimSun` (宋体).

**Gate Rule**: If any mandatory software or Python library is missing, **STOP** and provide exact installation instructions to the user.

---

### Stage 1 — Input Completeness Check & Scope Confirmation (Hard Gate)

Verify the user has supplied all three required inputs:
1. **Raw NMR data** (e.g., Bruker numbered folders `1/`, `2/`, `3/`... containing `fid`/`ser` and `acqus`/`acqu2s`).
2. **Preliminary MestReNova file** (`*.mnova`, preliminarily referenced, peak-picked, and integrated).
3. **ChemDraw structure with chemical shift annotations** (`*.cdx` strongly preferred so MestReNova 12 can natively embed a text-stripped clean structure; `.cdxml` accepted if converted or stripped).

**Gate Rules**:
- If any required input is missing, **STOP**, list exactly what is missing, and provide beginner-friendly preparation steps from [references/user_prep_guide.md](./references/user_prep_guide.md).
- Auto-scan the `.mnova` and raw folders with [scripts/audit_inputs.py](./scripts/audit_inputs.py) + [scripts/audit_nmr.qs](./scripts/audit_nmr.qs) to report:
  - Detected experiment inventory (`1H`, `13C`, `COSY`, `HSQC`, `HMBC`, `NOESY`/`ROESY`, `DEPT-135`).
  - Field strength (MHz) and deuterated solvent (matched against [resources/solvent_shifts.json](./resources/solvent_shifts.json)).
  - **Graceful degradation**: `1H` and `13C` are mandatory baseline. If any 2D spectrum (e.g., `NOESY`, `COSY`) is absent, explicitly list what is present vs absent and confirm with the user before degrading table columns (e.g., 5-column Table 1 without NOESY vs 6-column with NOESY/ROESY) and SI figure count.
  - **Carbon numbering & Table mode**: Confirm (a) carbon numbering scheme if not already drawn on the input structure, and (b) Table 1 (new compound, default) vs optional Table 2 (known compound with user-provided literature comparison data).

---

### Stage 2 — Data & Spectroscopy Consistency Verification (Scientific Hard Gate)

Using the output of [scripts/audit_inputs.py](./scripts/audit_inputs.py) and [scripts/audit_nmr.qs](./scripts/audit_nmr.qs), verify ALL of the following before formatting:

1. **Formula & Carbon Count**: Count distinct non-equivalent carbons in the ChemDraw structure vs 13C compound peaks (explicitly accounting for symmetry-equivalent pairs such as para-substituted rings).
2. **Shift Parity**: Cross-check every annotated shift on ChemDraw against actual peak maxima in `1H` (tolerance `±0.03 ppm`) and `13C` (tolerance `±0.3 ppm`). Check solvent referencing against [resources/solvent_shifts.json](./resources/solvent_shifts.json).
3. **1H Integral Parity**: Verify calibrated integral totals match expected proton counts (noting broad/exchangeable `OH`/`NH` signals).
4. **2D Integrity, Dynamic-Range Audit & Artifact Filtering**:
   - Check `HSQC` phase polarity (`CH`/`CH3` positive red vs `CH2` negative blue) and check for F1 spectral folding/aliasing artifacts.
   - Check `HMBC` F1/F2 referencing alignment and **filter out `1JCH` breakthrough satellite doublets** (`δH ± 1JCH/2`, typically `±0.10–0.13 ppm` around intense singlets/methyls) and intense-peak F2 wing bleed before populating Table 1 or drawing HMBC arrows.
   - Compute exact coupling constants (`J` in Hz) and line widths (`FWHM` in Hz) to distinguish `s` vs `br s`.
   - **2D External Trace Dynamic-Range Check**: Compute the real amplitude ratio (`Max/Min Ratio`) between the strongest peak (including residual solvent) and the weakest target compound peak inside each 2D projection window:
     - Moderate (`≤ 15:1`): default clean pre-`setPeaks` binding with `traces.horizontal/vertical.size = 0.18–0.21` achieves zero clipping and clear weak peaks.
     - High (`> 20:1`): linear display creates a physical trade-off between zero-clipping strong peaks and tall weak multiplets. **MUST notify the user** with the exact ratio and ask them to choose **Plan A** (Recommended default: pure linear zero-clipping, `traces.*.size = 0.20–0.22`, structure offset adjusted) or **Plan B** (Weak-multiplet priority: `traces.*.size = 0.17–0.18` with boosted trace gain allowing natural top-clipping of a single extreme singlet/solvent peak, since full quantitative 1D spectra appear in Figure S1/S2). Never silently clip or silently flatten weak peaks.

**Gate Rule**: If ANY real spectroscopic or chemical discrepancy is found (misassigned shift, wrong integral, missing carbon peak, solvent reference error), **TERMINATE immediately** and present a structured diagnostic report to the user. Proceed to Stage 3 ONLY after data consistency is verified.

---

### Stage 3 — Silent Generation Pipeline

Read detailed style parameters from [references/nmr_style_spec.md](./references/nmr_style_spec.md), [references/cdxml_and_word_spec.md](./references/cdxml_and_word_spec.md), and engineering safeguards from [references/mnova_headless_pitfalls.md](./references/mnova_headless_pitfalls.md). Prepare a compound `job.json` following [resources/job_config_schema.json](./resources/job_config_schema.json), then execute three clean stages:

#### 3A. Headless MestReNova Formatting & Export
1. Strip standalone text annotations from the user's `.cdx` into a temporary scratch `.cdx` via [scripts/strip_cdx_text.py](./scripts/strip_cdx_text.py).
2. Run [scripts/patch_mnova_colors.py](./scripts/patch_mnova_colors.py) (the Stage-3A orchestrator that automatically stages any non-ASCII/Chinese `raw_dir` or `scratch_dir` paths read-only into pure ASCII to prevent Windows MestReNova 12 `TextStream` encoding mojibake, runs `format_nmr.qs`, patches `QColor(#000080) -> #000000`, and runs `finalize_nmr.qs`) following the **mandatory non-clipping execution order**:
   - **Step A (Clean Re-import)**: Re-import clean raw `1/fid`, `2/fid` (eliminates stuck gray solvent labels) AND clean raw Bruker 2D data (`pdata/1/2rr` or `ser`, especially for HSQC/HMBC, to clear any residual manual trace zoom gain left in the user's `.mnova`).
   - **Step B (1D Reference & Full-Scale Fit ONLY — BEFORE `setPeaks`!)**: Reference `1H` and `13C`, reset full horizontal width (`horzZoom()`), and call `fitToHeight()`. **STRICTLY DO NOT call `setPeaks` or `setIntegrals` yet** (calling `setPeaks` with compound-only peaks before `setTrace` causes MestReNova to scale external traces by `Peak.Compound` max, magnifying and flat-top clipping stronger solvent peaks 2–3×!).
   - **Step C (Bind All 2D External Traces & Configure 2D)**: Bind `setTrace(spc1H, ...)` and `setTrace(spc13C, ...)` on all present 2D spectra, apply `traces.horizontal.size` & `traces.vertical.size` (`0.20–0.22` for Plan A, `0.17–0.18` for Plan B; strictly linear 1D external projections — never nonlinearly compress strong peaks or swap in low-res internal projections), phase, referencing, zoom, and thresholds. Under `plan_b_weak_priority`, configure per-2D `trace_c13_scale_peaks` (e.g., aliphatic carbons for HSQC, weak quaternary carbons for HMBC) to lift weak 13C traces natively, and optionally set `trace_h1_anchor_peak` (ppm or `"auto"`) to prevent high-dynamic-range 1H top/left traces from clipping intense singlets/triplets.
   - **Step D (Stray / Predicted Page Cleanup)**: Reorder verified measured pages (`orderedFinalPages`) to the front and delete **ALL** remaining non-whitelisted pages (both replaced old pages AND any trailing `Predicted 13C/1H` or unconfigured pages) so only verified measured spectra enter the final `.mnova` and SI PDF.
   - **Step E (1D Peak Picking, Integrals, Solvent Label Anchoring & Headroom AFTER 2D Trace Binding)**: Only after every 2D `setTrace` is bound, restore/apply full curated `setPeaks`, `setIntegrals`, standardized SI font sizing (`peaks = 46`, `integrals = 45`, `axes = 32`, solvent label `Times New Roman 13pt` placed via unified edge-aware `placeSolventLabel()` using `solvent_label_align: "auto" | "left" | "center" | "right"` and `solvent_label_gap_mm: 3.0` so labels placed left of a solvent peak anchor their right edge and never clip their subscript tail against the solvent bar), **1H integral brackets cleanly BELOW baseline** (`axes.margin.mm = 5.5`, `integrals.label.margin = 2`, appropriate negative `fromY`), and **non-destructive off-screen headroom expansion** (restore off-screen point to exact original float!).
3. `patch_mnova_colors.py` then patches `QColor(#000080) -> #000000` (overriding Mnova GSD Peak Color Rules so peak labels render pure black) and runs [scripts/finalize_nmr.qs](./scripts/finalize_nmr.qs) via `MestReNova.exe -nogui`:
   - Toggle and restore `"Red-Blue (Monochrome)"` palette on all 2D spectra so HSQC negative `CH2` contours render vibrant blue.
   - Save structure-free `<Name>-格式已处理.mnova`.
   - Embed the clean black unnumbered `.cdx` + bold Arial `10pt` `<Name>` label into open whitespace on every page (automatically shifting 2D top-left `dx`/`dy` right and down when trace strips are widened to `0.20–0.22` so zero collision occurs!), save `<Name>-含结构式.mnova`, export 100% vector PDF, and render 600 dpi page PNGs.

#### 3B. Standardized ChemDraw (`.cdxml`) & 600 dpi Structure Figures
Run [scripts/build_cdxml_and_figs.py](./scripts/build_cdxml_and_figs.py) using the verified atom coordinates, bonds, numbering, heteroatom colors, 2D correlations, and chemical shifts from `job.json`:
- Generates ONE consolidated `<Name>-结构式.cdxml` (Panels 1–4 strictly ACS Document 1996: `BondLength=14.40`, `LineWidth=0.60`, `BoldWidth=2`, `BondSpacing=18`, `Arial 10 pt` atom labels, `Arial 6 pt` black carbon numbers, no terminal `CH3`; **all 3–6 membered ring double bonds omit `DoublePosition` (`Auto`)** so ChemDraw 14/18/20+ renders them strictly inside the ring, while PyMuPDF orients ring double bonds inward via ring centroid and trims heteroatom double-bond secondary lines by `>= t_hetero + 0.6 pt`) containing **5 neatly spaced panels** in a 2-column × 3-row portrait layout:
  1. Pure black unnumbered (for SI spectra, `14.40 pt`)
  2. Pure black carbon-numbered (for backup/future use, `14.40 pt`)
  3. Heteroatom colored-bold numbered (`O` red bold, `N` blue bold, `S`/`Cl`/`Br`/`F`/`I`/`P` distinct readable bold colors — see [references/cdxml_and_word_spec.md](./references/cdxml_and_word_spec.md), `14.40 pt`)
  4. 2D key correlation diagram (red bold `COSY` bonds, blue curved `HMBC` arrows routed via open-bay concave side first, optional magenta dashed double-headed `NOESY`/`ROESY` arrows, and warning-free legend; supports optional `panel4_scale = 1.15–1.35` on compact skeletons and runs automated pure-geometry arc/bond/label/crossing collision pre-check writing `panel4_clearance_audit.json`)
  5. Pure black carbon-numbered structure **with chemical shift annotations** next to corresponding atoms — **independently enlarged by `panel5_scale` (default `1.50` -> `21.60 pt` bonds, 2.25× local area around each atom)** so multi-character `13C` shifts and stacked `1H` shifts never crowd or collide: carbon numbers at `Arial 6.5 pt` anchored tightly to their nearest carbon vertex (`~1.125×` local offset), **13C shifts in black** (`color="0"`, 1 decimal) and **1H shifts in blue** (`color="8"`, 2 decimals) at default `Arial 7.0 pt` (`InterpretChemically="no"`, with optional `panel5_shift_annotations` override), accompanied by a compact `13C shift (ppm)` / `1H shift (ppm)` color key and auto-adjusted Row 3 / page bounds.
- Automatically runs `audit_label_placements()` across Panels 2, 3, and 5 (writing `label_clearance_audit.json`) to block ring-interior carbon numbers/shifts, `< 1.0 pt` bond/double-bond overlaps, `< 0.8 pt` label collisions, and heteroatom secondary double-bond intrusions.
- Vector-renders crisp 600 dpi PNGs of panels 3 and 4 for embedding into the assignment Word document, plus a 300 dpi 5-panel QA preview (`preview_cdxml_5panel.png`).

#### 3C. Vector SI PDF, SI Word, and Three-Line Assignment Word
Run [scripts/build_si_and_table_docs.py](./scripts/build_si_and_table_docs.py):
- Assembles `<Name>-SI谱图样稿.pdf` (100% vector, A4 portrait, Times New Roman `Figure S1.`–`Figure Sn.` captions, centered page numbers).
- Trims 600 dpi PNGs into `<Name>-SI样式/单张高清谱图/` and builds `<Name>-SI谱图样稿.docx`.
- Builds `<Name>-信号归属.docx` with top colored-bold numbered structure + 2D correlation diagram + academic **three-line table** (`1.5 pt / 0.75 pt / 1.5 pt`, zero vertical borders, zero inner horizontal borders, single-line headers, Table 1 default or optional Table 2 literature comparison).
- Enforces strict Word compliance (Times New Roman + 宋体, Chinese point sizes, zero `outlineLvl`, zero soft line breaks `<w:br/>`, explicitly disabled `keepNext`/`keepLines`/`pageBreakBefore`/`suppressLineNumbers` so zero black squares appear).

---

### Stage 4 — Self-Contained Output Directory Assembly

Place ALL final files inside `<ParentDir>/<OriginalMnovaBasename>-SI样式/`:
- `<Name>-格式已处理.mnova` (structure-free formatted spectra)
- `<Name>-含结构式.mnova` (formatted spectra with unnumbered black structure)
- `<Name>-SI谱图样稿.pdf` (100% vector SI PDF)
- `<Name>-SI谱图样稿.docx` (editable SI Word)
- `<Name>-信号归属.docx` (three-line signal assignment Word + structures)
- `<Name>-结构式.cdxml` (single consolidated ChemDraw file with all versions)
- `单张高清谱图/Figure_S1_....png` ... `Figure_Sn_....png` (600 dpi trimmed PNGs)

Remove all temporary scratch files from the user's directory (keep scratch strictly in the agent's temp/artifact scratch space). Confirm parent directory contains zero stray new files.

---

### Stage 5 — Dual Quality Assurance Gate & Failure Routing (Hard Gate)

Run [scripts/qa_verify_outputs.py](./scripts/qa_verify_outputs.py), then perform mandatory visual inspection via `read_file`:

1. **Automated Programmatic Audit**:
   - Original files SHA-256 unchanged; all required deliverables present and non-empty; exactly ONE `.cdxml` and ZERO `.cdx` in `<Name>-SI样式/`.
   - PDF embedded font sizes verified (`peaks ~8.2–8.8 pt`, `integrals ~8.0–8.6 pt`, `axes ~5.6–6.3 pt`), zero garbled glyphs.
   - **1D Solvent Label Vector/Text Clearance Gate & Axis Edge Tick Anti-Clipping Check**: `qa_verify_outputs.py` computes exact Euclidean distance from every stroked spectrum curve/bar to the 1D solvent annotation union bbox (including trailing italic `d` and subscript digits) and blocks `ok: true` whenever any vector segment or nearby text intrudes within `2.5 pt` (`~0.88 mm`); automatically exports 300-dpi `qa_p<N>_solvent_zoom.png` crops and flags clipped leftmost/rightmost 1D horizontal axis major tick digits (e.g., `.0` or `00` from insufficient `zoom_x` edge padding).
   - **2D PNG Dimension Consistency & Clipping Anomaly Check**: Compare trimmed pixel widths and heights of all 600-dpi 2D PNGs (`单张高清谱图/Figure_S*_<2D>.png`). Any single 2D image significantly wider/taller than sibling 2D spectra on the same canvas (deviation `> 25 px`) automatically raises a **2D trace-clipping alert**.
   - **Panel 4 2D Arrow Geometric Clearance Gate**: `qa_verify_outputs.py` reads `panel4_clearance_audit.json` (pass `--fig-dir` when figures live in scratch) and blocks `ok: true` if ANY HMBC/NOESY arrow collides with a chemical bond (`< 1.8 pt` single / `< 2.4 pt` COSY or double), overlaps a heteroatom label (`< 1.8 pt`), or crosses another arrow (`< 1.5 pt`).
   - **CDXML Ring Double-Bond, Ring-Interior Label & Heteroatom Clearance Gates**: `qa_verify_outputs.py` directly audits the delivered `.cdxml` via `audit_cdxml_geometry()` (blocking any 3–6 membered ring double bond pointing outward in ChemDraw Cartesian coordinates and any carbon number/shift label inside a 3–6 membered ring) and checks `label_clearance_audit.json` (`hetero_double_bond_collisions == 0`, `labels_inside_ring == 0`, `label_bond_collisions == 0`, `label_overlaps == 0`).
   - Word XML compliance audit = `0` violations across both `.docx` files.
   - `.cdxml` XML well-formedness verified.
   - **Windows PowerShell 5.1 Word COM Preview Pitfall**: Whenever exporting `.docx` pages via Word COM for visual inspection, always copy Chinese-named `.docx` files to a pure-ASCII temp path and write `.ps1` scripts with UTF-8 BOM (`encoding="utf-8-sig"`) to prevent PowerShell 5.1 Chinese filename mojibake (`COMException`).
   - Numerical parity: every `δC`/`δH` in Table 1/2 matches `.mnova` peaks and ChemDraw annotations.
2. **Mandatory Multimodal Visual Inspection**:
   - Inspect EVERY page of `<Name>-SI谱图样稿.pdf`.
   - Inspect the **zoomed 1H baseline/integral strip** (`qa_1h_integrals_zoom.png`) to confirm every integral bracket sits **below** the baseline and every integral number sits cleanly **above** the x-axis.
   - Inspect the **300-dpi 1D solvent-label close-ups** (`qa_p1_solvent_zoom.png`, `qa_p2_solvent_zoom.png`, etc.) at `MediaResolution="high"` under a **zero-tolerance occlusion standard**: no stroke of the solvent label (including italic `d` and subscript digits such as `6` or `3`) may touch, graze, or be overlapped by any solvent peak bar, compound peak bar, peak pointer line, or embedded structure; clear white breathing space must surround all four edges, and outermost leftmost/rightmost 1D axis tick numbers must appear complete without edge truncation. Any micro-grazing MUST be fixed by adjusting `solvent_label_xy` / `solvent_label_align` / `solvent_label_gap_mm` and re-verifying rather than waived.
   - Inspect the **250-dpi zoomed 2D top and left external trace strips** (`qa_p<N>_2d_top_trace.png`, `qa_p<N>_2d_left_trace.png`) for EVERY 2D page to verify:
     a. Strong singlets and solvent multiplets (e.g., DMSO-*d*6 septet) end in sharp natural tips with zero flat-top clipping (Plan A) or only explicitly approved clipping (Plan B).
     b. Target weak multiplets (e.g., diastereotopic CH2 multiplets flanking intense singlets) remain visibly resolved rather than flattened into a straight line.
     c. Embedded structure & bold compound label remain cleanly inside 2D whitespace with zero contact against widened `0.20–0.22` trace baselines, cross-peaks, or axes.
   - Inspect `preview_cdxml_5panel.png` AND **separately open standalone 600 dpi `fig_2d_corr.png` and `fig_numbered_colored.png` with `read_file(MediaResolution="high")`** to audit every single COSY bond and HMBC/NOESY arrow at close range. **MUST reject and re-route (or enable `panel4_scale = 1.20–1.35`, up to 3 rounds) if ANY of the 4 zero-tolerance defects appear**:
     1. Mispointed arrow or excessive distance from target atom;
     2. Arrow arc overlapping, crossing, or grazing any bond (including red bold COSY) or heteroatom letter;
     3. Crossing arrows or colliding arrowheads;
     4. Overly compact/crowded skeleton degrading publication aesthetics.
   - Inspect the rendered page(s) of `<Name>-信号归属.docx` to confirm single-line table headers, crisp three-line borders, and balanced figure sizing.
3. **Failure Routing**:
   - **Layout / visual / XML defect** -> Adjust parameters automatically, regenerate, and re-run Stage 5 (up to 3 iterations) until 100% pass.
   - **Chemical shift / spectroscopic data conflict** -> **STOP immediately**, do NOT guess, and report the exact conflict to the user.

Only after ALL Stage 5 checks pass, report completion and provide clickable links to the delivery directory and every generated file.

---

## Incremental User-Edit Sync Mode (Lossless ChemDraw -> Word Update)

When a user has **manually edited** the delivered `<Name>-结构式.cdxml` in ChemDraw (e.g., fine-tuning Panel 4 HMBC/NOESY arrow arcs) and/or **manually edited** text, table cells, or footnotes in `<Name>-信号归属.docx`, **NEVER regenerate from an old `job.json` (which would overwrite user edits!)**. Instead, invoke [scripts/sync_cdxml_to_docx.py](./scripts/sync_cdxml_to_docx.py):

```powershell
# Single compound lossless sync (optional --fix-ring-double-pos & --export-word-preview)
python "<skill_dir>/scripts/sync_cdxml_to_docx.py" `
  --cdxml "<dir>/<Name>-结构式.cdxml" `
  --docx "<dir>/<Name>-信号归属.docx" `
  --fix-ring-double-pos --export-word-preview

# Batch directory scan
python "<skill_dir>/scripts/sync_cdxml_to_docx.py" --root-dir "<batch_dir>" --fix-ring-double-pos
```

Safeguards enforced automatically:
1. Checks Word/WPS file locks (`~$` lock file + write probe) and aborts with exit code `2` if open; backs up disk `.cdxml` and `.docx` into a temp/scratch backup directory first.
2. Directly parses disk `.cdxml` (ignoring legacy `<graphic SupersededBy="...">` ghosts), verifies curved-arrow endpoint error `<= 0.10 pt`, applies ring-inward double bonds + heteroatom secondary-line trimming, and renders 600-dpi `fig_numbered_colored.png` and `fig_2d_corr.png`.
3. Performs in-place ZIP media replacement of `word/media/image1.png` (and `image2.png` if present, gracefully supporting 1-image Table 2 docs) with aspect-ratio-matched `wp:extent`/`a:ext` capped at `5.6 in`, leaving all paragraphs, tables, footnotes, and user manual edits byte-for-byte untouched, followed by the 6-counter Word XML hygiene check.

---

## Reference Style & Desensitized Example

- Full parameter specifications: [references/nmr_style_spec.md](./references/nmr_style_spec.md), [references/cdxml_and_word_spec.md](./references/cdxml_and_word_spec.md), [references/mnova_headless_pitfalls.md](./references/mnova_headless_pitfalls.md).
- Desensitized public benchmark (Ibuprofen, `C13H18O2`, 600 MHz / 150 MHz in CDCl3; raw Bruker data from `cheminfo/bruker-data-test`, MIT License): [examples/ibuprofen_demo/README.md](./examples/ibuprofen_demo/README.md) with runnable JSON config, 5-page 100% vector SI PDF (`ibuprofen-SI谱图样稿.pdf`), 5-panel `.cdxml`, Table 1 & Table 2 `.docx`, and visual reference PNGs.
