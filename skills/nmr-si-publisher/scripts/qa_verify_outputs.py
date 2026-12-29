#!/usr/bin/env python3
"""Stage 5: Automated dual-layer QA verifier.
1) Checks delivery directory cleanliness (single .cdxml, zero .cdx, non-empty deliverables)
2) Verifies original input files SHA-256 unchanged
3) Audits Word XML compliance on all .docx files
4) Validates .cdxml XML well-formedness & Panel 4 geometric arrow collision gate
5) Audits 600-dpi 2D PNG trimmed pixel dimensions for strong-peak clipping anomalies
   (flags any 2D spectrum >25 px wider/taller than sibling 2D spectra on the same canvas)
6) Audits SI PDF font sizes (peaks/integrals/axes), 1D solvent-label vector/text clearance
   (blocking any hit within 2.5 pt), and 1D horizontal axis edge tick anti-clipping, and renders:
   - Per-page 180-dpi full previews
   - Dedicated 250-dpi zoomed 1H baseline/integral strip (qa_1h_integrals_zoom.png)
   - Dedicated 300-dpi zoomed 1D solvent-label close-ups (qa_p<N>_solvent_zoom.png)
   - Dedicated 250-dpi zoomed 2D top & left external trace strips (qa_p<N>_2d_top_trace.png,
     qa_p<N>_2d_left_trace.png) for mandatory visual verification of zero flat-top clipping,
     weak-multiplet visibility, and widened-trace structure clearance."""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import fitz
import numpy as np
from PIL import Image

SOLVENT_LABEL_RE = re.compile(
    r"(DMSO|CDCl|CD3OD|CD3CN|CD2Cl2|C6D6|D2O|MeOD|Acetone|Pyridine|Toluene|THF|DMF)",
    re.I,
)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_docx(path):
    with zipfile.ZipFile(path, "r") as z:
        xml = z.read("word/document.xml").decode("utf-8")
    return {
        "soft_br": len(re.findall(r'<w:br(?![^>]*w:type="page")[^>]*/>', xml)),
        "keepNext": len(re.findall(r'<w:keepNext(?![^>]*w:val="0")[^>]*/?>', xml)),
        "keepLines": len(re.findall(r'<w:keepLines(?![^>]*w:val="0")[^>]*/?>', xml)),
        "pageBreakBefore": len(re.findall(r'<w:pageBreakBefore(?![^>]*w:val="0")[^>]*/?>', xml)),
        "suppressLineNumbers": len(re.findall(r'<w:suppressLineNumbers(?![^>]*w:val="0")[^>]*/?>', xml)),
        "outlineLvl": len(re.findall(r'<w:outlineLvl', xml)),
    }


def audit_2d_png_dimensions(ddir, allow_plan_b=False, tol_px=25):
    """Detect 2D external-trace peak overflow/clipping via trimmed 600-dpi PNG pixel dimensions."""
    png_dir = os.path.join(ddir, "单张高清谱图")
    if not os.path.isdir(png_dir):
        return {}, []
    two_d_keys = ("COSY", "HSQC", "HMBC", "NOESY", "ROESY")
    dims = {}
    for fn in sorted(os.listdir(png_dir)):
        if fn.lower().endswith(".png") and any(k in fn.upper() for k in two_d_keys):
            w, h = Image.open(os.path.join(png_dir, fn)).size
            dims[fn] = [w, h]
    alerts = []
    if len(dims) >= 2:
        min_w = min(v[0] for v in dims.values())
        min_h = min(v[1] for v in dims.values())
        for fn, (w, h) in dims.items():
            dw, dh = w - min_w, h - min_h
            if dw > tol_px or dh > tol_px:
                msg = (
                    f"2D trace clipping/overflow anomaly suspected in {fn}: {w}x{h} px "
                    f"(exceeds sibling 2D baseline {min_w}x{min_h} px by +{dw}x+{dh} px; "
                    f"inspect top/left external trace strips for clipped solvent/strong peaks)"
                )
                if not allow_plan_b:
                    alerts.append(msg)
    return dims, alerts


def _rects_overlap(a, b):
    """Inclusive AABB overlap test that works even for zero-width vertical or zero-height horizontal line rects."""
    return not (a.x1 < b.x0 or a.x0 > b.x1 or a.y1 < b.y0 or a.y0 > b.y1)


def _segment_to_rect_dist(p1, p2, rect):
    """Exact Euclidean distance between line segment (p1, p2) and axis-aligned fitz.Rect."""
    x1, y1, x2, y2 = float(p1.x), float(p1.y), float(p2.x), float(p2.y)
    dx, dy = x2 - x1, y2 - y1
    # Liang-Barsky intersection test against rect
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - rect.x0),
        (dx, rect.x1 - x1),
        (-dy, y1 - rect.y0),
        (dy, rect.y1 - y1),
    ):
        if abs(p) < 1e-12:
            if q < 0.0:
                break
        else:
            t = q / p
            if p < 0.0:
                if t > t1:
                    break
                if t > t0:
                    t0 = t
            else:
                if t < t0:
                    break
                if t < t1:
                    t1 = t
    else:
        return 0.0

    def pt_rect_dist(px, py):
        rx = max(rect.x0 - px, 0.0, px - rect.x1)
        ry = max(rect.y0 - py, 0.0, py - rect.y1)
        return math.hypot(rx, ry)

    best = min(pt_rect_dist(x1, y1), pt_rect_dist(x2, y2))
    l2 = dx * dx + dy * dy
    for cx, cy in (
        (rect.x0, rect.y0),
        (rect.x1, rect.y0),
        (rect.x0, rect.y1),
        (rect.x1, rect.y1),
    ):
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / l2))
        d = math.hypot(cx - (x1 + t * dx), cy - (y1 + t * dy))
        if d < best:
            best = d
    return best


def _sample_cubic_bezier(p0, p1, p2, p3, steps=8):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0.x + 3 * mt**2 * t * p1.x + 3 * mt * t**2 * p2.x + t**3 * p3.x
        y = mt**3 * p0.y + 3 * mt**2 * t * p1.y + 3 * mt * t**2 * p2.y + t**3 * p3.y
        pts.append(fitz.Point(x, y))
    return pts


def audit_1d_solvent_label_and_crop(page, pno, qdir, min_clearance_pt=2.5):
    """Audit 1D solvent text annotation for vector/text occlusion (blocking < min_clearance_pt)
    and export a mandatory 300-dpi close-up crop (qa_p<N>_solvent_zoom.png)."""
    d = page.get_text("dict")
    solv_entries = []
    other_entries = []
    page_h = float(page.rect.height)
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for ln in b["lines"]:
            txt = "".join(sp["text"] for sp in ln["spans"]).strip()
            if not txt:
                continue
            r = fitz.Rect(ln["bbox"])
            # Exclude figure caption header (y <= 85 pt) and bottom page number footer
            if r.y0 <= 85.0 or r.y0 >= page_h - 70.0:
                continue
            max_sz = max(sp["size"] for sp in ln["spans"])
            if SOLVENT_LABEL_RE.search(txt) and max_sz >= 9.0:
                solv_entries.append((txt, r))
            else:
                other_entries.append((txt, r, max_sz))

    if not solv_entries:
        return None, [], None

    union = fitz.Rect(solv_entries[0][1])
    for _, r in solv_entries[1:]:
        union |= r

    # Absorb any trailing detached subscript digit span (e.g. '6' in DMSO-d6 or '3' in CDCl3)
    remaining_other = []
    for txt, r, max_sz in other_entries:
        is_trailing_sub = (
            re.fullmatch(r"\d+", txt)
            and 4.5 <= max_sz <= 9.5
            and (union.x1 - 2.0) <= r.x0 <= (union.x1 + 6.0)
            and r.y1 >= (union.y0 - 2.0)
            and r.y0 <= (union.y1 + 5.0)
        )
        if is_trailing_sub:
            union |= r
            solv_entries.append((txt, r))
        else:
            remaining_other.append((txt, r))

    inflated = fitz.Rect(
        union.x0 - min_clearance_pt,
        union.y0 - min_clearance_pt,
        union.x1 + min_clearance_pt,
        union.y1 + min_clearance_pt,
    )

    vector_hits = 0
    min_vec_dist = float("inf")
    near_box = fitz.Rect(union.x0 - 40.0, union.y0 - 40.0, union.x1 + 40.0, union.y1 + 40.0)
    for dr in page.get_drawings():
        r = dr.get("rect")
        if r is None or not _rects_overlap(r, near_box):
            continue
        is_stroked = dr.get("color") is not None
        items = dr.get("items", [])
        # Skip ONLY non-stroked large background/clip fill rects; NEVER skip large stroked spectrum curves!
        if not is_stroked and r.width > 300 and r.height > 200:
            continue
        for item in items:
            kind = item[0]
            if kind == "l":
                p1, p2 = item[1], item[2]
                seg_r = fitz.Rect(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))
                if not _rects_overlap(seg_r, near_box):
                    continue
                dist = _segment_to_rect_dist(p1, p2, union)
                if dist < min_vec_dist:
                    min_vec_dist = dist
                if dist < min_clearance_pt:
                    vector_hits += 1
            elif kind == "c":
                pts = _sample_cubic_bezier(item[1], item[2], item[3], item[4], steps=8)
                for a, b_pt in zip(pts[:-1], pts[1:]):
                    dist = _segment_to_rect_dist(a, b_pt, union)
                    if dist < min_vec_dist:
                        min_vec_dist = dist
                    if dist < min_clearance_pt:
                        vector_hits += 1
            elif kind == "re":
                rr = item[1]
                if rr.width > 300 and rr.height > 200:
                    continue
                if _rects_overlap(rr, inflated):
                    vector_hits += 1
                    min_vec_dist = 0.0

    text_hits = [t for t, r in remaining_other if _rects_overlap(r, inflated)]

    crop = fitz.Rect(
        max(0.0, union.x0 - 45.0),
        max(0.0, union.y0 - 35.0),
        min(float(page.rect.width), union.x1 + 55.0),
        min(float(page.rect.height), union.y1 + 45.0),
    )
    zoom_path = os.path.join(qdir, f"qa_p{pno+1}_solvent_zoom.png")
    page.get_pixmap(dpi=300, clip=crop, alpha=False).save(zoom_path)

    issues = []
    label_txt = "".join(t for t, _ in solv_entries)
    min_dist_val = round(min_vec_dist, 2) if math.isfinite(min_vec_dist) else None
    if vector_hits > 0:
        issues.append(
            f"Page {pno+1} 1D solvent label '{label_txt}' collides with or grazes spectrum curve/bar "
            f"({vector_hits} vector hit(s), min_dist={min_dist_val} pt < {min_clearance_pt} pt); "
            f"shift solvent_label_xy or use right/left edge anchor (solvent_label_align='auto'/'right')."
        )
    if text_hits:
        issues.append(
            f"Page {pno+1} 1D solvent label '{label_txt}' overlaps nearby text {text_hits} within {min_clearance_pt} pt."
        )
    meta = {
        "page": pno + 1,
        "label": label_txt,
        "bbox": [round(v, 2) for v in union],
        "vector_hits": vector_hits,
        "min_vector_dist_pt": min_dist_val,
        "text_overlaps": text_hits,
        "min_clearance_pt": min_clearance_pt,
        "zoom_crop": zoom_path,
    }
    return meta, issues, zoom_path


def audit_1d_axis_edge_ticks(page, pno):
    """Detect clipped leftmost/rightmost horizontal axis major tick digits on 1D NMR pages."""
    axis_rect = None
    for dr in page.get_drawings():
        r = dr.get("rect")
        if r and dr.get("color") is not None and r.width > 200.0 and r.height < 12.0 and r.y0 > 240.0:
            if axis_rect is None or r.y1 > axis_rect.y1:
                axis_rect = r
    if axis_rect is None:
        return None, []

    d = page.get_text("dict")
    ticks = []
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for ln in b["lines"]:
            txt = "".join(sp["text"] for sp in ln["spans"]).strip()
            if not txt:
                continue
            r = fitz.Rect(ln["bbox"])
            max_sz = max(sp["size"] for sp in ln["spans"])
            fonts = " ".join(sp["font"] for sp in ln["spans"])
            if (
                "Arial" in fonts
                and 4.5 <= max_sz <= 7.0
                and -2.0 <= (r.y0 - axis_rect.y1) <= 14.0
                and re.fullmatch(r"-?\d*\.?\d+", txt)
            ):
                ticks.append({"text": txt, "rect": r, "x0": r.x0, "x1": r.x1})

    if len(ticks) < 3:
        return None, []

    ticks.sort(key=lambda t: t["x0"])
    left_tick = ticks[0]
    right_tick = ticks[-1]
    issues = []

    for side, tk in (("leftmost", left_tick), ("rightmost", right_tick)):
        if re.match(r"^-?\.\d", tk["text"]):
            issues.append(
                f"Page {pno+1} 1D axis {side} tick '{tk['text']}' appears clipped (missing leading digit); "
                f"widen zoom_x padding (1H >= 0.2 ppm, 13C >= 5 ppm past outermost major tick)."
            )

    if left_tick["x0"] < axis_rect.x0 - 1.5:
        issues.append(
            f"Page {pno+1} 1D axis leftmost tick '{left_tick['text']}' overhangs axis left edge "
            f"(x0={left_tick['x0']:.2f} < axis_x0={axis_rect.x0:.2f} - 1.5 pt); widen downfield zoom_x padding."
        )
    if right_tick["x1"] > axis_rect.x1 + 1.5:
        issues.append(
            f"Page {pno+1} 1D axis rightmost tick '{right_tick['text']}' overhangs axis right edge "
            f"(x1={right_tick['x1']:.2f} > axis_x1={axis_rect.x1:.2f} + 1.5 pt); widen upfield zoom_x padding."
        )

    # Check arithmetic progression break at the left/right extreme (e.g. '200' clipped to '00' before '190, 180')
    try:
        vals = [float(t["text"]) for t in ticks]
        if len(vals) >= 4:
            mid_steps = [round(vals[i] - vals[i + 1], 4) for i in range(1, len(vals) - 2)]
            if mid_steps and all(abs(s - mid_steps[0]) < 1e-3 and s > 0 for s in mid_steps):
                step = mid_steps[0]
                if abs((vals[0] - vals[1]) - step) > 1e-3:
                    issues.append(
                        f"Page {pno+1} 1D axis leftmost tick '{left_tick['text']}' breaks uniform tick step "
                        f"({step:g} ppm before '{ticks[1]['text']}', suspected leading-digit clipping); widen downfield zoom_x."
                    )
                if abs((vals[-2] - vals[-1]) - step) > 1e-3:
                    issues.append(
                        f"Page {pno+1} 1D axis rightmost tick '{right_tick['text']}' breaks uniform tick step "
                        f"({step:g} ppm after '{ticks[-2]['text']}', suspected edge clipping); widen upfield zoom_x."
                    )
    except ValueError:
        pass

    meta = {
        "page": pno + 1,
        "axis_x": [round(axis_rect.x0, 2), round(axis_rect.x1, 2)],
        "leftmost_tick": {"text": left_tick["text"], "x0": round(left_tick["x0"], 2), "x1": round(left_tick["x1"], 2)},
        "rightmost_tick": {"text": right_tick["text"], "x0": round(right_tick["x0"], 2), "x1": round(right_tick["x1"], 2)},
        "tick_count": len(ticks),
    }
    return meta, issues


def _find_small_rings_cdxml(node_ids, edges, max_size=6):
    key_list = list(node_ids)
    order_idx = {k: i for i, k in enumerate(key_list)}
    adj = {k: [] for k in key_list}
    adj_set = {k: set() for k in key_list}
    for u, v in edges:
        if u in adj and v in adj and u != v:
            if v not in adj_set[u]:
                adj[u].append(v); adj_set[u].add(v)
            if u not in adj_set[v]:
                adj[v].append(u); adj_set[v].add(u)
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
                        has_chord = any(
                            path[j] in adj_set[path[i]]
                            for i in range(k)
                            for j in range(i + 2, k)
                            if not (i == 0 and j == k - 1)
                        )
                        if not has_chord:
                            seen.add(key)
                            rings.append(list(path))
                elif nb not in path and len(path) < max_size and order_idx[nb] > si:
                    stack.append((nb, path + [nb]))
    rings.sort(key=len)
    return rings


def _point_in_polygon(px, py, poly):
    n = len(poly)
    if n < 3:
        return False
    inside = False
    x1, y1 = poly[-1]
    for x2, y2 in poly:
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-18) + x1):
            inside = not inside
        x1, y1 = x2, y2
    return inside


def audit_cdxml_geometry(cdxml_path):
    """Audit disk .cdxml geometry directly across all fragments:
      1) Blocking: any 3-6 membered ring Order='2' bond carrying an outward DoublePosition
         in ChemDraw Cartesian convention (screen_cross > 0 & 'Right', or screen_cross < 0 & 'Left').
         Also warns on any explicit DoublePosition on a ring double bond (best practice: omit -> Auto).
      2) Blocking: any standalone <t> carbon number or shift label whose center lies strictly
         inside a 3-6 membered ring polygon."""
    tree = ET.parse(cdxml_path)
    root = tree.getroot()
    page = root.find("page")
    if page is None:
        return {"ok": True, "fragments": 0, "outward_ring_double_bonds": [], "ring_double_pos_warnings": [], "labels_inside_ring": []}, []

    frags = page.findall("fragment")
    outward_bonds = []
    ring_dpos_warns = []
    all_ring_polys = []

    for f_idx, frag in enumerate(frags):
        nodes = {}
        for n in frag.findall("n"):
            if "id" in n.attrib and "p" in n.attrib:
                parts = n.attrib["p"].strip().split()
                nodes[n.attrib["id"]] = (float(parts[0]), float(parts[1]))
        bonds = frag.findall("b")
        edges = [(b.attrib.get("B"), b.attrib.get("E")) for b in bonds if "B" in b.attrib and "E" in b.attrib]
        rings = _find_small_rings_cdxml(list(nodes.keys()), edges, max_size=6)
        for r_idx, r in enumerate(rings):
            all_ring_polys.append((f_idx + 1, r_idx, [nodes[k] for k in r]))

        for b in bonds:
            if b.attrib.get("Order") != "2":
                continue
            u, v = b.attrib.get("B"), b.attrib.get("E")
            ring = next((r for r in rings if u in r and v in r), None)
            if ring is None:
                continue
            dpos = b.attrib.get("DoublePosition")
            if not dpos:
                continue
            p1, p2 = nodes[u], nodes[v]
            rcx = sum(nodes[k][0] for k in ring) / len(ring)
            rcy = sum(nodes[k][1] for k in ring) / len(ring)
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            screen_cross = dx * (rcy - p1[1]) - dy * (rcx - p1[0])
            is_outward = (
                (screen_cross > 0.0 and dpos == "Right")
                or (screen_cross < 0.0 and dpos == "Left")
            )
            rec = {
                "panel": f_idx + 1,
                "bond_id": b.attrib.get("id", "?"),
                "DoublePosition": dpos,
                "screen_cross": round(screen_cross, 2),
            }
            if is_outward:
                outward_bonds.append(rec)
            else:
                ring_dpos_warns.append(rec)

    labels_in_ring = []
    for t_el in page.findall("t"):
        txt = "".join((s.text or "") for s in t_el.findall("s")).strip()
        if not txt:
            continue
        if "BoundingBox" in t_el.attrib:
            bb = [float(x) for x in t_el.attrib["BoundingBox"].strip().split()]
            cx, cy = 0.5 * (bb[0] + bb[2]), 0.5 * (bb[1] + bb[3])
        elif "p" in t_el.attrib:
            pp = [float(x) for x in t_el.attrib["p"].strip().split()]
            cx, cy = pp[0], pp[1] - 3.0
        else:
            continue
        for panel_no, r_idx, poly in all_ring_polys:
            if _point_in_polygon(cx, cy, poly):
                labels_in_ring.append({
                    "panel": panel_no,
                    "ring_index": r_idx,
                    "text": txt,
                    "center": [round(cx, 2), round(cy, 2)],
                })
                break

    issues = []
    if outward_bonds:
        sample = ", ".join(f"Panel {b['panel']} b#{b['bond_id']}({b['DoublePosition']})" for b in outward_bonds[:6])
        issues.append(
            f"CDXML ring double-bond direction error in {os.path.basename(cdxml_path)}: "
            f"{len(outward_bonds)} 3-6 membered ring double bond(s) point OUTSIDE the ring in ChemDraw "
            f"Cartesian coordinates ({sample}); omit DoublePosition (Auto) or run sync_cdxml_to_docx.py --fix-ring-double-pos."
        )
    if labels_in_ring:
        sample = ", ".join(f"Panel {x['panel']} '{x['text']}'@{x['center']}" for x in labels_in_ring[:6])
        issues.append(
            f"CDXML ring-interior label violation in {os.path.basename(cdxml_path)}: "
            f"{len(labels_in_ring)} carbon number/shift label(s) placed inside a 3-6 membered ring ({sample}); move outside ring."
        )

    meta = {
        "ok": len(issues) == 0,
        "fragments": len(frags),
        "small_rings_total": len(all_ring_polys),
        "outward_ring_double_bonds": outward_bonds,
        "ring_double_pos_warnings": ring_dpos_warns,
        "labels_inside_ring": labels_in_ring,
    }
    return meta, issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delivery-dir", required=True, help="Path to <Name>-SI样式 directory")
    ap.add_argument("--qa-out-dir", required=True, help="Scratch directory to store QA preview renders")
    ap.add_argument("--fig-dir", help="Optional directory containing fig_2d_corr.png, fig_numbered_colored.png, and panel4_clearance_audit.json")
    ap.add_argument("--orig-hashes-json", help="Optional audit_inputs JSON containing original_sha256")
    ap.add_argument("--allow-plan-b-clip", action="store_true", help="Acknowledge user-approved Plan B single-peak trace clipping")
    args = ap.parse_args()

    ddir = os.path.abspath(args.delivery_dir)
    qdir = os.path.abspath(args.qa_out_dir)
    fdir = os.path.abspath(args.fig_dir) if args.fig_dir else None
    os.makedirs(qdir, exist_ok=True)

    issues = []
    report = {"delivery_dir": ddir, "checks": {}, "qa_renders": [], "issues": issues}

    # 1. Structure file uniqueness rule
    files = os.listdir(ddir)
    cdxmls = [f for f in files if f.lower().endswith(".cdxml")]
    cdxs = [f for f in files if f.lower().endswith(".cdx")]
    report["checks"]["cdxml_count"] = len(cdxmls)
    report["checks"]["cdx_count"] = len(cdxs)
    if len(cdxmls) != 1:
        issues.append(f"Expected exactly 1 .cdxml file in delivery dir, found {len(cdxmls)}: {cdxmls}")
    if len(cdxs) != 0:
        issues.append(f"Found forbidden .cdx duplicate in delivery dir: {cdxs}")
    cdxml_geom_audits = {}
    for fn in cdxmls:
        cdxml_fp = os.path.join(ddir, fn)
        try:
            ET.parse(cdxml_fp)
            report["checks"][f"xml_valid:{fn}"] = True
            g_meta, g_issues = audit_cdxml_geometry(cdxml_fp)
            cdxml_geom_audits[fn] = g_meta
            issues.extend(g_issues)
        except Exception as exc:
            issues.append(f"Invalid CDXML {fn}: {exc}")
    report["checks"]["cdxml_geometry_audits"] = cdxml_geom_audits

    # 2. Original file read-only SHA-256 verification
    if args.orig_hashes_json and os.path.isfile(args.orig_hashes_json):
        orig_map = json.load(open(args.orig_hashes_json, encoding="utf-8")).get("original_sha256", {})
        hash_ok = {}
        for p, expected in orig_map.items():
            actual = sha256_file(p) if os.path.isfile(p) else "MISSING"
            ok = (actual == expected)
            hash_ok[p] = ok
            if not ok:
                issues.append(f"Original input file modified or missing: {p}")
        report["checks"]["original_files_untouched"] = hash_ok

    # 3. Word XML compliance check on all .docx files
    docx_audits = {}
    for fn in sorted(files):
        if fn.lower().endswith(".docx"):
            res = audit_docx(os.path.join(ddir, fn))
            docx_audits[fn] = res
            if any(v != 0 for v in res.values()):
                issues.append(f"DOCX XML violation in {fn}: {res}")
    report["checks"]["docx_xml_audits"] = docx_audits

    # 4. 600-dpi 2D PNG dimension consistency & clipping anomaly audit
    dims_2d, alerts_2d = audit_2d_png_dimensions(ddir, allow_plan_b=args.allow_plan_b_clip)
    report["checks"]["2d_png_dimensions"] = dims_2d
    issues.extend(alerts_2d)

    # 4b. Panel 4 2D correlation arrow geometric collision gate & mandatory 600-dpi close-up registration
    search_dirs = [d for d in (fdir, ddir) if d and os.path.isdir(d)]
    p4_audit_file = None
    for sd in search_dirs:
        cand = os.path.join(sd, "panel4_clearance_audit.json")
        if os.path.isfile(cand):
            p4_audit_file = cand
            break
    if p4_audit_file:
        p4_data = json.load(open(p4_audit_file, encoding="utf-8"))
        report["checks"]["panel4_clearance_audit"] = {
            "path": p4_audit_file,
            "ok": p4_data.get("ok", True),
            "panel4_scale": p4_data.get("panel4_scale", 1.0),
            "arrow_count": p4_data.get("arrow_count", 0),
            "collision_count": len(p4_data.get("collisions", [])),
            "warning_count": len(p4_data.get("warnings", [])),
        }
        for c in p4_data.get("collisions", []):
            issues.append(f"Panel 4 2D arrow collision ({c.get('type', 'collision')}): {c.get('message', c)}")

    # 4c. Panels 2/3/5 label ring-exclusion, bond clearance, and heteroatom double-bond gate
    lbl_audit_file = None
    for sd in search_dirs:
        cand = os.path.join(sd, "label_clearance_audit.json")
        if os.path.isfile(cand):
            lbl_audit_file = cand
            break
    if lbl_audit_file:
        l_data = json.load(open(lbl_audit_file, encoding="utf-8"))
        report["checks"]["label_clearance_audit"] = {
            "path": lbl_audit_file,
            "ok": l_data.get("ok", True),
            "labels_inside_ring": l_data.get("labels_inside_ring", 0),
            "label_bond_collisions": l_data.get("label_bond_collisions", 0),
            "label_overlaps": l_data.get("label_overlaps", 0),
            "hetero_double_bond_collisions": l_data.get("hetero_double_bond_collisions", 0),
        }
        for v in l_data.get("violations", []):
            issues.append(f"CDXML label/heteroatom placement violation ({v.get('type', 'violation')}): {v.get('message', v)}")

    for fig_name in ("fig_2d_corr.png", "fig_numbered_colored.png"):
        for sd in search_dirs:
            fp = os.path.join(sd, fig_name)
            if os.path.isfile(fp):
                if fp not in report["qa_renders"]:
                    report["qa_renders"].append(fp)
                break

    # 5. SI PDF font check, 1D solvent clearance / axis edge tick gates & visual preview rendering
    pdfs = [f for f in files if f.lower().endswith(".pdf")]
    pdf_info = {}
    solvent_clearance_audits = []
    axis_edge_audits = []
    two_d_caption_re = re.compile(r"\b(COSY|HSQC|HMBC|NOESY|ROESY)\b", re.I)

    for fn in pdfs:
        doc = fitz.open(os.path.join(ddir, fn))
        page_fonts = []
        for pno in range(len(doc)):
            p = doc[pno]
            page_text = p.get_text("text")
            d = p.get_text("dict")
            arial_sz = sorted({
                round(sp["size"], 2)
                for b in d["blocks"] if b["type"] == 0
                for ln in b["lines"]
                for sp in ln["spans"]
                if "Arial" in sp["font"] and sp["text"].strip()
            }, reverse=True)
            page_fonts.append({"page": pno + 1, "arial_pt_sizes": arial_sz})

            # Full-page 180-dpi preview
            prev_p = os.path.join(qdir, f"qa_pdf_p{pno+1}.png")
            p.get_pixmap(dpi=180, alpha=False).save(prev_p)
            report["qa_renders"].append(prev_p)

            is_1h = (pno == 0) or ("1H NMR" in page_text.replace("\n", " ") and "COSY" not in page_text)
            is_2d = bool(two_d_caption_re.search(page_text))

            if not is_2d:
                solv_meta, solv_issues, solv_zoom = audit_1d_solvent_label_and_crop(p, pno, qdir, min_clearance_pt=2.5)
                if solv_meta:
                    solv_meta["pdf"] = fn
                    solvent_clearance_audits.append(solv_meta)
                if solv_zoom:
                    report["qa_renders"].append(solv_zoom)
                issues.extend(solv_issues)

                tick_meta, tick_issues = audit_1d_axis_edge_ticks(p, pno)
                if tick_meta:
                    tick_meta["pdf"] = fn
                    axis_edge_audits.append(tick_meta)
                issues.extend(tick_issues)

            if is_1h or is_2d:
                hi_p = os.path.join(qdir, f"_qa_p{pno+1}_250.png")
                p.get_pixmap(dpi=250, alpha=False).save(hi_p)
                im = Image.open(hi_p).convert("RGB")
                w, h = im.size

                if is_1h:
                    # Dedicated 250-dpi zoomed 1H baseline/integral crop
                    crop = im.crop((int(w * 0.07), int(h * 0.35), int(w * 0.93), int(h * 0.55)))
                    crop_p = os.path.join(qdir, "qa_1h_integrals_zoom.png")
                    crop.save(crop_p)
                    report["qa_renders"].append(crop_p)
                    if not any(7.8 <= sz <= 9.5 for sz in arial_sz):
                        issues.append(f"{fn} Page {pno+1} peak/integral Arial font sizes out of [7.8, 9.5] pt range: {arial_sz}")

                if is_2d:
                    # Locate exact spectrum bounding box below caption (y in 11%..88% of A4 page)
                    arr = np.asarray(im)
                    y_band_0, y_band_1 = int(h * 0.11), int(h * 0.88)
                    sub = arr[y_band_0:y_band_1, :, :]
                    ys, xs = np.where(np.any(sub < 250, axis=2))
                    if len(ys) > 0:
                        sx0 = max(0, int(xs.min()) - 25)
                        sx1 = min(w, int(xs.max()) + 25)
                        sy0 = max(0, y_band_0 + int(ys.min()) - 25)
                        sy1 = min(h, y_band_0 + int(ys.max()) + 25)
                        sw, sh = sx1 - sx0, sy1 - sy0
                        # Top external 1H trace strip (top 28% of 2D box, full width)
                        top_p = os.path.join(qdir, f"qa_p{pno+1}_2d_top_trace.png")
                        im.crop((sx0, sy0, sx1, min(sy1, sy0 + int(sh * 0.30)))).save(top_p)
                        report["qa_renders"].append(top_p)
                        # Left external 1H/13C trace strip + top-left structure zone (left 32% of 2D box, full height)
                        left_p = os.path.join(qdir, f"qa_p{pno+1}_2d_left_trace.png")
                        im.crop((sx0, sy0, min(sx1, sx0 + int(sw * 0.32)), sy1)).save(left_p)
                        report["qa_renders"].append(left_p)

                os.remove(hi_p)

        pdf_info[fn] = {"pages": len(doc), "page_fonts": page_fonts}
        doc.close()
    report["checks"]["pdf_audit"] = pdf_info
    report["checks"]["1d_solvent_label_clearance"] = solvent_clearance_audits
    report["checks"]["1d_axis_edge_ticks"] = axis_edge_audits

    report["ok"] = len(issues) == 0
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
