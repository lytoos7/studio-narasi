@echo off
REM Pemeriksa sistem Studio Narasi untuk Windows (system checker).
REM Jalankan berkas ini bila pemasangan atau pemakaian pertama gagal.
REM Setiap baris yang BELUM ADA disertai satu petunjuk perbaikan singkat.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set GAGAL=0

echo ============================================================
echo  Studio Narasi - Cek Sistem (System Check)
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
  echo             Perbaikan: pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
  set GAGAL=1
  goto :eof
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
if not defined PYVER (
  echo [BELUM ADA] Python ditemukan tetapi tidak merespons, kemungkinan pintasan Microsoft Store.
  echo             Perbaikan: pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
  set GAGAL=1
  goto :eof
)
for /f "tokens=1,2 delims=." %%a in ("!PYVER!") do (
  set PYMAJ=%%a
  set PYMIN=%%b
)
if !PYMAJ! GTR 3 goto :py_baru
if !PYMAJ! EQU 3 if !PYMIN! GTR 12 goto :py_baru
if !PYMAJ! EQU 3 if !PYMIN! GEQ 10 goto :py_ok
echo [BELUM ADA] Python !PYVER! masih di bawah 3.10.
echo             Perbaikan: pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/
set GAGAL=1
goto :eof
:py_baru
echo [BELUM ADA] Python !PYVER! lebih baru dari 3.12 dan belum didukung.
echo             Perbaikan: pasang Python 3.10 sampai 3.12 dari https://www.python.org/downloads/
set GAGAL=1
goto :eof
:py_ok
echo [OK]        Python !PYVER!, versi 3.10 sampai 3.12
goto :eof

:cek_ffmpeg
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] FFmpeg tidak ditemukan di PATH.
  echo             Perbaikan: unduh FFmpeg 5.0 atau lebih baru dari https://ffmpeg.org/download.html, ekstrak, lalu tambahkan folder bin-nya ke PATH.
  set GAGAL=1
  goto :eof
)
set FFVER=
for /f "tokens=3" %%v in ('ffmpeg -version 2^>^&1 ^| findstr /C:"ffmpeg version"') do set FFVER=%%v
if not defined FFVER goto :ffmpeg_ver_unreadable
for /f "tokens=1 delims=." %%a in ("!FFVER!") do set FFMAJ=%%a
if not defined FFMAJ goto :ffmpeg_ver_unreadable
set FFBAD=
for /f "delims=0123456789" %%x in ("!FFMAJ!") do set FFBAD=1
if defined FFBAD goto :ffmpeg_ver_unreadable
if !FFMAJ! GEQ 5 (
  echo [OK]        FFmpeg !FFVER!, memenuhi syarat 5.0 atau lebih baru
) else (
  echo [BELUM ADA] FFmpeg !FFVER! lebih lama dari syarat 5.0.
  echo             Perbaikan: perbarui FFmpeg ke 5.0 atau lebih baru dari https://ffmpeg.org/download.html
  set GAGAL=1
)
goto :eof
:ffmpeg_ver_unreadable
echo [OK]        FFmpeg ditemukan di PATH, nomor versi tidak terbaca.
goto :eof

:cek_venv
if exist .venv\Scripts\python.exe (
  echo [OK]        Lingkungan virtual .venv sudah dibuat
) else (
  echo [BELUM ADA] Folder .venv belum ada.
  echo             Perbaikan: jalankan run.bat sekali, skrip itu yang membuat .venv.
  set GAGAL=1
)
goto :eof

:cek_piper
if not exist tools\piper\piper.exe (
  echo [BELUM ADA] Biner Piper di tools\piper\piper.exe belum ada.
  echo             Perbaikan: jalankan scripts\ambil-aset.ps1 dari PowerShell untuk mengunduhnya.
  set GAGAL=1
  goto :eof
)
tools\piper\piper.exe --help >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] Biner Piper ada tetapi tidak bisa dijalankan.
  echo             Perbaikan: hapus folder tools\piper lalu jalankan scripts\ambil-aset.ps1 lagi.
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
  echo [OK]        Model suara Bahasa Indonesia lengkap sebesar !MSIZE! byte
  goto :eof
)
echo [BELUM ADA] Model suara belum lengkap baru !MSIZE! byte, seharusnya sekitar 63 MB.
echo             Perbaikan: hapus isi folder models lalu jalankan scripts\ambil-aset.ps1 lagi.
set GAGAL=1
goto :eof
:model_missing
echo [BELUM ADA] Model suara atau berkas .onnx.json belum ada.
echo             Perbaikan: jalankan scripts\ambil-aset.ps1 untuk mengunduhnya.
set GAGAL=1
goto :eof

:cek_aplikasi
if not exist .venv\Scripts\python.exe goto :eof
.venv\Scripts\python -c "import app.main" >nul 2>nul
if errorlevel 1 (
  echo [BELUM ADA] Aplikasi belum bisa diimpor dari .venv.
  echo             Perbaikan: hapus folder .venv lalu jalankan run.bat lagi untuk memasang ulang kebutuhan.
  set GAGAL=1
) else (
  echo [OK]        Aplikasi bisa dijalankan impor app.main berhasil
)
goto :eof
