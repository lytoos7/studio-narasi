"""Mesin subtitle: audio narasi menjadi SRT dan ASS memakai Faster-Whisper.

Model dimuat sekali secara malas (lazy) lalu dipakai ulang. Ukuran model
diatur lewat variabel lingkungan SNI_WHISPER_MODEL (bawaan: small).
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

_model = None
_model_lock = threading.Lock()

MAX_WORDS_PER_CUE = 7
MAX_CUE_SECONDS = 2.6


def _get_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel

                size = os.environ.get("SNI_WHISPER_MODEL", "small")
                _model = WhisperModel(size, device="cpu", compute_type="int8")
    return _model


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


def build_cues(audio_path: Path, language: str = "id") -> list[dict]:
    """Transkrip audio lalu kelompokkan kata menjadi isyarat subtitle.

    `language` mengikuti bahasa suara narasi ("id" atau "en") agar
    transkripsi Faster-Whisper memakai model bahasa yang benar.
    """
    model = _get_model()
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


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narasi,DejaVu Sans,64,&H00FFFFFF,&H000000FF,&H00141414,&H64000000,-1,0,0,0,100,100,0,0,1,6,0,2,60,60,420,1
Style: Judul,DejaVu Sans,84,&H00FFFFFF,&H000000FF,&H00141414,&HAA000000,-1,0,0,0,100,100,0,0,3,6,0,8,80,80,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_ass(cues: list[dict], out_path: Path) -> Path:
    lines = [ASS_HEADER]
    for cue in cues:
        text = cue["text"].replace("\n", " ")
        lines.append(
            f"Dialogue: 0,{_fmt_ass(cue['start'])},{_fmt_ass(cue['end'])},"
            f"Narasi,,0,0,0,,{text}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
