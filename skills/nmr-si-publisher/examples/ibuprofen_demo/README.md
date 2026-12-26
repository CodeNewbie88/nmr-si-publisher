# Desensitized Public Reference Example: Ibuprofen (`C13H18O2`, 600 MHz, CDCl₃)

This directory contains a 100% public, open-licensed reference benchmark (**ibuprofen**, 2-(4-isobutylphenyl)propanoic acid, CAS 15687-27-1, `CDCl3`) generated end-to-end by the `nmr-si-publisher` scripts from real 600 MHz / 150 MHz Bruker raw NMR data. No proprietary or unpublished laboratory structures or spectra are included anywhere in this repository.

## Open-Access Raw NMR Data Source

- **Dataset**: `cheminfo/bruker-data-test` — Ibuprofen 600 MHz Bruker suite (`1H`, `13C`, `COSY`, `Edited HSQC`, `HMBC`)
- **Download Link**: [https://github.com/cheminfo/bruker-data-test/tree/main/data/zipped/ibuprofen](https://github.com/cheminfo/bruker-data-test/tree/main/data/zipped/ibuprofen)
- **License**: **MIT License** (same license as `nmr-si-publisher`; raw binary Bruker folders are omitted from this repository to keep the git clone lightweight)

## What This Reference Demonstrates

1. **Publication-Grade 5-Page 100% Vector SI PDF (`Figure S1–S5`)**:
   - Complete formatted SI spectra produced silently via headless MestReNova (`-nogui`): [ibuprofen-SI谱图样稿.pdf](./ibuprofen-SI谱图样稿.pdf)
   - `Figure S1`: 600 MHz `1H` NMR (`CDCl3`) with calibrated ACS font sizes (`~8.6 pt` peaks, `~8.5 pt` integrals, `~5.9 pt` axes), integral brackets strictly below baseline, and clean black structure embedded.
   - `Figure S2`: 150 MHz `13C` NMR (`CDCl3`) with clean `CDCl3` solvent label and all 10 verified carbon resonances (`180.9` down to `18.2 ppm`).
   - `Figure S3`: `1H–1H` COSY with sharp unclipped Plan A (`traces = 0.20`) 1H external projections.
   - `Figure S4`: Phase-sensitive **Edited HSQC** (`CH`/`CH3` positive **red** vs `CH2` negative **blue**, resolving C-10 `45.2 CH2` vs C-2 `45.1 CH`) with unclipped 1H/13C external traces.
   - `Figure S5`: `HMBC` with crisp diagnostic long-range correlations and unclipped external traces.
2. **Consolidated 5-Panel ACS Document 1996 `.cdxml` (with `1.50×` Panel 5)**:
   - Panels 1–4 strictly `14.40 pt` ACS 1996 (black unnumbered, black numbered `1–13`, red-bold heteroatom numbered, 2D COSY/HMBC diagram + warning-free legend); Panel 5 independently scaled `1.50×` (`21.60 pt`) with `6.5 pt` vertex-anchored carbon numbers and `7.0 pt` black `13C` / blue `1H` chemical shifts: [ibuprofen-结构式.cdxml](./ibuprofen-结构式.cdxml) and visual preview [preview_cdxml_5panel.png](./preview_cdxml_5panel.png).
3. **Academic Three-Line Word Tables (Rule-Compliant XML)**:
   - Default New Compound Table 1 (5 columns): [ibuprofen-信号归属.docx](./ibuprofen-信号归属.docx)
   - Optional Known Compound Literature Comparison Table 2: [ibuprofen-已知化合物对比表.docx](./ibuprofen-已知化合物对比表.docx)

## Re-Running the Self-Test

```powershell
python "../../scripts/check_env.py"
python "../../scripts/build_cdxml_and_figs.py" --config ibuprofen_spec.json --out-cdxml ibuprofen-结构式.cdxml --out-fig-dir .
python "../../scripts/build_si_and_table_docs.py" --config ibuprofen_spec.json --fig-dir . --assignment-only --table-mode new_table1 --out-docx ibuprofen-信号归属.docx
python "../../scripts/build_si_and_table_docs.py" --config ibuprofen_spec.json --fig-dir . --assignment-only --table-mode known_table2 --out-docx ibuprofen-已知化合物对比表.docx
python "../../scripts/qa_verify_outputs.py" --delivery-dir . --qa-out-dir _qa_tmp
```
