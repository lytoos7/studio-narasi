#!/usr/bin/env bash
# Jalankan Studio Narasi.
# Pemakaian pertama: skrip ini membuat .venv dan memasang kebutuhan.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 belum terpasang. Pasang Python 3.10 sampai 3.12 dulu,"
  echo "contoh di Ubuntu: sudo apt install python3 python3-venv"
  echo "di macOS: brew install python"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi

# Pulihkan .venv yang setengah jadi: foldernya mungkin sudah ada tetapi
# paketnya belum terpasang, misalnya karena internet putus di tengah
# pemasangan pertama. Aplikasi yang bisa diimpor menjadi bukti paket utuh.
if ! .venv/bin/python -c "import app.main" >/dev/null 2>&1; then
  if ! .venv/bin/pip install -r requirements.txt; then
    echo "Gagal memasang kebutuhan Python. Periksa koneksi internet, lalu jalankan lagi run.sh."
    exit 1
  fi
fi

if [ ! -f tools/piper.bin ] || [ ! -f models/id_ID-news_tts-medium.onnx ] || [ ! -f models/id_ID-news_tts-medium.onnx.json ]; then
  bash scripts/ambil-aset.sh || true
fi

# Cadangan lintas platform: bila model suara masih belum lengkap, coba
# pengunduh Python murni (urllib) sebelum menyerah.
if [ ! -f models/id_ID-news_tts-medium.onnx ] || [ ! -f models/id_ID-news_tts-medium.onnx.json ]; then
  if command -v python3 >/dev/null 2>&1; then
    python3 scripts/ambil-aset.py || true
  fi
fi

if [ ! -f tools/piper.bin ]; then
  echo "Berkas tools/piper.bin tidak ditemukan, unduhan aset Piper tidak lengkap."
  echo "Jalankan ./cek-sistem.sh untuk melihat bagian mana yang belum lengkap."
  exit 1
fi

# Server tidak boleh menyala sebelum model suara lengkap dua berkasnya
# dan ukuran berkas .onnx minimal 60 MB (unduhan terpotong ditolak).
if [ ! -f models/id_ID-news_tts-medium.onnx ] || [ ! -f models/id_ID-news_tts-medium.onnx.json ]; then
  echo "Model suara Bahasa Indonesia belum lengkap: berkas .onnx dan .onnx.json harus ada."
  echo "Jalankan ./cek-sistem.sh untuk melihat bagian mana yang belum lengkap."
  exit 1
fi

MODEL_SIZE=$(stat -c%s models/id_ID-news_tts-medium.onnx 2>/dev/null || stat -f%z models/id_ID-news_tts-medium.onnx 2>/dev/null || echo 0)
if [ "$MODEL_SIZE" -lt 60000000 ]; then
  echo "Model suara Bahasa Indonesia belum lengkap: ukuran berkas .onnx baru $MODEL_SIZE byte, seharusnya sekitar 63 MB."
  echo "Jalankan ./cek-sistem.sh untuk melihat bagian mana yang belum lengkap."
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "FFmpeg belum terpasang. Pasang dulu, contoh di Ubuntu: sudo apt install ffmpeg"
  exit 1
fi

echo "Studio Narasi berjalan. Buka http://127.0.0.1:8000 di browser."
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
