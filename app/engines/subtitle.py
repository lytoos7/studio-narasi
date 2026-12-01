"""Mesin subtitle: audio narasi menjadi SRT dan ASS memakai Faster-Whisper.

Model dimuat secara malas (lazy) per ukuran lalu disimpan di cache dan
dipakai ulang. Ukuran model dipilih per pekerjaan dari UI atau API
(base, small, medium); variabel lingkungan SNI_WHISPER_MODEL, bila
diatur, menggantikan pilihan itu sebagai bawaan paksa.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

_models: dict[str, object] = {}
_model_lock = threading.Lock()

MAX_WORDS_PER_CUE = 7
MAX_CUE_SECONDS = 2.6

MODEL_SIZES = ("base", "small", "medium")
DEFAULT_MODEL_SIZE = "small"

# Tingkat ketepatan yang disajikan UI dan API, dipetakan ke ukuran model.
ACCURACY_LEVELS = {"fast": "base", "balanced": "small", "best": "medium"}


def resolve_model_size(model_size: str | None = None) -> str:
    """Tentukan ukuran model Whisper yang dipakai satu pekerjaan.

    SNI_WHISPER_MODEL menang atas pilihan per pekerjaan; pilihan yang
    tidak dikenal jatuh ke ukuran bawaan.
    """
    env = os.environ.get("SNI_WHISPER_MODEL")
    if env:
        return env
    if model_size in MODEL_SIZES:
        return model_size
    return DEFAULT_MODEL_SIZE


def _get_model(size: str):
    model = _models.get(size)
    if model is None:
        with _model_lock:
            model = _models.get(size)
            if model is None:
                from faster_whisper import WhisperModel

                model = WhisperModel(size, device="cpu", compute_type="int8")
                _models[size] = model
    return model


def _fmt_srt(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass(seconds: float) -> str:
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def build_cues(
    audio_path: Path, language: str = "id", model_size: str | None = None
) -> list[dict]:
    """Transkrip audio lalu kelompokkan kata menjadi isyarat subtitle.

    `language` mengikuti bahasa suara narasi ("id" atau "en") agar
    transkripsi Faster-Whisper memakai model bahasa yang benar.
    `model_size` memilih ukuran model Whisper untuk pekerjaan ini
    ("base", "small", atau "medium"); SNI_WHISPER_MODEL tetap menang.
    """
    model = _get_model(resolve_model_size(model_size))
    segments, _info = model.transcribe(
        str(audio_path), language=language, word_timestamps=True,
        vad_filter=True,
    )
    cues: list[dict] = []
    current: list = []

    def flush():
        if not current:
            return
        cues.append(
            {
                "start": current[0].start,
                "end": current[-1].end,
                "text": " ".join(w.word.strip() for w in current).strip(),
            }
        )
        current.clear()

    for segment in segments:
        for word in segment.words or []:
            if current and (
                len(current) >= MAX_WORDS_PER_CUE
                or word.end - current[0].start > MAX_CUE_SECONDS
            ):
                flush()
            current.append(word)
    flush()
    return cues


def write_srt(cues: list[dict], out_path: Path) -> Path:
    lines = []
    for i, cue in enumerate(cues, start=1):
        lines.append(str(i))
        lines.append(f"{_fmt_srt(cue['start'])} --> {_fmt_srt(cue['end'])}")
        lines.append(cue["text"])
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


# Tata letak ASS per format video: resolusi acuan, ukuran huruf, dan
# margin untuk gaya Narasi (subtitle bawah) dan Judul (kait di atas).
ASS_LAYOUTS = {
    "9:16": {
        "play_x": 1080, "play_y": 1920,
        "narasi_size": 64, "narasi_ml": 60, "narasi_mr": 60, "narasi_mv": 420,
        "judul_size": 84, "judul_ml": 80, "judul_mr": 80, "judul_mv": 150,
    },
    "16:9": {
        "play_x": 1920, "play_y": 1080,
        "narasi_size": 54, "narasi_ml": 140, "narasi_mr": 140, "narasi_mv": 56,
        "judul_size": 76, "judul_ml": 140, "judul_mr": 140, "judul_mv": 64,
    },
}


def _ass_header(fmt: str) -> str:
    lay = ASS_LAYOUTS[fmt]
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {lay['play_x']}
PlayResY: {lay['play_y']}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narasi,DejaVu Sans,{lay['narasi_size']},&H00FFFFFF,&H000000FF,&H00141414,&H64000000,-1,0,0,0,100,100,0,0,1,6,0,2,{lay['narasi_ml']},{lay['narasi_mr']},{lay['narasi_mv']},1
Style: Judul,DejaVu Sans,{lay['judul_size']},&H00FFFFFF,&H000000FF,&H00141414,&HAA000000,-1,0,0,0,100,100,0,0,3,6,0,8,{lay['judul_ml']},{lay['judul_mr']},{lay['judul_mv']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_ass(cues: list[dict], out_path: Path, fmt: str = "9:16") -> Path:
    if fmt not in ASS_LAYOUTS:
        raise ValueError("Format tidak dikenal. / Unknown format.")
    lines = [_ass_header(fmt)]
    for cue in cues:
        text = cue["text"].replace("\n", " ")
        lines.append(
            f"Dialogue: 0,{_fmt_ass(cue['start'])},{_fmt_ass(cue['end'])},"
            f"Narasi,,0,0,0,,{text}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
