<div align="center">

<img src="./assets/banner.png" alt="nmr-si-publisher — Publication-Grade Headless NMR SI & Structure Assignment" width="100%"/>

<br/>

English | [简体中文](./README_ZH.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%20%2B%20MestReNova%2012%2B-0f766e.svg)](#2-prerequisites-and-environment)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)](#2-prerequisites-and-environment)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Compatible-1e3a5f.svg)](#3-installation)

*Turn raw Bruker NMR folders + a preliminary `.mnova` file + a shift-annotated ChemDraw `.cdx` into a self-contained, journal-ready SI PDF, editable Word SI, 5-panel ACS 1996 `.cdxml`, and three-line NMR assignment table — silently in the background, with zero desktop GUI interruption.*

</div>

---

## Table of Contents

- [1. Overview and Workflow](#1-overview-and-workflow)
- [2. Prerequisites and Environment](#2-prerequisites-and-environment)
- [3. Installation](#3-installation)
- [4. Required Input Materials](#4-required-input-materials)
- [5. Quick Start Usage Prompts](#5-quick-start-usage-prompts)
- [6. Output Deliverables and Visual Showcase](#6-output-deliverables-and-visual-showcase)
- [7. Repository Structure](#7-repository-structure)
- [8. Scientific Integrity, Privacy, and Disclaimer](#8-scientific-integrity-privacy-and-disclaimer)
- [9. Known Limitations and Roadmap](#9-known-limitations-and-roadmap)
- [10. Citation and License](#10-citation-and-license)

---

## 1. Overview and Workflow

Formatting NMR Supporting Information for *Journal of Natural Products*, *Organic Letters*, or graduate theses is repetitive and error-prone: gray automatic solvent labels refuse to disappear, MestReNova overrides compound peak colors to navy `#000080`, 1H integral brackets collide with peak bases, 2D external traces flat-top clip strong solvent peaks, and Word tables inherit hidden pagination markers.

`nmr-si-publisher` packages hard-won spectroscopic and software engineering safeguards into a **portable, 6-stage gated Agent Skill** compatible with Antigravity, Claude Code, Codex, Cursor, and other `SKILL.md`-compatible AI agents.

### 1.1 Key Capabilities

| Capability | What It Solves |
| :--- | :--- |
| **100% Headless Silent Execution** | Runs `MestReNova.exe -nogui` invisibly in the background — zero GUI popups and zero desktop focus interruption. |
| **Zero-Clipping 2D External Traces** | Auto-stages non-ASCII paths, cleanly re-imports raw 1D/2D data, removes stray `Predicted` pages, binds 2D traces before 1D peak picking, and supports Plan A (linear zero-clipping, `0.20–0.22`) and Plan B (`trace_c13_scale_peaks` + `trace_h1_anchor_peak`) when dynamic range exceeds `20:1`. |
| **ACS-Calibrated 1D Layout** | Matches ACS SI 100% zoom typography (`~8.5 pt` peaks/integrals, `~6.0 pt` axes), keeps 1H integral brackets strictly below baseline, and expands top headroom non-destructively (raw data 100% bitwise unmodified). |
| **Spectroscopic Artifact Filtering** | Cross-checks shift, integral, and carbon parity and filters `1JCH` breakthrough satellite doublets and HSQC F1 folding artifacts before compiling HMBC correlations. |
| **Single 5-Panel ACS 1996 `.cdxml`** | Outputs all 5 panels in one file with ring-aware `Auto` double bonds (zero ChemDraw outward-bond inversion), heteroatom double-bond trimming, Panel 2/3/5 ring-interior exclusion, Panel 4 collision pre-check + optional `panel4_scale`, Panel 5 `1.50×` (`21.60 pt`) black 13C / blue 1H shifts, and lossless ChemDraw-to-Word sync (`sync_cdxml_to_docx.py`). |
| **Academic Three-Line Word Tables** | Generates XML-audited `.docx` files (`Times New Roman` + `SimSun`, zero soft breaks, zero outline levels, zero hidden pagination squares) for **Table 1** (new compound, 4–6 columns) and optional **Table 2** (known-compound comparison, including cross-solvent / cross-MHz support). |
| **Programmatic + Visual Dual QA Gate** | Audits PDF font sizes, 1D solvent-label vector clearance (`≥ 2.5 pt`) & axis edge ticks, 600-dpi 2D clipping anomalies, CDXML ring double-bond/ring-label/Panel 4 arrow clearances, Word XML rules, and original-file SHA-256 integrity, plus mandatory high-res visual checks of 300-dpi 1D solvent close-ups, 250-dpi trace strips, and standalone 600-dpi `fig_2d_corr.png`. |

### 1.2 Six-Stage Gated Workflow

```mermaid
flowchart LR
    S0["Stage 0\nSilent Env Check\n(check_env.py)"] --> S1["Stage 1\nInput Completeness\n& Scope Confirm"]
    S1 --> S2["Stage 2\nData Parity &\nDynamic-Range Gate"]
    S2 -->|Conflict Found| STOP1["HALT & Report\n(Zero Fabrication)"]
    S2 -->|Verified| S3["Stage 3\nSilent Pipeline\nMnova -nogui + CDXML + DOCX"]
    S3 --> S4["Stage 4\nSelf-Contained\n<Name>-SI样式/"]
    S4 --> S5["Stage 5\nProgrammatic + Visual\nDual QA Gate"]
    S5 -->|Layout Defect| S3
    S5 -->|Data Conflict| STOP2["HALT & Report"]
    S5 -->|100% Pass| DONE["Deliver Verified Package\n(Originals Untouched)"]
```

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 2. Prerequisites and Environment

> **Commercial Software Notice**: This repository contains open-source automation scripts and workflow rules only. It does **not** bundle MestReNova or ChemDraw; you must have a legitimately licensed local copy of MestReNova.

| Component | Requirement | Notes |
| :--- | :--- | :--- |
| **Operating System** | Windows 10 / 11 | Required for desktop MestReNova `-nogui` CLI execution |
| **MestReNova** | v12.0+ (licensed) | Must support `-nogui`; auto-discovered via `MNOVA_EXE`, `PATH`, Windows Registry, or standard install paths |
| **Python** | 3.9+ | Install packages via `pip install -r requirements.txt` (`PyMuPDF`, `python-docx`, `lxml`, `Pillow`, `numpy`) |
| **System Fonts** | `Arial`, `Times New Roman`, `SimSun` (宋体) | Pre-installed on standard Windows systems |
| **ChemDraw** | Optional (v18+ / v20+) | Needed only if you wish to manually inspect or edit the generated `.cdxml` in ChemDraw GUI |

Run the built-in Stage 0 silent environment checker anytime to verify readiness:

```powershell
python "<path-to-skill>/scripts/check_env.py"
```

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 3. Installation

### 3.1 One-Prompt Installation via AI Agent (Recommended)

Simply paste the following prompt into **Antigravity**, **Claude Code**, **Codex**, **Cursor**, or any `SKILL.md`-compatible AI agent:

> Please install the `nmr-si-publisher` skill from `https://github.com/CodeNewbie88/nmr-si-publisher`:
> 1. Clone the repository and copy `skills/nmr-si-publisher/` into my global agent skills directory (e.g., `~/.agents/skills/nmr-si-publisher/` or your platform's global skills folder).
> 2. Install the Python dependencies listed in `requirements.txt` (`PyMuPDF`, `python-docx`, `lxml`, `Pillow`, `numpy`).
> 3. Run `scripts/check_env.py` silently to verify MestReNova `-nogui`, Python libraries, and system fonts, and report the result.

### 3.2 One-Line CLI via `npx skills`

```bash
npx skills add CodeNewbie88/nmr-si-publisher
pip install PyMuPDF python-docx lxml Pillow numpy
```

### 3.3 Manual Git Clone

```powershell
git clone https://github.com/CodeNewbie88/nmr-si-publisher.git
cd nmr-si-publisher
pip install -r requirements.txt
```

Copy `skills/nmr-si-publisher/` to your agent's skills discovery path:

| AI Agent / Platform | Global Skills Directory |
| :--- | :--- |
| **Antigravity / Cross-Agent Standard** | `~/.agents/skills/nmr-si-publisher/` |
| **Claude Code** | `~/.claude/skills/nmr-si-publisher/` |
| **Codex** | `~/.codex/skills/nmr-si-publisher/` |
| **Workspace-Local (Any Agent)** | `<your-project>/.agents/skills/nmr-si-publisher/` |

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 4. Required Input Materials

Before triggering the workflow, place all three required input materials in **one compound folder**.

### 4.1 Input and Output Overview Diagram

<div align="center">
  <img src="./assets/inputs_diagram_en.png" alt="Required Input Materials and Self-Contained Output Overview" width="100%"/>
</div>

### 4.2 Input Checklist and Standards

1. **Raw Bruker NMR Folders (`1/`, `2/`, `3/`, ...)**
   - **Mandatory baseline**: `1H` (`fid` + `acqus`) and `13C` (`fid` + `acqus`).
   - **Optional 2D / DEPT**: `COSY`, `HSQC`, `HMBC`, `NOESY`, `ROESY`, `DEPT-135`. If any 2D experiment was not acquired (e.g., no `NOESY`), the skill confirms the detected inventory with you and gracefully adapts SI figure numbering, 2D legend arrows, and Table 1 column count (4, 5, or 6 columns).
2. **Preliminary MestReNova File (`<Name>.mnova`)**
   - All acquired 1D and 2D spectra assembled into one `.mnova` file.
   - Preliminarily referenced to the deuterated solvent (`DMSO-d6`, `CDCl3`, `CD3OD`, `Acetone-d6`, `Pyridine-d5`, `CD3CN`, `D2O`, `C6D6`), with preliminary 1H/13C peak picking and 1H integration.
3. **Shift-Annotated ChemDraw Structure (`<Name>.cdx` strongly preferred)**
   - Confirmed structure with `13C` and `1H` chemical shifts annotated next to the corresponding atoms matching the `.mnova` peaks.
   - **Why `.cdx`?** MestReNova 12 headless scripting natively imports binary `.cdx` (or standard MDL V2000 `.mol` as an automatic fallback in `finalize_nmr.qs`, whereas `.cdxml` is skipped by Mnova 12) for clean vector structure embedding inside `.mnova`.
   - Not sure how to prepare preliminary files? See the built-in beginner guide: [`skills/nmr-si-publisher/references/user_prep_guide.md`](./skills/nmr-si-publisher/references/user_prep_guide.md).

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 5. Quick Start Usage Prompts

Open a new conversation with your AI agent and attach or point to your compound folder:

**New Compound (Default — Table 1 with 1D + 2D NMR):**
```text
Please use the nmr-si-publisher skill to process the NMR data in: <path/to/your/compound_folder>
This is a new compound. Run Stage 0-2 environment and data verification first, confirm any high dynamic-range or carbon numbering choices with me, and then silently generate the complete SI and assignment package.
```

**Known Compound (Optional — Table 2 with Literature Comparison):**
```text
Please use the nmr-si-publisher skill to process the NMR data in: <path/to/your/compound_folder>
Use known-compound comparison mode (Table 2). Here are the literature NMR shifts for comparison: <paste or attach literature table>.
```

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 6. Output Deliverables and Visual Showcase

### 6.1 Self-Contained Output Directory Layout

All generated deliverables are placed inside a **single self-contained folder** next to your original `.mnova`, leaving your original folder and raw files untouched (SHA-256 verified):

```text
<OriginalMnovaBasename>-SI样式/
├── <Name>-格式已处理.mnova        # Formatted spectra (structure-free, editable)
├── <Name>-含结构式.mnova          # Formatted spectra with clean black structure embedded
├── <Name>-SI谱图样稿.pdf          # 100% vector A4 SI PDF (Figure S1–Sn)
├── <Name>-SI谱图样稿.docx         # Editable Rule-compliant SI Word document
├── <Name>-信号归属.docx           # Colored numbered structure + 2D diagram + Three-Line Table 1/2
├── <Name>-结构式.cdxml            # Single consolidated ACS 1996 ChemDraw file (all 5 panels)
└── 单张高清谱图/                  # Individually trimmed 600-dpi PNGs (Figure_S1..Sn)
```

### 6.2 Public Open-Access Demo: Ibuprofen (600 MHz, CDCl3)

All repository examples and showcases are generated end-to-end by `nmr-si-publisher` from real, open-licensed **600 MHz Bruker raw NMR data of ibuprofen (`C13H18O2`, `CAS 15687-27-1`, 600 MHz / 150 MHz in CDCl3)** sourced from [`cheminfo/bruker-data-test`](https://github.com/cheminfo/bruker-data-test/tree/main/data/zipped/ibuprofen) (**MIT License** — raw Bruker archives are linked rather than committed to keep this repository lightweight). Explore all deliverables in [`examples/ibuprofen_demo/`](./skills/nmr-si-publisher/examples/ibuprofen_demo/README.md).

#### 6.2.1 Publication-Grade 5-Page 100% Vector SI Spectra (Figure S1–S5)

*(Generated silently via headless `MestReNova -nogui`: calibrated ACS font sizes, 1H integral brackets strictly below baseline, clean `CDCl3` labels, phase-sensitive Edited HSQC with red `CH`/`CH3` & blue `CH2`, and sharp unclipped Plan A 2D external traces — inspect the full vector PDF directly: [`ibuprofen-SI谱图样稿.pdf`](./skills/nmr-si-publisher/examples/ibuprofen_demo/ibuprofen-SI谱图样稿.pdf))*

<div align="center">
  <img src="./assets/output_si_spectra_showcase.png" alt="5-Page Vector SI NMR Spectra Showcase (Ibuprofen 600 MHz CDCl3)" width="100%"/>
</div>

#### 6.2.2 Consolidated 5-Panel ACS 1996 ChemDraw File (.cdxml)

*(Top-left: black unnumbered; Top-right: black numbered `1–13`; Mid-left: heteroatom colored-bold numbered; Mid-right: 2D COSY/HMBC diagram + warning-free legend — Panels 1–4 strictly `14.40 pt`; Bottom-left: independently scaled `1.50×` (`21.60 pt`) numbered structure with black 13C / blue 1H shifts + color key)*

<div align="center">
  <img src="./assets/output_cdxml_5panel.png" alt="5-Panel ACS 1996 ChemDraw Output Showcase (Ibuprofen)" width="88%"/>
</div>

#### 6.2.3 Academic Three-Line Signal-Assignment Word Tables (Table 1 and Table 2)

<div align="center">
  <img src="./assets/output_tables_showcase.png" alt="Academic Three-Line Assignment Word Table Showcase (Ibuprofen Table 1 and Table 2)" width="100%"/>
</div>

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 7. Repository Structure

```text
nmr-si-publisher/
├── README.md                              # English documentation (this file)
├── README_ZH.md                           # Chinese documentation (简体中文)
├── LICENSE                                # MIT License
├── CITATION.cff                           # Academic citation metadata
├── requirements.txt                       # Python dependencies
├── assets/                                # Desensitized visual diagrams & showcases
└── skills/
    └── nmr-si-publisher/
        ├── SKILL.md                       # Master 6-stage gated agent runbook
        ├── references/                    # Style specs, CDXML/Word rules, Mnova pitfalls, prep guide
        ├── resources/                     # Job JSON schema & 8-solvent chemical shift database
        ├── scripts/                       # Modular Python & MestReNova QtScript (-nogui) toolchain
        └── examples/ibuprofen_demo/       # Verified public 600 MHz MIT self-test & SI PDF benchmark
```

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 8. Scientific Integrity, Privacy, and Disclaimer

- **Local Offline Processing**: All NMR parsing, MestReNova formatting, ChemDraw XML synthesis, and Word/PDF assembly execute locally on your machine. (Note: during Stage 5 multimodal visual QA, rendered preview PNGs are inspected by whichever LLM backend powers your agent — consider your institutional data policy when handling unpublished structures with cloud LLMs.)
- **Zero-Fabrication Gate**: If chemical shifts, integrations, carbon counts, or 2D correlations disagree, the skill halts and reports the conflict rather than guessing.
- **Human Review Responsibility**: This tool automates formatting, artifact filtering, and consistency checks; final scientific responsibility for structure elucidation and NMR data accuracy prior to journal submission always rests with the authors.
- **Trademarks**: MestReNova is a trademark of Mestrelab Research S.L.; ChemDraw is a trademark of Revvity Signals Software, Inc. This project is an independent open-source automation skill and is not affiliated with either vendor.

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 9. Known Limitations and Roadmap

- [x] Windows + MestReNova 12+ headless (`-nogui`) automation for Bruker 1D/2D datasets
- [x] Multi-heteroatom bold coloring (`O`, `N`, `S`, `F`, `Cl`, `Br`, `I`, `P`) and 5-panel ACS 1996 `.cdxml`
- [x] Dynamic-range 2D external trace zero-clipping & dual programmatic/visual QA
- [ ] Direct pure-Python `.cdxml` -> `.cdx` encoder (removing `.cdx` preference for Mnova embedding)
- [ ] Varian / Agilent & JEOL raw data classification support
- [ ] macOS MestReNova headless wrapper support

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>

---

## 10. Citation and License

Released under the [MIT License](./LICENSE) — Copyright (c) 2026 **CodeWong**.

If `nmr-si-publisher` saves you time in preparing Supporting Information for a paper or thesis, you are welcome to star the repository or cite it:

```bibtex
@software{codewong_2026_nmr_si_publisher,
  author       = {CodeWong},
  title        = {{nmr-si-publisher}: Publication-Grade Headless NMR Supporting Information and Structure-Assignment Agent Skill},
  year         = {2026},
  version      = {1.4.0},
  license      = {MIT},
  url          = {https://github.com/CodeNewbie88/nmr-si-publisher}
}
```

<p align="right"><a href="#table-of-contents">↑ Back to Contents</a></p>
