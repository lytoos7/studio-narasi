# Unduh aset Studio Narasi untuk Windows yang tidak ikut Git:
# biner Piper 1.2.0 (piper_windows_amd64.zip) dan suara Bahasa Indonesia
# id_ID-news_tts-medium. Pasangan scripts/ambil-aset.sh untuk Linux/macOS.
# Unduhan model suara diverifikasi ukurannya (minimal 60 MB) dan diulang
# sekali secara otomatis bila tidak lengkap.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
New-Item -ItemType Directory -Force -Path "tools", "models" | Out-Null

$PiperVersion = "2023.11.14-2"
$PiperExe = "tools\piper\piper.exe"
$ModelPath = "models\id_ID-news_tts-medium.onnx"
$VoiceBase = "https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium"
$MinModelBytes = 60000000

function Download-File($Url, $Out) {
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        curl.exe -fL -o $Out $Url
        if ($LASTEXITCODE -ne 0) { throw "Unduhan gagal (download failed): $Url" }
    } else {
        Invoke-WebRequest -Uri $Url -OutFile $Out
    }
}

function Test-VoiceOk {
    if (-not (Test-Path $ModelPath)) { return $false }
    if (-not (Test-Path "$ModelPath.json")) { return $false }
    return (Get-Item $ModelPath).Length -ge $MinModelBytes
}

function Remove-PartFiles {
    # Berkas .part sisa unduhan yang gagal dibersihkan agar tidak
    # menumpuk dan tidak dikira model yang utuh pada jalankan berikutnya.
    # Jalur sukses memindahkan .part menjadi nama akhir lebih dulu,
    # jadi pembersihan ini aman dipanggil kapan pun unduhan gagal.
    Remove-Item -Force "$ModelPath.part" -ErrorAction SilentlyContinue
    Remove-Item -Force "$ModelPath.json.part" -ErrorAction SilentlyContinue
}

function Download-Voice {
    # Unduh ke berkas sementara .part dulu; nama akhir hanya dipakai
    # setelah kedua unduhan sukses, agar unduhan terpotong tidak pernah
    # menyamar sebagai model yang utuh.
    Download-File "$VoiceBase/id_ID-news_tts-medium.onnx" "$ModelPath.part"
    Download-File "$VoiceBase/id_ID-news_tts-medium.onnx.json" "$ModelPath.json.part"
    Move-Item -Force "$ModelPath.part" $ModelPath
    Move-Item -Force "$ModelPath.json.part" "$ModelPath.json"
}

if (-not (Test-Path $PiperExe)) {
    Write-Host "Mengunduh Piper untuk Windows..."
    $ZipPath = Join-Path $env:TEMP "piper_windows_amd64.zip"
    $ZipUrl = "https://github.com/rhasspy/piper/releases/download/$PiperVersion/piper_windows_amd64.zip"
    Download-File $ZipUrl $ZipPath
    $ExtractDir = Join-Path $env:TEMP "piper-extract"
    if (Test-Path $ExtractDir) { Remove-Item -Recurse -Force $ExtractDir }
    Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force
    # Zip Piper berisi satu folder "piper" (piper.exe + DLL + espeak-ng-data).
    Copy-Item -Recurse -Force (Join-Path $ExtractDir "piper") "tools\piper"
    Remove-Item -Force $ZipPath
    Remove-Item -Recurse -Force $ExtractDir
}

# Bila Python tersedia, pengunduh Python lintas platform
# (scripts\ambil-aset.py) mengurus model lebih dulu; unduhan langsung
# di bawah ini menjadi cadangannya.
$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($PythonCmd -and (Test-Path "scripts\ambil-aset.py") -and -not (Test-VoiceOk)) {
    try { & $PythonCmd.Source "scripts\ambil-aset.py" } catch { Write-Host "Pengunduh Python gagal: $($_.Exception.Message)" }
}

if (-not (Test-VoiceOk)) {
    Write-Host "Mengunduh suara Bahasa Indonesia (sekitar 63 MB)..."
    try { Download-Voice } catch { Write-Host "Percobaan pertama gagal: $($_.Exception.Message)"; Remove-PartFiles }
}
if (-not (Test-VoiceOk)) {
    Write-Host "Unduhan model suara belum lengkap, mengunduh ulang sekali lagi..."
    Remove-Item -Force $ModelPath -ErrorAction SilentlyContinue
    Remove-PartFiles
    try { Download-Voice } catch { Write-Host "Percobaan kedua gagal: $($_.Exception.Message)"; Remove-PartFiles }
}
if (-not (Test-VoiceOk)) {
    Remove-PartFiles
    Write-Host ""
    Write-Host "Unduhan model suara tidak lengkap (the voice model download is incomplete)."
    Write-Host "Periksa koneksi internet, hapus isi folder models, lalu jalankan lagi run.bat."
    Write-Host "Check your internet connection, delete the contents of the models folder, then run run.bat again."
    exit 1
}

Write-Host "Aset lengkap: tools\piper\piper.exe dan models\id_ID-news_tts-medium.onnx"
