#!/usr/bin/env python3
"""Stage 3A orchestrator: Backup original mnova -> headless format_nmr.qs ->
QColor(#000080 -> #000000) patch -> headless finalize_nmr.qs."""
import argparse
import json
import os
import shutil
import subprocess
import sys

NAVY_QCOLOR = b"\x01\xff\xff\x00\x00\x00\x00\x80\x80\x00\x00"
BLACK_QCOLOR = b"\x01\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00"


def run_mnova_hidden(mnova_exe, script_path, func_name):
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    r = subprocess.run(
        [mnova_exe, "-nogui", script_path, "-sf", func_name, "-w"],
        startupinfo=si,
        timeout=180,
    )
    if r.returncode != 0:
        raise RuntimeError(f"MestReNova failed ({func_name}, rc={r.returncode})")


def patch_navy_to_black(in_path, out_path):
    data = open(in_path, "rb").read()
    cnt = data.count(NAVY_QCOLOR)
    with open(out_path, "wb") as f:
        f.write(data.replace(NAVY_QCOLOR, BLACK_QCOLOR))
    return cnt


def main():
    ap = argparse.ArgumentParser(description="Run full headless MestReNova Stage-3A pipeline.")
    ap.add_argument("--config", required=True, help="Path to job.json")
    ap.add_argument("--mnova-exe", required=True, help="Path to MestReNova.exe")
    args = ap.parse_args()

    cfg_path = os.path.abspath(args.config)
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    scratch = os.path.abspath(cfg["paths"]["scratch_dir"])
    os.makedirs(scratch, exist_ok=True)

    # Read-only protection: always copy original mnova to scratch work_copy.mnova
    shutil.copy2(cfg["paths"]["mnova_input"], os.path.join(scratch, "work_copy.mnova"))

    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    header = f'var JOB_CONFIG_PATH = "{cfg_path.replace(os.sep, "/")}";\n'

    fmt_runner = os.path.join(scratch, "_run_format_nmr.qs")
    with open(fmt_runner, "w", encoding="utf-8") as f:
        f.write(header + open(os.path.join(scripts_dir, "format_nmr.qs"), encoding="utf-8").read())

    run_mnova_hidden(args.mnova_exe, fmt_runner, "formatNMRFromConfig")

    raw_mnova = os.path.join(scratch, "formatted_raw.mnova")
    blk_mnova = os.path.join(scratch, "formatted_black.mnova")
    cnt = patch_navy_to_black(raw_mnova, blk_mnova)
    print(f"Patched QColor(#000080) -> #000000 occurrences: {cnt}")

    fin_runner = os.path.join(scratch, "_run_finalize_nmr.qs")
    with open(fin_runner, "w", encoding="utf-8") as f:
        f.write(header + open(os.path.join(scripts_dir, "finalize_nmr.qs"), encoding="utf-8").read())

    run_mnova_hidden(args.mnova_exe, fin_runner, "finalizeNMRFromConfig")
    print("Stage 3A headless MestReNova pipeline completed cleanly.")


if __name__ == "__main__":
    main()
