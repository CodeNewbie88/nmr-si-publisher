#!/usr/bin/env python3
"""Stage 3A orchestrator: ASCII-safe path staging (fixes Windows MestReNova 12
TextStream non-ASCII/Chinese path mojibake) -> read-only backup of original .mnova ->
headless format_nmr.qs -> QColor(#000080 -> #000000) patch -> headless finalize_nmr.qs."""
import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

NAVY_QCOLOR = b"\x01\xff\xff\x00\x00\x00\x00\x80\x80\x00\x00"
BLACK_QCOLOR = b"\x01\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00"


def is_ascii(text):
    return all(ord(ch) < 128 for ch in str(text))


def make_ascii_temp_dir(prefix="nmr_si_ascii_"):
    base = tempfile.gettempdir()
    if not is_ascii(base):
        drive = os.path.splitdrive(os.path.abspath("."))[0] or "C:"
        base = os.path.join(drive + os.sep, "_nmr_si_tmp")
        os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def stage_raw_bruker_ascii(raw_dir, pages_cfg, work_dir):
    """Read-only copy ONLY the Bruker experiment subfolders referenced in pages_cfg
    into a pure-ASCII staging directory (<work_dir>/raw_bruker) so MestReNova 12's
    TextStream / serialization.importFile never encounters non-ASCII path mojibake."""
    staged_raw = os.path.join(work_dir, "raw_bruker")
    os.makedirs(staged_raw, exist_ok=True)
    needed_top = []
    seen = set()
    for pc in pages_cfg or []:
        rel = pc.get("reimport_raw_fid") or pc.get("reimport_raw_2d")
        if not rel:
            continue
        norm = str(rel).replace("\\", "/").strip("/")
        top = norm.split("/")[0] if "/" in norm else ""
        key = top if top else norm
        if key not in seen:
            seen.add(key)
            needed_top.append((top, norm))

    if not needed_top:
        return staged_raw

    for top, norm in needed_top:
        if top:
            src = os.path.join(raw_dir, top)
            dst = os.path.join(staged_raw, top)
            if os.path.isdir(src):
                if os.path.exists(dst):
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
            elif os.path.isfile(src):
                shutil.copy2(src, dst)
        else:
            src = os.path.join(raw_dir, norm)
            dst = os.path.join(staged_raw, norm)
            if os.path.isfile(src):
                shutil.copy2(src, dst)
    print(f"Staged non-ASCII raw_dir read-only to ASCII path: {staged_raw} (entries={sorted(seen)})")
    return staged_raw


def run_mnova_hidden(mnova_exe, script_path, func_name):
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    r = subprocess.run(
        [mnova_exe, "-nogui", script_path, "-sf", func_name, "-w"],
        startupinfo=si,
        timeout=240,
    )
    if r.returncode != 0:
        raise RuntimeError(f"MestReNova failed ({func_name}, rc={r.returncode})")


def patch_navy_to_black(in_path, out_path):
    data = open(in_path, "rb").read()
    cnt = data.count(NAVY_QCOLOR)
    with open(out_path, "wb") as f:
        f.write(data.replace(NAVY_QCOLOR, BLACK_QCOLOR))
    return cnt


def print_log_warnings(log_path, label):
    if not os.path.isfile(log_path):
        return
    txt = open(log_path, encoding="utf-8", errors="replace").read()
    for ln in txt.splitlines():
        if "WARN" in ln or "FATAL" in ln or "ERR" in ln:
            print(f"[{label}] {ln}")


def main():
    ap = argparse.ArgumentParser(description="Run full headless MestReNova Stage-3A pipeline.")
    ap.add_argument("--config", required=True, help="Path to job.json")
    ap.add_argument("--mnova-exe", required=True, help="Path to MestReNova.exe")
    args = ap.parse_args()

    cfg_path = os.path.abspath(args.config)
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    scratch = os.path.abspath(cfg["paths"]["scratch_dir"])
    os.makedirs(scratch, exist_ok=True)

    # Ensure all paths passed to MestReNova 12 (.qs + _ascii_job.json) are 100% pure ASCII
    temp_work_dir = None
    if is_ascii(scratch):
        work_dir = scratch
    else:
        temp_work_dir = make_ascii_temp_dir("nmr_si_work_")
        work_dir = temp_work_dir
        print(f"Non-ASCII scratch_dir detected; using ASCII staging dir: {work_dir}")

    try:
        # Read-only protection: always copy original .mnova to work_dir/work_copy.mnova
        shutil.copy2(cfg["paths"]["mnova_input"], os.path.join(work_dir, "work_copy.mnova"))

        # If work_dir differs from scratch, also stage structure_clean.cdx / structure_clean.mol if already generated
        if work_dir != scratch:
            for sfn in ("structure_clean.cdx", "structure_clean.mol"):
                src_s = os.path.join(scratch, sfn)
                if os.path.isfile(src_s):
                    shutil.copy2(src_s, os.path.join(work_dir, sfn))

        # Build ASCII-safe copy of job.json (ensure_ascii=True escapes any non-ASCII strings cleanly)
        staged_cfg = copy.deepcopy(cfg)
        staged_cfg["paths"]["scratch_dir"] = work_dir
        raw_dir = cfg.get("paths", {}).get("raw_dir", "")
        if raw_dir:
            raw_abs = os.path.abspath(raw_dir)
            if not is_ascii(raw_abs):
                staged_raw = stage_raw_bruker_ascii(
                    raw_abs,
                    cfg.get("nmr_processing", {}).get("pages", []),
                    work_dir,
                )
                staged_cfg["paths"]["raw_dir"] = staged_raw
            else:
                staged_cfg["paths"]["raw_dir"] = raw_abs

        # Replace non-ASCII input paths not directly needed by .qs so JSON stays clean
        staged_cfg["paths"]["mnova_input"] = os.path.join(work_dir, "work_copy.mnova")
        ascii_cfg_path = os.path.join(work_dir, "_ascii_job.json")
        with open(ascii_cfg_path, "w", encoding="ascii") as f:
            json.dump(staged_cfg, f, ensure_ascii=True, indent=2)

        scripts_dir = os.path.dirname(os.path.abspath(__file__))
        header = f'var JOB_CONFIG_PATH = "{ascii_cfg_path.replace(os.sep, "/")}";\n'

        fmt_runner = os.path.join(work_dir, "_run_format_nmr.qs")
        with open(fmt_runner, "w", encoding="utf-8") as f:
            f.write(header + open(os.path.join(scripts_dir, "format_nmr.qs"), encoding="utf-8").read())

        run_mnova_hidden(args.mnova_exe, fmt_runner, "formatNMRFromConfig")
        print_log_warnings(os.path.join(work_dir, "format_nmr_log.txt"), "format_nmr")

        raw_mnova = os.path.join(work_dir, "formatted_raw.mnova")
        blk_mnova = os.path.join(work_dir, "formatted_black.mnova")
        cnt = patch_navy_to_black(raw_mnova, blk_mnova)
        print(f"Patched QColor(#000080) -> #000000 occurrences: {cnt}")

        fin_runner = os.path.join(work_dir, "_run_finalize_nmr.qs")
        with open(fin_runner, "w", encoding="utf-8") as f:
            f.write(header + open(os.path.join(scripts_dir, "finalize_nmr.qs"), encoding="utf-8").read())

        run_mnova_hidden(args.mnova_exe, fin_runner, "finalizeNMRFromConfig")
        print_log_warnings(os.path.join(work_dir, "finalize_nmr_log.txt"), "finalize_nmr")

        if work_dir != scratch:
            for fn in os.listdir(work_dir):
                if fn.endswith((".mnova", ".pdf", "_log.txt")) or (fn.startswith("hi600_p") and fn.endswith(".png")):
                    shutil.copy2(os.path.join(work_dir, fn), os.path.join(scratch, fn))
        print("Stage 3A headless MestReNova pipeline completed cleanly.")
    finally:
        if temp_work_dir and os.path.isdir(temp_work_dir):
            shutil.rmtree(temp_work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
