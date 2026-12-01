@echo off
REM Pemeriksa sistem Studio Narasi Indonesia untuk Windows (system checker).
REM Jalankan berkas ini bila pemasangan atau pemakaian pertama gagal.
REM Setiap baris yang BELUM ADA disertai satu petunjuk perbaikan singkat.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set GAGAL=0

echo ============================================================
echo  Studio Narasi Indonesia - Cek Sistem (System Check)
echo ============================================================
echo.

call :cek_python
call :cek_ffmpeg
call :cek_venv
call :cek_piper
call :cek_model
call :cek_aplikasi

echo ============================================================
if "%GAGAL%"=="0" (
  echo  Semua lengkap. Jalankan run.bat lalu buka http://127.0.0.1:8000
  echo  All set. Run run.bat, then open http://127.0.0.1:8000
) else (
  echo  Masih ada yang kurang. Ikuti petunjuk perbaikan di atas,
  echo  lalu jalankan cek ini lagi.
  echo  Some items are missing. Follow the fix lines above,
  echo  then run this check again.
)
echo ============================================================
pause
exit /b 0

:cek_python
where python >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] Python tidak ditemukan di PATH.
  echo             Perbaikan (fix): pasang Python 3.10+ dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
  set GAGAL=1
  goto :eof
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
if not defined PYVER (
  echo [BELUM ADA] Python ditemukan tetapi tidak merespons, kemungkinan pintasan Microsoft Store.
  echo             Perbaikan (fix): pasang Python 3.10+ dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
  set GAGAL=1
  goto :eof
)
for /f "tokens=1,2 delims=." %%a in ("!PYVER!") do (
  set PYMAJ=%%a
  set PYMIN=%%b
)
if !PYMAJ! GTR 3 goto :py_ok
if !PYMAJ! EQU 3 if !PYMIN! GEQ 10 goto :py_ok
echo [BELUM ADA] Python !PYVER! masih di bawah 3.10.
echo             Perbaikan (fix): pasang Python 3.10+ dari https://www.python.org/downloads/
set GAGAL=1
goto :eof
:py_ok
echo [OK]        Python !PYVER! (3.10 atau lebih baru)
goto :eof

:cek_ffmpeg
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] FFmpeg tidak ditemukan di PATH.
  echo             Perbaikan (fix): unduh FFmpeg dari https://ffmpeg.org/download.html, ekstrak, lalu tambahkan folder bin-nya ke PATH.
  set GAGAL=1
) else (
  echo [OK]        FFmpeg ditemukan di PATH
)
goto :eof

:cek_venv
if exist .venv\Scripts\python.exe (
  echo [OK]        Lingkungan virtual .venv sudah dibuat
) else (
  echo [BELUM ADA] Folder .venv belum ada.
  echo             Perbaikan (fix): jalankan run.bat sekali, skrip itu yang membuat .venv.
  set GAGAL=1
)
goto :eof

:cek_piper
if not exist tools\piper\piper.exe (
  echo [BELUM ADA] Biner Piper (tools\piper\piper.exe) belum ada.
  echo             Perbaikan (fix): jalankan scripts\ambil-aset.ps1 dari PowerShell untuk mengunduhnya.
  set GAGAL=1
  goto :eof
)
tools\piper\piper.exe --help >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] Biner Piper ada tetapi tidak bisa dijalankan.
  echo             Perbaikan (fix): hapus folder tools\piper lalu jalankan scripts\ambil-aset.ps1 lagi.
  set GAGAL=1
) else (
  echo [OK]        Biner Piper ada dan bisa dijalankan
)
goto :eof

:cek_model
if not exist models\id_ID-news_tts-medium.onnx goto :model_missing
if not exist models\id_ID-news_tts-medium.onnx.json goto :model_missing
for %%F in (models\id_ID-news_tts-medium.onnx) do set MSIZE=%%~zF
if !MSIZE! GEQ 60000000 (
  echo [OK]        Model suara Bahasa Indonesia lengkap (!MSIZE! byte)
  goto :eof
)
echo [BELUM ADA] Model suara belum lengkap (baru !MSIZE! byte, seharusnya sekitar 63 MB).
echo             Perbaikan (fix): hapus isi folder models lalu jalankan scripts\ambil-aset.ps1 lagi.
set GAGAL=1
goto :eof
:model_missing
echo [BELUM ADA] Model suara atau berkas .onnx.json belum ada.
echo             Perbaikan (fix): jalankan scripts\ambil-aset.ps1 untuk mengunduhnya.
set GAGAL=1
goto :eof

:cek_aplikasi
if not exist .venv\Scripts\python.exe goto :eof
.venv\Scripts\python -c "import app.main" >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] Aplikasi belum bisa diimpor dari .venv.
  echo             Perbaikan (fix): hapus folder .venv lalu jalankan run.bat lagi untuk memasang ulang kebutuhan.
  set GAGAL=1
) else (
  echo [OK]        Aplikasi bisa dijalankan (impor app.main berhasil)
)
goto :eof
