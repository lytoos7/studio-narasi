@echo off
REM Jalankan Studio Narasi Indonesia di Windows.
REM Pemakaian pertama: skrip ini membuat .venv dan memasang kebutuhan.
cd /d "%~dp0"

if not exist .venv (
  python -m venv .venv
  .venv\Scripts\pip install -r requirements.txt
)

set NEED_ASSETS=
if not exist tools\piper\piper.exe set NEED_ASSETS=1
if not exist models\id_ID-news_tts-medium.onnx set NEED_ASSETS=1
if defined NEED_ASSETS (
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ambil-aset.ps1
  if errorlevel 1 (
    echo Gagal mengunduh aset Piper. Periksa koneksi internet lalu coba lagi.
    pause
    exit /b 1
  )
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg belum terpasang. Unduh dari https://ffmpeg.org/download.html lalu coba lagi.
  pause
  exit /b 1
)

echo Studio Narasi Indonesia berjalan di http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
