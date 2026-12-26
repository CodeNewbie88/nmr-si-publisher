#!/usr/bin/env python3
"""Stage 1-2: Scan input directory, classify Bruker raw experiments, parse CDX/CDXML
geometry & annotated chemical shifts, compute SHA-256 baseline hashes for read-only
protection, and optionally run headless audit_nmr.qs for cross-verification."""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def _is_ascii(text):
    return all(ord(ch) < 128 for ch in str(text))


def _make_ascii_temp_dir(prefix="nmr_audit_"):
    base = tempfile.gettempdir()
    if not _is_ascii(base):
        drive = os.path.splitdrive(os.path.abspath("."))[0] or "C:"
        base = os.path.join(drive + os.sep, "_nmr_si_tmp")
        os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_bruker_acqus(acqus_path):
    info = {}
    if not os.path.isfile(acqus_path):
        return info
    txt = open(acqus_path, encoding="latin-1", errors="ignore").read()
    for key in ("PULPROG", "SOLVENT", "NUC1", "NUC2", "SFO1", "BF1", "TD", "SW"):
        m = re.search(rf"^##\${key}=\s*(.+)$", txt, re.M)
        if m:
            info[key] = m.group(1).strip().strip("<>")
    return info


def classify_bruker_exp(exp_dir):
    acqus = parse_bruker_acqus(os.path.join(exp_dir, "acqus"))
    acqu2s = parse_bruker_acqus(os.path.join(exp_dir, "acqu2s"))
    has_fid = os.path.isfile(os.path.join(exp_dir, "fid"))
    has_ser = os.path.isfile(os.path.join(exp_dir, "ser"))
    pul = acqus.get("PULPROG", "").lower()
    nuc1 = acqus.get("NUC1", "").upper()
    kind = "UNKNOWN"
    if has_fid:
        if "dept" in pul:
            kind = "DEPT"
        elif "13c" in nuc1.lower() or "zgpg" in pul or "zgdc" in pul or "c13" in pul:
            kind = "13C"
        elif "1h" in nuc1.lower() or "zg" in pul:
            kind = "1H"
    elif has_ser:
        if "hsqc" in pul or "hmqc" in pul:
            kind = "HSQC"
        elif "hmbc" in pul:
            kind = "HMBC"
        elif "cosy" in pul:
            kind = "COSY"
        elif "noesy" in pul:
            kind = "NOESY"
        elif "roesy" in pul:
            kind = "ROESY"
        elif "tocsy" in pul:
            kind = "TOCSY"
    return {
        "folder": os.path.basename(exp_dir),
        "path": os.path.abspath(exp_dir),
        "type": kind,
        "dim": 2 if has_ser else (1 if has_fid else 0),
        "pulprog": acqus.get("PULPROG", ""),
        "solvent": acqus.get("SOLVENT", ""),
        "nuc1": nuc1,
        "nuc2": acqu2s.get("NUC1", ""),
        "bf1_mhz": float(acqus["BF1"]) if "BF1" in acqus else None,
    }


def parse_cdx(cdx_path):
    """Parse binary CDX nodes, bonds, and standalone annotated text strings."""
    data = open(cdx_path, "rb").read()
    if not data.startswith(b"VjCD0100"):
        raise ValueError(f"Not a valid binary CDX file: {cdx_path}")

    def parse_children(p):
        items = []
        while p < len(data):
            tag = struct.unpack_from("<H", data, p)[0]
            if tag == 0:
                return items, p + 2
            elif tag & 0x8000:
                obj_id = struct.unpack_from("<I", data, p + 2)[0]
                ch, p = parse_children(p + 6)
                items.append(("obj", tag, obj_id, ch))
            else:
                ln = struct.unpack_from("<H", data, p + 2)[0]
                hdr = 4
                if ln == 0xFFFF:
                    ln = struct.unpack_from("<I", data, p + 4)[0]
                    hdr = 8
                val = data[p + hdr : p + hdr + ln]
                items.append(("prop", tag, val, []))
                p += hdr + ln
        return items, p

    tree, _ = parse_children(22)
    nodes, bonds, texts = [], [], []

    def decode_cdx_text(raw):
        if len(raw) < 2:
            return ""
        nruns = struct.unpack_from("<H", raw, 0)[0]
        off = 2 + nruns * 10
        return raw[off:].decode("latin-1", errors="ignore").strip()

    def walk(lst, parent_tag=0):
        for kind, tag, val, ch in lst:
            if kind != "obj":
                continue
            props = {t: v for k, t, v, _ in ch if k == "prop"}
            if tag == 0x8004:  # Node
                pos = None
                if 0x0200 in props:
                    y, x = struct.unpack("<ii", props[0x0200])
                    pos = [round(x / 65536.0, 2), round(y / 65536.0, 2)]
                elem = struct.unpack("<H", props[0x0402])[0] if 0x0402 in props else 6
                nh = struct.unpack("<H", props[0x0408])[0] if 0x0408 in props else None
                nodes.append({"id": val, "element": elem, "num_h": nh, "pos": pos})
            elif tag == 0x8005:  # Bond
                b = struct.unpack("<I", props[0x0604])[0] if 0x0604 in props else None
                e = struct.unpack("<I", props[0x0605])[0] if 0x0605 in props else None
                order = struct.unpack("<H", props[0x0600])[0] if 0x0600 in props else 1
                disp = struct.unpack("<H", props[0x0601])[0] if 0x0601 in props else 0
                bonds.append({"id": val, "b": b, "e": e, "order": order, "display": disp})
            elif tag == 0x8006 and parent_tag != 0x8004:  # Standalone Text
                pos = None
                if 0x0200 in props:
                    y, x = struct.unpack("<ii", props[0x0200])
                    pos = [round(x / 65536.0, 2), round(y / 65536.0, 2)]
                txt = decode_cdx_text(props[0x0700]) if 0x0700 in props else ""
                if txt:
                    texts.append({"id": val, "pos": pos, "text": txt})
            else:
                walk(ch, tag)

    walk(tree)
    carbon_count = sum(1 for n in nodes if n["element"] == 6)
    hetero_counts = {}
    elem_sym = {7: "N", 8: "O", 9: "F", 15: "P", 16: "S", 17: "Cl", 35: "Br", 53: "I"}
    for n in nodes:
        if n["element"] != 6:
            s = elem_sym.get(n["element"], f"Z{n['element']}")
            hetero_counts[s] = hetero_counts.get(s, 0) + 1

    # Extract numeric chemical shift annotations from standalone texts
    shift_nums = []
    for t in texts:
        for m in re.finditer(r"\b(\d{1,3}\.\d{1,2})\b", t["text"]):
            shift_nums.append({"value": float(m.group(1)), "raw": m.group(1), "pos": t["pos"]})

    return {
        "format": "cdx",
        "node_count": len(nodes),
        "carbon_count": carbon_count,
        "heteroatoms": hetero_counts,
        "bond_count": len(bonds),
        "nodes": nodes,
        "bonds": bonds,
        "standalone_texts": texts,
        "annotated_shifts": shift_nums,
    }


def parse_cdxml(cdxml_path):
    tree = ET.parse(cdxml_path)
    root = tree.getroot()
    nodes, bonds, texts = [], [], []
    for n in root.iter("n"):
        p = [float(v) for v in n.attrib.get("p", "0 0").split()[:2]]
        elem = int(n.attrib.get("Element", "6"))
        nodes.append({"id": n.attrib.get("id"), "element": elem, "pos": p})
    for b in root.iter("b"):
        bonds.append({
            "id": b.attrib.get("id"),
            "b": b.attrib.get("B"),
            "e": b.attrib.get("E"),
            "order": int(b.attrib.get("Order", "1")),
        })
    page = root.find("page")
    if page is not None:
        for t in page.findall("t"):
            txt = "".join(t.itertext()).strip()
            p = [float(v) for v in t.attrib.get("p", "0 0").split()[:2]]
            if txt:
                texts.append({"id": t.attrib.get("id"), "pos": p, "text": txt})
    return {
        "format": "cdxml",
        "node_count": len(nodes),
        "carbon_count": sum(1 for n in nodes if n["element"] == 6),
        "bond_count": len(bonds),
        "nodes": nodes,
        "bonds": bonds,
        "standalone_texts": texts,
    }


def run_mnova_audit(mnova_exe, mnova_file, scratch_dir, audit_qs_path):
    os.makedirs(scratch_dir, exist_ok=True)
    abs_mnova = os.path.abspath(mnova_file)
    abs_scratch = os.path.abspath(scratch_dir)
    temp_dir = None
    try:
        if _is_ascii(abs_mnova) and _is_ascii(abs_scratch):
            in_mnova = abs_mnova
            work_dir = abs_scratch
        else:
            temp_dir = _make_ascii_temp_dir("nmr_audit_")
            work_dir = temp_dir
            in_mnova = os.path.join(work_dir, "audit_input.mnova")
            shutil.copy2(abs_mnova, in_mnova)

        out_json = os.path.join(work_dir, "mnova_audit_out.json")
        runner_qs = os.path.join(work_dir, "_run_audit_nmr.qs")
        base_qs = open(audit_qs_path, encoding="utf-8").read()
        header = (
            f'var AUDIT_IN_MNOVA = "{in_mnova.replace(os.sep, "/")}";\n'
            f'var AUDIT_OUT_JSON = "{out_json.replace(os.sep, "/")}";\n'
        )
        with open(runner_qs, "w", encoding="utf-8") as f:
            f.write(header + base_qs)
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        r = subprocess.run(
            [mnova_exe, "-nogui", runner_qs, "-sf", "auditMnovaDocument", "-w"],
            startupinfo=si,
            timeout=90,
        )
        if r.returncode == 0 and os.path.isfile(out_json):
            raw_bytes = open(out_json, "rb").read()
            try:
                data = json.loads(raw_bytes.decode("utf-8"))
            except UnicodeDecodeError:
                data = json.loads(raw_bytes.decode("gb18030", errors="replace"))
            final_out = os.path.join(abs_scratch, "mnova_audit_out.json")
            with open(final_out, "w", encoding="utf-8") as wf:
                json.dump(data, wf, ensure_ascii=False, indent=2)
            return data
        return {"error": f"Mnova audit failed (rc={r.returncode})"}
    finally:
        if temp_dir and os.path.isdir(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Stage 1-2 input completeness and data consistency scanner.")
    ap.add_argument("--input-dir", required=True, help="Directory containing raw Bruker folders, .mnova, and .cdx/.cdxml")
    ap.add_argument("--mnova", help="Explicit .mnova path (optional; auto-detected in input-dir)")
    ap.add_argument("--struct", help="Explicit .cdx or .cdxml path (optional; auto-detected in input-dir)")
    ap.add_argument("--mnova-exe", help="Path to MestReNova.exe (if provided, also runs headless mnova audit)")
    ap.add_argument("--scratch-dir", help="Scratch directory for temporary audit artifacts")
    ap.add_argument("--out", help="Optional output JSON report path")
    args = ap.parse_args()

    in_dir = os.path.abspath(args.input_dir)
    bruker_exps = []
    mnova_files = []
    cdx_files = []
    cdxml_files = []

    for entry in sorted(os.listdir(in_dir)):
        fp = os.path.join(in_dir, entry)
        if os.path.isdir(fp) and (os.path.isfile(os.path.join(fp, "acqus")) or os.path.isfile(os.path.join(fp, "fid")) or os.path.isfile(os.path.join(fp, "ser"))):
            bruker_exps.append(classify_bruker_exp(fp))
        elif os.path.isfile(fp):
            low = entry.lower()
            if low.endswith(".mnova") and "-格式已处理" not in entry and "-含结构式" not in entry:
                mnova_files.append(fp)
            elif low.endswith(".cdx"):
                cdx_files.append(fp)
            elif low.endswith(".cdxml"):
                cdxml_files.append(fp)

    mnova_path = os.path.abspath(args.mnova) if args.mnova else (mnova_files[0] if mnova_files else None)
    struct_path = os.path.abspath(args.struct) if args.struct else (cdx_files[0] if cdx_files else (cdxml_files[0] if cdxml_files else None))

    missing = []
    if not bruker_exps:
        missing.append("Raw NMR folders (Bruker numbered directories with fid/ser & acqus)")
    if not mnova_path:
        missing.append("Preliminary MestReNova file (*.mnova)")
    if not struct_path:
        missing.append("Shift-annotated ChemDraw structure (*.cdx preferred or *.cdxml)")

    hashes = {}
    for p in (mnova_path, struct_path):
        if p and os.path.isfile(p):
            hashes[p] = sha256_file(p)

    struct_info = None
    if struct_path and os.path.isfile(struct_path):
        if struct_path.lower().endswith(".cdx"):
            struct_info = parse_cdx(struct_path)
        else:
            struct_info = parse_cdxml(struct_path)

    mnova_audit = None
    if args.mnova_exe and mnova_path and args.scratch_dir:
        audit_qs = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_nmr.qs")
        mnova_audit = run_mnova_audit(args.mnova_exe, mnova_path, args.scratch_dir, audit_qs)

    detected_types = [e["type"] for e in bruker_exps]
    standard_set = ["1H", "13C", "COSY", "HSQC", "HMBC", "NOESY"]
    absent_standard = [s for s in standard_set if s not in detected_types and not (s == "NOESY" and "ROESY" in detected_types)]

    report = {
        "inputs_complete": len(missing) == 0,
        "missing_inputs": missing,
        "mnova_path": mnova_path,
        "struct_path": struct_path,
        "struct_is_cdx": bool(struct_path and struct_path.lower().endswith(".cdx")),
        "original_sha256": hashes,
        "bruker_experiments": bruker_exps,
        "absent_standard_experiments": absent_standard,
        "structure_summary": {
            "carbon_count": struct_info["carbon_count"],
            "bond_count": struct_info["bond_count"],
            "heteroatoms": struct_info.get("heteroatoms", {}),
            "annotated_shifts": struct_info.get("annotated_shifts", []),
            "standalone_texts": struct_info.get("standalone_texts", []),
        } if struct_info else None,
        "mnova_audit": mnova_audit,
    }

    txt = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(txt)
    print(txt)
    sys.exit(0 if report["inputs_complete"] else 2)


if __name__ == "__main__":
    main()
