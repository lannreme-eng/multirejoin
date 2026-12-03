
#!/data/data/com.termux/files/usr/bin/bash
# Installer MultiRejoin (aman dijalankan lewat: . <(curl -sL URL))

multirejoin_setup() {
    local GH_USER="lannreme-eng"
    local GH_REPO="multirejoin"
    local GH_BRANCH="main"
    local RAW="https://raw.githubusercontent.com/${GH_USER}/${GH_REPO}/${GH_BRANCH}"
    local DEST_DIR="/sdcard/Download"
    local TMPD="${TMPDIR:-$PREFIX/tmp}"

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
    local bin
    for bin in python curl; do
        if ! command -v "$bin" >/dev/null 2>&1; then
            echo "[*] Memasang $bin..."
            pkg install -y "$bin" || { echo "[!] Gagal memasang $bin"; return 1; }
        fi
    done

    # 3. Unduh & validasi (deltascript.py bersifat opsional)
    mkdir -p "$TMPD"
    local f TMP
    for f in multirejoin.py deltascript.py; do
        TMP="${TMPD}/${f}.$$"
        echo "[*] Mengunduh ${f}..."
        if ! curl -fsSL "${RAW}/${f}?t=$(date +%s)" -o "$TMP"; then
            echo "[!] Gagal mengunduh ${f}. Pastikan repo Public dan nama file benar."
            rm -f "$TMP"
            [ "$f" = "multirejoin.py" ] && return 1
            continue
        fi
        if ! grep -q "def main" "$TMP" || \
           ! python -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$TMP" 2>/dev/null; then
            echo "[!] ${f} yang terunduh tidak valid."
            rm -f "$TMP"
            [ "$f" = "multirejoin.py" ] && return 1
            continue
        fi
        cp "$TMP" "${DEST_DIR}/${f}" && rm -f "$TMP"
        echo "[OK] ${f} -> ${DEST_DIR}/${f}"
    done

    # 4. Perintah pintas
    printf '%s\n' \
        '#!/data/data/com.termux/files/usr/bin/bash' \
        'su -c "export PATH=$PATH:/data/data/com.termux/files/usr/bin && export TERM=xterm-256color && cd /sdcard/Download && python multirejoin.py"' \
        > "$PREFIX/bin/rejoin"
    printf '%s\n' \
        '#!/data/data/com.termux/files/usr/bin/bash' \
        'su -c "export PATH=$PATH:/data/data/com.termux/files/usr/bin && export TERM=xterm-256color && cd /sdcard/Download && python deltascript.py"' \
        > "$PREFIX/bin/deltascript"
    chmod +x "$PREFIX/bin/rejoin" "$PREFIX/bin/deltascript"

    echo "[OK] Ketik: rejoin        -> tools auto rejoin"
    echo "[OK] Ketik: deltascript   -> pasang script ke folder Delta"
}

multirejoin_setup
unset -f multirejoin_setup
