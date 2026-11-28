#!/usr/bin/env bash
# Jalankan Studio Narasi Indonesia.
# Pemakaian pertama: skrip ini membuat .venv dan memasang kebutuhan.
set -e
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f tools/piper.bin ] || [ ! -f models/id_ID-news_tts-medium.onnx ]; then
  bash scripts/ambil-aset.sh
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "FFmpeg belum terpasang. Pasang dulu, contoh di Ubuntu: sudo apt install ffmpeg"
  exit 1
fi

echo "Studio Narasi Indonesia berjalan di http://127.0.0.1:8000"
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
