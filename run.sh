#!/usr/bin/env bash
# Jalankan Studio Narasi Indonesia.
# Pemakaian pertama: skrip ini membuat .venv dan memasang kebutuhan.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 belum terpasang. Pasang Python 3.10 atau lebih baru dulu,"
  echo "contoh di Ubuntu: sudo apt install python3 python3-venv"
  echo "di macOS: brew install python"
  exit 1
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
  if ! .venv/bin/pip install -r requirements.txt; then
    echo "Gagal memasang kebutuhan Python. Periksa koneksi internet, lalu jalankan lagi run.sh."
    exit 1
  fi
fi

if [ ! -f tools/piper.bin ] || [ ! -f models/id_ID-news_tts-medium.onnx ]; then
  bash scripts/ambil-aset.sh || true
fi

# Cadangan lintas platform: bila model suara masih belum ada, coba
# pengunduh Python murni (urllib) sebelum menyerah.
if [ ! -f models/id_ID-news_tts-medium.onnx ] && command -v python3 >/dev/null 2>&1; then
  python3 scripts/ambil-aset.py || true
fi

if [ ! -f tools/piper.bin ]; then
  echo "Berkas tools/piper.bin tidak ditemukan, unduhan aset Piper tidak lengkap."
  echo "Jalankan ./cek-sistem.sh untuk melihat bagian mana yang belum lengkap."
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "FFmpeg belum terpasang. Pasang dulu, contoh di Ubuntu: sudo apt install ffmpeg"
  exit 1
fi

echo "Studio Narasi Indonesia berjalan. Buka http://127.0.0.1:8000 di browser."
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
