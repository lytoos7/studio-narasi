#!/usr/bin/env python3
"""Unduh model suara Bahasa Indonesia memakai Python murni (urllib).

Pasangan lintas platform untuk scripts/ambil-aset.sh dan
scripts/ambil-aset.ps1: skrip ini hanya mengurus model suara
id_ID-news_tts-medium (berkas .onnx dan .onnx.json) ke folder models/.
Biner Piper tetap diunduh oleh skrip shell atau PowerShell.

Ukuran model diverifikasi (minimal 60 MB, sama seperti skrip shell) dan
unduhan diulang sekali secara otomatis bila tidak lengkap. Semua pesan
ditulis dalam Bahasa Indonesia dan Inggris.

Download the Indonesian voice model with pure Python (urllib). This is
the cross-platform companion to the shell and PowerShell scripts: it
only fetches the voice model files into models/. The Piper binary is
still downloaded by the shell or PowerShell scripts.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
MODEL_NAME = "id_ID-news_tts-medium.onnx"
VOICE_BASE = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "id/id_ID/news_tts/medium"
)
MIN_MODEL_BYTES = 60_000_000


def _voice_ok() -> bool:
    model = MODELS_DIR / MODEL_NAME
    config = Path(str(model) + ".json")
    return (
        model.exists()
        and config.exists()
        and model.stat().st_size >= MIN_MODEL_BYTES
        and config.stat().st_size > 0
    )


def _download(url: str, dest: Path) -> None:
    request = urllib.request.Request(
        url, headers={"User-Agent": "StudioNarasi/2.0"}
    )
    tmp = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            with open(tmp, "wb") as fh:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    fh.write(block)
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _download_voice() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    _download(f"{VOICE_BASE}/{MODEL_NAME}", MODELS_DIR / MODEL_NAME)
    _download(
        f"{VOICE_BASE}/{MODEL_NAME}.json",
        Path(str(MODELS_DIR / MODEL_NAME) + ".json"),
    )


def main() -> int:
    if _voice_ok():
        print(
            "Model suara Bahasa Indonesia sudah lengkap. / "
            "The Indonesian voice model is already complete."
        )
        return 0

    for attempt in (1, 2):
        if attempt == 1:
            print(
                "Mengunduh suara Bahasa Indonesia (sekitar 63 MB)... / "
                "Downloading the Indonesian voice (about 63 MB)..."
            )
        else:
            print(
                "Unduhan model suara belum lengkap, mengunduh ulang "
                "sekali lagi... / The voice model download was "
                "incomplete, downloading once more..."
            )
            (MODELS_DIR / MODEL_NAME).unlink(missing_ok=True)
        try:
            _download_voice()
        except Exception as exc:
            print(f"Percobaan {attempt} gagal: {exc} / Attempt {attempt} failed: {exc}")
        if _voice_ok():
            print(
                "Model suara lengkap: models/id_ID-news_tts-medium.onnx / "
                "Voice model complete: models/id_ID-news_tts-medium.onnx"
            )
            return 0

    print(
        "Unduhan model suara tidak lengkap (the voice model download "
        "is incomplete).",
        file=sys.stderr,
    )
    print(
        "Periksa koneksi internet, hapus isi folder models, lalu "
        "jalankan lagi skrip ini.",
        file=sys.stderr,
    )
    print(
        "Check your internet connection, delete the contents of the "
        "models folder, then run this script again.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
