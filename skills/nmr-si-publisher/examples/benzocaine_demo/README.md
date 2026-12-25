# Desensitized Public Reference Example: Benzocaine (`C9H11NO2`)

This directory contains a 100% public, desensitized reference benchmark (**benzocaine**, ethyl 4-aminobenzoate, CAS 94-09-7, DMSO-*d*6) generated directly by the `nmr-si-publisher` scripts. No proprietary or unpublished laboratory structures/spectra are included anywhere in this skill.

## What This Reference Demonstrates

1. **Multi-Heteroatom Bold Coloring & 5-Panel Consolidated `.cdxml` (ACS Document 1996)**:
   - Oxygen atoms (`O`) in red bold (`color="4"`, `#FF0000`)
   - Nitrogen atom (`H2N`) in blue bold (`color="8"`, `#0000FF`) with proper subscript `2`
   - Five-panel consolidated `.cdxml` (Panels 1–4 strictly `14.40 pt` ACS 1996: black unnumbered, black numbered, heteroatom colored-bold numbered, 2D COSY/HMBC diagram + legend; Panel 5 independently enlarged `1.50×` to `21.60 pt` with `6.5 pt` carbon numbers and `7.0 pt` black 13C / blue 1H chemical shift annotations): [benzocaine-结构式.cdxml](./benzocaine-结构式.cdxml) and visual preview [preview_cdxml_5panel.png](./preview_cdxml_5panel.png)
2. **2D Key Correlation Diagram**:
   - Red bold `COSY` bonds (`C2–C3` and `C8–C9`)
   - Blue curved `HMBC` arrows (`H -> C`) + `COSY` / `HMBC` legend
3. **Academic Three-Line Word Tables (Rule-Compliant XML)**:
   - Default New Compound Table 1 (5 columns): [benzocaine-信号归属.docx](./benzocaine-信号归属.docx)
   - Optional Known Compound Literature Comparison Table 2: [benzocaine-已知化合物对比表.docx](./benzocaine-已知化合物对比表.docx)

## Re-Running the Self-Test

```powershell
python "../../scripts/check_env.py"
python "../../scripts/build_cdxml_and_figs.py" --config benzocaine_spec.json --out-cdxml benzocaine-结构式.cdxml --out-fig-dir .
python "../../scripts/build_si_and_table_docs.py" --config benzocaine_spec.json --fig-dir . --assignment-only --table-mode new_table1 --out-docx benzocaine-信号归属.docx
python "../../scripts/build_si_and_table_docs.py" --config benzocaine_spec.json --fig-dir . --assignment-only --table-mode known_table2 --out-docx benzocaine-已知化合物对比表.docx
python "../../scripts/qa_verify_outputs.py" --delivery-dir . --qa-out-dir _qa_tmp
```
