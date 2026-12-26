#!/usr/bin/env python3
"""Stage 3C: Assemble self-contained delivery directory (<Name>-SI样式/), vector SI PDF,
600-dpi trimmed PNGs, Rule-compliant SI Word (.docx), and Signal-Assignment Three-Line
Word (.docx) supporting both Table 1 (new compound, 4/5/6 dynamic cols) and Table 2
(known compound literature comparison)."""
import argparse
import json
import os
import re
import shutil
import zipfile
import fitz
import numpy as np
from PIL import Image
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOLVENT_DB = json.load(open(os.path.join(SKILL_ROOT, "resources", "solvent_shifts.json"), encoding="utf-8"))
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def clear_pagination_flags_on_pPr(pPr):
    for tag in ("w:keepNext", "w:keepLines", "w:pageBreakBefore", "w:suppressLineNumbers", "w:outlineLvl"):
        el = pPr.find(qn(tag))
        if el is not None:
            pPr.remove(el)
    for tag in ("w:keepNext", "w:keepLines", "w:pageBreakBefore", "w:suppressLineNumbers"):
        el = OxmlElement(tag)
        el.set(qn("w:val"), "0")
        pPr.append(el)


def set_run_fonts(run, size_pt=10.5, bold=False, italic=False, superscript=False, subscript=False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.font.color.rgb = RGBColor(0, 0, 0)
    run.bold = bold
    run.italic = italic
    run.font.superscript = superscript
    run.font.subscript = subscript
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:cs"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "宋体")


def init_compliant_doc(top_cm=2.54, bottom_cm=2.54, left_cm=2.54, right_cm=2.54):
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(top_cm)
        sec.bottom_margin = Cm(bottom_cm)
        sec.left_margin = Cm(left_cm)
        sec.right_margin = Cm(right_cm)
    ns = doc.styles["Normal"]
    ns.font.name = "Times New Roman"
    ns.font.size = Pt(10.5)
    ns.font.color.rgb = RGBColor(0, 0, 0)
    ns_rPr = ns._element.get_or_add_rPr()
    ns_rFonts = ns_rPr.find(qn("w:rFonts"))
    if ns_rFonts is None:
        ns_rFonts = OxmlElement("w:rFonts")
        ns_rPr.insert(0, ns_rFonts)
    ns_rFonts.set(qn("w:ascii"), "Times New Roman")
    ns_rFonts.set(qn("w:hAnsi"), "Times New Roman")
    ns_rFonts.set(qn("w:cs"), "Times New Roman")
    ns_rFonts.set(qn("w:eastAsia"), "宋体")
    clear_pagination_flags_on_pPr(ns._element.get_or_add_pPr())
    return doc


def clean_p(p, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=0, line_spacing=1.15):
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.keep_with_next = False
    p.paragraph_format.keep_together = False
    p.paragraph_format.page_break_before = False
    clear_pagination_flags_on_pPr(p._p.get_or_add_pPr())
    return p


def add_chem_text(p, text, size_pt=10.5, bold=False, italic=False):
    """Add rich text turning CH2/CH3 digits into subscripts and ^a/^b overlap markers into superscripts."""
    # Support explicit markup tags: <sub>...</sub>, <sup>...</sup>, <i>...</i>, <b>...</b>
    tokens = re.split(r"(<(?:sub|sup|i|b)>.*?</(?:sub|sup|i|b)>)", text)
    for tok in tokens:
        if not tok:
            continue
        m = re.match(r"^<(sub|sup|i|b)>(.*)</\1>$", tok)
        if m:
            tag, val = m.group(1), m.group(2)
            r = p.add_run(val)
            set_run_fonts(
                r, size_pt=size_pt,
                bold=(bold or tag == "b"),
                italic=(italic or tag == "i"),
                superscript=(tag == "sup"),
                subscript=(tag == "sub"),
            )
        else:
            # Auto-subscript digits immediately following CH/NH/OH/CD/D/C/H formulas
            parts = re.split(r"((?:CH|NH|CD|OH|D)\d+)", tok)
            for part in parts:
                if not part:
                    continue
                mf = re.match(r"^(CH|NH|CD|OH|D)(\d+)$", part)
                if mf:
                    r1 = p.add_run(mf.group(1))
                    set_run_fonts(r1, size_pt=size_pt, bold=bold, italic=italic)
                    r2 = p.add_run(mf.group(2))
                    set_run_fonts(r2, size_pt=size_pt, bold=bold, italic=italic, subscript=True)
                else:
                    r = p.add_run(part)
                    set_run_fonts(r, size_pt=size_pt, bold=bold, italic=italic)


def add_solvent_runs(p, solvent_key, size_pt=10.5, bold=False):
    info = SOLVENT_DB.get(solvent_key)
    if not info:
        r = p.add_run(solvent_key)
        set_run_fonts(r, size_pt=size_pt, bold=bold)
        return
    for txt, bld, itl, sup, sub in info["display_runs"]:
        r = p.add_run(txt)
        set_run_fonts(r, size_pt=size_pt, bold=(bold or bld), italic=itl, superscript=sup, subscript=sub)


def set_cell_borders(cell, top=None, bottom=None):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is None:
        tcBorders = OxmlElement("w:tcBorders")
        tcPr.append(tcBorders)
    for side, spec in (("top", top), ("bottom", bottom), ("left", None), ("right", None)):
        ex = tcBorders.find(qn(f"w:{side}"))
        if ex is not None:
            tcBorders.remove(ex)
        el = OxmlElement(f"w:{side}")
        if spec is None:
            el.set(qn("w:val"), "none")
        else:
            el.set(qn("w:val"), spec[0])
            el.set(qn("w:sz"), str(spec[1]))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), spec[2])
        tcBorders.append(el)


def set_cell_margins(cell, top=60, bottom=60, left=85, right=85):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = tcMar.find(qn(f"w:{side}"))
        if el is None:
            el = OxmlElement(f"w:{side}")
            tcMar.append(el)
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")


def set_cell_width_dxa(cell, dxa):
    tcPr = cell._tc.get_or_add_tcPr()
    tcW = tcPr.find(qn("w:tcW"))
    if tcW is None:
        tcW = OxmlElement("w:tcW")
        tcPr.insert(0, tcW)
    tcW.set(qn("w:w"), str(dxa))
    tcW.set(qn("w:type"), "dxa")


def configure_fixed_three_line_table(tbl, col_widths_cm):
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    col_dxa = [int(round(w * 566.929)) for w in col_widths_cm]
    tblPr = tbl._tbl.tblPr
    for tag in ("w:tblBorders", "w:tblW", "w:tblLayout"):
        ex = tblPr.find(qn(tag))
        if ex is not None:
            tblPr.remove(ex)
    tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        '</w:tblBorders>'
    ))
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(sum(col_dxa)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    tblPr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))
    tblGrid = tbl._tbl.tblGrid
    if tblGrid is not None:
        for gc, dxa in zip(tblGrid.findall(qn("w:gridCol")), col_dxa):
            gc.set(qn("w:w"), str(dxa))
    return col_dxa


def audit_docx_xml(path):
    with zipfile.ZipFile(path, "r") as z:
        xml = z.read("word/document.xml").decode("utf-8")
    res = {
        "soft_br": len(re.findall(r'<w:br(?![^>]*w:type="page")[^>]*/>', xml)),
        "keepNext": len(re.findall(r'<w:keepNext(?![^>]*w:val="0")[^>]*/?>', xml)),
        "keepLines": len(re.findall(r'<w:keepLines(?![^>]*w:val="0")[^>]*/?>', xml)),
        "pageBreakBefore": len(re.findall(r'<w:pageBreakBefore(?![^>]*w:val="0")[^>]*/?>', xml)),
        "suppressLineNumbers": len(re.findall(r'<w:suppressLineNumbers(?![^>]*w:val="0")[^>]*/?>', xml)),
        "outlineLvl": len(re.findall(r'<w:outlineLvl', xml)),
    }
    if any(v != 0 for v in res.values()):
        raise RuntimeError(f"Word XML compliance audit failed for {path}: {res}")
    return res


def build_assignment_docx(cfg, fig_num_path, fig_2d_path, out_docx_path, mode_override=None):
    doc = init_compliant_doc(2.54, 2.54, 2.54, 2.54)
    mode = mode_override or cfg.get("table_mode", "new_table1")
    comp_disp = cfg.get("compound_display_name") or cfg["compound_name"]
    comp_bold = cfg.get("structure_label") or cfg["compound_name"]
    solvent = cfg["solvent"]
    h1_mhz = cfg.get("h1_mhz", 600)
    c13_mhz = cfg.get("c13_mhz", 150)
    lit_solvent = cfg.get("literature_solvent") or solvent
    lit_h1_mhz = cfg.get("literature_h1_mhz") or h1_mhz
    lit_c13_mhz = cfg.get("literature_c13_mhz") or c13_mhz
    tbl_cfg = cfg["assignment_table"]

    # Insert 600-dpi structures at coordinated physical scale (supports independent figure_scale_2d for panel4_scale > 1.0)
    scale = float(tbl_cfg.get("figure_scale", 1.20))
    scale_2d = float(tbl_cfg.get("figure_scale_2d", scale))
    if fig_num_path and os.path.isfile(fig_num_path):
        w_px, _ = Image.open(fig_num_path).size
        w_cm = (w_px / 600.0) * 2.54 * scale
        p1 = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.CENTER, 0, 8)
        p1.add_run().add_picture(fig_num_path, width=Cm(min(14.5, w_cm)))

    if mode == "new_table1" and fig_2d_path and os.path.isfile(fig_2d_path):
        w_px2, _ = Image.open(fig_2d_path).size
        w_cm2 = (w_px2 / 600.0) * 2.54 * scale_2d
        p2 = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.CENTER, 4, 12)
        p2.add_run().add_picture(fig_2d_path, width=Cm(min(15.2, w_cm2)))

    # Caption
    p_cap = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.CENTER, 4, 6)
    if mode == "new_table1":
        set_run_fonts(p_cap.add_run("Table 1."), 10.5, bold=True)
        set_run_fonts(p_cap.add_run(" 1D and 2D NMR ("), 10.5)
        add_solvent_runs(p_cap, solvent, 10.5)
        set_run_fonts(p_cap.add_run(") data for "), 10.5)
        if comp_disp == comp_bold:
            set_run_fonts(p_cap.add_run(comp_bold), 10.5, bold=True)
        else:
            set_run_fonts(p_cap.add_run(comp_disp + " ("), 10.5)
            set_run_fonts(p_cap.add_run(comp_bold), 10.5, bold=True)
            set_run_fonts(p_cap.add_run(")"), 10.5)
        set_run_fonts(p_cap.add_run("."), 10.5)

        has_cosy = tbl_cfg.get("include_cosy", True)
        noesy_col = tbl_cfg.get("noesy_column_name")  # None, "NOESY", or "ROESY"
        cols = ["Pos.", "dC", "dH"]
        if has_cosy:
            cols.append("COSY")
        cols.append("HMBC")
        if noesy_col:
            cols.append(noesy_col)

        # Widths summing to 15.92 cm (ensuring "δH, mult. (J in Hz)" NEVER wraps!)
        if len(cols) == 6:
            col_widths_cm = [1.45, 2.55, 4.72, 2.00, 2.95, 2.25]
        elif len(cols) == 5:
            col_widths_cm = [1.65, 2.95, 5.25, 2.35, 3.72]
        else:
            col_widths_cm = [1.80, 3.40, 5.82, 4.90]

        rows_data = tbl_cfg["rows"]
        tbl = doc.add_table(rows=1 + len(rows_data), cols=len(cols))
        col_dxa = configure_fixed_three_line_table(tbl, col_widths_cm)

        # Header row
        hdr = tbl.rows[0]
        hdr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for ci, ck in enumerate(cols):
            cell = hdr.cells[ci]
            set_cell_width_dxa(cell, col_dxa[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, 80, 80, 80, 80)
            set_cell_borders(cell, top=("single", 12, "000000"), bottom=("single", 6, "000000"))
            p = clean_p(cell.paragraphs[0], WD_ALIGN_PARAGRAPH.LEFT, 0, 0, 1.10)
            if ck == "dC":
                add_chem_text(p, "δ<sub>C</sub>, type", 10.5, bold=True)
            elif ck == "dH":
                add_chem_text(p, "δ<sub>H</sub>, mult. (<i>J</i> in Hz)", 10.5, bold=True)
            else:
                set_run_fonts(p.add_run(ck), 10.5, bold=True)

        # Body rows
        last_i = len(rows_data) - 1
        for ri, rdata in enumerate(rows_data):
            row = tbl.rows[ri + 1]
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for ci, ck in enumerate(cols):
                cell = row.cells[ci]
                set_cell_width_dxa(cell, col_dxa[ci])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_margins(cell, 58, 58, 80, 80)
                set_cell_borders(cell, bottom=("single", 12, "000000") if ri == last_i else None)
                p = clean_p(cell.paragraphs[0], WD_ALIGN_PARAGRAPH.LEFT, 0, 0, 1.10)
                key_map = {"Pos.": "pos", "dC": "dc", "dH": "dh", "COSY": "cosy", "HMBC": "hmbc"}
                val = rdata.get(key_map.get(ck, "noesy"), "")
                if val:
                    add_chem_text(p, str(val), 10.5)
    else:
        # Optional Known Compound Table 2 (literature comparison — supports same or different solvent/MHz!)
        set_run_fonts(p_cap.add_run("Table 2."), 10.5, bold=True)
        set_run_fonts(p_cap.add_run(" Comparison of "), 10.5)
        if lit_solvent == solvent:
            add_chem_text(p_cap, "<sup>1</sup>H and <sup>13</sup>C NMR (", 10.5)
            add_solvent_runs(p_cap, solvent, 10.5)
            set_run_fonts(p_cap.add_run(") data for "), 10.5)
        else:
            add_chem_text(p_cap, "<sup>1</sup>H and <sup>13</sup>C NMR data for ", 10.5)
        set_run_fonts(p_cap.add_run(comp_disp), 10.5)
        if comp_disp != comp_bold:
            set_run_fonts(p_cap.add_run(" ("), 10.5)
            set_run_fonts(p_cap.add_run(comp_bold), 10.5, bold=True)
            set_run_fonts(p_cap.add_run(")"), 10.5)
        set_run_fonts(p_cap.add_run(" with literature report."), 10.5)

        col_widths_cm = [1.52, 2.75, 4.45, 2.75, 4.45]  # sum = 15.92 cm
        rows_data = tbl_cfg["rows"]
        lit_ref = cfg.get("literature_ref", "[1]")
        tbl = doc.add_table(rows=2 + len(rows_data), cols=5)
        col_dxa = configure_fixed_three_line_table(tbl, col_widths_cm)

        # Row 0: Grouped headers (merge Pos vertically, merge cols 1-2, merge cols 3-4)
        r0, r1 = tbl.rows[0], tbl.rows[1]
        r0._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        r1._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        r0.cells[0].merge(r1.cells[0])
        r0.cells[1].merge(r0.cells[2])
        r0.cells[3].merge(r0.cells[4])

        # Style Pos merged cell directly on underlying XML <w:tc> of row 0 and row 1
        # so both the 1.5 pt top rule and 0.75 pt mid rule run continuously edge-to-edge!
        c_pos = r0.cells[0]
        set_cell_width_dxa(c_pos, col_dxa[0])
        c_pos.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(c_pos, 70, 70, 80, 80)
        def set_raw_tc_borders(tc, top=None, bottom=None):
            tcPr = tc.get_or_add_tcPr()
            tb = tcPr.find(qn("w:tcBorders"))
            if tb is not None:
                tcPr.remove(tb)
            tb = OxmlElement("w:tcBorders")
            for side, spec in (("top", top), ("bottom", bottom), ("left", None), ("right", None)):
                el = OxmlElement(f"w:{side}")
                if spec is None:
                    el.set(qn("w:val"), "none")
                else:
                    el.set(qn("w:val"), spec[0]); el.set(qn("w:sz"), str(spec[1]))
                    el.set(qn("w:space"), "0"); el.set(qn("w:color"), spec[2])
                tb.append(el)
            tcPr.append(tb)
        set_raw_tc_borders(r0._tr.tc_lst[0], top=("single", 12, "000000"), bottom=None)
        set_raw_tc_borders(r1._tr.tc_lst[0], top=None, bottom=("single", 6, "000000"))
        set_run_fonts(clean_p(c_pos.paragraphs[0], WD_ALIGN_PARAGRAPH.LEFT, 0, 0, 1.1).add_run("Pos."), 10.5, bold=True)

        # Group headers (each group uses its own solvent: `solvent` for this study, `lit_solvent` for literature!)
        for c_idx, grp_label, grp_solv, w_sum in (
            (1, "this study", solvent, col_dxa[1] + col_dxa[2]),
            (3, "literature", lit_solvent, col_dxa[3] + col_dxa[4]),
        ):
            cell = r0.cells[c_idx]
            set_cell_width_dxa(cell, w_sum)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, 70, 50, 80, 80)
            set_cell_borders(cell, top=("single", 12, "000000"), bottom=("single", 6, "000000"))
            p = clean_p(cell.paragraphs[0], WD_ALIGN_PARAGRAPH.CENTER, 0, 0, 1.1)
            set_run_fonts(p.add_run(f"{comp_bold} in {grp_label} ("), 10.5, bold=True)
            add_solvent_runs(p, grp_solv, 10.5, bold=True)
            set_run_fonts(p.add_run(")" + (f"{lit_ref}" if grp_label == "literature" else "")), 10.5, bold=True)

        # Sub-headers row 1
        sub_hdrs = [None, "δ<sub>C</sub>, type", "δ<sub>H</sub>, mult. (<i>J</i> in Hz)",
                    "δ<sub>C</sub>, type", "δ<sub>H</sub>, mult. (<i>J</i> in Hz)"]
        for ci in range(1, 5):
            cell = r1.cells[ci]
            set_cell_width_dxa(cell, col_dxa[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, 55, 70, 80, 80)
            set_cell_borders(cell, top=("single", 6, "000000"), bottom=("single", 6, "000000"))
            add_chem_text(clean_p(cell.paragraphs[0], WD_ALIGN_PARAGRAPH.LEFT, 0, 0, 1.1), sub_hdrs[ci], 10.5, bold=True)

        last_i = len(rows_data) - 1
        for ri, rdata in enumerate(rows_data):
            row = tbl.rows[ri + 2]
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            vals = [rdata.get("pos", ""), rdata.get("dc", ""), rdata.get("dh", ""),
                    rdata.get("lit_dc", ""), rdata.get("lit_dh", "")]
            for ci, val in enumerate(vals):
                cell = row.cells[ci]
                set_cell_width_dxa(cell, col_dxa[ci])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_margins(cell, 55, 55, 80, 80)
                set_cell_borders(cell, bottom=("single", 12, "000000") if ri == last_i else None)
                p = clean_p(cell.paragraphs[0], WD_ALIGN_PARAGRAPH.LEFT, 0, 0, 1.1)
                if val:
                    add_chem_text(p, str(val), 10.5)

    # Footnote
    p_note = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.LEFT, 5, 0, 1.15)
    if mode != "new_table1" and (lit_solvent != solvent or lit_h1_mhz != h1_mhz or lit_c13_mhz != c13_mhz):
        lit_ref_fn = cfg.get("literature_ref", "[1]")
        add_chem_text(p_note, f"Recorded in this study at {h1_mhz} MHz for <sup>1</sup>H NMR and {c13_mhz} MHz for <sup>13</sup>C NMR in ", 9.0)
        add_solvent_runs(p_note, solvent, 9.0)
        add_chem_text(p_note, f"; literature data{lit_ref_fn} recorded at {lit_h1_mhz} MHz for <sup>1</sup>H NMR and {lit_c13_mhz} MHz for <sup>13</sup>C NMR in ", 9.0)
        add_solvent_runs(p_note, lit_solvent, 9.0)
    else:
        add_chem_text(p_note, f"Recorded at {h1_mhz} MHz for <sup>1</sup>H NMR and {c13_mhz} MHz for <sup>13</sup>C NMR in ", 9.0)
        add_solvent_runs(p_note, solvent, 9.0)
    extra_fn = tbl_cfg.get("footnote", "")
    set_run_fonts(p_note.add_run("."), 9.0)
    if extra_fn:
        add_chem_text(p_note, " " + extra_fn, 9.0)

    os.makedirs(os.path.dirname(os.path.abspath(out_docx_path)), exist_ok=True)
    doc.save(out_docx_path)
    audit = audit_docx_xml(out_docx_path)
    print(f"Saved {out_docx_path} (XML audit OK: {audit})")


def build_si_pdf_and_docx(cfg, out_dir):
    scratch = os.path.abspath(cfg["paths"]["scratch_dir"])
    vec_pdf_in = os.path.join(scratch, "final_with_struct_vector.pdf")
    if not os.path.isfile(vec_pdf_in):
        print("No MestReNova vector PDF found in scratch; skipping SI PDF/DOCX assembly.")
        return

    name = cfg["compound_name"]
    solvent = cfg["solvent"]
    h1_mhz = cfg.get("h1_mhz", 600)
    c13_mhz = cfg.get("c13_mhz", 150)
    pages_cfg = cfg["nmr_processing"]["pages"]
    png_dir = os.path.join(out_dir, "单张高清谱图")
    os.makedirs(png_dir, exist_ok=True)

    # Copy both structure-free & structure-embedded .mnova into self-contained output dir
    for src_fn, dst_fn in (("final_no_struct.mnova", f"{name}-格式已处理.mnova"),
                           ("final_with_struct.mnova", f"{name}-含结构式.mnova")):
        sp = os.path.join(scratch, src_fn)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(out_dir, dst_fn))

    # Trim 600-dpi PNGs
    trimmed_pngs = []
    for idx, pc in enumerate(pages_cfg):
        tp = pc["type"].replace(" ", "_")
        src_png = os.path.join(scratch, f"hi600_p{idx+1}.png")
        im = Image.open(src_png).convert("RGB")
        arr = np.asarray(im)
        ys, xs = np.where(np.any(arr < 252, axis=2))
        pad = 40
        cropped = im.crop((max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
                           min(arr.shape[1], int(xs.max()) + pad + 1), min(arr.shape[0], int(ys.max()) + pad + 1)))
        dst_png = os.path.join(png_dir, f"Figure_S{idx+1}_{tp}.png")
        cropped.save(dst_png, format="PNG", dpi=(600, 600))
        trimmed_pngs.append(dst_png)

    # Build 100% vector SI PDF
    font_reg = fitz.Font(fontfile=os.path.join(FONT_DIR, "times.ttf"))
    font_bld = fitz.Font(fontfile=os.path.join(FONT_DIR, "timesbd.ttf"))
    font_itl = fitz.Font(fontfile=os.path.join(FONT_DIR, "timesi.ttf"))
    solv_runs = SOLVENT_DB.get(solvent, {}).get("display_runs", [[solvent, False, False, False, False]])

    def make_caption_runs(idx, exp_type):
        runs = [(f"Figure S{idx+1}.", "B", 0, 1.0), (" ", "R", 0, 1.0)]
        if exp_type == "1H":
            runs += [("1", "R", -3.8, 0.68), (f"H NMR ({h1_mhz} MHz, ", "R", 0, 1.0)]
            for t, b, it, sup, sub in solv_runs:
                runs.append((t, "I" if it else "R", 2.2 if sub else (-3.8 if sup else 0), 0.68 if (sub or sup) else 1.0))
            runs += [(f") spectrum of ", "R", 0, 1.0), (name, "B", 0, 1.0), (".", "R", 0, 1.0)]
        elif exp_type == "13C":
            runs += [("13", "R", -3.8, 0.68), (f"C NMR ({c13_mhz} MHz, ", "R", 0, 1.0)]
            for t, b, it, sup, sub in solv_runs:
                runs.append((t, "I" if it else "R", 2.2 if sub else (-3.8 if sup else 0), 0.68 if (sub or sup) else 1.0))
            runs += [(f") spectrum of ", "R", 0, 1.0), (name, "B", 0, 1.0), (".", "R", 0, 1.0)]
        elif exp_type == "COSY":
            runs += [("1", "R", -3.8, 0.68), ("H\u2013", "R", 0, 1.0), ("1", "R", -3.8, 0.68),
                     ("H COSY spectrum of ", "R", 0, 1.0), (name, "B", 0, 1.0), (".", "R", 0, 1.0)]
        else:
            runs += [(f"{exp_type} spectrum of ", "R", 0, 1.0), (name, "B", 0, 1.0), (".", "R", 0, 1.0)]
        return runs

    src_vec = fitz.open(vec_pdf_in)
    out_pdf = fitz.open()
    A4_W, A4_H, MARGIN_X = 595.28, 841.89, 54.0
    CONTENT_W = A4_W - 2 * MARGIN_X

    for pno, pc in enumerate(pages_cfg):
        sp = src_vec[pno]
        pix = sp.get_pixmap(dpi=150, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        ys, xs = np.where(np.any(arr < 252, axis=2))
        sx, sy = sp.rect.width / pix.width, sp.rect.height / pix.height
        clip = fitz.Rect(max(0, xs.min() * sx - 6), max(0, ys.min() * sy - 6),
                         min(sp.rect.width, (xs.max() + 1) * sx + 6), min(sp.rect.height, (ys.max() + 1) * sy + 6))
        op = out_pdf.new_page(width=A4_W, height=A4_H)
        tw_r, tw_b, tw_i = fitz.TextWriter(op.rect), fitz.TextWriter(op.rect), fitz.TextWriter(op.rect)
        cx = MARGIN_X
        for txt, st, dy, sc in make_caption_runs(pno, pc["type"]):
            fs = 10.5 * sc
            f, tw = (font_bld, tw_b) if st == "B" else ((font_itl, tw_i) if st == "I" else (font_reg, tw_r))
            tw.append((cx, 74.0 + dy), txt, font=f, fontsize=fs)
            cx += f.text_length(txt, fontsize=fs)
        for tw in (tw_r, tw_b, tw_i):
            tw.write_text(op, color=(0, 0, 0))

        aspect = clip.height / clip.width
        disp_w = CONTENT_W
        disp_h = disp_w * aspect
        if disp_h > 650.0:
            disp_h = 650.0; disp_w = disp_h / aspect
        lx = (A4_W - disp_w) / 2.0
        op.show_pdf_page(fitz.Rect(lx, 92.0, lx + disp_w, 92.0 + disp_h), src_vec, pno, clip=clip)

        pnum = str(pno + 1)
        tw_p = fitz.TextWriter(op.rect)
        tw_p.append(((A4_W - font_reg.text_length(pnum, fontsize=10.0)) / 2.0, A4_H - 44.0), pnum, font=font_reg, fontsize=10.0)
        tw_p.write_text(op, color=(0, 0, 0))

    out_pdf_path = os.path.join(out_dir, f"{name}-SI谱图样稿.pdf")
    out_pdf.save(out_pdf_path, deflate=True, garbage=3)
    out_pdf.close()
    src_vec.close()
    print(f"Saved vector SI PDF: {out_pdf_path}")

    # Build Rule-compliant SI Word (.docx)
    doc = init_compliant_doc(2.2, 2.0, 2.0, 2.0)
    fp = clean_p(doc.sections[0].footer.paragraphs[0], WD_ALIGN_PARAGRAPH.CENTER, 0, 0)
    r_pg = fp.add_run()
    set_run_fonts(r_pg, 10.5)
    for xml_snip in (
        f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>',
        f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>',
        f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>',
        f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>',
    ):
        r_pg._r.append(parse_xml(xml_snip))

    for idx, pc in enumerate(pages_cfg):
        if idx > 0:
            p_brk = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.LEFT, 0, 0)
            p_brk.add_run()._r.append(parse_xml(f'<w:br {nsdecls("w")} w:type="page"/>'))
        p_cap = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.LEFT, 0, 8)
        set_run_fonts(p_cap.add_run(f"Figure S{idx+1}."), 10.5, bold=True)
        set_run_fonts(p_cap.add_run(" "), 10.5)
        tp = pc["type"]
        if tp == "1H":
            add_chem_text(p_cap, f"<sup>1</sup>H NMR ({h1_mhz} MHz, ", 10.5)
            add_solvent_runs(p_cap, solvent, 10.5)
            set_run_fonts(p_cap.add_run(") spectrum of "), 10.5)
        elif tp == "13C":
            add_chem_text(p_cap, f"<sup>13</sup>C NMR ({c13_mhz} MHz, ", 10.5)
            add_solvent_runs(p_cap, solvent, 10.5)
            set_run_fonts(p_cap.add_run(") spectrum of "), 10.5)
        elif tp == "COSY":
            add_chem_text(p_cap, "<sup>1</sup>H\u2013<sup>1</sup>H COSY spectrum of ", 10.5)
        else:
            set_run_fonts(p_cap.add_run(f"{tp} spectrum of "), 10.5)
        set_run_fonts(p_cap.add_run(name), 10.5, bold=True)
        set_run_fonts(p_cap.add_run("."), 10.5)

        p_img = clean_p(doc.add_paragraph(), WD_ALIGN_PARAGRAPH.CENTER, 2, 0)
        p_img.add_run().add_picture(trimmed_pngs[idx], width=Cm(16.8))

    out_si_docx = os.path.join(out_dir, f"{name}-SI谱图样稿.docx")
    doc.save(out_si_docx)
    audit = audit_docx_xml(out_si_docx)
    print(f"Saved SI DOCX: {out_si_docx} (XML audit OK: {audit})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="Path to job.json")
    ap.add_argument("--fig-dir", required=True, help="Directory containing fig_numbered_colored.png and fig_2d_corr.png")
    ap.add_argument("--out-dir", help="Delivery directory (defaults to cfg.paths.output_dir)")
    ap.add_argument("--assignment-only", action="store_true", help="Only build signal assignment DOCX (no SI PDF/mnova)")
    ap.add_argument("--table-mode", choices=["new_table1", "known_table2"], help="Override table_mode")
    ap.add_argument("--out-docx", help="Explicit output path for assignment DOCX")
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    name = cfg["compound_name"]
    out_dir = os.path.abspath(args.out_dir or cfg.get("paths", {}).get("output_dir") or ".")
    os.makedirs(out_dir, exist_ok=True)

    fig_num = os.path.join(args.fig_dir, "fig_numbered_colored.png")
    fig_2d = os.path.join(args.fig_dir, "fig_2d_corr.png")
    docx_out = args.out_docx or os.path.join(out_dir, f"{name}-信号归属.docx")
    build_assignment_docx(cfg, fig_num, fig_2d, docx_out, mode_override=args.table_mode)

    if not args.assignment_only:
        build_si_pdf_and_docx(cfg, out_dir)


if __name__ == "__main__":
    main()
