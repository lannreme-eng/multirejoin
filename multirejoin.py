#!/data/data/com.termux/files/usr/bin/python
import os
import re
import sys
import time
import json
import glob
import shlex
import hashlib
import urllib.request
import urllib.parse
import subprocess
from datetime import datetime

# === KONFIGURASI LINK DEFAULT ===
DEFAULT_GOFILE_URL = "https://gofile.io/d/vv77WeaK"
DEFAULT_LAUNCHER_URL = "https://gofile.io/d/c06000ca-1f3e-4e70-9a67-8a2b2b373b5f"
DEFAULT_FRIEND_PROFILE_URL = "https://www.roblox.com/share?code=fb708a7901325d44a1c1e1fdfd775fdf&type=Profile&source=ProfileShare&stamp=1797007435267"

CONFIG_FILE = "/sdcard/Download/multirejoin_config.json"
USER_AGENT = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36"
CHECK_INTERVAL = 6
LAUNCH_DELAY = 3          # jeda tambahan antar aplikasi
SETTLE_DELAY = 10         # tunggu aplikasi stabil (dipakai di Menu 3)
DEFAULT_JOIN_DELAY = 60   # detik menunggu Roblox masuk map sebelum buka Roblox berikutnya

# === SCRIPT YANG OTOMATIS DIMASUKKAN KE FOLDER AUTOEXECUTE DELTA ===
# PENTING: baris baru di dalam string harus ditulis \n (jangan tekan Enter).
DELTA_SCRIPTS = {
    "AJJAN.lua": 'loadstring(game:HttpGet("https://api.luarmor.net/files/v4/loaders/359e97f8618e9008afe5f496184ebb7c.lua"))()',
    "TRACKSTAT.lua": '_G.Config = {ApiKey = "KEY_24379aca2a96bee1b9d7f34ff80345c3"}\nloadstring(game:HttpGet("https://nomercy.cloud/trackstat.lua"))()',
}

DISCONNECT_KEYWORDS = [
    "Disconnected",
    "Connection lost",
    "Sending disconnect",
    "Client:Disconnect",
    "Error code: 277",
    "Error code: 267",
]

EXCLUDED_PKGS = {
    "com.termux",
    "com.termux.api",
    "com.termux.boot",
    "com.topjohnwu.magisk",
    "me.weishu.kernelsu",
}

G, Y, R, C, W = "\033[92m", "\033[93m", "\033[91m", "\033[96m", "\033[0m"

SYS_PATH = "/system/bin:/system/xbin:/vendor/bin:/product/bin:/apex/com.android.runtime/bin:/apex/com.android.art/bin"


# === HELPER SHELL ===
def sys_env():
    """Environment bersih untuk perintah sistem Android (tanpa PATH/library Termux)."""
    env = {
        "PATH": SYS_PATH,
        "ANDROID_ROOT": os.environ.get("ANDROID_ROOT", "/system"),
        "ANDROID_DATA": os.environ.get("ANDROID_DATA", "/data"),
        "HOME": "/data/local/tmp",
        "TERM": "xterm",
    }
    for k in ("ANDROID_RUNTIME_ROOT", "ANDROID_ART_ROOT", "ANDROID_I18N_ROOT",
              "ANDROID_TZDATA_ROOT", "ANDROID_STORAGE", "EXTERNAL_STORAGE",
              "BOOTCLASSPATH", "DEX2OATBOOTCLASSPATH", "SYSTEMSERVERCLASSPATH"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def run_rc(cmd, timeout=25):
    """Kembalikan (returncode, output). Memakai shell & PATH sistem Android."""
    try:
        res = subprocess.run(cmd, shell=True, executable="/system/bin/sh",
                             env=sys_env(), stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True,
                             errors="replace", timeout=timeout)
        return res.returncode, (res.stdout or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except Exception as e:
        return 1, str(e)


def run_cmd(cmd, timeout=25):
    return run_rc(cmd, timeout)[1]


def get_sdk():
    out = run_cmd("getprop ro.build.version.sdk")
    return int(out) if out.isdigit() else 30


_WM_SUPPORTED = None


def supports_windowing_mode():
    """Android 10+ mendukung 'am start --windowingMode' (jendela melayang)."""
    global _WM_SUPPORTED
    if _WM_SUPPORTED is None:
        _WM_SUPPORTED = get_sdk() >= 29 or "windowingMode" in run_cmd("am help 2>&1")
    return _WM_SUPPORTED


def am_failed(out):
    low = out.lower()
    return any(k in low for k in (
        "error", "exception", "unable to resolve",
        "does not exist", "aborted", "permission denial"))


def normalize_url(url):
    url = url.strip()
    if url.lower().startswith("https://"):
        return "https://" + url[8:]
    if url.lower().startswith("http://"):
        return "http://" + url[7:]
    return url


def load_config():
    cfg = {
        "gofile_url": DEFAULT_GOFILE_URL,
        "launcher_url": DEFAULT_LAUNCHER_URL,
        "roblox_pkgs": [],
        "place_id": "",
        "deep_link": "",
        "restart_minutes": 0,
        "join_delay": DEFAULT_JOIN_DELAY,
        "webhook_url": "",
        "delta_dir": "",
        "friend_profile_link": DEFAULT_FRIEND_PROFILE_URL,
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    # Link MediaFire lama sudah error -> otomatis diganti ke default Gofile
    if "mediafire.com" in cfg.get("launcher_url", ""):
        cfg["launcher_url"] = DEFAULT_LAUNCHER_URL
    return cfg


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


def get_join_delay(cfg):
    try:
        return max(0, int(cfg.get("join_delay", DEFAULT_JOIN_DELAY)))
    except Exception:
        return DEFAULT_JOIN_DELAY


def log(level, msg):
    now = datetime.now().strftime("%H:%M:%S")
    color = {"INFO": C, "OK": G, "WARN": Y, "ERR": R}.get(level, W)
    print(f"[{now}] {color}[{level}]{W} {msg}")


# === EKSTRAKTOR MEDIAFIRE & GOFILE ===
def resolve_mediafire_url(mf_url):
    mf_url = normalize_url(mf_url)
    req = urllib.request.Request(mf_url, headers={"User-Agent": USER_AGENT})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="ignore")
    patterns = [
        r'id="downloadButton"[^>]+href=["\'](https://[^"\']+)["\']',
        r'aria-label="Download file"[^>]+href=["\'](https://[^"\']+)["\']',
        r'href=["\'](https://download\d*\.mediafire\.com/[^"\']+)["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html)
        if m:
            return m.group(1)
    raise RuntimeError("Gagal mengambil direct link dari MediaFire.")


def get_gofile_salt():
    try:
        req = urllib.request.Request("https://gofile.io/dist/js/wt.obf.js", headers={"User-Agent": USER_AGENT})
        js_code = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="ignore")
        matches = re.findall(r'["\']([0-9a-f]{16,64})["\']', js_code)
        if matches:
            return matches[-1]
    except Exception:
        pass
    return "12af056dacea0b"


def build_wt(token, salt, offset=0):
    time_slot = (int(time.time()) // 14400) - offset
    raw = f"{USER_AGENT}::en-US::{token}::{time_slot}::{salt}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_gofile_guest_token():
    req = urllib.request.Request(
        "https://api.gofile.io/accounts",
        data=b"",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    resp = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
    if resp.get("status") == "ok":
        return resp["data"]["token"]
    raise RuntimeError("Gagal membuat token tamu Gofile.")


def fetch_gofile_apks(folder_url, max_files=None):
    """max_files=None -> ambil SEMUA apk di folder (tidak dibatasi)."""
    # ID folder bisa berupa kode pendek atau UUID (pakai tanda minus)
    m = re.search(r"gofile\.io/d/([a-zA-Z0-9-]+)", folder_url)
    if not m:
        raise ValueError("Format link folder Gofile tidak valid.")
    content_id = m.group(1)
    token = get_gofile_guest_token()
    salt = get_gofile_salt()

    data = None
    for offset in (0, 1):
        wt = build_wt(token, salt, offset=offset)
        api_url = f"https://api.gofile.io/contents/{content_id}?cache=true&sortField=name&sortDirection=1"
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": USER_AGENT,
                "Authorization": f"Bearer {token}",
                "Cookie": f"accountToken={token}",
                "X-Website-Token": wt,
                "X-BL": "en-US",
            },
        )
        res = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        if res.get("status") == "ok":
            data = res["data"]
            break

    if not data:
        raise RuntimeError("Gagal membaca isi folder Gofile.")

    apk_items = []
    for item in data.get("children", {}).values():
        if item.get("type") == "file" and item.get("name", "").lower().endswith(".apk"):
            apk_items.append((item["name"], item["link"]))
    apk_items.sort(key=lambda x: x[0])
    return apk_items[:max_files], token


def download_file(url, dest_path, label, gofile_token=None):
    log("INFO", f"Mengunduh {label}...")
    auth_header = ""
    if gofile_token:
        auth_header = f'-H "Authorization: Bearer {gofile_token}" -H "Cookie: accountToken={gofile_token}"'
    cmd = f'curl -L -A "{USER_AGENT}" {auth_header} --progress-bar "{url}" -o "{dest_path}"'
    code = os.system(cmd)
    if code != 0 or not os.path.exists(dest_path) or os.path.getsize(dest_path) < 500000:
        log("ERR", f"Gagal mengunduh {label}.")
        return False
    log("OK", f"{label} selesai ({os.path.getsize(dest_path) // (1024 * 1024)} MB).")
    return True


def download_launcher(launcher_url, dest):
    """Unduh APK launcher dari folder Gofile, MediaFire, atau link langsung."""
    if "gofile.io/d/" in launcher_url:
        apks, token = fetch_gofile_apks(launcher_url, max_files=None)
        if not apks:
            raise RuntimeError("Tidak ada file .apk di folder Gofile launcher.")
        pick = next((a for a in apks if "launcher" in a[0].lower()), apks[0])
        return download_file(pick[1], dest, f"Launcher ({pick[0]})", gofile_token=token)
    direct = resolve_mediafire_url(launcher_url) if "mediafire.com" in launcher_url else launcher_url
    return download_file(direct, dest, "Smart Launcher")


# === DETEKSI PAKET & AKTIVITAS LAUNCHER ===
def get_installed_packages(third_party_only=False):
    flag = "-3" if third_party_only else ""
    out = run_cmd(f"pm list packages {flag}")
    return set(line.replace("package:", "").strip() for line in out.splitlines() if line.startswith("package:"))


def detect_roblox_packages():
    """Deteksi SEMUA klon Roblox yang terpasang (tanpa batas jumlah)."""
    all_3rd = get_installed_packages(third_party_only=True)
    rblx = sorted([
        p for p in all_3rd
        if ("roblox" in p.lower() or "clien" in p.lower()) and p not in EXCLUDED_PKGS
    ])
    if rblx:
        return rblx

    # Fallback: tidak ada paket bernama roblox/clien -> ambil aplikasi pihak ketiga lain
    others = sorted([
        p for p in all_3rd
        if p not in EXCLUDED_PKGS and "ginlemon" not in p.lower()
        and "launcher" not in p.lower() and "ugphone" not in p.lower()
    ])
    return others[:3]


def get_pkgs(cfg):
    """Selalu deteksi ulang supaya klon baru langsung terbaca."""
    pkgs = detect_roblox_packages()
    if pkgs and cfg.get("roblox_pkgs") != pkgs:
        cfg["roblox_pkgs"] = pkgs
        save_config(cfg)
    return pkgs


def install_apk_and_detect_pkg(apk_path, label):
    before = get_installed_packages()
    log("INFO", f"Menginstal {label}...")
    res = run_cmd(f'pm install -r -g "{apk_path}"', timeout=180)
    if "Success" not in res:
        log("ERR", f"Gagal instal {label}: {res}")
        return None
    diff = list(get_installed_packages() - before)
    if diff:
        log("OK", f"{label} terinstal -> {diff[0]}")
        return diff[0]
    return "ALREADY_INSTALLED"


def set_default_launcher(launcher_pkg):
    if not launcher_pkg or launcher_pkg == "ALREADY_INSTALLED":
        sl_pkgs = [p for p in get_installed_packages() if "ginlemon.flower" in p]
        launcher_pkg = sl_pkgs[0] if sl_pkgs else None
    if launcher_pkg:
        out = run_cmd(f"cmd package resolve-activity --brief -c android.intent.category.HOME {launcher_pkg}")
        lines = [l.strip() for l in out.splitlines() if "/" in l]
        if lines:
            run_cmd(f"cmd package set-home-activity {lines[-1]}")
            log("OK", f"Default Home diatur ke {lines[-1]}")


def get_launcher_activity(pkg):
    for c in (
        f"cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER {pkg}",
        f"pm resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER {pkg}",
    ):
        out = run_cmd(c)
        for line in reversed(out.splitlines()):
            line = line.strip()
            if line.startswith(pkg + "/"):
                return line
    out = run_cmd(f"dumpsys package {pkg}", timeout=40)
    idx = out.find("android.intent.action.MAIN:")
    if idx != -1:
        m = re.search(rf"{re.escape(pkg)}/[\w.$]+", out[idx:])
        if m:
            return m.group(0)
    return ""


# === MODE JENDELA MELAYANG (tanpa resize) ===
def enable_freeform_mode():
    run_cmd("settings put global enable_freeform_support 1")
    run_cmd("settings put global force_resizable_activities 1")
    run_cmd("settings put secure force_resizable_activities 1")
    run_cmd("settings put global enable_non_resizable_multi_window 1")


# === AUTO PASANG SCRIPT KE FOLDER DELTA ===
def find_autoexec_dirs(pkgs):
    """Cari folder autoexec* milik Delta (di /sdcard/Delta* dan folder data tiap klon)."""
    roots = glob.glob("/sdcard/Delta*") + [f"/sdcard/Android/data/{p}/files" for p in pkgs]
    found, seen = [], set()
    for root in roots:
        if not os.path.isdir(root):
            continue
        base = root.rstrip("/").count("/")
        for dirpath, dirnames, _ in os.walk(root):
            if dirpath.count("/") - base >= 4:
                dirnames[:] = []
                continue
            for d in dirnames:
                if d.lower().startswith("autoexec"):
                    full = os.path.join(dirpath, d)
                    real = os.path.realpath(full)
                    if real not in seen:
                        seen.add(real)
                        found.append(full)
    return found


def install_delta_scripts(cfg, pkgs, quiet=False):
    """Tulis semua DELTA_SCRIPTS ke folder Autoexecute. Mengembalikan daftar folder."""
    custom = (cfg.get("delta_dir") or "").strip()
    dirs = [custom] if custom else find_autoexec_dirs(pkgs)
    if not dirs:
        dirs = ["/sdcard/Delta/Autoexecute"]

    done = []
    for d in dirs:
        try:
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
            done.append(d)
            if not quiet:
                log("OK", f"Script Delta terpasang di {d}: {', '.join(DELTA_SCRIPTS)}")
        except Exception as e:
            log("WARN", f"Gagal menulis ke {d}: {e}")
    return done


# === PROSES APLIKASI ===
def is_process_alive(pkg):
    rc, out = run_rc(f"pidof {pkg}")
    if out and all(t.isdigit() for t in out.split()):
        return True
    if rc == 1 and not out:
        return False
    # pidof tidak tersedia -> fallback ps
    rc, out = run_rc("ps -A 2>/dev/null || ps")
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[-1] == pkg:
            return True
    return False


def is_app_active(pkg):
    return is_process_alive(pkg)


def wait_process(pkg, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if is_process_alive(pkg):
            return True
        time.sleep(1)
    return False


def wait_ready(pkg, timeout=30, settle=True):
    """Tunggu sampai aplikasi benar-benar tampil (opsional: beri jeda supaya stabil)."""
    end = time.time() + timeout
    pat = re.compile(rf"[Rr]esumedActivity[^\n]*\b{re.escape(pkg)}/")
    while time.time() < end:
        if is_process_alive(pkg):
            out = run_cmd("dumpsys activity activities", timeout=40)
            if pat.search(out):
                break
        time.sleep(2)
    if settle:
        time.sleep(SETTLE_DELAY)


def wait_join(seconds, pkg=""):
    """Tunggu Roblox masuk ke map sebelum membuka Roblox berikutnya (hitung mundur)."""
    for left in range(int(seconds), 0, -1):
        print(f"\r{C}[WAIT]{W} Menunggu {pkg} masuk map... {left:3d} detik ", end="", flush=True)
        time.sleep(1)
    if seconds > 0:
        print()


def launch_app(pkg, deep_link, freeform):
    wm = "--windowingMode 5 " if freeform else ""
    act = get_launcher_activity(pkg)
    attempts = []  # (perintah, hanya_buka_app)
    if deep_link:
        base = f"am start --user 0 {wm}-a android.intent.action.VIEW -d {shlex.quote(deep_link)}"
        attempts.append((f"{base} -n {pkg}/com.roblox.client.ActivityProtocolLaunch", False))
        attempts.append((f"{base} {pkg}", False))
        if act:
            attempts.append((f"{base} -n {act}", False))
    if act:
        attempts.append((f"am start --user 0 {wm}-n {act}", True))
    if run_cmd("command -v monkey"):
        attempts.append((f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1", True))

    for cmd, plain in attempts:
        rc, out = run_rc(cmd)
        if rc != 0 or am_failed(out):
            last = out.splitlines()[-1][:100] if out else f"rc={rc}"
            log("WARN", f"{pkg}: gagal ({last})")
            continue
        if wait_process(pkg, 15):
            if plain and deep_link:
                # app terbuka tanpa map -> kirim deep link menyusul
                time.sleep(6)
                run_cmd(f"am start --user 0 -a android.intent.action.VIEW -d {shlex.quote(deep_link)} {pkg}")
            return True
    return False


def open_roblox(pkg, deep_link=None, force_restart=False, settle=True):
    """Buka aplikasi (tanpa resize) dan tunggu sampai tampil."""
    if force_restart:
        run_cmd(f"am force-stop {pkg}")
        time.sleep(1.5)

    freeform = supports_windowing_mode()
    ok = launch_app(pkg, deep_link, freeform)
    if not ok and freeform:
        ok = launch_app(pkg, deep_link, False)
    if not ok:
        log("ERR", f"{pkg} gagal dibuka. Kirim output WARN di atas untuk dianalisis.")
        return False

    wait_ready(pkg, settle=settle)
    return True


def get_latest_log(pkg):
    files = []
    for p in (
        f"/data/data/{pkg}/files/appData/logs/*.log",
        f"/sdcard/Android/data/{pkg}/files/appData/logs/*.log",
        f"/data/data/{pkg}/files/logs/*.log",
        f"/sdcard/Android/data/{pkg}/files/logs/*.log",
    ):
        files += glob.glob(p)
    return max(files, key=os.path.getmtime) if files else None


def send_webhook(url, text):
    if not url:
        return
    try:
        payload = json.dumps({"content": text}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=8)
    except Exception:
        pass


def parse_target_link(raw):
    raw = raw.strip()
    if raw.isdigit():
        return raw, f"roblox://placeId={raw}"
    m_share = re.search(r"roblox\.com/share\?code=([a-zA-Z0-9_-]+)", raw)
    if m_share:
        return "PrivateServer", f"roblox://navigation/share_links?code={m_share.group(1)}&type=Server"
    m_game = re.search(r"/games/(\d+)", raw) or re.search(r"placeId=(\d+)", raw)
    if m_game:
        pid = m_game.group(1)
        m_code = re.search(r"privateServerLinkCode=([0-9A-Za-z_-]+)", raw)
        if m_code:
            return pid, f"roblox://placeId={pid}&linkCode={m_code.group(1)}"
        return pid, f"roblox://placeId={pid}"
    return None, None


def parse_roblox_profile_link(raw):
    """Terima share link profil Roblox atau URL profil pengguna."""
    raw = raw.strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = "https://" + raw

    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return None

    if parsed.scheme.lower() == "roblox":
        query = urllib.parse.parse_qs(parsed.query)
        code = query.get("code", [""])[0]
        if (parsed.netloc.lower() == "navigation" and parsed.path == "/share_links"
                and query.get("type", [""])[0].lower() == "profile"
                and re.fullmatch(r"[A-Za-z0-9_-]+", code)):
            return raw
        return None

    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or not (host == "roblox.com" or host.endswith(".roblox.com")):
        return None

    if parsed.path.lower() == "/share":
        query = urllib.parse.parse_qs(parsed.query)
        code = query.get("code", [""])[0]
        if query.get("type", [""])[0].lower() == "profile" and re.fullmatch(r"[A-Za-z0-9_-]+", code):
            return raw
        return None

    if re.fullmatch(r"/users/\d+/profile/?", parsed.path, flags=re.IGNORECASE):
        return raw
    return None


# === FITUR TIAP MENU ===
def menu_auto_setup_apk(cfg):
    print(f"\n{C}--- [2] AUTO DOWNLOAD & INSTALL APK ROBLOX + LAUNCHER ---{W}")
    gf_in = input("Link Folder Gofile Roblox [Enter = default]: ").strip()
    gofile_url = normalize_url(gf_in) if gf_in else cfg.get("gofile_url", DEFAULT_GOFILE_URL)

    lnc_in = input("Link Folder Gofile Launcher [Enter = default]: ").strip()
    launcher_url = normalize_url(lnc_in) if lnc_in else cfg.get("launcher_url", DEFAULT_LAUNCHER_URL)

    cnt_in = input("Jumlah APK Roblox yang diinstal [Enter = semua di folder]: ").strip()
    max_files = int(cnt_in) if cnt_in.isdigit() and int(cnt_in) > 0 else None

    dl_dir = "/sdcard/Download/AutoRejoinAPK"
    os.makedirs(dl_dir, exist_ok=True)

    try:
        selected_apks, gf_token = fetch_gofile_apks(gofile_url, max_files=max_files)
    except Exception as e:
        log("ERR", str(e))
        input("\nTekan Enter untuk kembali ke menu...")
        return

    log("INFO", f"Ditemukan {len(selected_apks)} APK Roblox di folder.")

    for idx, (fname, flink) in enumerate(selected_apks, 1):
        dest = os.path.join(dl_dir, f"roblox_{idx}.apk")
        if download_file(flink, dest, f"Roblox {idx} ({fname})", gofile_token=gf_token):
            install_apk_and_detect_pkg(dest, f"Roblox {idx}")

    if launcher_url:
        lnc_dest = os.path.join(dl_dir, "launcher.apk")
        try:
            if download_launcher(launcher_url, lnc_dest):
                l_pkg = install_apk_and_detect_pkg(lnc_dest, "Smart Launcher")
                set_default_launcher(l_pkg)
        except Exception as e:
            log("WARN", f"Launcher dilewati: {e}")

    detected = detect_roblox_packages()

    cfg["gofile_url"] = gofile_url
    cfg["launcher_url"] = launcher_url
    cfg["roblox_pkgs"] = detected
    save_config(cfg)
    log("OK", f"Setup selesai! {len(detected)} paket terdeteksi: {', '.join(detected)}")
    input("\nTekan Enter untuk kembali ke menu...")


def menu_open_only(cfg):
    print(f"\n{C}--- [3] BUKA SEMUA ROBLOX (BUAT/LOGIN AKUN MANUAL) ---{W}")
    pkgs = get_pkgs(cfg)
    if not pkgs:
        log("ERR", "Belum ada Roblox terdeteksi. Jalankan Menu [2] terlebih dahulu.")
        input("\nTekan Enter untuk kembali...")
        return

    enable_freeform_mode()
    install_delta_scripts(cfg, pkgs)

    for idx, pkg in enumerate(pkgs):
        log("INFO", f"Membuka Window {idx + 1}/{len(pkgs)} ({pkg}) - tunggu sampai siap...")
        open_roblox(pkg, deep_link=None, force_restart=True)
        time.sleep(LAUNCH_DELAY)

    log("OK", f"{len(pkgs)} Roblox sudah dibuka. Silakan buat/login akun manual.")
    input("\nTekan Enter untuk kembali ke menu...")


def menu_set_map(cfg):
    print(f"\n{C}--- [4] ATUR ID MAP / PRIVATE SERVER ---{W}")
    raw = input("Masukkan ID Map atau Link Map / Private Server: ").strip()
    pid, dlink = parse_target_link(raw)
    if not pid:
        log("ERR", "Format ID Map atau Link tidak dikenali.")
    else:
        cfg["place_id"] = pid
        cfg["deep_link"] = dlink
        save_config(cfg)
        log("OK", f"Target Map tersimpan -> ID: {pid}")
    input("\nTekan Enter untuk kembali ke menu...")


def menu_open_friend_profile(cfg):
    print(f"\n{C}--- [8] BUKA PROFIL UNTUK TAMBAH TEMAN ---{W}")
    saved_link = cfg.get("friend_profile_link", DEFAULT_FRIEND_PROFILE_URL)
    raw = input("Link profil Roblox [Enter = link tersimpan]: ").strip() or saved_link
    profile_link = parse_roblox_profile_link(raw)
    if not profile_link:
        log("ERR", "Link tidak valid. Gunakan share link bertipe Profile atau URL profil Roblox.")
        input("\nTekan Enter untuk kembali...")
        return

    pkgs = get_pkgs(cfg)
    if not pkgs:
        log("ERR", "Aplikasi Roblox belum terdeteksi.")
        input("\nTekan Enter untuk kembali...")
        return

    print("Pilih aplikasi Roblox yang akan membuka profil:")
    for idx, pkg in enumerate(pkgs, 1):
        print(f"  [{idx}] {pkg}")
    print("  [0] Semua aplikasi")
    choice = input("Pilihan: ").strip()
    if choice == "0":
        selected = pkgs
    elif choice.isdigit() and 1 <= int(choice) <= len(pkgs):
        selected = [pkgs[int(choice) - 1]]
    else:
        log("ERR", "Pilihan aplikasi tidak valid.")
        input("\nTekan Enter untuk kembali...")
        return

    cfg["friend_profile_link"] = profile_link
    save_config(cfg)
    freeform = supports_windowing_mode()
    for pkg in selected:
        log("INFO", f"Membuka profil Roblox di {pkg}...")
        ok = launch_app(pkg, profile_link, freeform)
        if not ok and freeform:
            ok = launch_app(pkg, profile_link, False)
        if ok:
            log("OK", f"Profil dibuka di {pkg}. Tinjau profil lalu ketuk Tambah Teman di Roblox.")
        else:
            log("ERR", f"Profil gagal dibuka di {pkg}.")
        time.sleep(1)

    input("\nTekan Enter untuk kembali ke menu...")


def menu_set_timers(cfg):
    print(f"\n{C}--- [5] KONFIGURASI TIMER (JEDA JOIN & AUTO-RESTART) ---{W}")
    print(f" Jeda tunggu masuk map : {get_join_delay(cfg)} detik")
    print(f" Auto-restart berkala  : {cfg.get('restart_minutes', 0)} menit (0 = mati)")

    val = input("\nJeda tunggu masuk map sebelum buka Roblox berikutnya (detik) [Enter = tetap]: ").strip()
    if val.isdigit():
        cfg["join_delay"] = int(val)
        log("OK", f"Jeda join diatur ke {val} detik.")
    elif val:
        log("ERR", "Masukkan angka saja.")

    val = input("Restart paksa semua Roblox tiap berapa menit? (0 = mati) [Enter = tetap]: ").strip()
    if val.isdigit():
        cfg["restart_minutes"] = int(val)
        log("OK", f"Auto-restart diatur ke {val} menit.")
    elif val:
        log("ERR", "Masukkan angka saja.")

    save_config(cfg)
    input("\nTekan Enter untuk kembali ke menu...")


def menu_set_webhook(cfg):
    print(f"\n{C}--- [6] KONFIGURASI DISCORD WEBHOOK ---{W}")
    wh = input("Tempel URL Webhook Discord (kosongkan lalu Enter untuk mematikan): ").strip()
    cfg["webhook_url"] = wh
    save_config(cfg)
    log("OK", "Webhook diperbarui.")
    input("\nTekan Enter untuk kembali ke menu...")


def menu_install_delta(cfg):
    print(f"\n{C}--- [7] PASANG SCRIPT KE FOLDER DELTA ---{W}")
    pkgs = get_pkgs(cfg)
    print(f"Script  : {', '.join(DELTA_SCRIPTS)}")
    print(f"Folder  : {cfg.get('delta_dir') or '(otomatis)'}")
    custom = input("Path folder Autoexecute [Enter = otomatis, '-' = reset ke otomatis]: ").strip()
    if custom == "-":
        cfg["delta_dir"] = ""
        save_config(cfg)
    elif custom:
        cfg["delta_dir"] = custom
        save_config(cfg)
    install_delta_scripts(cfg, pkgs)
    input("\nTekan Enter untuk kembali ke menu...")


def render_status_table(pkgs, counts, statuses, place_id, start_ts):
    os.system("clear")
    uptime = int(time.time() - start_ts)
    mins, secs = divmod(uptime, 60)
    print(f"{C}============================================================{W}")
    print(f"{G}  AUTO REJOIN ACTIVE | {len(pkgs)} ROBLOX | MAP: {place_id} | {mins:02d}m {secs:02d}s{W}")
    print(f"{C}============================================================{W}")
    print("+--------+--------------------------+--------+-------------+")
    print("| Window | Package                  | Rejoin | Status      |")
    print("+--------+--------------------------+--------+-------------+")
    for i, pkg in enumerate(pkgs):
        short_pkg = (pkg[:22] + "..") if len(pkg) > 24 else pkg.ljust(24)
        st = statuses[i]
        st_color = G if st == "Running" else (Y if st in ("Rejoining", "Starting", "Joining") else R)
        print(f"|  W{str(i+1).ljust(3)} | {short_pkg} |  {str(counts[i]).rjust(3)}x  | {st_color}{st.ljust(11)}{W} |")
    print("+--------+--------------------------+--------+-------------+")
    print(f"{Y}Tekan CTRL + C untuk berhenti dan kembali ke menu utama.{W}\n")


def menu_start_rejoin(cfg):
    pkgs = get_pkgs(cfg)
    if not pkgs:
        log("ERR", "Belum ada Roblox terdeteksi. Jalankan Menu [2] terlebih dahulu.")
        input("\nTekan Enter untuk kembali...")
        return

    place_id = cfg.get("place_id", "")
    deep_link = cfg.get("deep_link", "")
    if not place_id or not deep_link:
        raw = input("Belum ada Map ID. Masukkan ID Map / Link Map sekarang: ").strip()
        place_id, deep_link = parse_target_link(raw)
        if not place_id:
            log("ERR", "ID Map tidak valid!")
            input("\nTekan Enter untuk kembali...")
            return
        cfg["place_id"] = place_id
        cfg["deep_link"] = deep_link
        save_config(cfg)

    enable_freeform_mode()
    install_delta_scripts(cfg, pkgs)
    time.sleep(2)

    n = len(pkgs)
    counts = [0] * n
    statuses = ["Starting"] * n
    log_positions = [{} for _ in range(n)]
    last_periodic_restart = time.time()
    restart_sec = cfg.get("restart_minutes", 0) * 60
    join_delay = get_join_delay(cfg)
    webhook = cfg.get("webhook_url", "")
    start_ts = time.time()

    def start_one(idx, pkg, label):
        """Buka satu Roblox -> masuk map -> tunggu masuk (jeda) -> baru lanjut ke berikutnya."""
        statuses[idx] = label
        render_status_table(pkgs, counts, statuses, place_id, start_ts)
        ok = open_roblox(pkg, deep_link=deep_link, force_restart=True, settle=False)
        if ok:
            statuses[idx] = "Joining"
            render_status_table(pkgs, counts, statuses, place_id, start_ts)
            wait_join(join_delay, pkg)
        statuses[idx] = "Running" if ok else "Gagal"
        lf = get_latest_log(pkg)
        if lf and os.path.exists(lf):
            log_positions[idx] = {"file": lf, "pos": os.path.getsize(lf)}
        return ok

    # Buka berurutan: satu masuk map dulu, baru yang berikutnya
    for idx, pkg in enumerate(pkgs):
        start_one(idx, pkg, "Starting")
        time.sleep(LAUNCH_DELAY)

    try:
        while True:
            if restart_sec > 0 and (time.time() - last_periodic_restart) >= restart_sec:
                for idx, pkg in enumerate(pkgs):
                    counts[idx] += 1
                    start_one(idx, pkg, "Rejoining")
                    time.sleep(LAUNCH_DELAY)
                last_periodic_restart = time.time()

            for idx, pkg in enumerate(pkgs):
                need_rejoin = False
                reason = ""

                if not is_app_active(pkg):
                    need_rejoin = True
                    reason = "Force Close / Tertutup"
                else:
                    curr_log = get_latest_log(pkg)
                    if curr_log:
                        prev_file = log_positions[idx].get("file")
                        prev_pos = log_positions[idx].get("pos", 0) if prev_file == curr_log else 0
                        try:
                            with open(curr_log, "r", errors="ignore") as f:
                                f.seek(prev_pos)
                                chunk = f.read()
                                log_positions[idx] = {"file": curr_log, "pos": f.tell()}
                            if any(k in chunk for k in DISCONNECT_KEYWORDS):
                                need_rejoin = True
                                reason = "Disconnect"
                        except Exception:
                            pass

                if need_rejoin:
                    counts[idx] += 1
                    send_webhook(webhook, f"⚠️ **Window {idx+1}** (`{pkg}`) terkena **{reason}**. Rejoin ke-{counts[idx]}...")
                    start_one(idx, pkg, "Rejoining")
                    time.sleep(LAUNCH_DELAY)
                else:
                    statuses[idx] = "Running"

            render_status_table(pkgs, counts, statuses, place_id, start_ts)
            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        print(f"\n{Y}Monitoring dijeda. Kembali ke menu utama...{W}")
        time.sleep(1)


# === TAMPILAN MENU UTAMA ===
def show_banner_and_menu(cfg):
    os.system("clear")
    pkgs = get_pkgs(cfg)

    map_display = cfg.get("place_id") or "Belum diatur"
    timer_display = f"{cfg.get('restart_minutes', 0)} Menit" if cfg.get("restart_minutes", 0) > 0 else "Mati"
    wh_display = "Aktif" if cfg.get("webhook_url") else "Mati"

    print(f"{C}=================================================={W}")
    print(f"{G}      MULTI-WINDOW CLOUD PHONE AUTO REJOIN CLI     {W}")
    print(f"{C}=================================================={W}")
    print(f" Roblox Terdeteksi : {G}{len(pkgs)} APK{W}")
    for i, p in enumerate(pkgs, 1):
        print(f"   - W{i}: {p}")
    print(f" Target Map ID     : {G}{map_display}{W}")
    print(f" Jeda Join         : {Y}{get_join_delay(cfg)} detik{W}")
    print(f" Auto-Restart      : {Y}{timer_display}{W}  |  Webhook: {Y}{wh_display}{W}")
    print(f" Script Delta      : {Y}{', '.join(n.replace('.lua', '') for n in DELTA_SCRIPTS)}{W}")
    print(f"{C}--------------------------------------------------{W}")
    print(f"  {G}[1]{W} Start Auto Rejoin (Semua Roblox + Tabel Status)")
    print(f"  {G}[2]{W} Auto Download & Install (Roblox + Launcher)")
    print(f"  {G}[3]{W} Buka Semua Roblox (Buat/Login Akun)")
    print(f"  {G}[4]{W} Atur ID Map / Link Private Server")
    print(f"  {G}[5]{W} Konfigurasi Timer (Jeda Join & Auto-Restart)")
    print(f"  {G}[6]{W} Konfigurasi Discord Webhook")
    print(f"  {G}[7]{W} Pasang Script ke Folder Delta")
    print(f"  {G}[8]{W} Buka Profil Roblox untuk Tambah Teman")
    print(f"  {R}[9]{W} Keluar")
    print(f"{C}=================================================={W}")


def main():
    if os.geteuid() != 0:
        print(f"{R}[ERROR] Jalankan script ini dengan akses Root (su -c)!{W}")
        sys.exit(1)

    cfg = load_config()
    while True:
        show_banner_and_menu(cfg)
        choice = input("\nPilih menu (1-9): ").strip()

        if choice == "1":
            menu_start_rejoin(cfg)
        elif choice == "2":
            menu_auto_setup_apk(cfg)
        elif choice == "3":
            menu_open_only(cfg)
        elif choice == "4":
            menu_set_map(cfg)
        elif choice == "5":
            menu_set_timers(cfg)
        elif choice == "6":
            menu_set_webhook(cfg)
        elif choice == "7":
            menu_install_delta(cfg)
        elif choice == "8":
            menu_open_friend_profile(cfg)
        elif choice == "9":
            print(f"{Y}Keluar dari tools.{W}")
            break
        else:
            print(f"{R}Pilihan tidak valid.{W}")
            time.sleep(1)


if __name__ == "__main__":
    main()
