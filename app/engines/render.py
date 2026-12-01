"""Mesin render: rakit video 9:16 (1080x1920) atau 16:9 (1920x1080) memakai FFmpeg.

Satu panggilan FFmpeg per render: latar (warna / gradasi / gambar) yang
diberi vignette halus dan grain tipis agar tidak terasa datar, subtitle
ASS terbakar, bilah kemajuan tipis di tepi bawah yang melebar mengikuti
waktu putar, musik latar opsional yang diturunkan volumenya, dan narasi
yang dinormalisasi ke -14 LUFS.

Gambar latar dari pengguna digerakkan perlahan (efek Ken Burns: zoom
masuk halus dari 1,00 ke 1,08 sepanjang video) memakai zoompan di atas
gambar yang sudah diskalakan dua kali ukuran target, resep yang terbukti
bebas getar. Judul kait muncul dengan pudar masuk (fade) lewat tag ASS.

Judul kait digambar sebagai peristiwa ASS bergaya Judul, bukan memakai
filter drawtext: drawtext tidak konsisten antarbuild FFmpeg (di sebagian
build teksnya tidak tergambar sama sekali tanpa pesan galat), sedangkan
libass berperilaku sama di semua platform yang didukung.

Bilah kemajuan digambar dengan filter geq pada potongan 8 piksel di tepi
bawah saja: geq menyediakan variabel T (cap waktu frame) sehingga lebar
bilah bisa mengikuti waktu putar, dan biayanya kecil karena hanya
mengevaluasi potongan itu, bukan seluruh frame.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

FPS = 30
BAR_HEIGHT = 8

# Format keluaran yang didukung: nama ke (lebar, tinggi).
FORMATS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}

# Kompatibilitas ke belakang: ukuran bawaan 9:16.
WIDTH, HEIGHT = FORMATS["9:16"]

THEMES = {
    "tinta": {"label": "Tinta (hitam hangat)", "top": "0x17130E", "bottom": "0x241C12", "accent": "0xD9A441"},
    "kertas": {"label": "Kertas (terang)", "top": "0xF5EFE3", "bottom": "0xE9DFC9", "accent": "0x8A6D1F"},
    "hutan": {"label": "Hutan (hijau tua)", "top": "0x0E2018", "bottom": "0x1C3A2A", "accent": "0xD9A441"},
    "laut": {"label": "Laut (biru tua)", "top": "0x0B1D2A", "bottom": "0x14384F", "accent": "0xD9A441"},
    "bara": {"label": "Bara (merah tua)", "top": "0x260F0C", "bottom": "0x471C14", "accent": "0xD9A441"},
    "samudra": {"label": "Samudra (teal tua)", "top": "0x05282B", "bottom": "0x0D4F4C", "accent": "0xD9A441"},
    "malam": {"label": "Malam (ungu malam)", "top": "0x150A24", "bottom": "0x2C1850", "accent": "0xD9A441"},
}


def _ycbcr(hex_color: str) -> tuple[int, int, int]:
    """Ubah warna 0xRRGGBB menjadi komponen YCbCr (BT.601, rentang terbatas)."""
    value = int(hex_color.replace("0x", ""), 16)
    r, g, b = (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF
    y = round(16 + (65.481 * r + 128.553 * g + 24.966 * b) / 255)
    cb = round(128 + (-37.797 * r - 74.203 * g + 112.0 * b) / 255)
    cr = round(128 + (112.0 * r - 93.786 * g - 18.214 * b) / 255)
    return y, cb, cr

def _with_title(ass_file: Path, title: str, total: float, out_file: Path) -> Path:
    """Salin ASS subtitle dan tambahkan judul kait sepanjang video.

    Judul diberi tag \\fad(500,0): pudar masuk lembut selama setengah
    detik pertama, tanpa pudar keluar.
    """
    from .subtitle import _fmt_ass

    content = ass_file.read_text(encoding="utf-8")
    clean = title.strip().replace("{", "").replace("}", "").replace("\n", " ")
    event = (
        f"Dialogue: 0,{_fmt_ass(0.0)},{_fmt_ass(total)},"
        f"Judul,,0,0,0,,{{\\fad(500,0)}}{clean}"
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
    fmt: str = "9:16",
) -> Path:
    if theme not in THEMES:
        raise ValueError("Tema tidak dikenal.")
    if fmt not in FORMATS:
        raise ValueError("Format tidak dikenal. / Unknown format.")
    width, height = FORMATS[fmt]
    if duration is None:
        from .narasi import probe_duration

        duration = probe_duration(narration)
    total = duration + 0.4

    inputs: list[str] = []
    filters: list[str] = []

    if bg_image is not None:
        # Ken Burns: gambar diskalakan ke dua kali ukuran target lalu
        # dipotong pas, kemudian zoompan memperbesar perlahan dari 1,00
        # ke 1,08 selama seluruh durasi. Satu gambar masukan (tanpa loop)
        # menghasilkan tepat total_frames bingkai keluaran.
        total_frames = max(1, round(total * FPS))
        big_w, big_h = width * 2, height * 2
        inputs += ["-i", str(bg_image)]
        filters.append(
            f"[0:v]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
            f"crop={big_w}:{big_h},"
            f"zoompan=z='min(1.08,1+0.08*on/{total_frames})'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={width}x{height}:fps={FPS},setsar=1[bgbase]"
        )
    else:
        t = THEMES[theme]
        inputs += [
            "-f", "lavfi", "-i",
            f"gradients=s={width}x{height}:c0={t['top']}:c1={t['bottom']}"
            f":x0=0:y0=0:x1=0:y1={height}:duration={total}:rate={FPS}",
        ]
        filters.append("[0:v]setsar=1[bgbase]")

    # Vignette halus (sudut PI/4, lebih lembut dari bawaan PI/5) dan grain
    # temporal sangat tipis, untuk gradasi maupun gambar latar, supaya
    # latar terasa dirancang dan bukan bidang datar.
    filters.append("[bgbase]vignette=angle=PI/4,noise=alls=4:allf=t[bg]")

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
    filters.append(f"[bg]ass='{ass_escaped}'[vsub]")

    # Bilah kemajuan setinggi BAR_HEIGHT di tepi paling bawah, berwarna
    # aksen tema, melebar dari 0 sampai selebar frame selama video berjalan.
    # Bidang kroma yuv420p setengah resolusi, jadi ambangnya width // 2.
    yv, cbv, crv = _ycbcr(THEMES[theme]["accent"])
    bar_y = height - BAR_HEIGHT
    filters.append("[vsub]split=2[vmain][vstrip]")
    filters.append(
        f"[vstrip]crop={width}:{BAR_HEIGHT}:0:{bar_y},"
        f"geq=lum='if(lt(X,{width}*T/{total:.3f}),{yv},lum(X,Y))'"
        f":cb='if(lt(X,{width // 2}*T/{total:.3f}),{cbv},cb(X,Y))'"
        f":cr='if(lt(X,{width // 2}*T/{total:.3f}),{crv},cr(X,Y))'[vbar]"
    )
    filters.append(f"[vmain][vbar]overlay=0:{bar_y}[vout]")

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
