#!/usr/bin/env bash
# Pemeriksa sistem Studio Narasi (system checker), Linux dan macOS.
# Jalankan berkas ini bila pemasangan atau pemakaian pertama gagal.
# Setiap baris yang BELUM ADA disertai satu petunjuk perbaikan singkat.
cd "$(dirname "$0")"

GAGAL=0
ok()   { echo "[OK]        $1"; }
miss() { echo "[BELUM ADA] $1"; echo "            Perbaikan (fix): $2"; GAGAL=1; }

echo "============================================================"
echo " Studio Narasi - Cek Sistem (System Check)"
echo "============================================================"

# Python 3.10 sampai 3.12 (rentang dukungan paket ini; paket av yang
# dipakai aplikasi belum mendukung Python 3.13 ke atas)
if command -v python3 >/dev/null 2>&1; then
  PYVER=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:3])))' 2>/dev/null)
  PYSTAT=$(python3 -c "import sys; v = sys.version_info[:2]; print(0 if (3, 10) <= v <= (3, 12) else (1 if v < (3, 10) else 2))" 2>/dev/null || echo "?")
  if [ "$PYSTAT" = "0" ]; then
    ok "Python $PYVER, dalam rentang dukungan 3.10 sampai 3.12"
  elif [ "$PYSTAT" = "1" ]; then
    miss "Python $PYVER masih di bawah 3.10" "Pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/"
  elif [ "$PYSTAT" = "2" ]; then
    miss "Python $PYVER lebih baru dari 3.12 dan belum didukung" "Pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/ dan pastikan perintah python3 mengarah ke versi itu"
  else
    miss "Python ditemukan tetapi nomor versinya tidak terbaca" "Pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/"
  fi
else
  miss "Python 3 tidak ditemukan" "Pasang Python 3.10 sampai 3.12, contoh Ubuntu: sudo apt install python3 python3-venv, macOS: brew install python"
fi

# FFmpeg 5.0+
if command -v ffmpeg >/dev/null 2>&1; then
  FFMAJ=$(ffmpeg -version 2>/dev/null | head -n 1 | sed -n 's/^ffmpeg version \([0-9][0-9]*\).*/\1/p')
  if [ -z "$FFMAJ" ]; then
    ok "FFmpeg ditemukan di PATH (nomor versi tidak terbaca, syarat 5.0+ tidak dapat dipastikan)"
  elif [ "$FFMAJ" -ge 5 ]; then
    ok "FFmpeg versi $FFMAJ.x (memenuhi syarat 5.0 atau lebih baru)"
  else
    miss "FFmpeg versi $FFMAJ.x lebih lama dari syarat 5.0" "Perbarui FFmpeg ke 5.0 atau lebih baru, contoh Ubuntu: sudo apt install ffmpeg, macOS: brew install ffmpeg"
  fi
else
  miss "FFmpeg tidak ditemukan di PATH" "Pasang FFmpeg 5.0 atau lebih baru, contoh Ubuntu: sudo apt install ffmpeg, macOS: brew install ffmpeg"
fi

# Lingkungan virtual
if [ -x .venv/bin/python ]; then
  ok "Lingkungan virtual .venv sudah dibuat"
else
  miss "Folder .venv belum ada" "Jalankan ./run.sh sekali, skrip itu yang membuat .venv"
fi

# Biner Piper: ada dan bisa dijalankan
PIPER=""
[ -f tools/piper.bin ] && PIPER="tools/piper.bin"
[ -f tools/piper/piper.exe ] && PIPER="tools/piper/piper.exe"
if [ -n "$PIPER" ]; then
  if "$PIPER" --help >/dev/null 2>&1; then
    ok "Biner Piper ada dan bisa dijalankan ($PIPER)"
  else
    miss "Biner Piper ada tetapi tidak bisa dijalankan ($PIPER)" "Hapus isi folder tools lalu jalankan bash scripts/ambil-aset.sh lagi"
  fi
else
  miss "Biner Piper belum ada" "Jalankan bash scripts/ambil-aset.sh untuk mengunduhnya"
fi

# Model suara: onnx + json ada dan ukuran onnx minimal 60 MB
MODEL="models/id_ID-news_tts-medium.onnx"
if [ -f "$MODEL" ] && [ -f "$MODEL.json" ]; then
  SIZE=$(stat -c%s "$MODEL" 2>/dev/null || stat -f%z "$MODEL" 2>/dev/null || echo 0)
  if [ "$SIZE" -ge 60000000 ]; then
    ok "Model suara Bahasa Indonesia lengkap ($SIZE byte)"
  else
    miss "Model suara belum lengkap (baru $SIZE byte, seharusnya sekitar 63 MB)" "Hapus isi folder models lalu jalankan bash scripts/ambil-aset.sh lagi"
  fi
else
  miss "Model suara atau berkas .onnx.json belum ada" "Jalankan bash scripts/ambil-aset.sh untuk mengunduhnya"
fi

# Aplikasi bisa diimpor dari .venv
if [ -x .venv/bin/python ]; then
  if .venv/bin/python -c "import app.main" >/dev/null 2>&1; then
    ok "Aplikasi bisa dijalankan (impor app.main berhasil)"
  else
    miss "Aplikasi belum bisa diimpor dari .venv" "Hapus folder .venv lalu jalankan ./run.sh lagi untuk memasang ulang kebutuhan"
  fi
fi

echo "============================================================"
if [ "$GAGAL" -eq 0 ]; then
  echo " Semua lengkap. Jalankan ./run.sh lalu buka http://127.0.0.1:8000"
  echo " All set. Run ./run.sh, then open http://127.0.0.1:8000"
else
  echo " Masih ada yang kurang. Ikuti petunjuk perbaikan di atas,"
  echo " lalu jalankan cek ini lagi."
  echo " Some items are missing. Follow the fix lines above,"
  echo " then run this check again."
fi
