"""Mesin narasi: teks Bahasa Indonesia menjadi audio memakai Piper (lokal).

Piper dipilih sebagai mesin bawaan karena benar-benar lokal dan luring:
tidak ada kunci API, tidak ada biaya, tidak ada data yang keluar dari
komputer pengguna. Suara Bahasa Indonesia yang dipakai adalah
id_ID-news_tts-medium dari katalog suara Piper (rhasspy/piper-voices).

Kebutuhan berkas (tidak ikut Git karena ukurannya besar, lihat
`scripts/ambil-aset.sh` untuk mengunduhnya):

- tools/piper.bin            biner Piper (dan folder espeak-ng-data di sisinya)
- models/id_ID-news_tts-medium.onnx (+ .onnx.json)

Kontrak modul ini sama dengan mesin narasi mana pun di aplikasi ini:
`VOICES`, `synthesize(text, voice, rate_percent, out_path)`, dan
`probe_duration(path)`. Mesin lain (misalnya Edge-TTS untuk suara
neural daring) dapat ditambahkan sebagai modul terpisah.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _find_piper() -> Path:
    """Cari biner Piper: SNI_PIPER_BIN menang, lalu tata letak Linux, lalu Windows."""
    env = os.environ.get("SNI_PIPER_BIN")
    if env:
        return Path(env)
    for candidate in (
        ROOT / "tools" / "piper.bin",
        ROOT / "tools" / "piper" / "piper.exe",
        ROOT / "tools" / "piper.exe",
    ):
        if candidate.exists():
            return candidate
    return ROOT / "tools" / "piper.bin"


PIPER_BIN = _find_piper()
MODEL = ROOT / "models" / "id_ID-news_tts-medium.onnx"

VOICES = [
    {
        "id": "piper-id-news",
        "label": "Pembaca Berita (Piper, lokal)",
        "gender": "netral",
    },
]

MAX_CHARS = 6000


def _split_chunks(text: str, limit: int = 700) -> list[str]:
    """Pecah naskah menjadi potongan aman di batas kalimat."""
    sentences = re.split(r"(?<=[.!?…])\s+", text.strip())
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        if len(sentence) > limit:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(sentence), limit):
                chunks.append(sentence[i : i + limit])
            continue
        candidate = f"{current} {sentence}".strip()
        if len(candidate) <= limit:
            current = candidate
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return [c for c in chunks if c]


def _check_assets() -> None:
    if not PIPER_BIN.exists():
        raise RuntimeError(
            "Biner Piper belum ada. Jalankan scripts/ambil-aset.sh (Linux/macOS) "
            "atau scripts/ambil-aset.ps1 (Windows) dulu, "
            "atau arahkan SNI_PIPER_BIN ke biner piper yang sudah terpasang."
        )
    if not MODEL.exists():
        raise RuntimeError(
            "Model suara Bahasa Indonesia belum ada. Jalankan scripts/ambil-aset.sh "
            "(Linux/macOS) atau scripts/ambil-aset.ps1 (Windows) dulu."
        )


def synthesize(text: str, voice: str, rate_percent: int, out_path: Path) -> Path:
    """Buat satu berkas audio narasi (MP3) dari naskah utuh."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("Naskah kosong.")
    if len(text) > MAX_CHARS:
        raise ValueError(f"Naskah terlalu panjang (maksimum {MAX_CHARS} karakter).")
    if voice not in {v["id"] for v in VOICES}:
        raise ValueError("Suara tidak dikenal.")
    _check_assets()

    # Tempo Piper memakai length_scale: >1 lebih lambat, <1 lebih cepat.
    rate_percent = max(-50, min(50, rate_percent))
    length_scale = 1.0 - rate_percent / 100.0

    workdir = out_path.parent / (out_path.stem + "-parts")
    workdir.mkdir(parents=True, exist_ok=True)
    chunks = _split_chunks(text)

    wavs: list[Path] = []
    for i, chunk in enumerate(chunks):
        wav = workdir / f"part-{i:03d}.wav"
        subprocess.run(
            [
                str(PIPER_BIN),
                "--model", str(MODEL),
                "--length-scale", f"{length_scale:.3f}",
                "--output_file", str(wav),
            ],
            input=chunk.encode("utf-8"),
            check=True, capture_output=True,
        )
        wavs.append(wav)

    if len(wavs) == 1:
        src = wavs[0]
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-codec:a", "libmp3lame", "-q:a", "2", str(out_path)],
            check=True, capture_output=True,
        )
    else:
        list_file = workdir / "concat.txt"
        list_file.write_text(
            "".join(f"file '{p.name}'\n" for p in wavs), encoding="utf-8"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(list_file), "-codec:a", "libmp3lame", "-q:a", "2",
                str(out_path),
            ],
            check=True, capture_output=True,
        )
    return out_path


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())
