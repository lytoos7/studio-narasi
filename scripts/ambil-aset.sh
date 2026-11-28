#!/usr/bin/env bash
# Unduh aset Studio Narasi Indonesia yang tidak ikut Git:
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
  *) echo "Platform belum didukung skrip ini. Untuk Windows, unduh piper_windows_amd64.zip dari rilis Piper lalu arahkan SNI_PIPER_BIN ke piper.exe."; exit 1 ;;
esac

if [ ! -f tools/piper.bin ]; then
  echo "Mengunduh Piper..."
  curl -sL -o /tmp/piper.tar.gz "https://github.com/rhasspy/piper/releases/download/${PIPER_VERSION}/${PIPER_TGZ}"
  tar xzf /tmp/piper.tar.gz -C /tmp
  cp /tmp/piper/piper tools/piper.bin
  cp /tmp/piper/libespeak-ng.so* /tmp/piper/libonnxruntime.so* /tmp/piper/libpiper_phonemize.so* /tmp/piper/libtashkeel_model.ort tools/
  cp -r /tmp/piper/espeak-ng-data tools/
  chmod +x tools/piper.bin
fi

VOICE_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium"
if [ ! -f models/id_ID-news_tts-medium.onnx ]; then
  echo "Mengunduh suara Bahasa Indonesia (sekitar 63 MB)..."
  curl -sL -o models/id_ID-news_tts-medium.onnx "${VOICE_BASE}/id_ID-news_tts-medium.onnx"
  curl -sL -o models/id_ID-news_tts-medium.onnx.json "${VOICE_BASE}/id_ID-news_tts-medium.onnx.json"
fi

echo "Aset lengkap: tools/piper.bin dan models/id_ID-news_tts-medium.onnx"
