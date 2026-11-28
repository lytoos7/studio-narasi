"""Mesin narasi: teks Bahasa Indonesia menjadi audio MP3 memakai Edge-TTS.

Edge-TTS dipilih sebagai mesin bawaan karena gratis, tanpa kunci API,
dan memiliki suara Bahasa Indonesia bawaan (id-ID-GadisNeural dan
id-ID-ArdiNeural). Mesin lain dapat ditambahkan sebagai modul baru
di folder ini dengan fungsi `synthesize` yang sama.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
from pathlib import Path

import edge_tts

VOICES = [
    {
        "id": "id-ID-GadisNeural",
        "label": "Gadis (perempuan)",
        "gender": "perempuan",
    },
    {
        "id": "id-ID-ArdiNeural",
        "label": "Ardi (laki-laki)",
        "gender": "laki-laki",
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


def _env_proxy() -> str | None:
    """Hormati proksi dari lingkungan (HTTPS_PROXY) bila ada.

    Di jaringan kantor atau server yang mewajibkan proksi, Edge-TTS
    gagal menyambung tanpa ini. Di komputer pribadi biasa variabelnya
    tidak ada dan sambungan berjalan langsung.
    """
    return (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("ALL_PROXY")
        or os.environ.get("all_proxy")
        or None
    )


async def _synth_one(text: str, voice: str, rate: str, out: Path) -> None:
    proxy = _env_proxy()
    kwargs = {"proxy": proxy} if proxy else {}
    communicate = edge_tts.Communicate(text, voice, rate=rate, **kwargs)
    await communicate.save(str(out))


async def _synth_all(chunks: list[str], voice: str, rate: str, workdir: Path) -> list[Path]:
    parts: list[Path] = []
    for i, chunk in enumerate(chunks):
        part = workdir / f"part-{i:03d}.mp3"
        await _synth_one(chunk, voice, rate, part)
        parts.append(part)
    return parts


def synthesize(text: str, voice: str, rate_percent: int, out_path: Path) -> Path:
    """Buat satu berkas MP3 narasi dari naskah utuh."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("Naskah kosong.")
    if len(text) > MAX_CHARS:
        raise ValueError(f"Naskah terlalu panjang (maksimum {MAX_CHARS} karakter).")
    if voice not in {v["id"] for v in VOICES}:
        raise ValueError("Suara tidak dikenal.")
    rate_percent = max(-50, min(50, rate_percent))
    rate = f"{rate_percent:+d}%"

    workdir = out_path.parent / (out_path.stem + "-parts")
    workdir.mkdir(parents=True, exist_ok=True)
    chunks = _split_chunks(text)
    parts = asyncio.run(_synth_all(chunks, voice, rate, workdir))

    if len(parts) == 1:
        parts[0].replace(out_path)
    else:
        list_file = workdir / "concat.txt"
        list_file.write_text(
            "".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(list_file), "-c", "copy", str(out_path),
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
