#!/usr/bin/env python3
"""Generic ACS Document 1996 5-panel ChemDraw (.cdxml) generator and 600-dpi vector
renderer supporting:
  Panel 1 (Top-Left):    Pure black unnumbered structure (for SI spectra)
  Panel 2 (Top-Right):   Pure black carbon-numbered structure (backup)
  Panel 3 (Mid-Left):    Multi-heteroatom colored-bold numbered structure (for Word table)
                         (O red, N blue, S amber, F/Cl green, Br maroon, I purple, P orange)
  Panel 4 (Mid-Right):   2D key correlation diagram (red bold COSY bonds, blue curved HMBC
                         arrows, optional magenta dashed double-headed NOESY/ROESY arrows + legend)
  Panel 5 (Bottom-Left): Pure black carbon-numbered structure WITH chemical shift annotations
                         next to corresponding atoms (13C shifts in black, 1H shifts in blue)
                         + concise color key."""
import argparse
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import fitz
import numpy as np
from PIL import Image

# Color index table matching references/cdxml_and_word_spec.md
COLORTABLE_ENTRIES = [
    (1.00, 1.00, 1.00),  # 2: white
    (0.00, 0.00, 0.00),  # 3: black
    (1.00, 0.00, 0.00),  # 4: red (O, COSY)
    (1.00, 1.00, 0.00),  # 5: yellow (standard slot)
    (0.00, 1.00, 0.00),  # 6: green (standard slot)
    (0.00, 1.00, 1.00),  # 7: cyan (standard slot)
    (0.00, 0.00, 1.00),  # 8: blue (N, HMBC, 1H shifts)
    (1.00, 0.00, 1.00),  # 9: magenta (NOESY/ROESY)
    (0.78, 0.50, 0.00),  # 10: dark amber (S)
    (0.00, 0.50, 0.00),  # 11: forest green (F, Cl)
    (0.55, 0.15, 0.00),  # 12: maroon brown (Br)
    (0.42, 0.05, 0.68),  # 13: deep purple (I)
    (0.85, 0.37, 0.01),  # 14: deep orange (P)
]

ELEM_COLOR_IDX = {
    8: 4,    # O -> red
    7: 8,    # N -> blue
    16: 10,  # S -> dark amber
    9: 11,   # F -> forest green
    17: 11,  # Cl -> forest green
    35: 12,  # Br -> maroon brown
    53: 13,  # I -> deep purple
    15: 14,  # P -> deep orange
}

ELEM_COLOR_RGB = {
    0: (0.0, 0.0, 0.0),
    3: (0.0, 0.0, 0.0),
    4: (1.0, 0.0, 0.0),
    8: (0.0, 0.0, 1.0),
    9: (1.0, 0.0, 1.0),
    10: (0.78, 0.50, 0.00),
    11: (0.00, 0.50, 0.00),
    12: (0.55, 0.15, 0.00),
    13: (0.42, 0.05, 0.68),
    14: (0.85, 0.37, 0.01),
}


def compute_arc_params(tail, head, ang_deg):
    tx, ty = tail
    hx, hy = head
    mx, my = (tx + hx) / 2.0, (ty + hy) / 2.0
    dx, dy = hx - tx, hy - ty
    L = math.hypot(dx, dy)
    if L < 1e-6:
        raise ValueError("Arrow tail and head coincide")
    abs_rad = math.radians(abs(ang_deg))
    R_arc = (L / 2.0) / math.sin(abs_rad / 2.0)
    d = (L / 2.0) / math.tan(abs_rad / 2.0)
    nx, ny = -dy / L, dx / L
    sign = 1.0 if ang_deg < 0 else -1.0
    cx = mx + sign * d * nx
    cy = my + sign * d * ny
    return {
        "tail": (tx, ty), "head": (hx, hy), "center": (cx, cy), "R": R_arc,
        "major": (cx + R_arc, cy), "minor": (cx, cy + R_arc), "ang_deg": ang_deg,
    }


def split_formula_runs(label):
    out = []
    for part in re.split(r"(\d+)", label):
        if not part:
            continue
        out.append((part, part.isdigit()))
    return out


class IDGen:
    def __init__(self, start=100):
        self.cur = start
    def next(self):
        self.cur += 1
        return self.cur


def make_cdxml_header(name, bbox, page_w=540, page_h=720):
    colors_xml = "\n".join(
        f'<color r="{r:.4f}" g="{g:.4f}" b="{b:.4f}"/>'
        for r, g, b in COLORTABLE_ENTRIES
    )
    return f'''<?xml version="1.0" encoding="UTF-8" ?>
<!DOCTYPE CDXML SYSTEM "http://www.cambridgesoft.com/xml/cdxml.dtd" >
<CDXML
 CreationProgram="ChemDraw 20.0.0.41"
 Name="{name}"
 BoundingBox="{bbox}"
 WindowPosition="0 0"
 WindowSize="0 0"
 FractionalWidths="yes"
 InterpretChemically="yes"
 ShowAtomQuery="yes"
 ShowAtomStereo="no"
 ShowAtomEnhancedStereo="yes"
 ShowAtomNumber="no"
 ShowResidueID="no"
 ShowBondQuery="yes"
 ShowBondRxn="yes"
 ShowBondStereo="no"
 ShowTerminalCarbonLabels="no"
 ShowNonTerminalCarbonLabels="no"
 HideImplicitHydrogens="no"
 LabelFont="3"
 LabelSize="10"
 LabelFace="96"
 CaptionFont="3"
 CaptionSize="10"
 HashSpacing="2.50"
 MarginWidth="1.60"
 LineWidth="0.60"
 BoldWidth="2"
 BondLength="14.40"
 BondSpacing="18"
 ChainAngle="120"
 LabelJustification="Auto"
 CaptionJustification="Left"
 AminoAcidTermini="HOH"
 ShowSequenceTermini="yes"
 ShowSequenceBonds="yes"
 ShowSequenceUnlinkedBranches="no"
 ResidueWrapCount="40"
 ResidueBlockCount="10"
 ResidueZigZag="yes"
 NumberResidueBlocks="no"
 PrintMargins="36 36 36 36"
 color="0"
 bgcolor="1"
><colortable>
{colors_xml}
</colortable><fonttable>
<font id="3" charset="iso-8859-1" name="Arial"/>
</fonttable><page
 id="1"
 BoundingBox="0 0 {int(page_w)} {int(page_h)}"
 HeaderPosition="36"
 FooterPosition="36"
 PrintTrimMarks="yes"
 HeightPages="1"
 WidthPages="1"
>'''


def resolve_pt(atom_pos, pt_spec):
    """Resolve either [x, y] or {"atom": "C8", "dx": 0.5, "dy": -2.8} or {"x": ..., "y": ...}."""
    if isinstance(pt_spec, dict):
        if "atom" in pt_spec:
            ax, ay = atom_pos[pt_spec["atom"]]
            return (ax + float(pt_spec.get("dx", 0.0)), ay + float(pt_spec.get("dy", 0.0)))
        return (float(pt_spec["x"]), float(pt_spec["y"]))
    return (float(pt_spec[0]), float(pt_spec[1]))


def get_panel_scale(struct_cfg, mode, scale_override=None):
    """Return panel coordinate scale: strictly 1.0 for Panels 1-3 (14.40 pt ACS 1996);
    optional panel4_scale (default 1.0) for Panel 4 (2D correlation diagram);
    panel5_scale (default 1.50 -> 21.60 pt bonds) for Panel 5."""
    if scale_override is not None:
        return float(scale_override)
    if mode == "black_num_shifts":
        return float(struct_cfg.get("panel5_scale", 1.50))
    if mode == "corr_2d":
        return float(struct_cfg.get("panel4_scale", 1.0))
    return 1.0


def resolve_arrow_pt(atom_pos, pt_spec, scale=1.0):
    """Resolve 2D correlation arrow endpoint on scaled Panel 4.
    When anchored to an atom, scales atom position by `scale` while keeping tight local
    pt offsets `(dx, dy)` by default (unless `scale_offsets: true`) so arrows stay
    closely anchored to enlarged vertices without drifting."""
    if isinstance(pt_spec, dict):
        if "atom" in pt_spec:
            ax, ay = atom_pos[pt_spec["atom"]]
            dx, dy = float(pt_spec.get("dx", 0.0)), float(pt_spec.get("dy", 0.0))
            if pt_spec.get("scale_offsets", False):
                return (ax * scale + dx * scale, ay * scale + dy * scale)
            return (ax * scale + dx, ay * scale + dy)
        return (float(pt_spec["x"]) * scale, float(pt_spec["y"]) * scale)
    return (float(pt_spec[0]) * scale, float(pt_spec[1]) * scale)


def sample_arc_points(tail, head, ang_deg, n_samples=40):
    arc = compute_arc_params(tail, head, ang_deg)
    cx, cy = arc["center"]
    R_arc = arc["R"]
    tx, ty = tail
    th0 = math.atan2(ty - cy, tx - cx)
    sweep = math.radians(-ang_deg)
    return [
        (cx + R_arc * math.cos(th0 + sweep * i / (n_samples - 1)),
         cy + R_arc * math.sin(th0 + sweep * i / (n_samples - 1)))
        for i in range(n_samples)
    ]


def _point_to_segment_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _point_to_rect_dist(px, py, rx0, ry0, rx1, ry1):
    dx = max(rx0 - px, 0.0, px - rx1)
    dy = max(ry0 - py, 0.0, py - ry1)
    return math.hypot(dx, dy)


def _segments_intersect(p1, p2, q1, q2):
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    def on_seg(a, b, c):
        return (min(a[0], b[0]) - 1e-6 <= c[0] <= max(a[0], b[0]) + 1e-6 and
                min(a[1], b[1]) - 1e-6 <= c[1] <= max(a[1], b[1]) + 1e-6)
    o1, o2 = orient(p1, p2, q1), orient(p1, p2, q2)
    o3, o4 = orient(q1, q2, p1), orient(q1, q2, p2)
    if (o1 > 1e-6 and o2 < -1e-6 or o1 < -1e-6 and o2 > 1e-6) and \
       (o3 > 1e-6 and o4 < -1e-6 or o3 < -1e-6 and o4 > 1e-6):
        return True
    if abs(o1) <= 1e-6 and on_seg(p1, p2, q1): return True
    if abs(o2) <= 1e-6 and on_seg(p1, p2, q2): return True
    if abs(o3) <= 1e-6 and on_seg(q1, q2, p1): return True
    if abs(o4) <= 1e-6 and on_seg(q1, q2, p2): return True
    return False


def _hetero_label_rect(atom, scale=1.0):
    lbl = atom.get("label")
    if not lbl:
        return None
    ax, ay = float(atom["x"]) * scale, float(atom["y"]) * scale
    est_w = max(7.4, len(lbl) * 6.8)
    align = atom.get("align", "Left")
    if align == "Right":
        x1 = ax + 3.9
        x0 = x1 - est_w
    elif align == "Center":
        x0, x1 = ax - est_w / 2.0, ax + est_w / 2.0
    else:
        x0 = ax - 3.9
        x1 = x0 + est_w
    return (x0, ay - 4.6, x1, ay + 4.2)


def audit_2d_arrow_clearances(struct_cfg, scale=None):
    """Pure-geometry collision & target-fidelity audit for Panel 4 (HMBC/NOESY arrows).
    Checks:
      1) Arc body vs all chemical bonds (single >= 1.8 pt, COSY red bold / double >= 2.4 pt)
      2) Arc body vs explicit heteroatom label BoundingBoxes (>= 1.8 pt)
      3) Arrow vs arrow crossing / mid-body overlap (>= 1.5 pt)
      4) Tail/head endpoint distance from target atom vertices (<= 5.5 * scale pt)."""
    atoms = struct_cfg["atoms"]
    bonds = struct_cfg["bonds"]
    atom_map = {a["key"]: a for a in atoms}
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    s = float(scale) if scale is not None else get_panel_scale(struct_cfg, "corr_2d")

    all_arrows = []
    for idx, arr in enumerate(struct_cfg.get("hmbc_arrows", [])):
        all_arrows.append(("HMBC", idx, arr))
    for idx, arr in enumerate(struct_cfg.get("noesy_arrows", [])):
        all_arrows.append(("NOESY", idx, arr))

    # Build rendered bond segments in scaled Panel 4 coordinates
    bond_segs = []
    for b in bonds:
        a1, a2 = atom_map[b["b"]], atom_map[b["e"]]
        p1 = (float(a1["x"]) * s, float(a1["y"]) * s)
        p2 = (float(a2["x"]) * s, float(a2["y"]) * s)
        t1 = 5.4 if (int(a1.get("element", 6)) != 6 or a1.get("label")) else 0.0
        t2 = 5.4 if (int(a2.get("element", 6)) != 6 or a2.get("label")) else 0.0
        q1, q2 = trim_segment(p1, p2, t1, t2)
        is_cosy = bool(b.get("cosy", False))
        order = int(b.get("order", 1))
        min_req = 2.4 if (is_cosy or order >= 2) else 1.8
        bond_segs.append({
            "b": b["b"], "e": b["e"], "q1": q1, "q2": q2,
            "is_cosy": is_cosy, "order": order, "min_req": min_req,
            "name": f'{b["b"]}-{b["e"]}' + (" (COSY)" if is_cosy else (f" (order={order})" if order >= 2 else "")),
        })

    # Build heteroatom label boxes
    label_boxes = []
    for a in atoms:
        rect = _hetero_label_rect(a, s)
        if rect is not None:
            label_boxes.append({"key": a["key"], "label": a.get("label"), "rect": rect})

    collisions = []
    warnings = []
    arrow_summaries = []
    sampled_arcs = []

    for kind, idx, arr in all_arrows:
        t_spec, h_spec = arr["tail"], arr["head"]
        t_atom = t_spec.get("atom") if isinstance(t_spec, dict) else None
        h_atom = h_spec.get("atom") if isinstance(h_spec, dict) else None
        t_pt = resolve_arrow_pt(atom_pos, t_spec, s)
        h_pt = resolve_arrow_pt(atom_pos, h_spec, s)
        ang = float(arr["angle"])
        pts = sample_arc_points(t_pt, h_pt, ang, n_samples=40)
        label = f"{kind}#{idx+1} ({t_atom or '?'}->{h_atom or '?'})"
        sampled_arcs.append((label, pts, t_atom, h_atom))

        # Check 4: Endpoint target fidelity
        max_off = 5.5 * s
        for role, akey, pt in (("tail", t_atom, t_pt), ("head", h_atom, h_pt)):
            if akey and akey in atom_pos:
                ax, ay = atom_pos[akey][0] * s, atom_pos[akey][1] * s
                d_ep = math.hypot(pt[0] - ax, pt[1] - ay)
                if d_ep > max_off:
                    warnings.append({
                        "type": "target_drift",
                        "arrow": label,
                        "role": role,
                        "atom": akey,
                        "dist_pt": round(d_ep, 2),
                        "limit_pt": round(max_off, 2),
                        "message": f"{label} {role} is {d_ep:.2f} pt from {akey} (limit {max_off:.2f} pt); verify target clarity",
                    })

        # Check 1: Arc vs chemical bonds
        # Interior points [4..35] (10%-90%) always checked; for non-incident bonds check [1..38]
        min_bond_d = 999.0
        worst_bond = None
        for bs in bond_segs:
            is_incident = (bs["b"] in (t_atom, h_atom) or bs["e"] in (t_atom, h_atom))
            sub_pts = pts[4:-4] if is_incident else pts[1:-1]
            d_min = min(_point_to_segment_dist(px, py, bs["q1"][0], bs["q1"][1], bs["q2"][0], bs["q2"][1]) for px, py in sub_pts)
            if d_min < min_bond_d:
                min_bond_d = d_min
                worst_bond = bs["name"]
            if d_min < bs["min_req"]:
                collisions.append({
                    "type": "bond_collision",
                    "arrow": label,
                    "bond": bs["name"],
                    "dist_pt": round(d_min, 2),
                    "required_pt": bs["min_req"],
                    "message": f"{label} collides with bond {bs['name']}: min_dist={d_min:.2f} pt < {bs['min_req']:.1f} pt",
                })

        # Check 2: Arc vs heteroatom text bounding boxes
        min_lbl_d = 999.0
        for lb in label_boxes:
            if lb["key"] == t_atom:
                sub_pts = pts[6:]
            elif lb["key"] == h_atom:
                sub_pts = pts[:-6]
            else:
                sub_pts = pts[2:-2]
            if not sub_pts:
                continue
            r = lb["rect"]
            d_min = min(_point_to_rect_dist(px, py, r[0], r[1], r[2], r[3]) for px, py in sub_pts)
            if d_min < min_lbl_d:
                min_lbl_d = d_min
            if d_min < 1.8:
                collisions.append({
                    "type": "label_collision",
                    "arrow": label,
                    "atom": f"{lb['key']}({lb['label']})",
                    "dist_pt": round(d_min, 2),
                    "required_pt": 1.8,
                    "message": f"{label} overlaps heteroatom label {lb['key']}({lb['label']}): min_dist={d_min:.2f} pt < 1.8 pt",
                })

        arrow_summaries.append({
            "arrow": label,
            "angle": ang,
            "min_bond_dist_pt": round(min_bond_d, 2) if min_bond_d < 900 else None,
            "nearest_bond": worst_bond,
            "min_label_dist_pt": round(min_lbl_d, 2) if min_lbl_d < 900 else None,
        })

    # Check 3: Arrow vs Arrow crossing or mid-body overlap
    for i in range(len(sampled_arcs)):
        lbl_i, pts_i, _, _ = sampled_arcs[i]
        body_i = pts_i[4:-4]
        for j in range(i + 1, len(sampled_arcs)):
            lbl_j, pts_j, _, _ = sampled_arcs[j]
            body_j = pts_j[4:-4]
            crossed = False
            for a in range(len(body_i) - 1):
                for b in range(len(body_j) - 1):
                    if _segments_intersect(body_i[a], body_i[a + 1], body_j[b], body_j[b + 1]):
                        crossed = True
                        break
                if crossed:
                    break
            d_pair = min(math.hypot(p[0] - q[0], p[1] - q[1]) for p in body_i for q in body_j)
            if crossed or d_pair < 1.5:
                collisions.append({
                    "type": "arrow_crossing" if crossed else "arrow_overlap",
                    "arrow": f"{lbl_i} vs {lbl_j}",
                    "dist_pt": 0.0 if crossed else round(d_pair, 2),
                    "required_pt": 1.5,
                    "message": f"{lbl_i} {'crosses' if crossed else 'overlaps'} {lbl_j} (min_dist={0.0 if crossed else d_pair:.2f} pt)",
                })

    return {
        "ok": len(collisions) == 0,
        "panel4_scale": s,
        "arrow_count": len(all_arrows),
        "collisions": collisions,
        "warnings": warnings,
        "arrows": arrow_summaries,
    }


def compute_panel4_bounds(struct_cfg, scale=1.0):
    """Compute local (min_x, max_x, min_y, max_y, cap_dy) for Panel 4 (corr_2d)."""
    atoms = struct_cfg["atoms"]
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    xs_b, ys_b = [], []
    for a in atoms:
        ax, ay = float(a["x"]) * scale, float(a["y"]) * scale
        rect = _hetero_label_rect(a, scale)
        if rect is not None:
            xs_b.extend([rect[0], rect[2]])
            ys_b.extend([rect[1], rect[3]])
        else:
            xs_b.append(ax)
            ys_b.append(ay)
    for key in ("hmbc_arrows", "noesy_arrows"):
        for arr in struct_cfg.get(key, []):
            t_pt = resolve_arrow_pt(atom_pos, arr["tail"], scale)
            h_pt = resolve_arrow_pt(atom_pos, arr["head"], scale)
            for px, py in sample_arc_points(t_pt, h_pt, float(arr["angle"]), n_samples=24):
                xs_b.append(px)
                ys_b.append(py)
    max_atom_y = max(float(a["y"]) * scale for a in atoms)
    base_cap_dy = float(struct_cfg.get("caption_offset_y", max(float(a["y"]) for a in atoms) + 18.0)) * scale
    max_content_y = max(ys_b) if ys_b else max_atom_y
    cap_dy = max(base_cap_dy, max_content_y + 16.0)
    return min(xs_b), max(xs_b), min(ys_b), max(ys_b), cap_dy


def nearest_atom_key(atoms, x, y, carbons_only=False):
    cands = [a for a in atoms if (not carbons_only or int(a.get("element", 6)) == 6)]
    if not cands:
        cands = atoms
    best = min(cands, key=lambda a: math.hypot(float(a["x"]) - x, float(a["y"]) - y))
    return best["key"]


def resolve_carbon_number_pt(struct_cfg, atom_pos, cn, scale):
    nx, ny = float(cn["x"]), float(cn["y"])
    if abs(scale - 1.0) < 1e-6:
        return (nx, ny)
    akey = cn.get("atom")
    if not akey or akey not in atom_pos:
        akey = nearest_atom_key(struct_cfg["atoms"], nx, ny, carbons_only=True)
    ax, ay = atom_pos[akey]
    off_scale = float(struct_cfg.get("panel5_num_offset_scale", 1.0 + 0.25 * (scale - 1.0)))
    return (ax * scale + (nx - ax) * off_scale, ay * scale + (ny - ay) * off_scale)


def get_panel5_shifts(struct_cfg):
    explicit = struct_cfg.get("panel5_shift_annotations")
    if explicit:
        return explicit, True
    return struct_cfg.get("shift_annotations", []), False


def resolve_shift_pt(struct_cfg, atom_pos, sh, scale, is_explicit_panel5=False):
    if isinstance(sh, dict) and "atom" in sh:
        ax, ay = atom_pos[sh["atom"]]
        dx, dy = float(sh.get("dx", 0.0)), float(sh.get("dy", 0.0))
        if is_explicit_panel5 or abs(scale - 1.0) < 1e-6:
            return (ax * scale + dx, ay * scale + dy)
        off_scale = float(struct_cfg.get("panel5_shift_offset_scale", 1.0 + 0.25 * (scale - 1.0)))
        return (ax * scale + dx * off_scale, ay * scale + dy * off_scale)
    x, y = float(sh["x"]), float(sh["y"])
    if is_explicit_panel5 or abs(scale - 1.0) < 1e-6:
        return (x, y)
    akey = nearest_atom_key(struct_cfg["atoms"], x, y, carbons_only=False)
    ax, ay = atom_pos[akey]
    off_scale = float(struct_cfg.get("panel5_shift_offset_scale", 1.0 + 0.25 * (scale - 1.0)))
    return (ax * scale + (x - ax) * off_scale, ay * scale + (y - ay) * off_scale)


def compute_panel5_bounds(struct_cfg, scale):
    """Compute local (min_x, max_x, min_y, max_y, cap_dy) for scaled Panel 5."""
    atoms = struct_cfg["atoms"]
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    xs_b, ys_b = [], []
    for a in atoms:
        ax, ay = float(a["x"]) * scale, float(a["y"]) * scale
        lbl = a.get("label") or ""
        if lbl:
            est_w = max(8.0, len(lbl) * 6.8)
            align = a.get("align", "Left")
            if align == "Right":
                xs_b.extend([ax + 4.0 - est_w, ax + 4.0])
            elif align == "Center":
                xs_b.extend([ax - est_w / 2.0, ax + est_w / 2.0])
            else:
                xs_b.extend([ax - 4.0, ax - 4.0 + est_w])
            ys_b.extend([ay - 6.0, ay + 6.0])
        else:
            xs_b.append(ax)
            ys_b.append(ay)

    cn_fs = float(struct_cfg.get("panel5_carbon_num_size", 6.5))
    for cn in struct_cfg.get("carbon_numbers", []):
        nx, ny = resolve_carbon_number_pt(struct_cfg, atom_pos, cn, scale)
        hw = max(3.0, len(str(cn["text"])) * cn_fs * 0.35)
        xs_b.extend([nx - hw, nx + hw])
        ys_b.extend([ny - cn_fs * 0.6, ny + cn_fs * 0.6])

    shifts, is_explicit = get_panel5_shifts(struct_cfg)
    def_sh_fs = float(struct_cfg.get("panel5_shift_size", 7.0))
    for sh in shifts:
        sx, sy = resolve_shift_pt(struct_cfg, atom_pos, sh, scale, is_explicit)
        fs = float(sh.get("size", def_sh_fs))
        est_w = len(str(sh["text"])) * fs * 0.60
        align = sh.get("align", "Center")
        if align == "Right":
            xs_b.extend([sx - est_w, sx])
        elif align == "Left":
            xs_b.extend([sx, sx + est_w])
        else:
            xs_b.extend([sx - est_w / 2.0, sx + est_w / 2.0])
        ys_b.extend([sy - fs * 0.65, sy + fs * 0.65])

    max_atom_y = max(float(a["y"]) * scale for a in atoms)
    base_cap_dy = float(struct_cfg.get("caption_offset_y", max(float(a["y"]) for a in atoms) + 18.0)) * scale
    max_content_y = max(ys_b) if ys_b else max_atom_y
    cap_dy = max(base_cap_dy, max_content_y + 18.0)
    return min(xs_b), max(xs_b), min(ys_b), max(ys_b), cap_dy


def find_small_rings(atom_keys, bonds, max_size=6):
    """Detect chordless 3..max_size membered small rings on a molecular graph."""
    key_list = list(atom_keys)
    order_idx = {k: i for i, k in enumerate(key_list)}
    adj = {k: [] for k in key_list}
    adj_set = {k: set() for k in key_list}
    for b in bonds:
        u, v = b["b"], b["e"]
        if u in adj and v in adj and u != v:
            if v not in adj_set[u]:
                adj[u].append(v)
                adj_set[u].add(v)
            if u not in adj_set[v]:
                adj[v].append(u)
                adj_set[v].add(u)

    rings, seen = [], set()
    for start in key_list:
        start_i = order_idx[start]
        stack = [(start, [start])]
        while stack:
            curr, path = stack.pop()
            for nb in adj[curr]:
                if nb == start and len(path) >= 3:
                    key = frozenset(path)
                    if key not in seen:
                        # Chordless check: no bond between non-adjacent ring vertices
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
                elif nb not in path and len(path) < max_size and order_idx[nb] > start_i:
                    stack.append((nb, path + [nb]))
    rings.sort(key=len)
    return rings


def bond_smallest_ring(b_key, e_key, rings):
    """Return the smallest 3..6-membered ring containing both endpoints of bond (b_key, e_key), or None."""
    for r in rings:
        if b_key in r and e_key in r:
            return r
    return None


def _point_in_polygon(px, py, poly):
    """Ray-casting point-in-polygon check; returns True if (px, py) lies strictly inside poly."""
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


def _rect_to_rect_dist(r1, r2):
    dx = max(r2[0] - r1[2], r1[0] - r2[2], 0.0)
    dy = max(r2[1] - r1[3], r1[1] - r2[3], 0.0)
    return math.hypot(dx, dy)


def _segment_to_rect_dist_2d(p1, p2, rect):
    """Exact Euclidean distance from segment (p1, p2) to axis-aligned rect (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = rect
    ax, ay = p1
    bx, by = p2
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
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

    best = min(_point_to_rect_dist(ax, ay, x0, y0, x1, y1),
               _point_to_rect_dist(bx, by, x0, y0, x1, y1))
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        d = _point_to_segment_dist(cx, cy, ax, ay, bx, by)
        if d < best:
            best = d
    return best


def build_fragment_xml(idg, zgen, struct_cfg, comp_label, ox, oy, mode, scale_override=None):
    """
    mode:
      'black_unnum'      : pure black unnumbered (SI, strictly 14.40 pt ACS 1996)
      'black_num'        : pure black numbered (backup, strictly 14.40 pt ACS 1996)
      'colored_num'      : multi-heteroatom colored-bold numbered (Word table, 14.40 pt)
      'corr_2d'          : black-bold heteroatoms + COSY/HMBC/NOESY correlations (14.40 pt)
      'black_num_shifts' : pure black numbered + 13C (black) & 1H (blue) chemical shifts
                           (independently enlarged by panel5_scale, default 1.50 -> 21.60 pt)
    """
    atoms = struct_cfg["atoms"]
    bonds = struct_cfg["bonds"]
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    rings = find_small_rings([a["key"] for a in atoms], bonds, max_size=6)
    scale = get_panel_scale(struct_cfg, mode, scale_override)

    frag_id = idg.next()
    frag_z = zgen.next()
    node_ids = {}
    lines = []
    xs, ys = [], []

    for a in atoms:
        nid = idg.next(); nz = zgen.next()
        node_ids[a["key"]] = nid
        x, y = ox + float(a["x"]) * scale, oy + float(a["y"]) * scale
        xs.append(x); ys.append(y)
        elem = int(a.get("element", 6))
        lbl = a.get("label")
        if elem == 6 and not lbl:
            lines.append(f'  <n id="{nid}" p="{x:.2f} {y:.2f}" Z="{nz}" AS="N"/>')
        else:
            nh = a.get("num_h", 0)
            align = a.get("align", "Left")
            if mode == "colored_num":
                col_idx = ELEM_COLOR_IDX.get(elem, 0)
                face_main = "97"
                col_attr = f' color="{col_idx}"' if col_idx != 0 else ""
            elif mode == "corr_2d":
                col_idx = 0
                face_main = "97"
                col_attr = ""
            else:
                col_idx = 0
                face_main = "96"
                col_attr = ""

            est_w = max(7.8, len(lbl) * 6.8)
            if align == "Right":
                tx = x + 3.90
                bb = f'{tx-est_w:.2f} {y-4.60:.2f} {tx:.2f} {y+4.00:.2f}'
                align_attr = ' LabelJustification="Right" Justification="Right" LabelAlignment="Right"'
            else:
                tx = x - 3.90
                bb = f'{tx:.2f} {y-4.60:.2f} {tx+est_w:.2f} {y+4.00:.2f}'
                align_attr = ' LabelJustification="Left" LabelAlignment="Left"' if len(lbl) > 1 else ' LabelJustification="Left"'

            s_runs = []
            for seg, is_sub in split_formula_runs(lbl):
                fcode = "33" if (is_sub and face_main == "97") else ("32" if is_sub else face_main)
                s_runs.append(f'<s font="3" size="10" color="{col_idx}" face="{fcode}">{seg}</s>')
            lines.append(
                f'  <n id="{nid}" p="{x:.2f} {y:.2f}" Z="{nz}"{col_attr} Element="{elem}" NumHydrogens="{nh}" NeedsClean="yes" AS="N">'
                f'<t p="{tx:.2f} {y+3.90:.2f}" BoundingBox="{bb}"{col_attr}{align_attr}>'
                f'{"".join(s_runs)}</t></n>'
            )

    for b in bonds:
        bid = idg.next(); bz = zgen.next()
        attrs = [f'id="{bid}"', f'Z="{bz}"', f'B="{node_ids[b["b"]]}"', f'E="{node_ids[b["e"]]}"']
        order = int(b.get("order", 1))
        if order != 1:
            attrs.append(f'Order="{order}"')
            in_ring = (order == 2 and bond_smallest_ring(b["b"], b["e"], rings) is not None)
            # CRITICAL ChemDraw CDXML rule: NEVER emit DoublePosition="Left"/"Right" on 3-6 membered
            # ring double bonds (CDXML uses Cartesian y-up so screen-Right draws OUTSIDE the ring in
            # ChemDraw 14/18/20+!). Omitting DoublePosition lets ChemDraw's native ring engine keep
            # every ring double bond strictly inside the ring.
            if not in_ring and b.get("double_pos"):
                attrs.append(f'DoublePosition="{b["double_pos"]}"')
        if b.get("stereo") == "Wedged":
            attrs.append('Display="WedgeBegin"')
        elif b.get("stereo") == "Hashed":
            attrs.append('Display="WedgedHashBegin"')
        if mode == "corr_2d" and b.get("cosy", False):
            attrs.append('color="4"')
            attrs.append('Display="Bold"')
        attrs.append('BS="N"')
        lines.append(f'  <b {" ".join(attrs)}/>')

    frag_bb = f'{min(xs)-8:.2f} {min(ys)-8:.2f} {max(xs)+14:.2f} {max(ys)+8:.2f}'
    xml_parts = [f'<fragment id="{frag_id}" BoundingBox="{frag_bb}" Z="{frag_z}">'] + lines + ['</fragment>']

    # Carbon numbers: 6.0 pt on Panels 2 & 3; 6.5 pt anchored tightly to nearest carbon on scaled Panel 5
    if mode in ("black_num", "colored_num", "black_num_shifts"):
        cn_fs = float(struct_cfg.get("panel5_carbon_num_size", 6.5)) if mode == "black_num_shifts" else 6.0
        for cn in struct_cfg.get("carbon_numbers", []):
            tid = idg.next(); tz = zgen.next()
            nx, ny = resolve_carbon_number_pt(struct_cfg, atom_pos, cn, scale)
            txt = str(cn["text"])
            est_w = max(3.6, len(txt) * cn_fs * 0.56)
            px, py = ox + nx - est_w / 2.0, oy + ny + cn_fs * 0.36
            bb = f'{px:.2f} {py-cn_fs*0.9:.2f} {px+est_w:.2f} {py+1.5:.2f}'
            xml_parts.append(
                f'<t id="{tid}" p="{px:.2f} {py:.2f}" BoundingBox="{bb}" Z="{tz}" '
                f'InterpretChemically="no" LineHeight="auto">'
                f'<s font="3" size="{cn_fs:.1f}" color="0">{txt}</s></t>'
            )

    # Chemical shift annotations (Panel 5: 13C black color="0", 1H blue color="8", default Arial 7.0 pt)
    if mode == "black_num_shifts":
        shifts, is_explicit = get_panel5_shifts(struct_cfg)
        def_sh_fs = float(struct_cfg.get("panel5_shift_size", 7.0 if scale > 1.05 else 6.5))
        for sh in shifts:
            sx, sy = resolve_shift_pt(struct_cfg, atom_pos, sh, scale, is_explicit)
            txt = str(sh["text"])
            kind = str(sh.get("kind", "C")).upper()
            align = sh.get("align", "Center")
            col_idx = "8" if kind == "H" else "0"
            col_attr = ' color="8"' if kind == "H" else ""
            fs = float(sh.get("size", def_sh_fs))
            est_w = len(txt) * fs * 0.56
            px = ox + sx
            py = oy + sy + fs * 0.36
            if align == "Right":
                bb = f'{px-est_w:.2f} {py-fs*0.9:.2f} {px:.2f} {py+1.5:.2f}'
                j_attr = ' CaptionJustification="Right" Justification="Right"'
            elif align == "Left":
                bb = f'{px:.2f} {py-fs*0.9:.2f} {px+est_w:.2f} {py+1.5:.2f}'
                j_attr = ' CaptionJustification="Left" Justification="Left"'
            else:
                bb = f'{px-est_w/2:.2f} {py-fs*0.9:.2f} {px+est_w/2:.2f} {py+1.5:.2f}'
                j_attr = ' CaptionJustification="Center" Justification="Center"'
            tid = idg.next(); tz = zgen.next()
            xml_parts.append(
                f'<t id="{tid}" p="{px:.2f} {py:.2f}" BoundingBox="{bb}" Z="{tz}"{col_attr} '
                f'InterpretChemically="no"{j_attr} LineHeight="auto">'
                f'<s font="3" size="{fs:.1f}" color="{col_idx}">{txt}</s></t>'
            )

    if mode == "corr_2d":
        for arr in struct_cfg.get("hmbc_arrows", []):
            t_loc = resolve_arrow_pt(atom_pos, arr["tail"], scale)
            h_loc = resolve_arrow_pt(atom_pos, arr["head"], scale)
            ang = float(arr["angle"])
            arc = compute_arc_params((ox + t_loc[0], oy + t_loc[1]), (ox + h_loc[0], oy + h_loc[1]), ang)
            aid = idg.next(); az = zgen.next()
            tx, ty = arc["tail"]; hx, hy = arc["head"]; cx, cy = arc["center"]
            majx, majy = arc["major"]; minx, miny = arc["minor"]
            xml_parts.append(
                f'<arrow id="{aid}" BoundingBox="{min(tx,hx)-2:.2f} {min(ty,hy)-2:.2f} {max(tx,hx)+2:.2f} {max(ty,hy)+2:.2f}" Z="{az}" '
                f'color="8" FillType="None" ArrowheadHead="Full" ArrowheadType="Solid" '
                f'HeadSize="800" ArrowheadCenterSize="700" ArrowheadWidth="200" AngularSize="{ang:.1f}" '
                f'Head3D="{hx:.2f} {hy:.2f} 0" Tail3D="{tx:.2f} {ty:.2f} 0" '
                f'Center3D="{cx:.2f} {cy:.2f} 0" MajorAxisEnd3D="{majx:.2f} {majy:.2f} 0" '
                f'MinorAxisEnd3D="{minx:.2f} {miny:.2f} 0"/>'
            )
        for arr in struct_cfg.get("noesy_arrows", []):
            t_loc = resolve_arrow_pt(atom_pos, arr["tail"], scale)
            h_loc = resolve_arrow_pt(atom_pos, arr["head"], scale)
            ang = float(arr["angle"])
            arc = compute_arc_params((ox + t_loc[0], oy + t_loc[1]), (ox + h_loc[0], oy + h_loc[1]), ang)
            aid = idg.next(); az = zgen.next()
            tx, ty = arc["tail"]; hx, hy = arc["head"]; cx, cy = arc["center"]
            majx, majy = arc["major"]; minx, miny = arc["minor"]
            xml_parts.append(
                f'<arrow id="{aid}" BoundingBox="{min(tx,hx)-2:.2f} {min(ty,hy)-2:.2f} {max(tx,hx)+2:.2f} {max(ty,hy)+2:.2f}" Z="{az}" '
                f'color="9" LineType="Dashed" FillType="None" ArrowheadHead="Full" ArrowheadTail="Full" ArrowheadType="Solid" '
                f'HeadSize="800" ArrowheadCenterSize="700" ArrowheadWidth="200" AngularSize="{ang:.1f}" '
                f'Head3D="{hx:.2f} {hy:.2f} 0" Tail3D="{tx:.2f} {ty:.2f} 0" '
                f'Center3D="{cx:.2f} {cy:.2f} 0" MajorAxisEnd3D="{majx:.2f} {majy:.2f} 0" '
                f'MinorAxisEnd3D="{minx:.2f} {miny:.2f} 0"/>'
            )

    cap_dx = float(struct_cfg.get("caption_offset_x", 0.0)) * scale
    if mode == "black_num_shifts":
        _, _, _, _, cap_dy = compute_panel5_bounds(struct_cfg, scale)
    elif mode == "corr_2d" and abs(scale - 1.0) > 1e-6:
        _, _, _, _, cap_dy = compute_panel4_bounds(struct_cfg, scale)
    else:
        cap_dy = float(struct_cfg.get("caption_offset_y", max(float(a["y"]) for a in atoms) + 18.0))

    lid = idg.next(); lz = zgen.next()
    lx_c, ly_c = ox + cap_dx, oy + cap_dy
    xml_parts.append(
        f'<t id="{lid}" p="{lx_c:.2f} {ly_c:.2f}" BoundingBox="{lx_c-20:.2f} {ly_c-9:.2f} {lx_c+20:.2f} {ly_c+2.5:.2f}" '
        f'Z="{lz}" InterpretChemically="no" CaptionJustification="Center" Justification="Center" LineHeight="auto">'
        f'<s font="3" size="10" color="0" face="1">{comp_label}</s></t>'
    )
    return "\n".join(xml_parts)


def build_legend_xml(idg, zgen, lx, ly, has_cosy, has_hmbc, noesy_label=None):
    parts = []
    cur_y = ly
    if has_cosy:
        # Use non-chemical bold red <arrow> without arrowhead so ChemDraw NEVER shows a red squiggly chemical warning!
        aid = idg.next(); az = zgen.next()
        parts.append(
            f'<arrow id="{aid}" BoundingBox="{lx:.2f} {cur_y-1:.2f} {lx+18:.2f} {cur_y+1:.2f}" Z="{az}" '
            f'color="4" LineType="Bold" FillType="None" '
            f'Head3D="{lx+18:.2f} {cur_y:.2f} 0" Tail3D="{lx:.2f} {cur_y:.2f} 0"/>'
        )
        t1 = idg.next(); tz1 = zgen.next()
        parts.append(
            f'<t id="{t1}" p="{lx+26:.2f} {cur_y+3.6:.2f}" BoundingBox="{lx+26:.2f} {cur_y-5.5:.2f} {lx+56:.2f} {cur_y+5.0:.2f}" '
            f'Z="{tz1}" InterpretChemically="no" LineHeight="auto">'
            f'<s font="3" size="10" color="0">COSY</s></t>'
        )
        cur_y += 19.0
    if has_hmbc:
        arc = compute_arc_params((lx, cur_y + 1.5), (lx + 18.0, cur_y + 1.5), -70.0)
        aid = idg.next(); az = zgen.next()
        tx, ty = arc["tail"]; hx, hy = arc["head"]; cx, cy = arc["center"]
        majx, majy = arc["major"]; minx, miny = arc["minor"]
        parts.append(
            f'<arrow id="{aid}" BoundingBox="{lx:.2f} {cur_y-4:.2f} {lx+18:.2f} {cur_y+3:.2f}" Z="{az}" '
            f'color="8" FillType="None" ArrowheadHead="Full" ArrowheadType="Solid" '
            f'HeadSize="800" ArrowheadCenterSize="700" ArrowheadWidth="200" AngularSize="-70.0" '
            f'Head3D="{hx:.2f} {hy:.2f} 0" Tail3D="{tx:.2f} {ty:.2f} 0" '
            f'Center3D="{cx:.2f} {cy:.2f} 0" MajorAxisEnd3D="{majx:.2f} {majy:.2f} 0" '
            f'MinorAxisEnd3D="{minx:.2f} {miny:.2f} 0"/>'
        )
        t2 = idg.next(); tz2 = zgen.next()
        parts.append(
            f'<t id="{t2}" p="{lx+26:.2f} {cur_y+3.6:.2f}" BoundingBox="{lx+26:.2f} {cur_y-5.5:.2f} {lx+56:.2f} {cur_y+5.0:.2f}" '
            f'Z="{tz2}" InterpretChemically="no" LineHeight="auto">'
            f'<s font="3" size="10" color="0">HMBC</s></t>'
        )
        cur_y += 19.0
    if noesy_label:
        arc = compute_arc_params((lx, cur_y + 1.5), (lx + 18.0, cur_y + 1.5), -70.0)
        aid = idg.next(); az = zgen.next()
        tx, ty = arc["tail"]; hx, hy = arc["head"]; cx, cy = arc["center"]
        majx, majy = arc["major"]; minx, miny = arc["minor"]
        parts.append(
            f'<arrow id="{aid}" BoundingBox="{lx:.2f} {cur_y-4:.2f} {lx+18:.2f} {cur_y+3:.2f}" Z="{az}" '
            f'color="9" LineType="Dashed" FillType="None" ArrowheadHead="Full" ArrowheadTail="Full" ArrowheadType="Solid" '
            f'HeadSize="800" ArrowheadCenterSize="700" ArrowheadWidth="200" AngularSize="-70.0" '
            f'Head3D="{hx:.2f} {hy:.2f} 0" Tail3D="{tx:.2f} {ty:.2f} 0" '
            f'Center3D="{cx:.2f} {cy:.2f} 0" MajorAxisEnd3D="{majx:.2f} {majy:.2f} 0" '
            f'MinorAxisEnd3D="{minx:.2f} {miny:.2f} 0"/>'
        )
        t3 = idg.next(); tz3 = zgen.next()
        parts.append(
            f'<t id="{t3}" p="{lx+26:.2f} {cur_y+3.6:.2f}" BoundingBox="{lx+26:.2f} {cur_y-5.5:.2f} {lx+66:.2f} {cur_y+5.0:.2f}" '
            f'Z="{tz3}" InterpretChemically="no" LineHeight="auto">'
            f'<s font="3" size="10" color="0">{noesy_label}</s></t>'
        )
    return "\n".join(parts)


def build_shift_legend_xml(idg, zgen, lx, ly):
    """Compact pure-ASCII color legend beside Panel 5 (13C black, 1H blue)."""
    t1 = idg.next(); tz1 = zgen.next()
    t2 = idg.next(); tz2 = zgen.next()
    return "\n".join([
        f'<t id="{t1}" p="{lx:.2f} {ly:.2f}" BoundingBox="{lx:.2f} {ly-8:.2f} {lx+68:.2f} {ly+2:.2f}" '
        f'Z="{tz1}" InterpretChemically="no" LineHeight="auto">'
        f'<s font="3" size="8" color="0" face="64">13</s><s font="3" size="8" color="0">C shift (ppm)</s></t>',
        f'<t id="{t2}" p="{lx:.2f} {ly+15:.2f}" BoundingBox="{lx:.2f} {ly+7:.2f} {lx+68:.2f} {ly+17:.2f}" '
        f'Z="{tz2}" color="8" InterpretChemically="no" LineHeight="auto">'
        f'<s font="3" size="8" color="8" face="64">1</s><s font="3" size="8" color="8">H shift (ppm)</s></t>',
    ])


# ==============================================================================
# PyMuPDF Vector Renderer (exact match to CDXML ACS 1996 specs)
# ==============================================================================
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT_ARIAL = fitz.Font(fontfile=os.path.join(FONT_DIR, "arial.ttf"))
FONT_ARIAL_BD = fitz.Font(fontfile=os.path.join(FONT_DIR, "arialbd.ttf"))


def trim_segment(p1, p2, trim1, trim2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return p1, p2
    ux, uy = dx / L, dy / L
    return (p1[0] + ux * trim1, p1[1] + uy * trim1), (p2[0] - ux * trim2, p2[1] - uy * trim2)


def draw_curved_arrow(page, tail, head, ang_deg, color=(0.0, 0.0, 1.0), lw=0.65, dashed=False, double_head=False):
    arc = compute_arc_params(tail, head, ang_deg)
    cx, cy = arc["center"]
    R_arc = arc["R"]
    tx, ty = tail; hx, hy = head
    th0 = math.atan2(ty - cy, tx - cx)
    sweep = math.radians(-ang_deg)

    head_len = 3.2
    head_half_w = 1.15
    d_ang = (head_len * 0.72) / R_arc
    start_a = th0 + (math.copysign(d_ang, sweep) if double_head else 0.0)
    end_a = th0 + sweep - math.copysign(d_ang, sweep)
    eff_sweep = end_a - start_a
    steps = max(28, int(abs(math.degrees(eff_sweep)) / 2.0))
    pts = [fitz.Point(cx + R_arc * math.cos(start_a + eff_sweep * i / steps),
                      cy + R_arc * math.sin(start_a + eff_sweep * i / steps))
           for i in range(steps + 1)]

    sh1 = page.new_shape()
    sh1.draw_polyline(pts)
    sh1.finish(color=color, fill=None, width=lw, lineCap=1, lineJoin=1,
               closePath=False, dashes="[2.2 1.8] 0" if dashed else None)
    sh1.commit()

    def draw_head(px, py, angle_at_tip, direction_sign):
        tan_x = -direction_sign * math.sin(angle_at_tip)
        tan_y = direction_sign * math.cos(angle_at_tip)
        nrm_x, nrm_y = -tan_y, tan_x
        tip = fitz.Point(px, py)
        bx, by = px - head_len * tan_x, py - head_len * tan_y
        nx, ny = px - head_len * 0.75 * tan_x, py - head_len * 0.75 * tan_y
        sh2 = page.new_shape()
        sh2.draw_polyline([
            tip,
            fitz.Point(bx + head_half_w * nrm_x, by + head_half_w * nrm_y),
            fitz.Point(nx, ny),
            fitz.Point(bx - head_half_w * nrm_x, by - head_half_w * nrm_y),
        ])
        sh2.finish(color=color, fill=color, width=0.05, closePath=True)
        sh2.commit()

    sgn = 1.0 if sweep > 0 else -1.0
    draw_head(hx, hy, th0 + sweep, sgn)
    if double_head:
        draw_head(tx, ty, th0, -sgn)


def draw_formula_label(page, x, y, label, align, fnt, color, fs=10.0):
    runs = split_formula_runs(label)
    widths = [fnt.text_length(s, fontsize=fs * (0.72 if sub else 1.0)) for s, sub in runs]
    total_w = sum(widths)
    if align == "Right":
        last_w = fnt.text_length(label[-1], fontsize=fs)
        cx = x + last_w / 2.0 - total_w
    elif align == "Center":
        cx = x - total_w / 2.0
    else:
        first_w = fnt.text_length(label[0], fontsize=fs)
        cx = x - first_w / 2.0

    base_y = y + 3.58
    tw = fitz.TextWriter(page.rect)
    for (seg, is_sub), w in zip(runs, widths):
        cur_fs = fs * (0.72 if is_sub else 1.0)
        dy = 2.1 if is_sub else 0.0
        tw.append((cx, base_y + dy), seg, font=fnt, fontsize=cur_fs)
        cx += w
    tw.write_text(page, color=color)


def draw_structure_vector(page, struct_cfg, comp_label, ox, oy, mode, scale_override=None):
    atoms = struct_cfg["atoms"]
    bonds = struct_cfg["bonds"]
    atom_map = {a["key"]: a for a in atoms}
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    rings = find_small_rings([a["key"] for a in atoms], bonds, max_size=6)
    scale = get_panel_scale(struct_cfg, mode, scale_override)
    B_LEN = 14.40

    def ring_inward_sgn(b_rec, p1, p2):
        r = bond_smallest_ring(b_rec["b"], b_rec["e"], rings)
        if r is None:
            return None
        rcx = sum(ox + atom_pos[k][0] * scale for k in r) / len(r)
        rcy = sum(oy + atom_pos[k][1] * scale for k in r) / len(r)
        dx_r, dy_r = p2[0] - p1[0], p2[1] - p1[1]
        cross = dx_r * (rcy - p1[1]) - dy_r * (rcx - p1[0])
        return 1.0 if cross > 0.0 else -1.0

    cosy_edges = []
    for b in bonds:
        if mode == "corr_2d" and b.get("cosy", False):
            cosy_edges.append(b)
            continue
        a1, a2 = atom_map[b["b"]], atom_map[b["e"]]
        p1 = (ox + float(a1["x"]) * scale, oy + float(a1["y"]) * scale)
        p2 = (ox + float(a2["x"]) * scale, oy + float(a2["y"]) * scale)
        has_h1 = (int(a1.get("element", 6)) != 6 or bool(a1.get("label")))
        has_h2 = (int(a2.get("element", 6)) != 6 or bool(a2.get("label")))
        t1 = 5.6 if has_h1 else 0.0
        t2 = 5.6 if has_h2 else 0.0
        q1, q2 = trim_segment(p1, p2, t1, t2)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        nx, ny = -dy / L, dx / L
        # Panels 1-4 stay strictly ACS 1996 (14.40 * 0.18); scaled Panel 5 scales double-bond spacing with actual L
        sep = (L * 0.17) if abs(scale - 1.0) > 1e-6 else (B_LEN * 0.18)
        order = int(b.get("order", 1))
        dpos = b.get("double_pos", "Center")
        inward_sgn = ring_inward_sgn(b, p1, p2) if order == 2 else None

        sh = page.new_shape()
        if order == 1:
            sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
            sh.finish(color=(0, 0, 0), width=0.65, lineCap=1)
        elif order == 2:
            if inward_sgn is None and dpos == "Center":
                half = sep / 2.0
                sh.draw_line(fitz.Point(q1[0] + nx * half, q1[1] + ny * half),
                             fitz.Point(q2[0] + nx * half, q2[1] + ny * half))
                sh.draw_line(fitz.Point(q1[0] - nx * half, q1[1] - ny * half),
                             fitz.Point(q2[0] - nx * half, q2[1] - ny * half))
            else:
                sgn = inward_sgn if inward_sgn is not None else (1.0 if dpos == "Right" else -1.0)
                sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
                # Trim offset secondary pi-bond by heteroatom clearance (+0.6 pt beyond main bond trim)
                st1 = max(t1 + 0.6, 2.0 * scale) if has_h1 else (2.0 * scale)
                st2 = max(t2 + 0.6, 2.0 * scale) if has_h2 else (2.0 * scale)
                s1, s2 = trim_segment(p1, p2, st1, st2)
                sh.draw_line(fitz.Point(s1[0] + sgn * nx * sep, s1[1] + sgn * ny * sep),
                             fitz.Point(s2[0] + sgn * nx * sep, s2[1] + sgn * ny * sep))
            sh.finish(color=(0, 0, 0), width=0.65, lineCap=1)
        elif order == 3:
            sh.draw_line(fitz.Point(*q1), fitz.Point(*q2))
            sh.draw_line(fitz.Point(q1[0] + nx * sep, q1[1] + ny * sep),
                         fitz.Point(q2[0] + nx * sep, q2[1] + ny * sep))
            sh.draw_line(fitz.Point(q1[0] - nx * sep, q1[1] - ny * sep),
                         fitz.Point(q2[0] - nx * sep, q2[1] - ny * sep))
            sh.finish(color=(0, 0, 0), width=0.65, lineCap=1)
        sh.commit()

    if mode == "corr_2d" and cosy_edges:
        for b in cosy_edges:
            a1, a2 = atom_map[b["b"]], atom_map[b["e"]]
            p1 = (ox + float(a1["x"]) * scale, oy + float(a1["y"]) * scale)
            p2 = (ox + float(a2["x"]) * scale, oy + float(a2["y"]) * scale)
            has_h1 = (int(a1.get("element", 6)) != 6 or bool(a1.get("label")))
            has_h2 = (int(a2.get("element", 6)) != 6 or bool(a2.get("label")))
            t1 = 5.6 if has_h1 else 0.0
            t2 = 5.6 if has_h2 else 0.0
            q1, q2 = trim_segment(p1, p2, t1, t2)
            shc = page.new_shape()
            shc.draw_line(fitz.Point(*q1), fitz.Point(*q2))
            shc.finish(color=(1.0, 0.0, 0.0), width=2.0, lineCap=1, lineJoin=1)
            shc.commit()
            inward_sgn = ring_inward_sgn(b, p1, p2) if int(b.get("order", 1)) == 2 else None
            if int(b.get("order", 1)) == 2 and (inward_sgn is not None or b.get("double_pos") in ("Left", "Right")):
                dx, dy = p2[0] - p1[0], p2[1] - p1[1]
                L = math.hypot(dx, dy)
                nx, ny = -dy / L, dx / L
                sgn = inward_sgn if inward_sgn is not None else (1.0 if b["double_pos"] == "Right" else -1.0)
                sep = (L * 0.17) if abs(scale - 1.0) > 1e-6 else (B_LEN * 0.18)
                st1 = max(t1 + 0.6, 2.2 * scale) if has_h1 else (2.2 * scale)
                st2 = max(t2 + 0.6, 2.2 * scale) if has_h2 else (2.2 * scale)
                s1, s2 = trim_segment(p1, p2, st1, st2)
                shp = page.new_shape()
                shp.draw_line(fitz.Point(s1[0] + sgn * nx * sep, s1[1] + sgn * ny * sep),
                              fitz.Point(s2[0] + sgn * nx * sep, s2[1] + sgn * ny * sep))
                shp.finish(color=(0, 0, 0), width=0.65, lineCap=1)
                shp.commit()

    for a in atoms:
        lbl = a.get("label")
        if not lbl:
            continue
        elem = int(a.get("element", 6))
        x, y = ox + float(a["x"]) * scale, oy + float(a["y"]) * scale
        if mode == "colored_num":
            col = ELEM_COLOR_RGB.get(ELEM_COLOR_IDX.get(elem, 0), (0, 0, 0))
            fnt = FONT_ARIAL_BD
        elif mode == "corr_2d":
            col = (0, 0, 0)
            fnt = FONT_ARIAL_BD
        else:
            col = (0, 0, 0)
            fnt = FONT_ARIAL
        draw_formula_label(page, x, y, lbl, a.get("align", "Left"), fnt, col, fs=10.0)

    if mode in ("black_num", "colored_num", "black_num_shifts"):
        cn_fs = float(struct_cfg.get("panel5_carbon_num_size", 6.5)) if mode == "black_num_shifts" else 6.0
        for cn in struct_cfg.get("carbon_numbers", []):
            txt = str(cn["text"])
            nx, ny = resolve_carbon_number_pt(struct_cfg, atom_pos, cn, scale)
            w = FONT_ARIAL.text_length(txt, fontsize=cn_fs)
            tw = fitz.TextWriter(page.rect)
            tw.append((ox + nx - w / 2.0, oy + ny + cn_fs * 0.36), txt, font=FONT_ARIAL, fontsize=cn_fs)
            tw.write_text(page, color=(0, 0, 0))

    if mode == "black_num_shifts":
        shifts, is_explicit = get_panel5_shifts(struct_cfg)
        def_sh_fs = float(struct_cfg.get("panel5_shift_size", 7.0 if scale > 1.05 else 6.5))
        for sh in shifts:
            sx, sy = resolve_shift_pt(struct_cfg, atom_pos, sh, scale, is_explicit)
            txt = str(sh["text"])
            kind = str(sh.get("kind", "C")).upper()
            align = sh.get("align", "Center")
            fs = float(sh.get("size", def_sh_fs))
            col = (0.0, 0.0, 1.0) if kind == "H" else (0.0, 0.0, 0.0)
            w = FONT_ARIAL.text_length(txt, fontsize=fs)
            if align == "Right":
                tx = ox + sx - w
            elif align == "Left":
                tx = ox + sx
            else:
                tx = ox + sx - w / 2.0
            ty = oy + sy + fs * 0.36
            tw = fitz.TextWriter(page.rect)
            tw.append((tx, ty), txt, font=FONT_ARIAL, fontsize=fs)
            tw.write_text(page, color=col)

    if mode == "corr_2d":
        for arr in struct_cfg.get("hmbc_arrows", []):
            t = resolve_arrow_pt(atom_pos, arr["tail"], scale)
            h = resolve_arrow_pt(atom_pos, arr["head"], scale)
            draw_curved_arrow(page, (ox + t[0], oy + t[1]), (ox + h[0], oy + h[1]),
                              float(arr["angle"]), color=(0.0, 0.0, 1.0), lw=0.65)
        for arr in struct_cfg.get("noesy_arrows", []):
            t = resolve_arrow_pt(atom_pos, arr["tail"], scale)
            h = resolve_arrow_pt(atom_pos, arr["head"], scale)
            draw_curved_arrow(page, (ox + t[0], oy + t[1]), (ox + h[0], oy + h[1]),
                              float(arr["angle"]), color=(1.0, 0.0, 1.0), lw=0.65,
                              dashed=True, double_head=True)

    cap_dx = float(struct_cfg.get("caption_offset_x", 0.0)) * scale
    if mode == "black_num_shifts":
        _, _, _, _, cap_dy = compute_panel5_bounds(struct_cfg, scale)
    elif mode == "corr_2d" and abs(scale - 1.0) > 1e-6:
        _, _, _, _, cap_dy = compute_panel4_bounds(struct_cfg, scale)
    else:
        cap_dy = float(struct_cfg.get("caption_offset_y", max(float(a["y"]) for a in atoms) + 18.0))
    w_lbl = FONT_ARIAL_BD.text_length(comp_label, fontsize=10.0)
    tw_c = fitz.TextWriter(page.rect)
    tw_c.append((ox + cap_dx - w_lbl / 2.0, oy + cap_dy), comp_label, font=FONT_ARIAL_BD, fontsize=10.0)
    tw_c.write_text(page, color=(0, 0, 0))


def draw_legend_vector(page, lx, ly, has_cosy, has_hmbc, noesy_label=None):
    cur_y = ly
    if has_cosy:
        sh = page.new_shape()
        sh.draw_line(fitz.Point(lx, cur_y), fitz.Point(lx + 18.0, cur_y))
        sh.finish(color=(1.0, 0.0, 0.0), width=2.0, lineCap=1)
        sh.commit()
        tw = fitz.TextWriter(page.rect)
        tw.append((lx + 26.0, cur_y + 3.5), "COSY", font=FONT_ARIAL, fontsize=10.0)
        tw.write_text(page, color=(0, 0, 0))
        cur_y += 19.0
    if has_hmbc:
        draw_curved_arrow(page, (lx, cur_y + 1.5), (lx + 18.0, cur_y + 1.5), -70.0, color=(0.0, 0.0, 1.0), lw=0.75)
        tw = fitz.TextWriter(page.rect)
        tw.append((lx + 26.0, cur_y + 3.5), "HMBC", font=FONT_ARIAL, fontsize=10.0)
        tw.write_text(page, color=(0, 0, 0))
        cur_y += 19.0
    if noesy_label:
        draw_curved_arrow(page, (lx, cur_y + 1.5), (lx + 18.0, cur_y + 1.5), -70.0,
                          color=(1.0, 0.0, 1.0), lw=0.75, dashed=True, double_head=True)
        tw = fitz.TextWriter(page.rect)
        tw.append((lx + 26.0, cur_y + 3.5), noesy_label, font=FONT_ARIAL, fontsize=10.0)
        tw.write_text(page, color=(0, 0, 0))


def draw_shift_legend_vector(page, lx, ly):
    fs, sfs = 8.0, 5.6
    # 13C shift (ppm) in black
    tw1 = fitz.TextWriter(page.rect)
    tw1.append((lx, ly - 2.6), "13", font=FONT_ARIAL, fontsize=sfs)
    w13 = FONT_ARIAL.text_length("13", fontsize=sfs)
    tw1.append((lx + w13, ly), "C shift (ppm)", font=FONT_ARIAL, fontsize=fs)
    tw1.write_text(page, color=(0.0, 0.0, 0.0))
    # 1H shift (ppm) in blue
    tw2 = fitz.TextWriter(page.rect)
    tw2.append((lx, ly + 15.0 - 2.6), "1", font=FONT_ARIAL, fontsize=sfs)
    w1 = FONT_ARIAL.text_length("1", fontsize=sfs)
    tw2.append((lx + w1, ly + 15.0), "H shift (ppm)", font=FONT_ARIAL, fontsize=fs)
    tw2.write_text(page, color=(0.0, 0.0, 1.0))


def audit_label_placements(struct_cfg):
    """Pure-geometry pre-check for Panels 2/3 & Panel 5 carbon numbers, chemical shifts,
    and heteroatom double-bond secondary line clearance:
      1) Ring-interior exclusion (ray-casting inside 3-6 membered rings unless allow_inside_ring=True)
      2) Label-to-bond clearance >= 1.0 pt (including offset secondary double-bond lines!)
      3) Label-to-label / label-to-heteroatom clearance >= 0.8 pt
      4) Heteroatom ink-box vs secondary double-bond clearance (zero intrusion)."""
    atoms = struct_cfg["atoms"]
    bonds = struct_cfg["bonds"]
    atom_map = {a["key"]: a for a in atoms}
    atom_pos = {a["key"]: (float(a["x"]), float(a["y"])) for a in atoms}
    rings = find_small_rings([a["key"] for a in atoms], bonds, max_size=6)
    p5_scale = get_panel_scale(struct_cfg, "black_num_shifts")
    shifts_p5, is_explicit_p5 = get_panel5_shifts(struct_cfg)

    violations = []
    counts = {
        "labels_inside_ring": 0,
        "label_bond_collisions": 0,
        "label_overlaps": 0,
        "hetero_double_bond_collisions": 0,
    }

    panel_specs = [("Panels 2/3", 1.0, False)]
    if shifts_p5:
        panel_specs.append(("Panel 5", p5_scale, True))

    B_LEN = 14.40
    for panel_name, scale, include_shifts in panel_specs:
        # 1. Build scaled 3-6 membered ring polygons
        ring_polys = [
            [(atom_pos[k][0] * scale, atom_pos[k][1] * scale) for k in r]
            for r in rings
        ]

        # 2. Build rendered bond segments (single, primary double, secondary double, triple)
        bond_segs = []
        secondary_segs = []
        for b in bonds:
            a1, a2 = atom_map[b["b"]], atom_map[b["e"]]
            p1 = (float(a1["x"]) * scale, float(a1["y"]) * scale)
            p2 = (float(a2["x"]) * scale, float(a2["y"]) * scale)
            has_h1 = (int(a1.get("element", 6)) != 6 or bool(a1.get("label")))
            has_h2 = (int(a2.get("element", 6)) != 6 or bool(a2.get("label")))
            t1 = 5.6 if has_h1 else 0.0
            t2 = 5.6 if has_h2 else 0.0
            q1, q2 = trim_segment(p1, p2, t1, t2)
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            L = math.hypot(dx, dy)
            if L < 1e-6:
                continue
            nx, ny = -dy / L, dx / L
            sep = (L * 0.17) if abs(scale - 1.0) > 1e-6 else (B_LEN * 0.18)
            order = int(b.get("order", 1))
            dpos = b.get("double_pos", "Center")
            bname = f'{b["b"]}-{b["e"]}'
            if order == 1:
                bond_segs.append((bname, q1, q2))
            elif order == 2:
                r = bond_smallest_ring(b["b"], b["e"], rings)
                if r is None and dpos == "Center":
                    half = sep / 2.0
                    s_a1 = (q1[0] + nx * half, q1[1] + ny * half)
                    s_a2 = (q2[0] + nx * half, q2[1] + ny * half)
                    s_b1 = (q1[0] - nx * half, q1[1] - ny * half)
                    s_b2 = (q2[0] - nx * half, q2[1] - ny * half)
                    bond_segs.append((bname + " (double)", s_a1, s_a2))
                    bond_segs.append((bname + " (double)", s_b1, s_b2))
                else:
                    if r is not None:
                        rcx = sum(atom_pos[k][0] * scale for k in r) / len(r)
                        rcy = sum(atom_pos[k][1] * scale for k in r) / len(r)
                        cross = dx * (rcy - p1[1]) - dy * (rcx - p1[0])
                        sgn = 1.0 if cross > 0.0 else -1.0
                    else:
                        sgn = 1.0 if dpos == "Right" else -1.0
                    bond_segs.append((bname + " (double primary)", q1, q2))
                    st1 = max(t1 + 0.6, 2.0 * scale) if has_h1 else (2.0 * scale)
                    st2 = max(t2 + 0.6, 2.0 * scale) if has_h2 else (2.0 * scale)
                    s1, s2 = trim_segment(p1, p2, st1, st2)
                    p_sec1 = (s1[0] + sgn * nx * sep, s1[1] + sgn * ny * sep)
                    p_sec2 = (s2[0] + sgn * nx * sep, s2[1] + sgn * ny * sep)
                    bond_segs.append((bname + " (double secondary)", p_sec1, p_sec2))
                    secondary_segs.append((bname, p_sec1, p_sec2))
            elif order == 3:
                bond_segs.append((bname + " (triple)", q1, q2))
                bond_segs.append((bname + " (triple)", (q1[0] + nx * sep, q1[1] + ny * sep), (q2[0] + nx * sep, q2[1] + ny * sep)))
                bond_segs.append((bname + " (triple)", (q1[0] - nx * sep, q1[1] - ny * sep), (q2[0] - nx * sep, q2[1] - ny * sep)))

        # 3. Build heteroatom label true ink boxes
        hetero_boxes = []
        for a in atoms:
            lbl = a.get("label")
            if not lbl:
                continue
            ax, ay = float(a["x"]) * scale, float(a["y"]) * scale
            runs = split_formula_runs(lbl)
            total_w = sum(FONT_ARIAL_BD.text_length(s, fontsize=10.0 * (0.72 if sub else 1.0)) for s, sub in runs)
            align = a.get("align", "Left")
            if align == "Right":
                last_w = FONT_ARIAL_BD.text_length(lbl[-1], fontsize=10.0)
                x0 = ax + last_w / 2.0 - total_w
            elif align == "Center":
                x0 = ax - total_w / 2.0
            else:
                first_w = FONT_ARIAL_BD.text_length(lbl[0], fontsize=10.0)
                x0 = ax - first_w / 2.0
            hb = (x0, ay - 3.6, x0 + total_w, ay + 3.6)
            hetero_boxes.append((f'hetero:{a["key"]}({lbl})', hb))

        # Check secondary double-bond lines vs heteroatom ink boxes
        for bname, sp1, sp2 in secondary_segs:
            for hname, hb in hetero_boxes:
                d = _segment_to_rect_dist_2d(sp1, sp2, hb)
                if d < 0.5:
                    counts["hetero_double_bond_collisions"] += 1
                    violations.append({
                        "type": "hetero_double_bond_collision",
                        "panel": panel_name,
                        "bond": bname,
                        "heteroatom": hname,
                        "min_dist_pt": round(d, 2),
                        "message": f"{panel_name}: secondary double bond {bname} intrudes on {hname} (dist={d:.2f} pt < 0.5 pt)",
                    })

        # 4. Collect carbon number & shift true ink boxes
        label_items = []
        cn_fs = float(struct_cfg.get("panel5_carbon_num_size", 6.5)) if include_shifts else 6.0
        for cn in struct_cfg.get("carbon_numbers", []):
            txt = str(cn["text"])
            nx_c, ny_c = resolve_carbon_number_pt(struct_cfg, atom_pos, cn, scale)
            w = FONT_ARIAL.text_length(txt, fontsize=cn_fs)
            hh = cn_fs * 0.36
            rect = (nx_c - w / 2.0, ny_c - hh, nx_c + w / 2.0, ny_c + hh)
            label_items.append({
                "kind": "carbon_number",
                "text": txt,
                "cx": nx_c, "cy": ny_c, "rect": rect,
                "allow_inside_ring": bool(cn.get("allow_inside_ring", False)),
            })

        if include_shifts:
            def_sh_fs = float(struct_cfg.get("panel5_shift_size", 7.0 if scale > 1.05 else 6.5))
            for sh in shifts_p5:
                txt = str(sh["text"])
                sx, sy = resolve_shift_pt(struct_cfg, atom_pos, sh, scale, is_explicit_p5)
                fs = float(sh.get("size", def_sh_fs))
                w = FONT_ARIAL.text_length(txt, fontsize=fs)
                hh = fs * 0.36
                align = sh.get("align", "Center")
                if align == "Right":
                    x0, x1 = sx - w, sx
                elif align == "Left":
                    x0, x1 = sx, sx + w
                else:
                    x0, x1 = sx - w / 2.0, sx + w / 2.0
                rect = (x0, sy - hh, x1, sy + hh)
                label_items.append({
                    "kind": f'shift_{str(sh.get("kind", "C")).upper()}',
                    "text": txt,
                    "cx": 0.5 * (x0 + x1), "cy": sy, "rect": rect,
                    "allow_inside_ring": bool(sh.get("allow_inside_ring", False)),
                })

        # Check 1: Ring-interior exclusion
        for it in label_items:
            if it["allow_inside_ring"]:
                continue
            for r_idx, poly in enumerate(ring_polys):
                if _point_in_polygon(it["cx"], it["cy"], poly):
                    counts["labels_inside_ring"] += 1
                    violations.append({
                        "type": "label_inside_ring",
                        "panel": panel_name,
                        "kind": it["kind"],
                        "text": it["text"],
                        "ring_index": r_idx,
                        "center": [round(it["cx"], 2), round(it["cy"], 2)],
                        "message": f"{panel_name}: {it['kind']} '{it['text']}' center ({it['cx']:.1f}, {it['cy']:.1f}) lies inside small ring #{r_idx}; move outside the ring.",
                    })
                    break

        # Check 2: Bond & double-bond secondary line clearance >= 1.0 pt
        for it in label_items:
            best_d = float("inf")
            best_b = None
            for bname, bp1, bp2 in bond_segs:
                d = _segment_to_rect_dist_2d(bp1, bp2, it["rect"])
                if d < best_d:
                    best_d = d
                    best_b = bname
            if best_d < 1.0:
                counts["label_bond_collisions"] += 1
                violations.append({
                    "type": "label_bond_collision",
                    "panel": panel_name,
                    "kind": it["kind"],
                    "text": it["text"],
                    "bond": best_b,
                    "min_dist_pt": round(best_d, 2),
                    "message": f"{panel_name}: {it['kind']} '{it['text']}' too close to bond {best_b} (dist={best_d:.2f} pt < 1.0 pt).",
                })

        # Check 3: Label-to-label & label-to-heteroatom clearance >= 0.8 pt
        for i in range(len(label_items)):
            for j in range(i + 1, len(label_items)):
                d = _rect_to_rect_dist(label_items[i]["rect"], label_items[j]["rect"])
                if d < 0.8:
                    counts["label_overlaps"] += 1
                    violations.append({
                        "type": "label_overlap",
                        "panel": panel_name,
                        "a": f"{label_items[i]['kind']}:{label_items[i]['text']}",
                        "b": f"{label_items[j]['kind']}:{label_items[j]['text']}",
                        "min_dist_pt": round(d, 2),
                        "message": f"{panel_name}: '{label_items[i]['text']}' overlaps/crowds '{label_items[j]['text']}' (dist={d:.2f} pt < 0.8 pt).",
                    })
            for hname, hb in hetero_boxes:
                d = _rect_to_rect_dist(label_items[i]["rect"], hb)
                if d < 0.8:
                    counts["label_overlaps"] += 1
                    violations.append({
                        "type": "label_hetero_overlap",
                        "panel": panel_name,
                        "a": f"{label_items[i]['kind']}:{label_items[i]['text']}",
                        "b": hname,
                        "min_dist_pt": round(d, 2),
                        "message": f"{panel_name}: '{label_items[i]['text']}' overlaps/crowds {hname} (dist={d:.2f} pt < 0.8 pt).",
                    })

    return {
        "ok": len(violations) == 0,
        "ring_count": len(rings),
        **counts,
        "violations": violations,
    }


def auto_crop_png(src_path, dst_path, pad=24):
    im = Image.open(src_path).convert("RGB")
    arr = np.asarray(im)
    ys, xs = np.where(np.any(arr < 252, axis=2))
    if len(ys) == 0:
        im.save(dst_path, format="PNG", dpi=(600, 600))
        return im.size
    cropped = im.crop((max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
                       min(im.width, int(xs.max()) + pad + 1), min(im.height, int(ys.max()) + pad + 1)))
    cropped.save(dst_path, format="PNG", dpi=(600, 600))
    return cropped.size


def build_from_config(cfg, out_cdxml_path, out_fig_dir):
    os.makedirs(os.path.dirname(os.path.abspath(out_cdxml_path)), exist_ok=True)
    os.makedirs(out_fig_dir, exist_ok=True)

    struct_cfg = cfg["structure"]
    comp_label = cfg.get("structure_label", cfg["compound_name"])
    has_cosy = any(b.get("cosy", False) for b in struct_cfg["bonds"])
    has_hmbc = len(struct_cfg.get("hmbc_arrows", [])) > 0
    noesy_label = struct_cfg.get("noesy_label") if len(struct_cfg.get("noesy_arrows", [])) > 0 else None
    has_shifts = len(get_panel5_shifts(struct_cfg)[0]) > 0
    panel4_scale = get_panel_scale(struct_cfg, "corr_2d")
    panel5_scale = get_panel_scale(struct_cfg, "black_num_shifts")

    # Run automated pure-geometry Panel 4 arrow clearance & target-fidelity audit
    p4_audit = audit_2d_arrow_clearances(struct_cfg, scale=panel4_scale)
    audit_path = os.path.join(out_fig_dir, "panel4_clearance_audit.json")
    with open(audit_path, "w", encoding="utf-8") as af:
        json.dump(p4_audit, af, ensure_ascii=False, indent=2)
    if p4_audit["collisions"]:
        print(f"[PANEL 4 COLLISION ALERT] {len(p4_audit['collisions'])} collision(s) detected at panel4_scale={panel4_scale}:")
        for c in p4_audit["collisions"]:
            print(f"  - {c['message']}")
        print("  -> Fix arrow routing (prefer open-bay concave side) or increase structure.panel4_scale (e.g. 1.20-1.35).")
    else:
        print(f"Panel 4 geometry clearance audit OK (arrows={p4_audit['arrow_count']}, panel4_scale={panel4_scale}, collisions=0, warnings={len(p4_audit['warnings'])}).")
    for w in p4_audit["warnings"]:
        print(f"  [PANEL 4 WARN] {w['message']}")

    # Run automated Panels 2/3 & Panel 5 label ring-exclusion, bond clearance, and heteroatom double-bond audit
    lbl_audit = audit_label_placements(struct_cfg)
    lbl_audit_path = os.path.join(out_fig_dir, "label_clearance_audit.json")
    with open(lbl_audit_path, "w", encoding="utf-8") as lf:
        json.dump(lbl_audit, lf, ensure_ascii=False, indent=2)
    if lbl_audit["violations"]:
        print(f"[LABEL PLACEMENT ALERT] {len(lbl_audit['violations'])} violation(s) detected:")
        for v in lbl_audit["violations"]:
            print(f"  - {v['message']}")
    else:
        print(f"Panels 2/3/5 label placement audit OK (rings={lbl_audit['ring_count']}, inside_ring=0, bond_collisions=0, overlaps=0, hetero_dbl_collisions=0).")

    xs = [float(a["x"]) for a in struct_cfg["atoms"]]
    ys = [float(a["y"]) for a in struct_cfg["atoms"]]
    mol_w = max(xs) - min(xs)
    mol_h = max(ys) - min(ys)

    col_gap = max(165.0, mol_w + 95.0)
    row_gap = max(145.0, mol_h + 85.0)
    base_cap_dy = float(struct_cfg.get("caption_offset_y", max(ys) + 18.0))
    p1 = (115.0, 95.0)
    p2 = (115.0 + col_gap, 95.0)
    p3 = (115.0, 95.0 + row_gap)

    # Row 2 Right: Panel 4 (auto-sized for optional panel4_scale >= 1.0 so it never overlaps Panel 2, Panel 3, or legend)
    p4_min_x, p4_max_x, p4_min_y, p4_max_y, p4_cap_dy = compute_panel4_bounds(struct_cfg, panel4_scale)
    row1_bottom = p2[1] + max(max(ys) + 28.0, base_cap_dy + 12.0)
    p4_x = max(115.0 + col_gap, p3[0] + max(xs) + 48.0 - p4_min_x)
    p4_y = max(95.0 + row_gap, row1_bottom + 28.0 - p4_min_y)
    p4 = (p4_x, p4_y)
    leg_x = p4[0] + max(max(xs) * panel4_scale + 32.0, p4_max_x + 26.0)
    leg_y = p4[1] - 8.0

    # Row 3: Panel 5 (independently scaled by panel5_scale, default 1.50x -> 21.60 pt bonds)
    row2_bottom = max(
        p3[1] + max(max(ys) + 28.0, base_cap_dy + 12.0),
        p4[1] + max(p4_max_y + 24.0, p4_cap_dy + 12.0),
    )
    if has_shifts:
        p5_min_x, p5_max_x, p5_min_y, p5_max_y, p5_cap_dy = compute_panel5_bounds(struct_cfg, panel5_scale)
        p5_x = max(55.0 - p5_min_x, 115.0 + (min(xs) - p5_min_x) * 0.35)
        p5_y = max(row2_bottom + 34.0 - p5_min_y, 95.0 + 2.0 * row_gap + 16.0)
        p5 = (p5_x, p5_y)
        sleg_x = p5_x + p5_max_x + 30.0
        sleg_y = p5_y + (p5_min_y + p5_max_y) / 2.0 - 8.0
    else:
        p5 = (120.0, max(row2_bottom + 34.0, 95.0 + 2.0 * row_gap + 16.0))
        p5_cap_dy = base_cap_dy
        sleg_x, sleg_y = p5[0] + max(xs) + 48.0, p5[1] - 4.0

    idg = IDGen(100)
    zgen = IDGen(10)
    body = [
        build_fragment_xml(idg, zgen, struct_cfg, comp_label, p1[0], p1[1], "black_unnum"),
        build_fragment_xml(idg, zgen, struct_cfg, comp_label, p2[0], p2[1], "black_num"),
        build_fragment_xml(idg, zgen, struct_cfg, comp_label, p3[0], p3[1], "colored_num"),
        build_fragment_xml(idg, zgen, struct_cfg, comp_label, p4[0], p4[1], "corr_2d"),
        build_legend_xml(idg, zgen, leg_x, leg_y, has_cosy, has_hmbc, noesy_label),
    ]
    if has_shifts:
        body.append(build_fragment_xml(idg, zgen, struct_cfg, comp_label, p5[0], p5[1], "black_num_shifts"))
        body.append(build_shift_legend_xml(idg, zgen, sleg_x, sleg_y))

    sheet_w = max(480.0, leg_x + 92.0, (sleg_x + 92.0) if has_shifts else 0.0)
    sheet_h = max(340.0, (p5[1] + p5_cap_dy + 34.0) if has_shifts else (row2_bottom + 40.0))
    page_w = max(540, int(math.ceil(sheet_w)))
    page_h = max(720, int(math.ceil(sheet_h)))
    cdxml_str = make_cdxml_header(
        os.path.basename(out_cdxml_path),
        f"20.00 20.00 {sheet_w-20:.2f} {sheet_h-20:.2f}",
        page_w=page_w,
        page_h=page_h,
    ) + "\n" + "\n".join(body) + "\n</page></CDXML>\n"
    with open(out_cdxml_path, "w", encoding="utf-8") as f:
        f.write(cdxml_str)
    ET.parse(out_cdxml_path)

    # Render full multi-panel preview (5 panels when shift_annotations provided)
    doc_all = fitz.open()
    pg_all = doc_all.new_page(width=sheet_w, height=sheet_h)
    draw_structure_vector(pg_all, struct_cfg, comp_label, p1[0], p1[1], "black_unnum")
    draw_structure_vector(pg_all, struct_cfg, comp_label, p2[0], p2[1], "black_num")
    draw_structure_vector(pg_all, struct_cfg, comp_label, p3[0], p3[1], "colored_num")
    draw_structure_vector(pg_all, struct_cfg, comp_label, p4[0], p4[1], "corr_2d")
    draw_legend_vector(pg_all, leg_x, leg_y, has_cosy, has_hmbc, noesy_label)
    if has_shifts:
        draw_structure_vector(pg_all, struct_cfg, comp_label, p5[0], p5[1], "black_num_shifts")
        draw_shift_legend_vector(pg_all, sleg_x, sleg_y)
    prev_name = "preview_cdxml_5panel.png" if has_shifts else "preview_cdxml_4panel.png"
    prev_p = os.path.join(out_fig_dir, prev_name)
    pg_all.get_pixmap(dpi=300, alpha=False).save(prev_p)
    doc_all.close()

    # Render standalone 600-dpi colored numbered structure (Panel 3 -> Word)
    cw = max(140.0, mol_w + 80.0)
    ch = max(130.0, mol_h + 85.0)
    cx0, cy0 = cw / 2.0 - (min(xs) + max(xs)) / 2.0, ch / 2.0 - (min(ys) + max(ys)) / 2.0 - 8.0
    doc_r = fitz.open()
    pg_r = doc_r.new_page(width=cw, height=ch)
    draw_structure_vector(pg_r, struct_cfg, comp_label, cx0, cy0, "colored_num")
    raw_r = os.path.join(out_fig_dir, "_raw_numbered_colored.png")
    pg_r.get_pixmap(dpi=600, alpha=False).save(raw_r)
    doc_r.close()
    fig_num_p = os.path.join(out_fig_dir, "fig_numbered_colored.png")
    sz1 = auto_crop_png(raw_r, fig_num_p)
    os.remove(raw_r)

    # Render standalone 600-dpi 2D correlation diagram + legend (Panel 4 -> Word, auto-sized for panel4_scale)
    p4_w = p4_max_x - p4_min_x
    p4_h = max(p4_max_y, p4_cap_dy + 6.0) - p4_min_y
    cw2 = max(230.0, p4_w + 175.0)
    ch2 = max(145.0, p4_h + 70.0)
    ox2 = 40.0 - p4_min_x
    oy2 = 34.0 - p4_min_y
    doc_c = fitz.open()
    pg_c = doc_c.new_page(width=cw2, height=ch2)
    draw_structure_vector(pg_c, struct_cfg, comp_label, ox2, oy2, "corr_2d")
    draw_legend_vector(pg_c, ox2 + max(max(xs) * panel4_scale + 32.0, p4_max_x + 26.0), oy2 - 8.0, has_cosy, has_hmbc, noesy_label)
    raw_c = os.path.join(out_fig_dir, "_raw_2d_corr.png")
    pg_c.get_pixmap(dpi=600, alpha=False).save(raw_c)
    doc_c.close()
    fig_2d_p = os.path.join(out_fig_dir, "fig_2d_corr.png")
    sz2 = auto_crop_png(raw_c, fig_2d_p)
    os.remove(raw_c)

    print(f"Wrote CDXML ({'5-panel' if has_shifts else '4-panel'}): {out_cdxml_path}")
    print(f"Wrote 600dpi figures: fig_numbered_colored={sz1}, fig_2d_corr={sz2}, preview={prev_p}, p4_audit={audit_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="Path to compound job.json")
    ap.add_argument("--out-cdxml", required=True, help="Output consolidated .cdxml path")
    ap.add_argument("--out-fig-dir", required=True, help="Directory for 600-dpi structure PNGs and multi-panel preview")
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding="utf-8"))
    build_from_config(cfg, args.out_cdxml, args.out_fig_dir)


if __name__ == "__main__":
    main()
