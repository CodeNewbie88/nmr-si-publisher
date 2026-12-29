#!/usr/bin/env python3
"""Lossless incremental ChemDraw (.cdxml) -> Signal-Assignment Word (.docx) sync tool.

Use this script whenever the user has manually refined arrows/structures in ChemDraw
and/or manually edited text/tables/footnotes in <Name>-信号归属.docx. It:
  1) Verifies the target .docx is not locked by Word/WPS and backs up disk originals;
  2) Optionally strips erroneous DoublePosition attributes on 3-6 membered ring double
     bonds in-place (--fix-ring-double-pos) while preserving 100% of user ChemDraw edits;
  3) Directly parses the disk .cdxml (ignoring ChemDraw compatibility <graphic SupersededBy=...>)
     and vector-renders 600-dpi Panel 3 (colored numbered) & Panel 4 (2D correlation + legend)
     PNGs plus a 220-dpi full-sheet preview, enforcing exact ring-inward double bonds,
     heteroatom secondary-bond trimming, and arrow endpoint error <= 0.10 pt;
  4) Replaces ONLY the embedded image media bytes (image1.png and optional image2.png) and
     matching wp:extent / a:ext aspect ratios inside the .docx ZIP archive — leaving every
     paragraph, table cell, footnote, and user manual Word edit byte-for-byte untouched;
  5) Runs the 6-counter Word XML hygiene check and optionally exports silent Word COM page
     PNGs via a pure-ASCII temp path + UTF-8-BOM PowerShell helper (--export-word-preview)."""
import argparse
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import fitz
import numpy as np
from PIL import Image

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT_ARIAL = fitz.Font(fontfile=os.path.join(FONT_DIR, "arial.ttf"))
FONT_ARIAL_BD = fitz.Font(fontfile=os.path.join(FONT_DIR, "arialbd.ttf"))
FONT_ARIAL_IT = fitz.Font(fontfile=os.path.join(FONT_DIR, "ariali.ttf"))
FONT_ARIAL_BI = fitz.Font(fontfile=os.path.join(FONT_DIR, "arialbi.ttf"))

DEFAULT_COLORS = {
    0: (0.0, 0.0, 0.0),
    1: (1.0, 1.0, 1.0),
    2: (1.0, 1.0, 1.0),
    3: (0.0, 0.0, 0.0),
    4: (1.0, 0.0, 0.0),
    5: (1.0, 1.0, 0.0),
    6: (0.0, 1.0, 0.0),
    7: (0.0, 1.0, 1.0),
    8: (0.0, 0.0, 1.0),
    9: (1.0, 0.0, 1.0),
}

EMU_PER_INCH = 914400
MAX_IMG_WIDTH_EMU = int(round(5.6 * EMU_PER_INCH))


def parse_xy(s):
    parts = s.strip().split()
    return (float(parts[0]), float(parts[1]))


def parse_bbox(s):
    parts = [float(x) for x in s.strip().split()]
    return (parts[0], parts[1], parts[2], parts[3])


def parse_colortable(root):
    colors = dict(DEFAULT_COLORS)
    ct = root.find("colortable")
    if ct is not None:
        idx = 2
        for c in ct.findall("color"):
            colors[idx] = (float(c.attrib.get("r", 0)), float(c.attrib.get("g", 0)), float(c.attrib.get("b", 0)))
            idx += 1
    return colors


def find_small_rings(node_ids, edges, max_size=6):
    """Detect chordless 3..max_size membered small rings on a fragment graph."""
    key_list = list(node_ids)
    order_idx = {k: i for i, k in enumerate(key_list)}
    adj = {k: [] for k in key_list}
    adj_set = {k: set() for k in key_list}
    for u, v in edges:
        if u in adj and v in adj and u != v:
            if v not in adj_set[u]:
                adj[u].append(v)
                adj_set[u].add(v)
            if u not in adj_set[v]:
                adj[v].append(u)
                adj_set[v].add(u)
    rings, seen = [], set()
    for start in key_list:
        si = order_idx[start]
        stack = [(start, [start])]
        while stack:
            curr, path = stack.pop()
            for nb in adj[curr]:
                if nb == start and len(path) >= 3:
                    key = frozenset(path)
                    if key not in seen:
                        k = len(path)
                        has_chord = False
                        for i in range(k):
                            for j in range(i + 2, k):
                                if i == 0 and j == k - 1:
                                    continue
                                if path[j] in adj_set[path[i]]:
                                    has_chord = True
                                    break
                            if has_chord:
                                break
                        if not has_chord:
                            seen.add(key)
                            rings.append(list(path))
                elif nb not in path and len(path) < max_size and order_idx[nb] > si:
                    stack.append((nb, path + [nb]))
    rings.sort(key=len)
    return rings


def bond_smallest_ring(u, v, rings):
    for r in rings:
        if u in r and v in r:
            return r
    return None


def trim_segment(p1, p2, trim1, trim2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return p1, p2
    ux, uy = dx / L, dy / L
    return (p1[0] + ux * trim1, p1[1] + uy * trim1), (p2[0] - ux * trim2, p2[1] - uy * trim2)


def fix_cdxml_ring_double_positions(cdxml_path):
    """Remove DoublePosition attribute from 3-6 membered ring Order='2' bonds in-place
    while preserving exact ChemDraw XML structure, arrows, graphics, and DOCTYPE."""
    tree = ET.parse(cdxml_path)
    root = tree.getroot()
    page = root.find("page")
    if page is None:
        return []

    bond_ids_to_clean = []
    for frag in page.findall("fragment"):
        nodes = [n.attrib["id"] for n in frag.findall("n") if "id" in n.attrib]
        bonds = frag.findall("b")
        edges = [(b.attrib.get("B"), b.attrib.get("E")) for b in bonds if "B" in b.attrib and "E" in b.attrib]
        rings = find_small_rings(nodes, edges, max_size=6)
        for b in bonds:
            if b.attrib.get("Order") == "2" and "DoublePosition" in b.attrib:
                if bond_smallest_ring(b.attrib.get("B"), b.attrib.get("E"), rings) is not None:
                    bond_ids_to_clean.append(b.attrib["id"])

    if not bond_ids_to_clean:
        return []

    raw = open(cdxml_path, "r", encoding="utf-8").read()
    cleaned = []
    for bid in bond_ids_to_clean:
        pat = re.compile(rf'(<b\b[^>]*\bid="{re.escape(bid)}"[^>]*?)\s+DoublePosition="[^"]*"([^>]*/>)')
        raw_new, cnt = pat.subn(r"\1\2", raw, count=1)
        if cnt == 0:
            # Handle DoublePosition appearing before id="..."
            pat2 = re.compile(rf'(<b\b[^>]*?)\s+DoublePosition="[^"]*"([^>]*\bid="{re.escape(bid)}"[^>]*/>)')
            raw_new, cnt = pat2.subn(r"\1\2", raw, count=1)
        if cnt > 0:
            raw = raw_new
            cleaned.append(bid)

    if cleaned:
        tmp_p = cdxml_path + ".tmp"
        with open(tmp_p, "w", encoding="utf-8") as f:
            f.write(raw)
        ET.parse(tmp_p)
        os.replace(tmp_p, cdxml_path)
    return cleaned


def _pick_font(face):
    is_bold = bool(face & 1)
    is_italic = bool(face & 2)
    if is_bold and is_italic:
        return FONT_ARIAL_BI
    if is_bold:
        return FONT_ARIAL_BD
    if is_italic:
        return FONT_ARIAL_IT
    return FONT_ARIAL


def _expand_text_runs(t_elem, colors, default_col_idx=0, default_size=10.0):
    """Expand <t> children <s> into (text, font, fontsize, color_rgb, dy_offset) runs."""
    runs = []
    t_col = int(t_elem.attrib.get("color", default_col_idx))
    for s in t_elem.findall("s"):
        txt = s.text or ""
        if not txt:
            continue
        face = int(s.attrib.get("face", 0))
        fs = float(s.attrib.get("size", default_size))
        col_idx = int(s.attrib.get("color", t_col))
        rgb = colors.get(col_idx, (0.0, 0.0, 0.0))
        fnt = _pick_font(face)
        # face & 32 -> explicit subscript; face & 64 -> explicit superscript;
        # face == 96 or 97 (32+64 [+1]) -> ChemDraw auto-formula (digits subscripted)
        is_formula = (face & 96) == 96
        is_sub = (face & 32) and not is_formula
        is_sup = (face & 64) and not is_formula
        if is_formula:
            for seg in re.split(r"(\d+)", txt):
                if not seg:
                    continue
                if seg.isdigit():
                    runs.append((seg, fnt, fs * 0.72, rgb, 2.1))
                else:
                    runs.append((seg, fnt, fs, rgb, 0.0))
        elif is_sub:
            runs.append((txt, fnt, fs * 0.72, rgb, 2.1))
        elif is_sup:
            runs.append((txt, fnt, fs * 0.72, rgb, -2.6))
        else:
            runs.append((txt, fnt, fs, rgb, 0.0))
    return runs


def _draw_text_element(page, t_elem, colors, ox, oy, atom_xy=None, default_col_idx=0):
    runs = _expand_text_runs(t_elem, colors, default_col_idx=default_col_idx)
    if not runs:
        return
    widths = [fnt.text_length(seg, fontsize=fs) for seg, fnt, fs, _, _ in runs]
    total_w = sum(widths)
    just = (
        t_elem.attrib.get("LabelJustification")
        or t_elem.attrib.get("Justification")
        or t_elem.attrib.get("CaptionJustification")
        or "Left"
    )
    if atom_xy is not None:
        ax, ay = atom_xy[0] + ox, atom_xy[1] + oy
        first_seg, first_fnt, first_fs, _, _ = runs[0]
        last_seg, last_fnt, last_fs, _, _ = runs[-1]
        if just == "Right":
            lw = last_fnt.text_length(last_seg[-1], fontsize=last_fs)
            cx = ax + lw / 2.0 - total_w
        elif just == "Center":
            cx = ax - total_w / 2.0
        else:
            fw = first_fnt.text_length(first_seg[0], fontsize=first_fs)
            cx = ax - fw / 2.0
        base_y = ay + first_fs * 0.358
    else:
        if "p" in t_elem.attrib:
            px, py = parse_xy(t_elem.attrib["p"])
            px += ox
            py += oy
            if just == "Center":
                cx = px - total_w / 2.0
            elif just == "Right":
                cx = px - total_w
            else:
                cx = px
            base_y = py
        elif "BoundingBox" in t_elem.attrib:
            x0, y0, x1, y1 = parse_bbox(t_elem.attrib["BoundingBox"])
            cx = x0 + ox
            base_y = y1 + oy - 1.5
        else:
            return

    for (seg, fnt, fs, rgb, dy), w in zip(runs, widths):
        tw = fitz.TextWriter(page.rect)
        tw.append((cx, base_y + dy), seg, font=fnt, fontsize=fs)
        tw.write_text(page, color=rgb)
        cx += w


def _draw_cdxml_arrow(page, arr_elem, colors, ox, oy):
    """Render a ChemDraw <arrow> element with exact arc geometry verification."""
    if "Tail3D" not in arr_elem.attrib or "Head3D" not in arr_elem.attrib:
        return 0.0
    tx, ty = parse_xy(arr_elem.attrib["Tail3D"])
    hx, hy = parse_xy(arr_elem.attrib["Head3D"])
    tx += ox; ty += oy; hx += ox; hy += oy
    col_idx = int(arr_elem.attrib.get("color", 0))
    rgb = colors.get(col_idx, (0.0, 0.0, 0.0))
    line_type = arr_elem.attrib.get("LineType", "")
    is_bold = "Bold" in line_type
    is_dashed = "Dashed" in line_type
    has_head = arr_elem.attrib.get("ArrowheadHead", "") not in ("", "None")
    has_tail = arr_elem.attrib.get("ArrowheadTail", "") not in ("", "None")
    lw = 2.0 if is_bold else 0.65

    ang_str = arr_elem.attrib.get("AngularSize")
    if not ang_str or abs(float(ang_str)) < 1e-3:
        # Straight arrow or bold red COSY legend bar
        sh = page.new_shape()
        sh.draw_line(fitz.Point(tx, ty), fitz.Point(hx, hy))
        sh.finish(color=rgb, width=lw, lineCap=1, dashes="[2.2 1.8] 0" if is_dashed else None)
        sh.commit()
        if has_head or has_tail:
            dx, dy = hx - tx, hy - ty
            L = math.hypot(dx, dy)
            if L > 1e-6:
                ux, uy = dx / L, dy / L
                nx, ny = -uy, ux
                hlen, hw = 3.2, 1.15
                def _straight_head(px, py, sx, sy):
                    bx, by = px - hlen * sx, py - hlen * sy
                    ix, iy = px - hlen * 0.75 * sx, py - hlen * 0.75 * sy
                    shh = page.new_shape()
                    shh.draw_polyline([
                        fitz.Point(px, py),
                        fitz.Point(bx + hw * nx, by + hw * ny),
                        fitz.Point(ix, iy),
                        fitz.Point(bx - hw * nx, by - hw * ny),
                    ])
                    shh.finish(color=rgb, fill=rgb, width=0.05, closePath=True)
                    shh.commit()
                if has_head:
                    _straight_head(hx, hy, ux, uy)
                if has_tail:
                    _straight_head(tx, ty, -ux, -uy)
        return 0.0

    ang_deg = float(ang_str)
    if "Center3D" in arr_elem.attrib:
        cx, cy = parse_xy(arr_elem.attrib["Center3D"])
        cx += ox; cy += oy
        R_arc = math.hypot(tx - cx, ty - cy)
    else:
        mx, my = (tx + hx) / 2.0, (ty + hy) / 2.0
        dx, dy = hx - tx, hy - ty
        L = math.hypot(dx, dy)
        abs_rad = math.radians(abs(ang_deg))
        R_arc = (L / 2.0) / math.sin(abs_rad / 2.0)
        d = (L / 2.0) / math.tan(abs_rad / 2.0)
        nx, ny = -dy / L, dx / L
        sign = 1.0 if ang_deg < 0 else -1.0
        cx, cy = mx + sign * d * nx, my + sign * d * ny

    th0 = math.atan2(ty - cy, tx - cx)
    sweep = math.radians(-ang_deg)
    end_x = cx + R_arc * math.cos(th0 + sweep)
    end_y = cy + R_arc * math.sin(th0 + sweep)
    head_err = math.hypot(end_x - hx, end_y - hy)

    # Fallback if ChemDraw flipped AngularSize sign on an edited arrow
    if head_err > 0.15:
        alt_sweep = math.radians(ang_deg)
        alt_err = math.hypot((cx + R_arc * math.cos(th0 + alt_sweep)) - hx,
                             (cy + R_arc * math.sin(th0 + alt_sweep)) - hy)
        if alt_err < head_err:
            sweep = alt_sweep
            head_err = alt_err

    head_len = 3.2
    head_half_w = 1.15
    d_ang = (head_len * 0.72) / max(R_arc, 1e-6)
    start_a = th0 + (math.copysign(d_ang, sweep) if has_tail else 0.0)
    end_a = th0 + sweep - (math.copysign(d_ang, sweep) if has_head else 0.0)
    eff_sweep = end_a - start_a
    steps = max(28, int(abs(math.degrees(eff_sweep)) / 2.0))
    pts = [
        fitz.Point(cx + R_arc * math.cos(start_a + eff_sweep * i / steps),
                   cy + R_arc * math.sin(start_a + eff_sweep * i / steps))
        for i in range(steps + 1)
    ]
    sh1 = page.new_shape()
    sh1.draw_polyline(pts)
    sh1.finish(color=rgb, fill=None, width=lw, lineCap=1, lineJoin=1,
               closePath=False, dashes="[2.2 1.8] 0" if is_dashed else None)
    sh1.commit()

    def _draw_arc_head(px, py, angle_at_tip, direction_sign):
        tan_x = -direction_sign * math.sin(angle_at_tip)
        tan_y = direction_sign * math.cos(angle_at_tip)
        nrm_x, nrm_y = -tan_y, tan_x
        bx, by = px - head_len * tan_x, py - head_len * tan_y
        ix, iy = px - head_len * 0.75 * tan_x, py - head_len * 0.75 * tan_y
        sh2 = page.new_shape()
        sh2.draw_polyline([
            fitz.Point(px, py),
            fitz.Point(bx + head_half_w * nrm_x, by + head_half_w * nrm_y),
            fitz.Point(ix, iy),
            fitz.Point(bx - head_half_w * nrm_x, by - head_half_w * nrm_y),
        ])
        sh2.finish(color=rgb, fill=rgb, width=0.05, closePath=True)
        sh2.commit()

    sgn = 1.0 if sweep > 0 else -1.0
    if has_head:
        _draw_arc_head(hx, hy, th0 + sweep, sgn)
    if has_tail:
        _draw_arc_head(tx, ty, th0, -sgn)
    return head_err


def _draw_cdxml_fragment(page, frag, colors, ox, oy):
    """Render a <fragment> with exact ring-inward double bonds and heteroatom dual-line trimming."""
    nodes = {}
    for n in frag.findall("n"):
        if "id" not in n.attrib or "p" not in n.attrib:
            continue
        nid = n.attrib["id"]
        xy = parse_xy(n.attrib["p"])
        t_el = n.find("t")
        has_label = (t_el is not None) or (int(n.attrib.get("Element", 6)) != 6)
        nodes[nid] = {
            "xy": xy,
            "elem": int(n.attrib.get("Element", 6)),
            "color": int(n.attrib.get("color", 0)),
            "t": t_el,
            "has_label": has_label,
        }

    bonds = frag.findall("b")
    edges = [(b.attrib.get("B"), b.attrib.get("E")) for b in bonds if "B" in b.attrib and "E" in b.attrib]
    rings = find_small_rings(list(nodes.keys()), edges, max_size=6)

    # Estimate local panel scale from median bond length (14.40 pt baseline)
    blens = [
        math.hypot(nodes[u]["xy"][0] - nodes[v]["xy"][0], nodes[u]["xy"][1] - nodes[v]["xy"][1])
        for u, v in edges if u in nodes and v in nodes
    ]
    med_len = float(np.median(blens)) if blens else 14.40
    local_scale = med_len / 14.40

    def draw_single_bond(b_el, is_bold_pass):
        u, v = b_el.attrib.get("B"), b_el.attrib.get("E")
        if u not in nodes or v not in nodes:
            return
        n1, n2 = nodes[u], nodes[v]
        p1 = (n1["xy"][0] + ox, n1["xy"][1] + oy)
        p2 = (n2["xy"][0] + ox, n2["xy"][1] + oy)
        has_h1, has_h2 = n1["has_label"], n2["has_label"]
        t1 = 5.6 if has_h1 else 0.0
        t2 = 5.6 if has_h2 else 0.0
        q1, q2 = trim_segment(p1, p2, t1, t2)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        if L < 1e-6:
            return
        nx, ny = -dy / L, dx / L
        sep = (L * 0.17) if abs(local_scale - 1.0) > 0.08 else (14.40 * 0.18)

        order = int(b_el.attrib.get("Order", 1))
        disp = b_el.attrib.get("Display", "")
        col_idx = int(b_el.attrib.get("color", 0))
        rgb = colors.get(col_idx, (0.0, 0.0, 0.0))
        is_bold = (disp == "Bold")
        if is_bold != is_bold_pass:
            return

        if disp in ("WedgeBegin", "WedgeEnd"):
            a_pt, b_pt = (q1, q2) if disp == "WedgeBegin" else (q2, q1)
            hw = 2.0
            sh = page.new_shape()
            sh.draw_polyline([
                fitz.Point(*a_pt),
                fitz.Point(b_pt[0] + nx * hw, b_pt[1] + ny * hw),
                fitz.Point(b_pt[0] - nx * hw, b_pt[1] - ny * hw),
            ])
            sh.finish(color=rgb, fill=rgb, width=0.2, closePath=True)
            sh.commit()
            return

        if disp in ("WedgedHashBegin", "WedgedHashEnd"):
            a_pt, b_pt = (q1, q2) if disp == "WedgedHashBegin" else (q2, q1)
            n_hash = max(5, int(round(L / 2.5)))
            for i in range(1, n_hash + 1):
                f = i / n_hash
                hw = 2.0 * f
                mx = a_pt[0] + (b_pt[0] - a_pt[0]) * f
                my = a_pt[1] + (b_pt[1] - a_pt[1]) * f
                sh = page.new_shape()
                sh.draw_line(fitz.Point(mx + nx * hw, my + ny * hw), fitz.Point(mx - nx * hw, my - ny * hw))
                sh.finish(color=rgb, width=0.60, lineCap=1)
                sh.commit()
            return

        if is_bold:
            shc = page.new_shape()
            shc.draw_line(fitz.Point(*q1), fitz.Point(*q2))
            shc.finish(color=rgb, width=2.0, lineCap=1, lineJoin=1)
            shc.commit()
            if order == 2:
                r = bond_smallest_ring(u, v, rings)
                if r is not None:
                    rcx = sum(nodes[k]["xy"][0] + ox for k in r) / len(r)
                    rcy = sum(nodes[k]["xy"][1] + oy for k in r) / len(r)
                    sgn = 1.0 if (dx * (rcy - p1[1]) - dy * (rcx - p1[0])) > 0.0 else -1.0
                else:
                    dpos = b_el.attrib.get("DoublePosition", "Left")
                    # ChemDraw Cartesian convention: Left -> +n_screen, Right -> -n_screen
                    sgn = -1.0 if dpos == "Right" else 1.0
                st1 = max(t1 + 0.6, 2.2 * local_scale) if has_h1 else (2.2 * local_scale)
                st2 = max(t2 + 0.6, 2.2 * local_scale) if has_h2 else (2.2 * local_scale)
                s1, s2 = trim_segment(p1, p2, st1, st2)
                shp = page.new_shape()
                shp.draw_line(fitz.Point(s1[0] + sgn * nx * sep, s1[1] + sgn * ny * sep),
                              fitz.Point(s2[0] + sgn * nx * sep, s2[1] + sgn * ny * sep))
                shp.finish(color=(0.0, 0.0, 0.0), width=0.65, lineCap=1)
                shp.commit()
            return

        sh = page.new_shape()
        if order == 1:
            sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
        elif order == 2:
            r = bond_smallest_ring(u, v, rings)
            dpos = b_el.attrib.get("DoublePosition", "")
            if r is None and dpos in ("", "Center"):
                half = sep / 2.0
                sh.draw_line(fitz.Point(q1[0] + nx * half, q1[1] + ny * half),
                             fitz.Point(q2[0] + nx * half, q2[1] + ny * half))
                sh.draw_line(fitz.Point(q1[0] - nx * half, q1[1] - ny * half),
                             fitz.Point(q2[0] - nx * half, q2[1] - ny * half))
            else:
                if r is not None:
                    rcx = sum(nodes[k]["xy"][0] + ox for k in r) / len(r)
                    rcy = sum(nodes[k]["xy"][1] + oy for k in r) / len(r)
                    sgn = 1.0 if (dx * (rcy - p1[1]) - dy * (rcx - p1[0])) > 0.0 else -1.0
                else:
                    # ChemDraw Cartesian convention for non-ring explicit Left/Right
                    sgn = -1.0 if dpos == "Right" else 1.0
                sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
                st1 = max(t1 + 0.6, 2.0 * local_scale) if has_h1 else (2.0 * local_scale)
                st2 = max(t2 + 0.6, 2.0 * local_scale) if has_h2 else (2.0 * local_scale)
                s1, s2 = trim_segment(p1, p2, st1, st2)
                sh.draw_line(fitz.Point(s1[0] + sgn * nx * sep, s1[1] + sgn * ny * sep),
                             fitz.Point(s2[0] + sgn * nx * sep, s2[1] + sgn * ny * sep))
        elif order == 3:
            sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
            sh.draw_line(fitz.Point(q1[0] + nx * sep, q1[1] + ny * sep),
                         fitz.Point(q2[0] + nx * sep, q2[1] + ny * sep))
            sh.draw_line(fitz.Point(q1[0] - nx * sep, q1[1] - ny * sep),
                         fitz.Point(q2[0] - nx * sep, q2[1] - ny * sep))
        sh.finish(color=rgb, width=0.65, lineCap=1)
        sh.commit()

    for b_el in bonds:
        draw_single_bond(b_el, is_bold_pass=False)
    for b_el in bonds:
        draw_single_bond(b_el, is_bold_pass=True)

    for nd in nodes.values():
        if nd["t"] is not None:
            _draw_text_element(page, nd["t"], colors, ox, oy, atom_xy=nd["xy"], default_col_idx=nd["color"])


def _elem_center(el):
    if "BoundingBox" in el.attrib:
        x0, y0, x1, y1 = parse_bbox(el.attrib["BoundingBox"])
        return (0.5 * (x0 + x1), 0.5 * (y0 + y1))
    if "Tail3D" in el.attrib and "Head3D" in el.attrib:
        tx, ty = parse_xy(el.attrib["Tail3D"])
        hx, hy = parse_xy(el.attrib["Head3D"])
        return (0.5 * (tx + hx), 0.5 * (ty + hy))
    if "p" in el.attrib:
        return parse_xy(el.attrib["p"])
    return None


def _elem_bbox(el):
    if el.tag == "fragment":
        pts = [parse_xy(n.attrib["p"]) for n in el.findall("n") if "p" in n.attrib]
        if pts:
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            return (min(xs) - 12.0, min(ys) - 12.0, max(xs) + 14.0, max(ys) + 12.0)
    if "BoundingBox" in el.attrib:
        return parse_bbox(el.attrib["BoundingBox"])
    if "Tail3D" in el.attrib and "Head3D" in el.attrib:
        tx, ty = parse_xy(el.attrib["Tail3D"])
        hx, hy = parse_xy(el.attrib["Head3D"])
        return (min(tx, hx) - 4, min(ty, hy) - 4, max(tx, hx) + 4, max(ty, hy) + 4)
    if "p" in el.attrib:
        px, py = parse_xy(el.attrib["p"])
        return (px - 6, py - 8, px + 14, py + 4)
    return None


def _point_to_bbox_dist(px, py, bb):
    dx = max(bb[0] - px, 0.0, px - bb[2])
    dy = max(bb[1] - py, 0.0, py - bb[3])
    return math.hypot(dx, dy)


def auto_crop_png(src_path, dst_path, pad=24, dpi=600):
    im = Image.open(src_path).convert("RGB")
    arr = np.asarray(im)
    ys, xs = np.where(np.any(arr < 252, axis=2))
    if len(ys) == 0:
        im.save(dst_path, format="PNG", dpi=(dpi, dpi))
        return im.size
    cropped = im.crop((max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
                       min(im.width, int(xs.max()) + pad + 1), min(im.height, int(ys.max()) + pad + 1)))
    cropped.save(dst_path, format="PNG", dpi=(dpi, dpi))
    return cropped.size


def render_panels_from_cdxml(cdxml_path, out_dir):
    """Parse a disk .cdxml directly and render:
      - fig_numbered_colored.png (600 dpi, Panel 3)
      - fig_2d_corr.png (600 dpi, Panel 4 + COSY/HMBC/NOESY legend)
      - preview_cdxml_5panel.png (220 dpi, full sheet overview)."""
    os.makedirs(out_dir, exist_ok=True)
    tree = ET.parse(cdxml_path)
    root = tree.getroot()
    colors = parse_colortable(root)
    page = root.find("page")
    if page is None:
        raise RuntimeError(f"No <page> element found in {cdxml_path}")

    frags = page.findall("fragment")
    if not frags:
        raise RuntimeError(f"No <fragment> elements found in {cdxml_path}")

    # Strictly ignore ChemDraw compatibility <graphic SupersededBy="..."> duplicates!
    top_texts = page.findall("t")
    top_arrows = page.findall("arrow")
    frag_bboxes = [_elem_bbox(fr) for fr in frags]

    # Assign each top-level <t> and <arrow> to its nearest fragment
    frag_texts = [[] for _ in frags]
    frag_arrows = [[] for _ in frags]
    for t_el in top_texts:
        c = _elem_center(t_el)
        if c is None:
            continue
        best_i = min(range(len(frags)), key=lambda i: _point_to_bbox_dist(c[0], c[1], frag_bboxes[i]))
        frag_texts[best_i].append(t_el)
    for a_el in top_arrows:
        c = _elem_center(a_el)
        if c is None:
            continue
        best_i = min(range(len(frags)), key=lambda i: _point_to_bbox_dist(c[0], c[1], frag_bboxes[i]))
        frag_arrows[best_i].append(a_el)

    # Identify Panel 4 (2D correlation diagram: has bold colored bonds or curved arrows)
    p4_idx = None
    for i, fr in enumerate(frags):
        has_bold_b = any(b.attrib.get("Display") == "Bold" for b in fr.findall("b"))
        has_curved_a = any("AngularSize" in a.attrib for a in frag_arrows[i])
        if has_bold_b or has_curved_a:
            p4_idx = i
            break
    if p4_idx is None and len(frags) >= 4:
        p4_idx = 3

    # Identify Panel 3 (colored numbered: has non-black heteroatom color in <n> or <s>, distinct from p4)
    p3_idx = None
    for i, fr in enumerate(frags):
        if i == p4_idx:
            continue
        has_colored_het = any(
            int(n.attrib.get("color", 0)) not in (0, 3)
            or any(int(s.attrib.get("color", 0)) not in (0, 3) for s in n.findall(".//s"))
            for n in fr.findall("n")
        )
        if has_colored_het:
            p3_idx = i
            break
    if p3_idx is None:
        p3_idx = 2 if len(frags) >= 3 else 0

    def render_single_panel(idx, dst_png, dpi=600):
        bbs = [frag_bboxes[idx]]
        for el in frag_texts[idx] + frag_arrows[idx]:
            bb = _elem_bbox(el)
            if bb:
                bbs.append(bb)
        min_x = min(b[0] for b in bbs) - 24.0
        min_y = min(b[1] for b in bbs) - 24.0
        max_x = max(b[2] for b in bbs) + 28.0
        max_y = max(b[3] for b in bbs) + 24.0
        w, h = max(80.0, max_x - min_x), max(80.0, max_y - min_y)
        ox, oy = -min_x, -min_y

        doc = fitz.open()
        pg = doc.new_page(width=w, height=h)
        _draw_cdxml_fragment(pg, frags[idx], colors, ox, oy)
        for t_el in frag_texts[idx]:
            _draw_text_element(pg, t_el, colors, ox, oy)
        max_err = 0.0
        for a_el in frag_arrows[idx]:
            err = _draw_cdxml_arrow(pg, a_el, colors, ox, oy)
            if err > max_err:
                max_err = err
        raw_p = dst_png + ".raw.png"
        pg.get_pixmap(dpi=dpi, alpha=False).save(raw_p)
        doc.close()
        sz = auto_crop_png(raw_p, dst_png, pad=24, dpi=dpi)
        os.remove(raw_p)
        return sz, max_err

    fig3_path = os.path.join(out_dir, "fig_numbered_colored.png")
    sz3, err3 = render_single_panel(p3_idx, fig3_path, dpi=600)

    fig4_path = None
    sz4, err4 = None, 0.0
    if p4_idx is not None:
        fig4_path = os.path.join(out_dir, "fig_2d_corr.png")
        sz4, err4 = render_single_panel(p4_idx, fig4_path, dpi=600)

    # Full-sheet 220-dpi overview preview
    all_bbs = [b for b in frag_bboxes if b]
    for el in top_texts + top_arrows:
        bb = _elem_bbox(el)
        if bb:
            all_bbs.append(bb)
    s_min_x = min(b[0] for b in all_bbs) - 24.0
    s_min_y = min(b[1] for b in all_bbs) - 24.0
    s_max_x = max(b[2] for b in all_bbs) + 28.0
    s_max_y = max(b[3] for b in all_bbs) + 24.0
    sw, sh = max(200.0, s_max_x - s_min_x), max(200.0, s_max_y - s_min_y)
    doc_all = fitz.open()
    pg_all = doc_all.new_page(width=sw, height=sh)
    for fr in frags:
        _draw_cdxml_fragment(pg_all, fr, colors, -s_min_x, -s_min_y)
    for t_el in top_texts:
        _draw_text_element(pg_all, t_el, colors, -s_min_x, -s_min_y)
    for a_el in top_arrows:
        _draw_cdxml_arrow(pg_all, a_el, colors, -s_min_x, -s_min_y)
    prev_path = os.path.join(out_dir, "preview_cdxml_5panel.png")
    pg_all.get_pixmap(dpi=220, alpha=False).save(prev_path)
    doc_all.close()

    return {
        "panel3_index": p3_idx,
        "panel4_index": p4_idx,
        "fig_numbered_colored": fig3_path,
        "fig_numbered_colored_size": list(sz3),
        "fig_2d_corr": fig4_path,
        "fig_2d_corr_size": list(sz4) if sz4 else None,
        "preview_5panel": prev_path,
        "max_arrow_head_err_pt": round(max(err3, err4), 4),
    }


def check_docx_unlocked(docx_path):
    lock_file = os.path.join(os.path.dirname(docx_path), "~$" + os.path.basename(docx_path))
    if os.path.exists(lock_file):
        return False, f"Word lock file detected: {lock_file}. Please save and close the document in Word/WPS first."
    try:
        with open(docx_path, "r+b"):
            pass
    except OSError as exc:
        return False, f"File is currently locked/open ({exc}). Please save and close {docx_path} first."
    return True, "OK"


def audit_docx_xml_hygiene(docx_path):
    with zipfile.ZipFile(docx_path, "r") as z:
        xml = z.read("word/document.xml").decode("utf-8")
    return {
        "soft_br": len(re.findall(r'<w:br(?![^>]*w:type="page")[^>]*/>', xml)),
        "keepNext": len(re.findall(r'<w:keepNext(?![^>]*w:val="0")[^>]*/?>', xml)),
        "keepLines": len(re.findall(r'<w:keepLines(?![^>]*w:val="0")[^>]*/?>', xml)),
        "pageBreakBefore": len(re.findall(r'<w:pageBreakBefore(?![^>]*w:val="0")[^>]*/?>', xml)),
        "suppressLineNumbers": len(re.findall(r'<w:suppressLineNumbers(?![^>]*w:val="0")[^>]*/?>', xml)),
        "outlineLvl": len(re.findall(r'<w:outlineLvl', xml)),
    }


def replace_docx_images_lossless(docx_path, new_img1_path, new_img2_path=None):
    """In-place ZIP replacement of embedded PNG media + matching wp:extent/a:ext aspect ratio.
    Leaves all paragraphs, tables, footnotes, styles, and manual Word edits byte-for-byte untouched."""
    with zipfile.ZipFile(docx_path, "r") as zin:
        rels_xml = zin.read("word/_rels/document.xml.rels").decode("utf-8")
        doc_xml = zin.read("word/document.xml").decode("utf-8")
        names = zin.namelist()

    # Map rId -> target media path
    rid_to_target = {}
    for m in re.finditer(r'<Relationship\b[^>]*\bId="(rId\d+)"[^>]*\bTarget="([^"]+)"', rels_xml):
        rid_to_target[m.group(1)] = m.group(2)
    for m in re.finditer(r'<Relationship\b[^>]*\bTarget="([^"]+)"[^>]*\bId="(rId\d+)"', rels_xml):
        rid_to_target[m.group(2)] = m.group(1)

    # Locate drawing blocks in document order
    drawing_pat = re.compile(r'<w:drawing\b.*?</w:drawing>', re.S)
    drawings = list(drawing_pat.finditer(doc_xml))
    if not drawings:
        raise RuntimeError(f"No <w:drawing> embedded images found in {docx_path}")

    img_inputs = [new_img1_path]
    if new_img2_path and os.path.isfile(new_img2_path) and len(drawings) >= 2:
        img_inputs.append(new_img2_path)

    media_replacements = {}
    updated_info = []
    out_chunks = []
    last_pos = 0

    for idx, m_draw in enumerate(drawings):
        out_chunks.append(doc_xml[last_pos:m_draw.start()])
        blk = m_draw.group(0)
        if idx < len(img_inputs):
            m_blip = re.search(r'r:embed="(rId\d+)"', blk)
            if m_blip:
                rid = m_blip.group(1)
                target = rid_to_target.get(rid, "")
                zip_member = "word/" + target.lstrip("/")
                if zip_member in names:
                    new_p = img_inputs[idx]
                    nw, nh = Image.open(new_p).size
                    media_replacements[zip_member] = open(new_p, "rb").read()
                    # Preserve original display height cy, adjust cx to exact new aspect ratio, cap cx <= 5.6 in
                    m_ext = re.search(r'<wp:extent\b[^>]*\bcx="(\d+)"[^>]*\bcy="(\d+)"', blk)
                    if m_ext:
                        old_cx, old_cy = int(m_ext.group(1)), int(m_ext.group(2))
                        new_cy = old_cy
                        new_cx = int(round(new_cy * (nw / nh)))
                        if new_cx > MAX_IMG_WIDTH_EMU:
                            scale_down = MAX_IMG_WIDTH_EMU / new_cx
                            new_cx = MAX_IMG_WIDTH_EMU
                            new_cy = int(round(new_cy * scale_down))
                        blk = re.sub(
                            r'(<wp:extent\b[^>]*\bcx=")\d+("[^>]*\bcy=")\d+(")',
                            rf'\g<1>{new_cx}\g<2>{new_cy}\g<3>',
                            blk,
                            count=1,
                        )
                        blk = re.sub(
                            r'(<a:ext\b[^>]*\bcx=")\d+("[^>]*\bcy=")\d+(")',
                            rf'\g<1>{new_cx}\g<2>{new_cy}\g<3>',
                            blk,
                        )
                        updated_info.append({
                            "slot": idx + 1, "media": zip_member, "px": [nw, nh],
                            "old_emu": [old_cx, old_cy], "new_emu": [new_cx, new_cy],
                        })
        out_chunks.append(blk)
        last_pos = m_draw.end()
    out_chunks.append(doc_xml[last_pos:])
    new_doc_xml = "".join(out_chunks)

    tmp_docx = docx_path + ".sync.tmp"
    with zipfile.ZipFile(docx_path, "r") as zin, zipfile.ZipFile(tmp_docx, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename == "word/document.xml":
                zout.writestr(item, new_doc_xml.encode("utf-8"))
            elif item.filename in media_replacements:
                zout.writestr(item, media_replacements[item.filename])
            else:
                zout.writestr(item, zin.read(item.filename))
    os.replace(tmp_docx, docx_path)
    return updated_info


def export_word_preview_pngs(docx_path, out_dir):
    """Silently export Word pages via Word COM using a pure-ASCII temp path + UTF-8-BOM .ps1
    so Windows PowerShell 5.1 never mangles Chinese filenames."""
    os.makedirs(out_dir, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="nmr_word_prev_")
    ascii_docx = os.path.join(tmp_dir, "doc_preview.docx")
    ascii_pdf = os.path.join(tmp_dir, "doc_preview.pdf")
    ps1_path = os.path.join(tmp_dir, "export_pdf.ps1")
    pngs = []
    try:
        shutil.copy2(docx_path, ascii_docx)
        ps_body = (
            f'$word = New-Object -ComObject Word.Application\n'
            f'$word.Visible = $false\n'
            f'$word.DisplayAlerts = 0\n'
            f'try {{\n'
            f'  $doc = $word.Documents.Open("{ascii_docx}", $false, $true)\n'
            f'  $doc.ExportAsFixedFormat("{ascii_pdf}", 17)\n'
            f'  $doc.Close($false)\n'
            f'}} finally {{\n'
            f'  $word.Quit()\n'
            f'}}\n'
        )
        # UTF-8 with BOM is mandatory for Windows PowerShell 5.1 script safety
        with open(ps1_path, "w", encoding="utf-8-sig") as f:
            f.write(ps_body)
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1_path],
            capture_output=True, text=True, timeout=60,
        )
        if r.returncode != 0 or not os.path.isfile(ascii_pdf):
            return {"ok": False, "error": (r.stderr or r.stdout).strip(), "pngs": []}
        pdf = fitz.open(ascii_pdf)
        stem = os.path.splitext(os.path.basename(docx_path))[0]
        for i in range(len(pdf)):
            out_p = os.path.join(out_dir, f"word_preview_{stem}_p{i+1}.png")
            pdf[i].get_pixmap(dpi=200, alpha=False).save(out_p)
            pngs.append(out_p)
        pdf.close()
        return {"ok": True, "pngs": pngs}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def sync_pair(cdxml_path, docx_path, backup_dir, preview_dir, fix_ring_dbl=False, export_word_prev=False, dry_run=False):
    ok_lock, lock_msg = check_docx_unlocked(docx_path)
    if not ok_lock:
        return {"ok": False, "cdxml": cdxml_path, "docx": docx_path, "error": lock_msg, "locked": True}

    os.makedirs(backup_dir, exist_ok=True)
    os.makedirs(preview_dir, exist_ok=True)
    shutil.copy2(cdxml_path, os.path.join(backup_dir, os.path.basename(cdxml_path)))
    shutil.copy2(docx_path, os.path.join(backup_dir, os.path.basename(docx_path)))

    cleaned_bonds = []
    if fix_ring_dbl and not dry_run:
        cleaned_bonds = fix_cdxml_ring_double_positions(cdxml_path)

    render_res = render_panels_from_cdxml(cdxml_path, preview_dir)
    if render_res["max_arrow_head_err_pt"] > 0.10:
        return {
            "ok": False,
            "cdxml": cdxml_path,
            "docx": docx_path,
            "error": f"Curved arrow head geometry error {render_res['max_arrow_head_err_pt']} pt > 0.10 pt; aborting Word sync.",
            "render": render_res,
        }

    replaced = []
    hygiene = {}
    word_prev = None
    if not dry_run:
        replaced = replace_docx_images_lossless(
            docx_path,
            render_res["fig_numbered_colored"],
            render_res.get("fig_2d_corr"),
        )
        hygiene = audit_docx_xml_hygiene(docx_path)
        if any(v != 0 for v in hygiene.values()):
            return {
                "ok": False,
                "cdxml": cdxml_path,
                "docx": docx_path,
                "error": f"Word XML hygiene check failed after sync: {hygiene}",
                "hygiene": hygiene,
            }
        if export_word_prev:
            word_prev = export_word_preview_pngs(docx_path, preview_dir)

    return {
        "ok": True,
        "cdxml": cdxml_path,
        "docx": docx_path,
        "backup_dir": backup_dir,
        "fixed_ring_double_bonds": cleaned_bonds,
        "render": render_res,
        "replaced_media": replaced,
        "docx_xml_hygiene": hygiene,
        "word_preview": word_prev,
    }


def discover_pairs(root_dir):
    pairs = []
    for cur, _, files in os.walk(root_dir):
        cdxmls = [f for f in files if f.lower().endswith(".cdxml")]
        docxs = [f for f in files if f.lower().endswith(".docx") and "信号归属" in f and not f.startswith("~$")]
        if len(cdxmls) == 1 and len(docxs) >= 1:
            pairs.append((os.path.join(cur, cdxmls[0]), os.path.join(cur, sorted(docxs)[0])))
    return pairs


def main():
    ap = argparse.ArgumentParser(description="Lossless incremental sync from edited .cdxml to signal-assignment .docx")
    ap.add_argument("--cdxml", help="Path to single compound .cdxml")
    ap.add_argument("--docx", help="Path to matching single compound *-信号归属.docx")
    ap.add_argument("--root-dir", help="Batch mode: scan subdirectories for .cdxml + *-信号归属.docx pairs")
    ap.add_argument("--backup-dir", help="Directory to store pre-modification backups (defaults to system temp)")
    ap.add_argument("--preview-dir", help="Directory to save 600-dpi PNGs & previews (defaults to system temp)")
    ap.add_argument("--fix-ring-double-pos", action="store_true", help="Strip erroneous DoublePosition attrs on 3-6 ring double bonds in-place")
    ap.add_argument("--export-word-preview", action="store_true", help="Silently export Word page PNG previews via Word COM")
    ap.add_argument("--dry-run", action="store_true", help="Render & verify arrow accuracy without modifying disk .cdxml/.docx")
    args = ap.parse_args()

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base_bkp = args.backup_dir or os.path.join(tempfile.gettempdir(), "nmr_si_sync_backup", ts)
    base_prev = args.preview_dir or os.path.join(tempfile.gettempdir(), "nmr_si_sync_preview", ts)

    pairs = []
    if args.cdxml and args.docx:
        pairs.append((os.path.abspath(args.cdxml), os.path.abspath(args.docx)))
    elif args.root_dir:
        pairs = discover_pairs(os.path.abspath(args.root_dir))
    else:
        ap.error("Provide either (--cdxml AND --docx) or --root-dir.")

    results = []
    any_locked = False
    all_ok = True
    for idx, (cp, dp) in enumerate(pairs):
        tag = os.path.splitext(os.path.basename(cp))[0] if len(pairs) > 1 else ""
        bdir = os.path.join(base_bkp, tag) if tag else base_bkp
        pdir = os.path.join(base_prev, tag) if tag else base_prev
        res = sync_pair(
            cp, dp, bdir, pdir,
            fix_ring_dbl=args.fix_ring_double_pos,
            export_word_prev=args.export_word_preview,
            dry_run=args.dry_run,
        )
        results.append(res)
        if not res["ok"]:
            all_ok = False
            if res.get("locked"):
                any_locked = True

    print(json.dumps({"ok": all_ok, "count": len(results), "results": results}, ensure_ascii=False, indent=2))
    sys.exit(2 if any_locked else (0 if all_ok else 1))


if __name__ == "__main__":
    main()
