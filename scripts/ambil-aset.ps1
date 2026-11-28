# Unduh aset Studio Narasi Indonesia untuk Windows yang tidak ikut Git:
# biner Piper 1.2.0 (piper_windows_amd64.zip) dan suara Bahasa Indonesia
# id_ID-news_tts-medium. Pasangan scripts/ambil-aset.sh untuk Linux/macOS.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
New-Item -ItemType Directory -Force -Path "tools", "models" | Out-Null

$PiperVersion = "2023.11.14-2"
$PiperExe = "tools\piper\piper.exe"

if (-not (Test-Path $PiperExe)) {
    Write-Host "Mengunduh Piper untuk Windows..."
    $ZipPath = Join-Path $env:TEMP "piper_windows_amd64.zip"
    $ZipUrl = "https://github.com/rhasspy/piper/releases/download/$PiperVersion/piper_windows_amd64.zip"
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        curl.exe -L -o $ZipPath $ZipUrl
    } else {
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath
    }
    $ExtractDir = Join-Path $env:TEMP "piper-extract"
    if (Test-Path $ExtractDir) { Remove-Item -Recurse -Force $ExtractDir }
    Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force
    # Zip Piper berisi satu folder "piper" (piper.exe + DLL + espeak-ng-data).
    Copy-Item -Recurse -Force (Join-Path $ExtractDir "piper") "tools\piper"
    Remove-Item -Force $ZipPath
    Remove-Item -Recurse -Force $ExtractDir
}

$VoiceBase = "https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium"
$ModelPath = "models\id_ID-news_tts-medium.onnx"
if (-not (Test-Path $ModelPath)) {
    Write-Host "Mengunduh suara Bahasa Indonesia (sekitar 63 MB)..."
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        curl.exe -L -o $ModelPath "$VoiceBase/id_ID-news_tts-medium.onnx"
        curl.exe -L -o "$ModelPath.json" "$VoiceBase/id_ID-news_tts-medium.onnx.json"
    } else {
        Invoke-WebRequest -Uri "$VoiceBase/id_ID-news_tts-medium.onnx" -OutFile $ModelPath
        Invoke-WebRequest -Uri "$VoiceBase/id_ID-news_tts-medium.onnx.json" -OutFile "$ModelPath.json"
    }
}

Write-Host "Aset lengkap: tools\piper\piper.exe dan models\id_ID-news_tts-medium.onnx"
