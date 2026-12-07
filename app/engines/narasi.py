"""Mesin narasi: teks menjadi audio memakai Piper (lokal).

Piper dipilih sebagai mesin bawaan karena benar-benar lokal dan luring:
tidak ada kunci API, tidak ada biaya, tidak ada data yang keluar dari
komputer pengguna. Tiga suara tersedia:

- Bahasa Indonesia: id_ID-news_tts-medium dari katalog suara Piper
  (rhasspy/piper-voices). Ikut diunduh saat pemakaian pertama oleh
  `scripts/ambil-aset.sh` / `scripts/ambil-aset.ps1`.
- Inggris (AS): en_US-lessac-medium dan en_US-amy-medium dari katalog
  yang sama. Keduanya opsional dan malas (lazy): berkasnya baru diunduh
  oleh aplikasi sendiri saat suara itu pertama kali dipilih, jadi paket
  dasar tetap ramping.

Kebutuhan berkas (tidak ikut Git karena ukurannya besar):

- tools/piper.bin            biner Piper (dan folder espeak-ng-data di sisinya)
- models/id_ID-news_tts-medium.onnx (+ .onnx.json)
- models/en_US-lessac-medium.onnx (+ .onnx.json), diunduh saat dibutuhkan
- models/en_US-amy-medium.onnx (+ .onnx.json), diunduh saat dibutuhkan
"""

from __future__ import annotations

import os
import re
import subprocess
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT / "models"

# Jeda tetap antaradegan (detik) saat menggabungkan audio multi-adegan.
SCENE_PAUSE_SECONDS = 0.25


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

# Daftar publik yang disajikan /api/voices. "id" entri pertama adalah
# kontrak lama dan tidak boleh berubah.
VOICES = [
    {
        "id": "piper-id-news",
        "label": "Pembaca Berita (Piper, Bahasa Indonesia)",
        "gender": "netral",
        "lang": "id",
    },
    {
        "id": "piper-en-lessac",
        "label": "English Narrator (Piper, US English)",
        "gender": "netral",
        "lang": "en",
    },
    {
        "id": "piper-en-amy",
        "label": "English Narrator, Female (Piper, US English)",
        "gender": "perempuan",
        "lang": "en",
    },
]

# Berkas model per suara. Suara malas (lazy) tidak ikut unduhan pemakaian
# pertama; aplikasilah yang mengunduhnya saat pertama kali dipilih.
_VOICE_FILES = {
    "piper-id-news": {
        "model": "id_ID-news_tts-medium.onnx",
        "lazy": False,
        "url_base": None,
    },
    "piper-en-lessac": {
        "model": "en_US-lessac-medium.onnx",
        "lazy": True,
        "url_base": (
            "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
            "en/en_US/lessac/medium"
        ),
    },
    # Amy di cabang utama piper-voices sudah dilatih ulang dengan Piper
    # yang lebih baru: konfigurasinya memakai simbol diftong banyak
    # codepoint yang tidak dapat dimuat biner Piper 1.2 bawaan paket ini.
    # URL dipaku ke revisi terakhir yang masih memakai konfigurasi klasik.
    "piper-en-amy": {
        "model": "en_US-amy-medium.onnx",
        "lazy": True,
        "url_base": (
            "https://huggingface.co/rhasspy/piper-voices/resolve/"
            "e70533d22ac02da609b7427dd1a8bd5349295e98/"
            "en/en_US/amy/medium"
        ),
    },
}

# Kompatibilitas ke belakang: model bawaan (Bahasa Indonesia).
MODEL = MODELS_DIR / _VOICE_FILES["piper-id-news"]["model"]

# Ambang ukuran wajar model: ketiga model medium Piper yang dipakai
# aplikasi ini (id_ID-news_tts, en_US-lessac, en_US-amy) masing-masing
# berukuran sekitar 63 MB, jadi ambangnya disamakan dengan skrip
# ambil-aset, yaitu 60 MB, untuk semua jalur unduhan.
MIN_MODEL_BYTES = 60_000_000

MAX_CHARS = 6000


def _concat_entry(path: Path) -> str:
    """Format satu baris file untuk demuxer concat FFmpeg (aman di Windows/Linux)."""
    posix = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{posix}'\n"


def _voice_entry(voice: str) -> dict:
    for entry in VOICES:
        if entry["id"] == voice:
            return entry
    raise ValueError("Suara tidak dikenal. / Unknown voice.")


def voice_language(voice: str) -> str:
    """Kode bahasa transkripsi untuk suara ini ('id' atau 'en')."""
    try:
        return _voice_entry(voice)["lang"]
    except ValueError:
        return "id"


def _model_path(voice: str) -> Path:
    return MODELS_DIR / _VOICE_FILES[voice]["model"]


def voice_model_missing(voice: str) -> bool:
    """True bila berkas model suara ini belum ada di folder models/."""
    if voice not in _VOICE_FILES:
        return False
    path = _model_path(voice)
    return not (path.exists() and Path(str(path) + ".json").exists())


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


def _download_file(url: str, dest: Path) -> None:
    """Unduh satu berkas: urllib lebih dulu, curl atau wget sebagai cadangan."""
    request = urllib.request.Request(url, headers={"User-Agent": "StudioNarasi/2.0"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            with open(dest, "wb") as fh:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    fh.write(block)
        return
    except Exception:
        dest.unlink(missing_ok=True)
    for cmd in (
        ["curl", "-fL", "--retry", "2", "-o", str(dest), url],
        ["wget", "-q", "-O", str(dest), url],
    ):
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=600)
            return
        except Exception:
            dest.unlink(missing_ok=True)
            continue
    raise RuntimeError("unduhan gagal")


def _download_model(voice: str) -> Path:
    """Unduh model suara malas (model + konfigurasi) dan periksa ukurannya."""
    info = _VOICE_FILES[voice]
    model = _model_path(voice)
    config = Path(str(model) + ".json")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tmp_model = model.with_suffix(".onnx.part")
    tmp_config = Path(str(model) + ".json.part")
    try:
        _download_file(f"{info['url_base']}/{info['model']}", tmp_model)
        if tmp_model.stat().st_size < MIN_MODEL_BYTES:
            raise RuntimeError("ukuran model tidak wajar")
        _download_file(f"{info['url_base']}/{info['model']}.json", tmp_config)
        if tmp_config.stat().st_size == 0:
            raise RuntimeError("berkas konfigurasi model kosong")
    except Exception:
        tmp_model.unlink(missing_ok=True)
        tmp_config.unlink(missing_ok=True)
        raise RuntimeError(
            "Gagal mengunduh model suara Inggris. Periksa koneksi internet, "
            "lalu coba lagi. / Failed to download the English voice model. "
            "Check your internet connection, then try again."
        ) from None
    tmp_model.replace(model)
    tmp_config.replace(config)
    return model


def _ensure_assets(voice: str, progress=None) -> Path:
    """Pastikan biner Piper dan model suara ini siap; kembalikan jalur model."""
    if not PIPER_BIN.exists():
        raise RuntimeError(
            "Biner Piper belum ada. Jalankan scripts/ambil-aset.sh (Linux/macOS) "
            "atau scripts/ambil-aset.ps1 (Windows) dulu, "
            "atau arahkan SNI_PIPER_BIN ke biner piper yang sudah terpasang."
        )
    info = _VOICE_FILES[voice]
    if not voice_model_missing(voice):
        return _model_path(voice)
    if not info["lazy"]:
        raise RuntimeError(
            "Model suara Bahasa Indonesia belum ada. Jalankan scripts/ambil-aset.sh "
            "(Linux/macOS) atau scripts/ambil-aset.ps1 (Windows) dulu."
        )
    if progress is not None:
        progress("downloading_voice")
    return _download_model(voice)


def split_scenes(text: str) -> list[str]:
    """Pecah naskah menjadi adegan untuk mode gambar adegan dan produksi.

    Paragraf (dipisah baris kosong) adalah adegan. Bila seluruh naskah
    hanya satu blok, kalimat dikelompokkan dua sampai tiga per adegan
    agar jumlah adegan masuk akal untuk jumlah gambar yang wajar.
    """
    raw = text.replace("\r\n", "\n").strip()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(paragraphs) > 1:
        return [" ".join(p.split()) for p in paragraphs]
    block = " ".join(raw.split())
    if not block:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", block) if s.strip()]
    if len(sentences) <= 3:
        return [block]
    scenes: list[str] = []
    i = 0
    while i < len(sentences):
        remaining = len(sentences) - i
        if remaining == 4:
            take = 2
        elif remaining <= 3:
            take = remaining
        else:
            take = 3
        scenes.append(" ".join(sentences[i : i + take]))
        i += take
    return scenes


def _make_silence_wav(ref_wav: Path, duration: float, out_wav: Path) -> Path:
    """Buat WAV hening dengan format persis mengikuti ref_wav."""
    with wave.open(str(ref_wav), "rb") as src:
        nchannels = src.getnchannels()
        sampwidth = src.getsampwidth()
        framerate = src.getframerate()
    nframes = max(1, int(round(framerate * duration)))
    with wave.open(str(out_wav), "wb") as dst:
        dst.setnchannels(nchannels)
        dst.setsampwidth(sampwidth)
        dst.setframerate(framerate)
        dst.writeframes(b"\x00" * (nframes * nchannels * sampwidth))
    return out_wav


def _synthesize_piper_wav(
    text: str, model: Path, length_scale: float, workdir: Path, tag: str
) -> Path:
    """Sintesis satu teks (satu adegan) menjadi satu berkas WAV."""
    chunks = _split_chunks(text)
    wavs: list[Path] = []
    for i, chunk in enumerate(chunks):
        wav = workdir / f"{tag}-{i:03d}.wav"
        subprocess.run(
            [
                str(PIPER_BIN),
                "--model", str(model),
                "--length-scale", f"{length_scale:.3f}",
                "--output_file", str(wav),
            ],
            input=chunk.encode("utf-8"),
            check=True, capture_output=True,
        )
        wavs.append(wav)
    if len(wavs) == 1:
        return wavs[0]
    merged = workdir / f"{tag}-gabung.wav"
    list_file = workdir / f"{tag}-concat.txt"
    list_file.write_text(
        "".join(_concat_entry(p) for p in wavs), encoding="utf-8"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
         "-c:a", "pcm_s16le", str(merged)],
        check=True, capture_output=True,
    )
    return merged


def concat_wavs_to_mp3(
    wavs: list[Path], out_path: Path, workdir: Path, pause_seconds: float = 0.0
) -> Path:
    """Gabung beberapa WAV menjadi satu MP3 narasi (opsional dengan jeda tetap)."""
    if len(wavs) == 1:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wavs[0]), "-codec:a", "libmp3lame",
             "-q:a", "2", str(out_path)],
            check=True, capture_output=True,
        )
        return out_path
    entries: list[Path] = []
    silence: Path | None = None
    if pause_seconds > 0.0:
        silence = _make_silence_wav(wavs[0], pause_seconds, workdir / "jeda-adegan.wav")
    for idx, wav in enumerate(wavs):
        entries.append(wav)
        if silence is not None and idx < len(wavs) - 1:
            entries.append(silence)
    list_file = workdir / "concat-adegan.txt"
    list_file.write_text(
        "".join(_concat_entry(p) for p in entries), encoding="utf-8"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
         "-codec:a", "libmp3lame", "-q:a", "2", str(out_path)],
        check=True, capture_output=True,
    )
    return out_path


def concat_scenes_to_mp3(
    scene_results: list[dict],
    out_path: Path,
    workdir: Path,
    pause_seconds: float = SCENE_PAUSE_SECONDS,
) -> list[dict]:
    """Gabung audio per adegan dengan jeda tetap dan hitung ulang waktu adegan."""
    wavs = [s["wav"] for s in scene_results]
    effective_pause = pause_seconds if len(wavs) > 1 and pause_seconds > 0.0 else 0.0
    concat_wavs_to_mp3(wavs, out_path, workdir, pause_seconds=effective_pause)
    updated: list[dict] = []
    cursor = 0.0
    for i, item in enumerate(scene_results):
        raw_dur = float(item["duration"])
        seg_dur = raw_dur + (effective_pause if i < len(scene_results) - 1 else 0.0)
        updated.append(
            {
                "index": item["index"],
                "text": item["text"],
                "wav": item["wav"],
                "start": cursor,
                "duration": seg_dur,
            }
        )
        cursor += seg_dur
    return updated


def synthesize_scenes(
    scenes: list[str], voice: str, rate_percent: int, workdir: Path, progress=None
) -> list[dict]:
    """Sintesis tiap adegan dengan Piper; kembalikan jalur + durasi per adegan."""
    _voice_entry(voice)
    model = _ensure_assets(voice, progress=progress)
    if progress is not None:
        progress("narrating")
    rate_percent = max(-50, min(50, rate_percent))
    length_scale = 1.0 - rate_percent / 100.0
    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        wav = _synthesize_piper_wav(scene, model, length_scale, workdir, f"adegan-{i:02d}")
        duration = probe_duration(wav)
        results.append(
            {"index": i, "text": scene, "wav": wav, "start": cursor, "duration": duration}
        )
        cursor += duration
    return results


def synthesize(text: str, voice: str, rate_percent: int, out_path: Path, progress=None) -> Path:
    """Buat satu berkas audio narasi (MP3) dari naskah utuh."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("Naskah kosong. / The script is empty.")
    if len(text) > MAX_CHARS:
        raise ValueError(
            f"Naskah terlalu panjang (maksimum {MAX_CHARS} karakter). / "
            f"The script is too long (maximum {MAX_CHARS} characters)."
        )
    _voice_entry(voice)
    model = _ensure_assets(voice, progress=progress)
    if progress is not None:
        progress("narrating")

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
                "--model", str(model),
                "--length-scale", f"{length_scale:.3f}",
                "--output_file", str(wav),
            ],
            input=chunk.encode("utf-8"),
            check=True, capture_output=True,
        )
        wavs.append(wav)

    concat_wavs_to_mp3(wavs, out_path, workdir, pause_seconds=0.0)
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