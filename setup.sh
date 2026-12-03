#!/data/data/com.termux/files/usr/bin/bash
# Installer MultiRejoin (aman dijalankan lewat: . <(curl -sL URL))

multirejoin_setup() {
    local GH_USER="lannreme-eng"
    local GH_REPO="multirejoin"
    local GH_BRANCH="main"
    local RAW="https://raw.githubusercontent.com/${GH_USER}/${GH_REPO}/${GH_BRANCH}"
    local DEST_DIR="/sdcard/Download"
    local DEST="${DEST_DIR}/multirejoin.py"
    local TMP="${TMPDIR:-$PREFIX/tmp}/multirejoin.py.$$"

    echo "== Setup MultiRejoin =="

    # 1. Akses storage
    if [ ! -w "$DEST_DIR" ]; then
        echo "[*] Meminta izin storage..."
        termux-setup-storage
        sleep 3
        if [ ! -w "$DEST_DIR" ]; then
            echo "[!] /sdcard belum bisa ditulis. Izinkan storage lalu jalankan ulang."
            return 1
        fi
    fi

    # 2. Dependensi
    for bin in python curl; do
        if ! command -v "$bin" >/dev/null 2>&1; then
            echo "[*] Memasang $bin..."
            pkg install -y "$bin" || { echo "[!] Gagal memasang $bin"; return 1; }
        fi
    done

    # 3. Unduh (anti-cache)
    echo "[*] Mengunduh multirejoin.py..."
    mkdir -p "$(dirname "$TMP")"
    if ! curl -fsSL "${RAW}/multirejoin.py?t=$(date +%s)" -o "$TMP"; then
        echo "[!] Gagal mengunduh. Pastikan repo Public dan nama file benar."
        rm -f "$TMP"
        return 1
    fi

    # 4. Validasi isi file
    if ! grep -q "def main" "$TMP" || \
       ! python -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$TMP" 2>/dev/null; then
        echo "[!] File yang terunduh tidak valid."
        rm -f "$TMP"
        return 1
    fi
    cp "$TMP" "$DEST" && rm -f "$TMP"

    # 5. Shortcut perintah 'rejoin'
    printf '%s\n' \
        '#!/data/data/com.termux/files/usr/bin/bash' \
        'su -c "export PATH=$PATH:/data/data/com.termux/files/usr/bin && export TERM=xterm-256color && cd /sdcard/Download && python multirejoin.py"' \
        > "$PREFIX/bin/rejoin"
    chmod +x "$PREFIX/bin/rejoin"

    echo "[OK] Terpasang di: $DEST"
    echo "[OK] Jalankan dengan mengetik: rejoin"
}

multirejoin_setup
unset -f multirejoin_setup
