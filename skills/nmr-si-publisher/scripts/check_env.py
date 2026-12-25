#!/usr/bin/env python3
"""Stage 0: Silent environment, MestReNova (-nogui), Python library, and font check."""
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile


def find_mnova_exe():
    candidates = []
    env_p = os.environ.get("MNOVA_EXE")
    if env_p:
        candidates.append(env_p)
    which_p = shutil.which("MestReNova.exe") or shutil.which("MestReNova")
    if which_p:
        candidates.append(which_p)

    # Check common Windows install paths across drives
    rel_paths = [
        r"Program Files\Mestrelab Research S.L\MestReNova\MestReNova.exe",
        r"Program Files (x86)\Mestrelab Research S.L\MestReNova\MestReNova.exe",
        r"NMR\MestReNova.exe",
        r"MestReNova\MestReNova.exe",
        r"Software\MestReNova\MestReNova.exe",
    ]
    for drive in ("C:", "D:", "E:", "F:"):
        for rp in rel_paths:
            candidates.append(os.path.join(drive + os.sep, rp))

    # Check Windows Registry uninstall / app paths silently
    try:
        import winreg
        reg_keys = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\MestReNova.exe"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Mestrelab Research S.L.\MestReNova"),
        ]
        for hive, subkey in reg_keys:
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    if val:
                        candidates.append(val.strip('"'))
            except OSError:
                pass
    except ImportError:
        pass

    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def test_mnova_nogui(mnova_exe):
    """Run a 2-second silent -nogui smoke test without touching the desktop GUI."""
    with tempfile.TemporaryDirectory(prefix="nmr_env_") as td:
        qs_path = os.path.join(td, "smoke.qs")
        out_path = os.path.join(td, "smoke.txt")
        qs_code = (
            "function smokeTest() {\n"
            f'  var f = new File("{out_path.replace(os.sep, "/")}");\n'
            "  f.open(File.WriteOnly);\n"
            "  var ts = new TextStream(f);\n"
            '  ts.write("hasGui=" + Application.mainWindow.hasGui);\n'
            "  ts.flush(); f.close();\n"
            "  if (!Application.mainWindow.hasGui) Application.quit();\n"
            "}\n"
        )
        with open(qs_path, "w", encoding="utf-8") as f:
            f.write(qs_code)
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        try:
            r = subprocess.run(
                [mnova_exe, "-nogui", qs_path, "-sf", "smokeTest", "-w"],
                startupinfo=si,
                timeout=30,
                capture_output=True,
                text=True,
            )
            if os.path.isfile(out_path):
                txt = open(out_path, encoding="utf-8").read().strip()
                return (r.returncode == 0 and "hasGui=false" in txt), txt
            return False, f"rc={r.returncode}, no output written"
        except Exception as exc:
            return False, str(exc)


def check_python_libs():
    required = {
        "fitz": "PyMuPDF",
        "docx": "python-docx",
        "lxml": "lxml",
        "PIL": "Pillow",
        "numpy": "numpy",
    }
    res = {}
    for mod, pkg in required.items():
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "installed")
            res[pkg] = {"ok": True, "version": str(ver)}
        except ImportError:
            res[pkg] = {"ok": False, "install": f"pip install {pkg}"}
    return res


def check_fonts():
    font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    needed = {
        "Arial": "arial.ttf",
        "Arial Bold": "arialbd.ttf",
        "Times New Roman": "times.ttf",
        "Times New Roman Bold": "timesbd.ttf",
        "Times New Roman Italic": "timesi.ttf",
        "SimSun (宋体)": ["simsun.ttc", "simsun.ttf"],
    }
    res = {}
    for name, files in needed.items():
        flist = [files] if isinstance(files, str) else files
        found = None
        for fn in flist:
            p = os.path.join(font_dir, fn)
            if os.path.isfile(p):
                found = p
                break
        res[name] = {"ok": found is not None, "path": found}
    return res


def main():
    smoke = "--skip-smoke" not in sys.argv
    mnova_exe = find_mnova_exe()
    mnova_ok = False
    mnova_detail = "MestReNova.exe not found; install MestReNova or set MNOVA_EXE env var"
    if mnova_exe:
        if smoke:
            mnova_ok, mnova_detail = test_mnova_nogui(mnova_exe)
        else:
            mnova_ok, mnova_detail = True, "found (smoke skipped)"

    libs = check_python_libs()
    fonts = check_fonts()

    all_ok = (
        mnova_ok
        and all(v["ok"] for v in libs.values())
        and all(v["ok"] for v in fonts.values())
    )
    report = {
        "ok": all_ok,
        "python": sys.executable,
        "mnova": {"ok": mnova_ok, "path": mnova_exe, "detail": mnova_detail},
        "python_libs": libs,
        "fonts": fonts,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
