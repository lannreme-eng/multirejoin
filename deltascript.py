#!/data/data/com.termux/files/usr/bin/python
import os
import glob
import time
import subprocess
from datetime import datetime

# === SCRIPT YANG DIMASUKKAN KE FOLDER DELTA ===
DELTA_SCRIPTS = {
    "Follow.lua": 'loadstring(game:HttpGet("https://gist.githubusercontent.com/lannreme-eng/0d1af61a3a2a8b23374b74008f06abb0/raw/3556339f7956fa96f652e7526bd97faa7eb913c0/Testing.lua"))()',
    "DB.lua": 'loadstring(game:HttpGet("https://api.goha.dev/loader"))()',
}

G, Y, R, C, W = "\033[92m", "\033[93m", "\033[91m", "\033[96m", "\033[0m"
SYS_PATH = "/system/bin:/system/xbin:/vendor/bin:/product/bin:/apex/com.android.runtime/bin:/apex/com.android.art/bin"


def log(level, msg):
    now = datetime.now().strftime("%H:%M:%S")
    color = {"INFO": C, "OK": G, "WARN": Y, "ERR": R}.get(level, W)
    print(f"[{now}] {color}[{level}]{W} {msg}")


def run_cmd(cmd, timeout=25):
    env = {"PATH": SYS_PATH, "ANDROID_ROOT": "/system", "ANDROID_DATA": "/data", "HOME": "/data/local/tmp"}
    try:
        res = subprocess.run(cmd, shell=True, executable="/system/bin/sh", env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", timeout=timeout)
        return (res.stdout or "").strip()
    except Exception:
        return ""


def detect_roblox_packages():
    out = run_cmd("pm list packages -3")
    pkgs = [l.replace("package:", "").strip() for l in out.splitlines() if l.startswith("package:")]
    return sorted(p for p in pkgs if "roblox" in p.lower() or "clien" in p.lower())


def scan_dirs(roots, match, max_depth):
    """Cari folder yang namanya cocok di dalam roots (maksimal kedalaman tertentu)."""
    found, seen = [], set()
    for root in roots:
        if not os.path.isdir(root):
            continue
        base = root.rstrip("/").count("/")
        for dirpath, dirnames, _ in os.walk(root):
            if dirpath.count("/") - base >= max_depth:
                dirnames[:] = []
                continue
            for d in dirnames:
                if match(d.lower()):
                    full = os.path.join(dirpath, d)
                    real = os.path.realpath(full)
                    if real not in seen:
                        seen.add(real)
                        found.append(full)
    return found


def find_scripts_dirs():
    roots = glob.glob("/sdcard/Delta*")
    dirs = scan_dirs(roots, lambda n: n == "scripts", 2)
    return dirs or ["/sdcard/Delta/Scripts"]


def find_autoexec_dirs(pkgs):
    roots = glob.glob("/sdcard/Delta*") + [f"/sdcard/Android/data/{p}/files" for p in pkgs]
    dirs = scan_dirs(roots, lambda n: n.startswith("autoexec"), 4)
    return dirs or ["/sdcard/Delta/Autoexecute"]


def write_scripts(dirs, label):
    ok = []
    for d in dirs:
        try:
            existed = os.path.isdir(d)
            os.makedirs(d, exist_ok=True)
            for name, code in DELTA_SCRIPTS.items():
                path = os.path.join(d, name)
                cur = None
                if os.path.exists(path):
                    with open(path, "r", errors="ignore") as f:
                        cur = f.read().strip()
                if cur != code:
                    with open(path, "w") as f:
                        f.write(code + "\n")
                try:
                    os.chmod(path, 0o666)
                except Exception:
                    pass
            ok.append(d)
            note = "" if existed else " (folder dibuat baru)"
            log("OK", f"{label}: {d}{note} -> {', '.join(DELTA_SCRIPTS)}")
        except Exception as e:
            log("WARN", f"{label}: gagal menulis ke {d}: {e}")
    return ok


def install_scripts_folder():
    return write_scripts(find_scripts_dirs(), "Scripts")


def install_autoexec_folder():
    return write_scripts(find_autoexec_dirs(detect_roblox_packages()), "Autoexecute")


def show_menu():
    os.system("clear")
    print(f"{C}=================================================={W}")
    print(f"{G}           DELTA SCRIPT INSTALLER                 {W}")
    print(f"{C}=================================================={W}")
    print(f" Script : {Y}{', '.join(n.replace('.lua', '') for n in DELTA_SCRIPTS)}{W}")
    print(f"{C}--------------------------------------------------{W}")
    print(f"  {G}[1]{W} Masukkan ke folder Delta / Scripts")
    print(f"  {G}[2]{W} Masukkan ke folder Delta / Autoexecute")
    print(f"  {G}[3]{W} Masukkan ke keduanya")
    print(f"  {R}[4]{W} Keluar")
    print(f"{C}=================================================={W}")


def main():
    while True:
        show_menu()
        choice = input("\nPilih menu (1-4): ").strip()
        if choice == "1":
            install_scripts_folder()
        elif choice == "2":
            install_autoexec_folder()
        elif choice == "3":
            install_scripts_folder()
            install_autoexec_folder()
        elif choice == "4":
            print(f"{Y}Keluar.{W}")
            break
        else:
            print(f"{R}Pilihan tidak valid.{W}")
            time.sleep(1)
            continue
        input("\nTekan Enter untuk kembali ke menu...")


if __name__ == "__main__":
    main()
