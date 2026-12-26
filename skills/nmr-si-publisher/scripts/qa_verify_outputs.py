#!/usr/bin/env python3
"""Stage 5: Automated dual-layer QA verifier.
1) Checks delivery directory cleanliness (single .cdxml, zero .cdx, non-empty deliverables)
2) Verifies original input files SHA-256 unchanged
3) Audits Word XML compliance on all .docx files
4) Validates .cdxml XML well-formedness
5) Audits 600-dpi 2D PNG trimmed pixel dimensions for strong-peak clipping anomalies
   (flags any 2D spectrum >25 px wider/taller than sibling 2D spectra on the same canvas)
6) Audits SI PDF font sizes (peaks/integrals/axes) and renders:
   - Per-page 180-dpi full previews
   - Dedicated 250-dpi zoomed 1H baseline/integral strip (qa_1h_integrals_zoom.png)
   - Dedicated 250-dpi zoomed 2D top & left external trace strips (qa_p<N>_2d_top_trace.png,
     qa_p<N>_2d_left_trace.png) for mandatory visual verification of zero flat-top clipping,
     weak-multiplet visibility, and widened-trace structure clearance."""
import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import fitz
import numpy as np
from PIL import Image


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
    for fn in cdxmls:
        try:
            ET.parse(os.path.join(ddir, fn))
            report["checks"][f"xml_valid:{fn}"] = True
        except Exception as exc:
            issues.append(f"Invalid CDXML {fn}: {exc}")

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

    for fig_name in ("fig_2d_corr.png", "fig_numbered_colored.png"):
        for sd in search_dirs:
            fp = os.path.join(sd, fig_name)
            if os.path.isfile(fp):
                if fp not in report["qa_renders"]:
                    report["qa_renders"].append(fp)
                break

    # 5. SI PDF font check & visual preview rendering (1H integral zoom + 2D top/left trace strip zooms!)
    pdfs = [f for f in files if f.lower().endswith(".pdf")]
    pdf_info = {}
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

    report["ok"] = len(issues) == 0
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
