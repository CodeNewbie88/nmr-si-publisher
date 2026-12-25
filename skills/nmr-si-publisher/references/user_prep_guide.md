# Input Preparation Guide for Users (When Required Inputs Are Missing)

Provide the relevant section below whenever Stage 1 detects missing or unprocessed inputs.

## 1. Raw NMR Data (Bruker Folders)
- Locate the compound's raw NMR acquisition folder containing numbered experiment subdirectories (`1/`, `2/`, `3/`, ...), each holding `fid` (1D) or `ser` (2D), `acqus`, and `pdata/1/`.
- Copy or point the agent to the parent folder containing all numbered experiment directories for that single compound.

## 2. Preliminary MestReNova File (`.mnova`)
If you have not yet assembled or preliminarily processed a `.mnova` file:
1. Drag all numbered Bruker experiment folders (`1`, `2`, `3`, ...) into one MestReNova document (Order recommended: Page 1 `1H`, Page 2 `13C`, Page 3 `COSY`, Page 4 `HSQC`, Page 5 `HMBC`, Page 6 `NOESY`/`ROESY` if acquired).
2. **1H NMR (Page 1)**:
   - Perform phase correction and baseline correction if distorted.
   - Reference the residual deuterated solvent peak (`Analysis -> Reference`, e.g., DMSO-*d*6 = `2.50 ppm`, CDCl3 = `7.26 ppm`, CD3OD = `3.31 ppm`).
   - Run preliminary Peak Picking (`K`) on compound signals and Integrate (`I`) compound signals, normalizing one clean isolated peak (e.g., a 3H methyl singlet/triplet = `3.00` or 1H methine = `1.00`).
3. **13C NMR (Page 2)**:
   - Reference the deuterated solvent center peak (e.g., DMSO-*d*6 = `39.52 ppm`, CDCl3 = `77.16 ppm`, CD3OD = `49.00 ppm`).
   - Run preliminary Peak Picking on compound carbon signals.
4. **2D NMR (COSY / HSQC / HMBC / NOESY)**:
   - Ensure phase correction is reasonable on phase-sensitive 2D spectra (HSQC/NOESY), and save as `<CompoundName>.mnova` in the same folder as the raw Bruker directories.

## 3. Shift-Annotated ChemDraw Structure (`.cdx` Preferred)
1. Draw the confirmed planar (or stereochemical) structure of the compound in ChemDraw.
2. Annotate the corresponding `13C` shift (1 decimal place, e.g., `167.4`) and `1H` shift (2 decimal places, e.g., `1.72`) next to each atom so the agent can cross-verify every signal against the `.mnova` file.
3. Optional: If you want a specific carbon numbering scheme, also note the starting carbon (`C-1`) or draw small numbers next to carbons.
4. Save as binary ChemDraw format **`<CompoundName>.cdx`** (recommended over `.cdxml` for seamless MestReNova embedding) in the same folder as `<CompoundName>.mnova`.
