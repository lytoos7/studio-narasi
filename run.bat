@echo off
REM Jalankan Studio Narasi di Windows.
REM Pemakaian pertama: skrip ini membuat .venv dan memasang kebutuhan.
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 goto :python_missing
python --version >nul 2>nul
if errorlevel 1 goto :python_missing

if not exist .venv\Scripts\python.exe (
  python -m venv .venv
  if errorlevel 1 (
    echo Gagal membuat folder .venv.
    echo Failed to create the .venv folder.
    echo Pastikan Python terpasang lengkap, lalu jalankan lagi run.bat.
    echo Make sure Python is fully installed, then run run.bat again.
    pause
    exit /b 1
  )
)

REM Pulihkan .venv yang setengah jadi: foldernya mungkin sudah ada tetapi
REM paketnya belum terpasang, misalnya karena internet putus di tengah
REM pemasangan pertama. Aplikasi yang bisa diimpor menjadi bukti paket utuh.
REM Recover a half-finished .venv: the folder may exist while its packages
REM were never installed, for example when the connection dropped midway.
.venv\Scripts\python -c "import app.main" >nul 2>nul
if errorlevel 1 (
  .venv\Scripts\pip install -r requirements.txt
  if errorlevel 1 (
    echo ============================================================
    echo  Gagal memasang kebutuhan Python.
    echo  Failed to install the Python packages.
    echo  Periksa koneksi internet, lalu jalankan lagi run.bat.
    echo  Check your internet connection, then run run.bat again.
    echo ============================================================
    pause
    exit /b 1
  )
)

set NEED_ASSETS=
if not exist tools\piper\piper.exe set NEED_ASSETS=1
if not exist models\id_ID-news_tts-medium.onnx set NEED_ASSETS=1
if not exist models\id_ID-news_tts-medium.onnx.json set NEED_ASSETS=1
if defined NEED_ASSETS (
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ambil-aset.ps1
  if errorlevel 1 (
    echo Gagal mengunduh aset Piper. Periksa koneksi internet lalu coba lagi.
    pause
    exit /b 1
  )
)

REM Cadangan lintas platform: bila model suara masih belum ada, coba
REM pengunduh Python murni dari .venv.
REM Cross-platform fallback: if the voice model is still missing, try
REM the pure Python downloader from .venv.
set NEED_PYDL=
if not exist models\id_ID-news_tts-medium.onnx set NEED_PYDL=1
if not exist models\id_ID-news_tts-medium.onnx.json set NEED_PYDL=1
if defined NEED_PYDL (
  if exist .venv\Scripts\python.exe (
    .venv\Scripts\python scripts\ambil-aset.py
  )
)

if not exist tools\piper\piper.exe (
  echo Berkas tools\piper\piper.exe tidak ditemukan, unduhan aset Piper tidak lengkap.
  echo The file tools\piper\piper.exe is missing, the Piper download was incomplete.
  echo Jalankan cek-sistem.bat untuk melihat bagian mana yang belum lengkap.
  echo Run cek-sistem.bat to see which part is incomplete.
  pause
  exit /b 1
)

if not exist models\id_ID-news_tts-medium.onnx.json (
  echo Berkas model suara belum lengkap, berkas .onnx.json tidak ditemukan.
  echo The voice model files are incomplete, the .onnx.json file is missing.
  echo Jalankan cek-sistem.bat untuk melihat bagian mana yang belum lengkap.
  echo Run cek-sistem.bat to see which part is incomplete.
  pause
  exit /b 1
)

if not exist models\id_ID-news_tts-medium.onnx (
  echo Berkas model suara belum lengkap, berkas .onnx tidak ditemukan.
  echo The voice model files are incomplete, the .onnx file is missing.
  echo Jalankan cek-sistem.bat untuk melihat bagian mana yang belum lengkap.
  echo Run cek-sistem.bat to see which part is incomplete.
  pause
  exit /b 1
)

for %%F in (models\id_ID-news_tts-medium.onnx) do set MSIZE=%%~zF
if %MSIZE% LSS 60000000 (
  echo Berkas model suara belum lengkap, ukuran berkas .onnx baru %MSIZE% byte.
  echo The voice model file is incomplete, the .onnx file is only %MSIZE% bytes.
  echo Ukuran seharusnya sekitar 63 MB. Hapus isi folder models lalu jalankan lagi run.bat.
  echo It should be about 63 MB. Delete the contents of the models folder, then run run.bat again.
  pause
  exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg belum terpasang. Unduh dari https://ffmpeg.org/download.html lalu coba lagi.
  pause
  exit /b 1
)

echo ============================================================
echo  Studio Narasi berjalan.
echo  Buka alamat ini di browser / Open this address in your browser:
echo    http://127.0.0.1:8000
echo  Tutup jendela ini untuk berhenti / Close this window to stop.
echo ============================================================
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
exit /b 0

:python_missing
echo ============================================================
echo  Python belum terpasang / Python is not installed
echo ============================================================
echo  Pasang Python 3.10 sampai 3.12 dari:
echo  Install Python 3.10 to 3.12 from:
echo    https://www.python.org/downloads/
echo  Saat memasang, centang "Add Python to PATH".
echo  During setup, tick "Add Python to PATH".
echo  Setelah itu jalankan lagi run.bat ini.
echo  After that, run this run.bat again.
echo ============================================================
pause
exit /b 1
