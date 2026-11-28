"""Mesin render: rakit video vertikal 1080x1920 memakai FFmpeg.

Satu panggilan FFmpeg per render: latar (warna / gradasi / gambar),
subtitle ASS terbakar, musik latar opsional yang diturunkan volumenya,
dan narasi yang dinormalisasi ke -14 LUFS.

Judul kait digambar sebagai peristiwa ASS bergaya Judul, bukan memakai
filter drawtext: drawtext tidak konsisten antarbuild FFmpeg (di sebagian
build teksnya tidak tergambar sama sekali tanpa pesan galat), sedangkan
libass berperilaku sama di semua platform yang didukung.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

WIDTH, HEIGHT, FPS = 1080, 1920, 30

THEMES = {
    "tinta": {"label": "Tinta (hitam hangat)", "top": "0x17130E", "bottom": "0x241C12"},
    "kertas": {"label": "Kertas (terang)", "top": "0xF5EFE3", "bottom": "0xE9DFC9"},
    "hutan": {"label": "Hutan (hijau tua)", "top": "0x0E2018", "bottom": "0x1C3A2A"},
    "laut": {"label": "Laut (biru tua)", "top": "0x0B1D2A", "bottom": "0x14384F"},
    "bara": {"label": "Bara (merah tua)", "top": "0x260F0C", "bottom": "0x471C14"},
}

def _with_title(ass_file: Path, title: str, total: float, out_file: Path) -> Path:
    """Salin ASS subtitle dan tambahkan judul kait sepanjang video."""
    from .subtitle import _fmt_ass

    content = ass_file.read_text(encoding="utf-8")
    clean = title.strip().replace("{", "").replace("}", "").replace("\n", " ")
    event = (
        f"Dialogue: 0,{_fmt_ass(0.0)},{_fmt_ass(total)},"
        f"Judul,,0,0,0,,{clean}"
    )
    out_file.write_text(content.rstrip("\n") + "\n" + event + "\n", encoding="utf-8")
    return out_file


def render_video(
    narration: Path,
    ass_file: Path,
    out_path: Path,
    title: str = "",
    theme: str = "tinta",
    bg_image: Path | None = None,
    music: Path | None = None,
    duration: float | None = None,
) -> Path:
    if theme not in THEMES:
        raise ValueError("Tema tidak dikenal.")
    if duration is None:
        from .narasi import probe_duration

        duration = probe_duration(narration)
    total = duration + 0.4

    inputs: list[str] = []
    filters: list[str] = []

    if bg_image is not None:
        inputs += ["-loop", "1", "-i", str(bg_image)]
        filters.append(
            f"[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},setsar=1[bg]"
        )
    else:
        t = THEMES[theme]
        inputs += [
            "-f", "lavfi", "-i",
            f"gradients=s={WIDTH}x{HEIGHT}:c0={t['top']}:c1={t['bottom']}"
            f":x0=0:y0=0:x1=0:y1={HEIGHT}:duration={total}:rate={FPS}",
        ]
        filters.append("[0:v]setsar=1[bg]")

    inputs += ["-i", str(narration)]
    narration_idx = 1
    music_idx = None
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        music_idx = 2

    if title.strip():
        effective_ass = _with_title(
            ass_file, title, total, out_path.parent / (out_path.stem + ".ass")
        )
    else:
        effective_ass = ass_file

    ass_escaped = str(effective_ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    filters.append(f"[bg]ass='{ass_escaped}'[vout]")

    filters.append(f"[{narration_idx}:a]loudnorm=I=-14:TP=-1.5:LRA=11[voice]")
    if music_idx is not None:
        filters.append(f"[{music_idx}:a]volume=0.10,atrim=0:{total:.2f}[mus]")
        filters.append("[voice][mus]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        audio_label = "aout"
    else:
        audio_label = "voice"

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", f"[{audio_label}]",
        "-t", f"{total:.2f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("FFmpeg gagal merender: " + result.stderr[-800:])
    return out_path
