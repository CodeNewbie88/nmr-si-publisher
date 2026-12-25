# MestReNova Headless (`-nogui`) Engineering Pitfalls & Verified Fixes

Every rule below was empirically discovered and verified on MestReNova 12 headless automation. Ignoring any one of them causes silent visual regressions.

## 1. Silent Invocation Without Desktop Interruption
- Always launch via:
  `MestReNova.exe -nogui "<script.qs>" -sf "<functionName>" -w`
  with Windows `CREATE_NO_WINDOW` / `STARTF_USESHOWWINDOW` (`wShowWindow = 0`).
- Running without `-nogui` routes `-sf` into the user's open foreground MestReNova GUI window and steals focus.
- Always end every `.qs` script with:
  ```js
  if (!Application.mainWindow.hasGui) Application.quit();
  ```
  Otherwise the hidden headless process hangs indefinitely after the function finishes.

## 2. `doAction()` Crashes in `-nogui` Mode
- `Application.mainWindow.doAction(...)` throws `'doAction' is not supported in GUI-less mode`.
- Use ONLY pure object APIs: `spc.proc.setParameter(...)`, `spc.process(...)`, `spc.reference(...)`, `spc.setPeaks(...)`, `spc.setIntegrals(...)`, `spc.fitToHeight()`, `spc.horzZoom(...)`, `spc.vertZoom(...)`, `spc.zoom(...)`, `spc.setTrace(...)`, `doc.movePages(...)`, `doc.deletePages(...)`, `serialization.open/importFile/save`.

## 3. Eliminating Stuck Gray Auto-Solvent Peak Labels
- Spectra referenced interactively in GUI often retain a hidden gray solvent label (e.g., `-2.50 DMSO-d6`, `39.52 DMSO-d6`) that survives `setPeaks(new Peaks())`.
- Do NOT use `FreqShift[1]` to hack around it (it corrupts 13C phasing).
- **Verified fix**: Import fresh raw `1/fid` and `2/fid` via `serialization.importFile(...)`, apply exact `spc.reference(1, oldShift, newShift, false, 0)`, match page item rectangle to the original page, reorder pages, and delete the old 1H/13C pages. Result: identical shifts and phasing, zero gray solvent labels.

## 4. Overriding GSD Navy Peak Color (`#000080` -> `#000000`) + Restoring 2D Blue Contours
- MestReNova's GSD Peak Color Rules override `spc.setProperty("peaks.color", "#000000")` for `Peak.Compound`, rendering 1D peak labels in dark navy `#000080`.
- **Verified fix**:
  1. After saving the raw `.mnova`, replace serialized Qt `QColor(#000080)` bytes (`\x01\xff\xff\x00\x00\x00\x00\x80\x80\x00\x00`) with `QColor(#000000)` (`\x01\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00`).
  2. **CRITICAL**: Because `#000080` also appears inside serialized 2D monochrome negative-contour palettes, immediately re-open the patched `.mnova` in `-nogui`, switch each 2D spectrum to a temporary palette (e.g., `"Green-Blue (Monochrome)"` or `"Red-Blue (Gradient)"`), switch it back to `"Red-Blue (Monochrome)"`, call `.update()`, and natively re-save via `serialization.save(..., "mnova")`. This guarantees pure black 1D peaks AND vibrant blue negative `CH2` contours on HSQC.

## 5. Preventing Clipped, Magnified, or Solid-Black 2D External Traces (CRITICAL ORDER)

Three distinct MestReNova traps corrupt 2D external traces if ignored:

1. **Trap 5A — Calling `setPeaks` (Compound-Only) BEFORE `setTrace` Auto-Magnifies & Clips Solvent Peaks**:
   - If you call `spc13C.setPeaks(compoundPeaks)` (or `spc1H.setPeaks(...)`) leaving stronger solvent peaks (e.g., DMSO-*d*6 `39.5 ppm` or CDCl3 `77.2 ppm`) unmarked, and THEN call `spc2D.setTrace(spc13C, false)`, MestReNova scales the external 2D projection relative to the maximum `Peak.Compound` height rather than the overall `realMax`.
   - Result: the stronger solvent peak gets amplified 2–3× and **flat-top clipped** right at the rectangular trace boundary!
2. **Trap 5B — Reusing Old 2D Pages Retains Hidden Manual Trace Gain**:
   - User-provided `.mnova` files often contain old 2D pages whose external trace vertical gain was previously dragged upward in GUI. Re-running `setTrace(...)` on those old 2D objects does NOT reliably reset the hidden trace gain multiplier.
3. **Trap 5C — Vertically Zooming 1D Spectra BEFORE `setTrace` Turns 2D Traces Into Solid Black Brushes**:
   - Calling `vertZoom` on `spc13C`/`spc1H` before `setTrace` copies the zoomed scale into the 2D trace.
4. **Trap 5D — MestReNova Hard-Clips External Traces at `traces.*.size`**:
   - External traces are strictly clipped at the rectangular strip defined by `traces.horizontal.size` and `traces.vertical.size`. Enlarging the page canvas or shrinking the 2D box will NEVER stop peak clipping; only clean full-scale binding + widening `traces.*.size` (`0.18–0.22`) increases physical linear height without clipping.

- **Verified Mandatory Execution Order**:
  1. Cleanly re-import raw Bruker 1D (`1/fid`, `2/fid`) AND raw Bruker 2D data (`pdata/1/2rr` or `ser`, especially for HSQC and HMBC) to eliminate both stuck gray solvent labels and historical residual 2D trace zoom gain.
  2. On clean `spc1H` and `spc13C`: apply ONLY `reference(...)`, `horzZoom()` (full width reset), and `fitToHeight()`. **DO NOT call `setPeaks(...)` or `setIntegrals(...)` yet!**
  3. Bind ALL 2D external projections (`setTrace(spc1H, true)` / `setTrace(spc13C or spc1H, false)`) and set widened trace strip sizes (`0.20–0.22` for Plan A, `0.17–0.18` for Plan B).
  4. **ONLY AFTER all 2D traces are bound**, execute `setPeaks(...)`, `setIntegrals(...)`, `axes.margin.mm`, non-destructive off-screen headroom expansion, `vertZoom(...)`, and solvent text labels on Page 1 (1H) and Page 2 (13C).
  5. When widening 2D trace strips from `0.13` to `0.20–0.22`, shift the embedded top-left structure coordinates `(dx, dy)` right and down proportionally so it stays well clear of the widened top/left trace baselines.

## 6. Positioning `Text` Items (`DMSO-d6`, Compound Label)
- Assigning `txt.left = ...` / `txt.top = ...` directly on newly created `draw.text(...)` items often fails to move them.
- **Verified fix**: Always move text and molecule items with `item.translate(targetX - item.left, targetY - item.top)` followed by `item.update()`.

## 7. Non-Destructive Top Headroom Expansion + Integral Brackets Below Baseline
- `spc.vertZoom(fromY, toY)` ALWAYS clamps `[fromY, toY]` to `spc.getFullScaleLimits()`, where `fitToHeight()` sets `full.toY = 1.10 * realMax` and `full.fromY = -0.10 * realMax`.
- With enlarged `peaks.font = 46` and `integrals.label.font = 45`, `1.10 * realMax` lets tall singlets collide with top peak leader lines, while shrinking `|fromY|` (e.g. `-700` vs `-1480`) drops the baseline (`y = 0`) BELOW the integral segment brackets (`|---|`) so brackets cut across peak bases!
- **Verified fix**:
  1. Call `spc.horzZoom()` (full width) so an off-screen noise point (e.g., `-3.2 ppm` for 1H or `-18.0 ppm` for 13C, far outside the displayed chemical shift window) is in scope.
  2. Read its exact original floating-point value `origVal = spc.real(idx)`.
  3. Temporarily set `spc.setReal(idx, targetMax)` (e.g., `1.38 * peakMax`), call `spc.fitToHeight()` (updates `fullScaleLimits` cleanly to `[-0.10*targetMax, 1.10*targetMax]`), and **immediately restore** `spc.setReal(idx, origVal)` (raw spectrum data remains 100% bitwise unmodified!).
  4. Apply `spc.horzZoom(xMin, xMax, "ppm")`, `spc.setProperty("axes.margin.mm", 5.5)`, `spc.setProperty("integrals.label.margin", 2)`, and `spc.vertZoom(fromY, toY)` where `fromY ≈ -0.10 * toY` (e.g., `-1480, 14800`).
  5. Both `curScaleLimits` and exact `origVal` persist 100% natively across save and reload.

## 8. Structure Embedding Format (`CDX` vs `CDXML`)
- MestReNova 12's `serialization.importFile(path, "", doc)` natively imports binary `.cdx` files, whereas `.cdxml` files are silently skipped (`itemCount` unchanged).
- Therefore, strip standalone text labels directly from the user's input `.cdx` via `scripts/strip_cdx_text.py` into scratch for MestReNova embedding, while delivering the standardized multi-panel `.cdxml` as the single structure file in `<Name>-SI样式/`.

## 9. Non-ASCII / Chinese Path Mojibake in MestReNova 12 `TextStream` (Windows)
- On Chinese Windows, MestReNova 12's `TextStream.readAll()` decodes UTF-8 JSON using the local ANSI codepage (GBK/CP936). If `raw_dir`, `mnova_input`, or `scratch_dir` contains non-ASCII characters (e.g., Chinese folder names), paths become mojibake and `serialization.importFile` silently fails to create a page, falling back to old `.mnova` pages (risking double referencing and residual trace gain).
- **Verified fix**: Both `scripts/patch_mnova_colors.py` and `scripts/audit_inputs.py` detect non-ASCII paths automatically, copy only the required Bruker experiment folders / input `.mnova` read-only into a pure-ASCII staging directory, serialize `_ascii_job.json` with `ensure_ascii=True`, and copy final outputs back to the user's requested scratch directory while printing any `WARN`/`FATAL` lines immediately.

## 10. Native Plan B Weak-13C Boost & High-DR 1H Anti-Clipping Anchor
- Calling `vertZoom` on `spc13C` does NOT change `s2.setTrace(spc13C, false)` scaling. However, temporarily assigning target `Peak.Compound` peaks on `spc13C` (`trace_c13_scale_peaks`, e.g., aliphatic carbons for HSQC, weak quaternary carbons for HMBC) right before `setTrace(spc13C, false)` reliably lifts weak 13C peaks under Plan B while letting only extreme solvent peaks (e.g. DMSO-*d*6) clip naturally; Step 5 then restores the full curated 13C compound peak list. Because sharp 13C peaks are only `~0.008 ppm` wide, `format_nmr.qs` automatically snaps each supplied ppm to the exact local maximum within `±0.35 ppm` (`±0.08 ppm` for 1H) and includes a `< 0.5% realMax` noise-floor guard that safely falls back to full-scale un-picked traces if a target misses every real peak (preventing noise blow-up).
- Conversely, when `1H` contains broad OH/NH peaks causing extreme total dynamic range, binding an un-picked `spc1H` can cause MestReNova to auto-amplify and clip intense sharp singlets/triplets. Setting `trace_h1_anchor_peak` (exact max peak ppm or `"auto"`) temporarily anchors `spc1H` to its global maximum before `setTrace(spc1H, ...)`, guaranteeing 100% unclipped sharp tips on all 2D top and left 1H traces.

## 11. Stray Non-Measured Pages (`Predicted 13C/1H`) Leaking Into SI PDF
- User-provided `.mnova` files frequently carry trailing `Predicted 13C` or `Predicted 1H` pages. Deleting only `oldPagesToDrop` leaves unconfigured pages inside `doc` so they enter `final_with_struct_vector.pdf`.
- **Verified fix**: In `scripts/format_nmr.qs` Step 4, always call `doc.movePages(0, orderedFinalPages)` and delete **every** remaining page at index `>= orderedFinalPages.length`, ensuring the final `.mnova` and SI PDF contain strictly the verified measured experiments listed in `pages`.
