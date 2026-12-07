#!/usr/bin/env bash
# Unduh aset Studio Narasi yang tidak ikut Git:
# biner Piper 1.2.0 dan suara Bahasa Indonesia id_ID-news_tts-medium.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p tools models

PIPER_VERSION="2023.11.14-2"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)  PIPER_TGZ="piper_linux_x86_64.tar.gz" ;;
  Linux-aarch64) PIPER_TGZ="piper_linux_arm64.tar.gz" ;;
  Darwin-arm64)  PIPER_TGZ="piper_macos_aarch64.tar.gz" ;;
  Darwin-x86_64) PIPER_TGZ="piper_macos_x86_64.tar.gz" ;;
  *) echo "Platform belum didukung skrip ini. Untuk Windows, jalankan scripts/ambil-aset.ps1 dari PowerShell."; exit 1 ;;
esac

if [ ! -f tools/piper.bin ]; then
  echo "Mengunduh Piper..."
  curl -sfL -o /tmp/piper.tar.gz "https://github.com/rhasspy/piper/releases/download/${PIPER_VERSION}/${PIPER_TGZ}"
  tar xzf /tmp/piper.tar.gz -C /tmp
  cp /tmp/piper/piper tools/piper.bin
  # Pustaka pendamping Piper berbeda akhiran per platform:
  # Linux memakai .so, macOS memakai .dylib.
  if [ "$(uname -s)" = "Darwin" ]; then
    POLA_PUSTAKA="libespeak-ng*.dylib libonnxruntime*.dylib libpiper_phonemize*.dylib"
  else
    POLA_PUSTAKA="libespeak-ng.so* libonnxruntime.so* libpiper_phonemize.so*"
  fi
  for pola in $POLA_PUSTAKA; do
    for berkas in /tmp/piper/$pola; do
      if [ -e "$berkas" ]; then cp "$berkas" tools/; fi
    done
  done
  cp /tmp/piper/libtashkeel_model.ort tools/
  cp -r /tmp/piper/espeak-ng-data tools/
  chmod +x tools/piper.bin
fi

VOICE_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium"
MODEL="models/id_ID-news_tts-medium.onnx"
MIN_MODEL_BYTES=60000000

# Berkas .part sisa unduhan yang gagal selalu dibersihkan saat skrip
# berakhir, apa pun jalur keluarnya. Jalur sukses memindahkan .part
# menjadi nama akhir lebih dulu, jadi pembersihan ini aman.
cleanup_parts() {
  rm -f "$MODEL.part" "$MODEL.json.part"
}
trap cleanup_parts EXIT

file_size() {
  stat -c%s "$1" 2>/dev/null || stat -f%z "$1" 2>/dev/null || echo 0
}

voice_ok() {
  [ -f "$MODEL" ] || return 1
  [ -f "$MODEL.json" ] || return 1
  [ "$(file_size "$MODEL")" -ge "$MIN_MODEL_BYTES" ]
}

download_voice() {
  # Unduh ke berkas sementara .part dulu; nama akhir hanya dipakai
  # setelah kedua unduhan sukses, agar unduhan terpotong tidak pernah
  # menyamar sebagai model yang utuh.
  curl -sfL -o "$MODEL.part" "${VOICE_BASE}/id_ID-news_tts-medium.onnx"
  curl -sfL -o "$MODEL.json.part" "${VOICE_BASE}/id_ID-news_tts-medium.onnx.json"
  mv -f "$MODEL.part" "$MODEL"
  mv -f "$MODEL.json.part" "$MODEL.json"
}

# Bila Python tersedia, pengunduh Python lintas platform
# (scripts/ambil-aset.py) mengurus model lebih dulu; unduhan curl di
# bawah ini menjadi cadangannya.
if ! voice_ok && command -v python3 >/dev/null 2>&1 && [ -f scripts/ambil-aset.py ]; then
  python3 scripts/ambil-aset.py || true
fi

# Unduhan model diverifikasi ukurannya dan diulang sekali bila tidak lengkap.
if ! voice_ok; then
  echo "Mengunduh suara Bahasa Indonesia (sekitar 63 MB)..."
  download_voice || true
fi
if ! voice_ok; then
  echo "Unduhan model suara belum lengkap, mengunduh ulang sekali lagi..."
  rm -f "$MODEL"
  cleanup_parts
  download_voice || true
fi
if ! voice_ok; then
  echo "Unduhan model suara tidak lengkap (the voice model download is incomplete)." >&2
  echo "Periksa koneksi internet, hapus isi folder models, lalu jalankan lagi skrip ini." >&2
  echo "Check your internet connection, delete the contents of the models folder, then run this script again." >&2
  exit 1
fi

echo "Aset lengkap: tools/piper.bin dan models/id_ID-news_tts-medium.onnx"
