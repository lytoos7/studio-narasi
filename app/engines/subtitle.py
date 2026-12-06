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

# Batas kata dan karakter per isyarat agar selalu maksimal 2 baris.
MAX_WORDS_PER_CUE = 6
MAX_CHARS_PER_CUE = 42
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
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass(seconds: float) -> str:
    cs = int(round(max(0.0, seconds) * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _clean_ass_text(text: str) -> str:
    return text.replace("{", "").replace("}", "").replace("\n", " ").strip()


def build_cues(
    audio_path: Path, language: str | None = "id", model_size: str | None = None
) -> list[dict]:
    """Transkrip audio lalu kelompokkan kata menjadi isyarat subtitle.

    `language` mengikuti bahasa suara narasi ("id", "en", atau None untuk
    deteksi otomatis). `model_size` memilih ukuran model Whisper
    ("base", "small", atau "medium"); SNI_WHISPER_MODEL tetap menang.
    """
    model = _get_model(resolve_model_size(model_size))
    segments, _info = model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )
    cues: list[dict] = []
    current: list = []

    def flush():
        if not current:
            return
        words = [
            {"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
            for w in current
            if w.word and w.word.strip()
        ]
        if not words:
            current.clear()
            return
        cues.append(
            {
                "start": words[0]["s"],
                "end": words[-1]["e"],
                "text": " ".join(w["w"] for w in words),
                "words": words,
            }
        )
        current.clear()

    for segment in segments:
        for word in segment.words or []:
            token = (word.word or "").strip()
            if not token:
                continue
            current_chars = sum(len((w.word or "").strip()) + 1 for w in current)
            if current and (
                len(current) >= MAX_WORDS_PER_CUE
                or current_chars + len(token) > MAX_CHARS_PER_CUE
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
# margin untuk gaya Narasi/Karaoke (subtitle bawah) dan Judul (kait atas).
ASS_LAYOUTS = {
    "9:16": {
        "play_x": 1080, "play_y": 1920,
        "narasi_size": 58, "narasi_ml": 68, "narasi_mr": 68, "narasi_mv": 410,
        "judul_size": 78, "judul_ml": 80, "judul_mr": 80, "judul_mv": 156,
    },
    "16:9": {
        "play_x": 1920, "play_y": 1080,
        "narasi_size": 50, "narasi_ml": 150, "narasi_mr": 150, "narasi_mv": 58,
        "judul_size": 70, "judul_ml": 150, "judul_mr": 150, "judul_mv": 68,
    },
}

# Huruf yang dibundel aplikasi (app/assets/fonts, lisensi OFL).
FONT_TITLE = "Montserrat ExtraBold"
FONT_SUBTITLE = "Montserrat SemiBold"

# Gaya subtitle yang dikenal UI dan API.
SUBTITLE_STYLES = ("karaoke", "klasik")


def _ass_header(fmt: str) -> str:
    lay = ASS_LAYOUTS[fmt]
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {lay['play_x']}
PlayResY: {lay['play_y']}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narasi,{FONT_SUBTITLE},{lay['narasi_size']},&H00FFFFFF,&H000000FF,&H0010141C,&H80000000,0,0,0,0,100,100,0,0,1,5,2,2,{lay['narasi_ml']},{lay['narasi_mr']},{lay['narasi_mv']},1
Style: Karaoke,{FONT_SUBTITLE},{lay['narasi_size']},&H0041A4D9,&H00FFFFFF,&H0010141C,&H80000000,0,0,0,0,100,100,0,0,1,5,2,2,{lay['narasi_ml']},{lay['narasi_mr']},{lay['narasi_mv']},1
Style: Judul,{FONT_TITLE},{lay['judul_size']},&H00FFFFFF,&H000000FF,&H000C111D,&H99000000,0,0,0,0,100,100,2,0,1,7,3,8,{lay['judul_ml']},{lay['judul_mr']},{lay['judul_mv']},1
Style: Aksen,{FONT_SUBTITLE},20,&H0041A4D9,&H0041A4D9,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _karaoke_text(cue: dict) -> str | None:
    """Bangun teks ASS karaoke dengan tag \\k per kata.

    Kata tampil putih (SecondaryColour) lalu berubah emas (PrimaryColour)
    tepat saat diucapkan. Jeda antarkata ikut dihitung agar sorotan tidak
    bergeser mendahului suara. Kembalikan None bila cap waktu kata tidak
    lengkap, agar pemanggil jatuh otomatis ke gaya klasik.
    """
    words = cue.get("words") or []
    if not words:
        return None
    parts: list[str] = []
    cursor = float(cue["start"])
    for i, word in enumerate(words):
        if word.get("s") is None or word.get("e") is None or not word.get("w"):
            return None
        token = _clean_ass_text(str(word["w"]))
        if not token:
            continue
        w_start = float(word["s"])
        w_end = float(word["e"])
        gap = w_start - cursor
        if gap > 0.02:
            gap_cs = max(1, int(round(gap * 100)))
            parts.append(f"{{\\k{gap_cs}}}")
            cursor += gap_cs / 100.0
        dur_cs = max(1, int(round(max(0.01, w_end - cursor) * 100)))
        prefix = "" if i == 0 else " "
        parts.append(f"{{\\k{dur_cs}}}{prefix}{token}")
        cursor += dur_cs / 100.0
    return "".join(parts) if parts else None


def write_ass(
    cues: list[dict], out_path: Path, fmt: str = "9:16", style: str = "karaoke"
) -> Path:
    if fmt not in ASS_LAYOUTS:
        raise ValueError("Format tidak dikenal. / Unknown format.")
    if style not in SUBTITLE_STYLES:
        style = "klasik"
    lines = [_ass_header(fmt)]
    for cue in cues:
        ass_style = "Narasi"
        text = _clean_ass_text(str(cue.get("text", "")))
        if not text:
            continue
        if style == "karaoke":
            karaoke = _karaoke_text(cue)
            if karaoke is not None:
                ass_style = "Karaoke"
                text = karaoke
        lines.append(
            f"Dialogue: 0,{_fmt_ass(cue['start'])},{_fmt_ass(cue['end'])},"
            f"{ass_style},,0,0,0,,{text}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def append_hook_events(
    ass_path: Path,
    hook_words: list[str],
    starts: list[float],
    end: float,
    out_path: Path,
    fmt: str = "9:16",
) -> Path:
    """Tambahkan peristiwa judul hook kata per kata (mode produksi).

    Tiap langkah berakhir tepat saat kata berikutnya muncul agar tidak
    saling menumpuk di libass. Kata terbaru muncul dengan warna emas dan
    skala singkat (\\t), sementara kata sebelumnya tetap stabil putih.
    """
    words = [_clean_ass_text(w).upper() for w in hook_words if w and w.strip()]
    if not words:
        out_path.write_text(ass_path.read_text(encoding="utf-8"), encoding="utf-8")
        return out_path

    # Pastikan urutan waktu naik monoton dan selalu berada sebelum `end`.
    safe_end = max(0.8, float(end))
    clean_starts: list[float] = []
    for i in range(len(words)):
        raw_t = float(starts[i]) if i < len(starts) else (
            clean_starts[-1] + 0.25 if clean_starts else 0.05
        )
        t = max(0.0, raw_t)
        if clean_starts and t < clean_starts[-1] + 0.08:
            t = clean_starts[-1] + 0.08
        clean_starts.append(t)

    if clean_starts[-1] >= safe_end - 0.15:
        first_t = min(clean_starts[0], max(0.0, safe_end - 0.6))
        span = max(0.2, (safe_end - 0.25) - first_t)
        step = span / max(1, len(words))
        clean_starts = [first_t + step * i for i in range(len(words))]

    lay = ASS_LAYOUTS.get(fmt, ASS_LAYOUTS["9:16"])
    play_x = lay["play_x"]
    mv = lay["judul_mv"]
    bar_w = min(260, int(play_x * 0.24))
    bar_h = 10
    bar_x = (play_x - bar_w) // 2
    bar_y = max(24, mv - 36)

    lines = [ass_path.read_text(encoding="utf-8").rstrip("\n")]
    lines.append(
        f"Dialogue: 1,{_fmt_ass(clean_starts[0])},{_fmt_ass(safe_end)},"
        f"Aksen,,0,0,0,,{{\\pos({bar_x},{bar_y})\\fad(220,250)\\p1}}"
        f"m 0 0 l {bar_w} 0 l {bar_w} {bar_h} l 0 {bar_h}{{\\p0}}"
    )

    for i in range(len(words)):
        seg_start = clean_starts[i]
        seg_end = clean_starts[i + 1] if i < len(words) - 1 else safe_end
        if seg_end <= seg_start + 0.02:
            seg_end = seg_start + 0.05
        shown = words[: i + 1]
        last = shown[-1]
        head = " ".join(shown[:-1])
        line_fade = ""
        if i == 0 and len(words) == 1:
            line_fade = "\\fad(120,250)"
        elif i == 0:
            line_fade = "\\fad(100,0)"
        elif i == len(words) - 1:
            line_fade = "\\fad(0,250)"
        pop_tag = (
            "{"
            + (line_fade if not head else "")
            + "\\1c&H41A4D9&\\fscx114\\fscy114\\t(0,140,\\fscx100\\fscy100)}"
        )
        if head:
            head_prefix = f"{{{line_fade}}}" if line_fade else ""
            text = f"{head_prefix}{head} {pop_tag}{last}"
        else:
            text = f"{pop_tag}{last}"
        lines.append(
            f"Dialogue: 2,{_fmt_ass(seg_start)},{_fmt_ass(seg_end)},"
            f"Judul,,0,0,0,,{text}"
        )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path