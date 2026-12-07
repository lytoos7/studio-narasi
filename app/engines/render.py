"""Mesin render: rakit video 9:16 (1080x1920) atau 16:9 (1920x1080) memakai FFmpeg.

Mendukung tiga jalur lokal penuh:
1. Mode sederhana tanpa gambar adegan: latar gradasi tema atau satu gambar
   latar dengan gerak Ken Burns halus, judul ASS, subtitle, dan bilah progres.
2. Mode sederhana dengan gambar adegan: tiap adegan memakai gambar dengan
   gerak Ken Burns masuk/keluar bergantian, crossfade 0,5 detik, total
   durasi video presisi mengikuti narasi.
3. Mode produksi: plat layar penuh dengan push-in perlahan dan crossfade,
   scrim gradasi, subtitle karaoke + hook kata per kata, chip fakta pil emas,
   wordmark kanal, dan kartu debat 3 detik terakhir tanpa bilah progres.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

FPS = 30
BAR_HEIGHT = 8
SCENE_FADE = 0.5
DEBATE_CARD_DURATION = 3.0

# Folder huruf tampilan yang dibundel (Montserrat, OFL).
FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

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


def _escape_filter_path(path: Path) -> str:
    text = str(path).replace("\\", "/")
    for ch in (":", "'", ";", ",", "[", "]"):
        text = text.replace(ch, "\\" + ch)
    return text


def _with_title(
    ass_file: Path, title: str, total: float, out_file: Path, fmt: str = "9:16"
) -> Path:
    """Salin ASS subtitle dan tambahkan judul kait sepanjang video.

    Judul tampil huruf besar tegas, jarak huruf renggang (\\fsp), aksen
    pita emas di atasnya, masuk dengan pudar (\\fad), naik halus (\\move),
    serta skala masuk halus memakai tag \\t.
    """
    from .subtitle import ASS_LAYOUTS, _fmt_ass

    lay = ASS_LAYOUTS[fmt]
    play_x = lay["play_x"]
    mv = lay["judul_mv"]
    content = ass_file.read_text(encoding="utf-8")
    clean = (
        title.strip().upper().replace("{", "").replace("}", "").replace("\n", " ")
    )
    bar_w = min(260, int(play_x * 0.24))
    bar_h = 10
    bar_x = (play_x - bar_w) // 2
    bar_y = max(24, mv - 36)
    bar = (
        f"Dialogue: 0,{_fmt_ass(0.0)},{_fmt_ass(total)},"
        f"Aksen,,0,0,0,,{{\\pos({bar_x},{bar_y})\\fad(420,0)"
        f"\\fscx20\\t(0,480,\\fscx100)\\p1}}"
        f"m 0 0 l {bar_w} 0 l {bar_w} {bar_h} l 0 {bar_h}{{\\p0}}"
    )
    event = (
        f"Dialogue: 1,{_fmt_ass(0.0)},{_fmt_ass(total)},"
        f"Judul,,0,0,0,,{{\\fad(420,0)\\fscx92\\fscy92"
        f"\\t(0,500,\\fscx100\\fscy100)"
        f"\\move({play_x // 2},{mv + 28},{play_x // 2},{mv},0,500)\\fsp2}}{clean}"
    )
    out_file.write_text(
        content.rstrip("\n") + "\n" + bar + "\n" + event + "\n", encoding="utf-8"
    )
    return out_file


def _run_ffmpeg(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("FFmpeg gagal merender: " + result.stderr[-800:])


def _audio_filters(
    narration_idx: int,
    music_idx: int | None,
    total: float,
    pad_to_total: bool = False,
):
    """Filter audio bersama: narasi loudnorm -14 LUFS, musik opsional pelan."""
    if pad_to_total:
        filters = [
            f"[{narration_idx}:a]loudnorm=I=-14:TP=-1.5:LRA=11,"
            f"apad,atrim=0:{total:.3f}[voice]"
        ]
    else:
        filters = [f"[{narration_idx}:a]loudnorm=I=-14:TP=-1.5:LRA=11[voice]"]
    if music_idx is not None:
        fade_start = max(0.0, total - 1.0)
        filters.append(
            f"[{music_idx}:a]volume=0.10,atrim=0:{total:.3f},"
            f"afade=t=out:st={fade_start:.3f}:d=1.0[mus]"
        )
        filters.append(
            "[voice][mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
        )
        return filters, "aout"
    return filters, "voice"


def _encode_cmd(inputs, filters, out_path: Path, total: float, audio_label: str):
    return [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", f"[{audio_label}]",
        "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ]


def _align_scene_frames(
    scene_durations: list[float], target_duration: float
) -> tuple[list[int], int]:
    """Ratakan durasi tiap adegan dan crossfade ke batas frame integer.

    Total jumlah frame adegan disesuaikan persis dengan durasi narasi
    aktual, dan durasi crossfade dijaga tidak pernah melebihi 45% adegan
    terpendek agar xfade selalu aman.
    """
    raw = [max(0.2, float(d)) for d in scene_durations]
    raw_sum = sum(raw)
    target_frames = max(len(raw) * 6, int(round(max(0.2, target_duration) * FPS)))
    scale = (target_frames / FPS) / raw_sum if raw_sum > 0 else 1.0
    frames = [max(6, int(round(d * scale * FPS))) for d in raw]
    diff = target_frames - sum(frames)
    frames[-1] = max(6, frames[-1] + diff)

    if len(frames) <= 1:
        return frames, 0
    desired_fade = max(1, int(round(SCENE_FADE * FPS)))
    max_safe_fade = max(1, int(min(frames) * 0.45))
    fade_frames = min(desired_fade, max_safe_fade)
    return frames, fade_frames


def _ken_burns_segment(
    input_idx: int,
    frames: int,
    width: int,
    height: int,
    label: str,
    zoom_out: bool = False,
) -> str:
    """Satu segmen gambar diam menjadi video gerak Ken Burns.

    Gambar diskalakan dua kali target lalu dipotong pas (cover-crop tanpa
    distorsi untuk rasio berapa pun), kemudian zoompan bergerak halus.
    """
    frames = max(1, int(frames))
    denom = max(1, frames - 1)
    big_w, big_h = width * 2, height * 2
    if zoom_out:
        z = f"max(1.0,1.08-0.08*on/{denom})"
    else:
        z = f"min(1.08,1+0.08*on/{denom})"
    return (
        f"[{input_idx}:v]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
        f"crop={big_w}:{big_h},"
        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={width}x{height}:fps={FPS},setsar=1,format=yuv420p{label}"
    )


def _join_with_crossfades(
    seg_labels: list[str], scene_frames: list[int], fade_frames: int
):
    """Gabung segmen dengan xfade di batas frame eksak.

    Segmen selain terakhir diperpanjang sebesar fade_frames; offset tiap
    xfade adalah akumulasi scene_frames sebelumnya, sehingga total frame
    keluaran sama persis dengan sum(scene_frames).
    """
    if len(seg_labels) == 1:
        return [], seg_labels[0]
    filters: list[str] = []
    current = seg_labels[0]
    fade_sec = fade_frames / FPS
    offset_frames = scene_frames[0]
    for k in range(1, len(seg_labels)):
        out_label = f"[gab{k}]"
        offset_sec = offset_frames / FPS
        filters.append(
            f"{current}{seg_labels[k]}xfade=transition=fade:"
            f"duration={fade_sec:.6f}:offset={offset_sec:.6f}{out_label}"
        )
        current = out_label
        offset_frames += scene_frames[k]
    return filters, current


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
        total_frames = max(1, round(total * FPS))
        denom = max(1, total_frames - 1)
        big_w, big_h = width * 2, height * 2
        inputs += ["-i", str(bg_image)]
        filters.append(
            f"[0:v]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
            f"crop={big_w}:{big_h},"
            f"zoompan=z='min(1.08,1+0.08*on/{denom})'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={width}x{height}:fps={FPS},setsar=1[bgbase]"
        )
    else:
        t = THEMES[theme]
        inputs += [
            "-f", "lavfi", "-i",
            f"gradients=s={width}x{height}:c0={t['top']}:c1={t['bottom']}"
            f":x0=0:y0=0:x1=0:y1={height}:duration={total:.3f}:rate={FPS}",
        ]
        filters.append("[0:v]setsar=1[bgbase]")

    # Paksa yuv420p sejak awal rantai: sumber gradasi lavfi keluar sebagai
    # RGB, sedangkan filter geq bilah progres di bawah mengasumsikan
    # subsampling kroma YUV 4:2:0 (lebar kroma = lebar // 2).
    filters.append("[bgbase]format=yuv420p,vignette=angle=PI/4,noise=alls=4:allf=t[bg]")

    inputs += ["-i", str(narration)]
    narration_idx = 1
    music_idx = None
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        music_idx = 2

    if title.strip():
        effective_ass = _with_title(
            ass_file, title, total, out_path.parent / (out_path.stem + ".ass"), fmt=fmt
        )
    else:
        effective_ass = ass_file

    ass_escaped = _escape_filter_path(effective_ass)
    fonts_escaped = _escape_filter_path(FONTS_DIR)
    filters.append(f"[bg]ass='{ass_escaped}':fontsdir='{fonts_escaped}'[vsub]")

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

    audio_filters, audio_label = _audio_filters(narration_idx, music_idx, total)
    filters += audio_filters
    _run_ffmpeg(_encode_cmd(inputs, filters, out_path, total, audio_label))
    return out_path


def render_scenes_video(
    narration: Path,
    ass_file: Path,
    out_path: Path,
    title: str = "",
    theme: str = "tinta",
    scene_images: list[Path] | None = None,
    scene_durations: list[float] | None = None,
    music: Path | None = None,
    fmt: str = "9:16",
) -> Path:
    """Mode sederhana dengan gambar adegan: tiap adegan tampil dengan
    gambarnya (bergiliran bila gambar lebih sedikit), gerak Ken Burns
    masuk dan keluar bergantian, disambung crossfade 0,5 detik, total
    durasi video persis mengikuti durasi narasi."""
    if theme not in THEMES:
        raise ValueError("Tema tidak dikenal.")
    if fmt not in FORMATS:
        raise ValueError("Format tidak dikenal. / Unknown format.")
    if not scene_images or not scene_durations:
        raise ValueError("Gambar adegan kosong. / Scene images are empty.")

    from .narasi import probe_duration

    width, height = FORMATS[fmt]
    narration_dur = probe_duration(narration)
    scene_frames, fade_frames = _align_scene_frames(scene_durations, narration_dur)
    total = sum(scene_frames) / FPS

    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for i, s_frames in enumerate(scene_frames):
        image = scene_images[i % len(scene_images)]
        inputs += ["-i", str(image)]
        label = f"[adg{i}]"
        labels.append(label)
        seg_frames = s_frames + (fade_frames if i < len(scene_frames) - 1 else 0)
        filters.append(
            _ken_burns_segment(
                i, seg_frames, width, height, label, zoom_out=(i % 2 == 1)
            )
        )

    join_filters, joined = _join_with_crossfades(labels, scene_frames, fade_frames)
    filters += join_filters
    filters.append(f"{joined}vignette=angle=PI/4,noise=alls=4:allf=t[bg]")

    narration_idx = len(scene_frames)
    inputs += ["-i", str(narration)]
    music_idx = None
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        music_idx = narration_idx + 1

    if title.strip():
        effective_ass = _with_title(
            ass_file, title, total, out_path.parent / (out_path.stem + ".ass"), fmt=fmt
        )
    else:
        effective_ass = ass_file
    filters.append(
        f"[bg]ass='{_escape_filter_path(effective_ass)}'"
        f":fontsdir='{_escape_filter_path(FONTS_DIR)}'[vsub]"
    )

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

    audio_filters, audio_label = _audio_filters(narration_idx, music_idx, total)
    filters += audio_filters
    _run_ffmpeg(_encode_cmd(inputs, filters, out_path, total, audio_label))
    return out_path


def render_production(
    narration: Path,
    ass_file: Path,
    out_path: Path,
    plates: list[Path],
    scene_durations: list[float],
    scrim: Path,
    wordmark: Path | None = None,
    chips: list[dict] | None = None,
    debate_card: Path | None = None,
    music: Path | None = None,
    fmt: str = "9:16",
) -> Path:
    """Mode produksi, gaya video kanal: plat layar penuh dengan push-in
    lambat dan crossfade, scrim gelap, subtitle karaoke dan hook kata per
    kata (di dalam ASS), chip fakta emas di tengah adegan, wordmark kanal
    di sudut atas, dan kartu debat 3 detik terakhir di atas plat terakhir
    yang digelapkan. Tanpa bilah progres tipis."""
    if fmt not in FORMATS:
        raise ValueError("Format tidak dikenal. / Unknown format.")
    if not plates or not scene_durations:
        raise ValueError("Plat adegan kosong. / Scene plates are empty.")

    from .narasi import probe_duration

    width, height = FORMATS[fmt]
    narration_dur = probe_duration(narration)
    scene_frames, fade_frames = _align_scene_frames(scene_durations, narration_dur)
    narration_end = sum(scene_frames) / FPS

    debat_start = narration_end
    if debate_card is not None:
        total = narration_end + DEBATE_CARD_DURATION
        # Perpanjangan ekor untuk kartu debat: tambahkan bingkai debat ke
        # segmen plat terakhir (push-in berlanjut perlahan di bawah kartu
        # yang nyaris buram). Jangan memakai tpad sesudah xfade: terbukti
        # tpad tidak memanjangkan aliran sesudah rantai xfade, sehingga
        # aliran video berhenti tepat di akhir narasi sedangkan audio
        # terus berjalan dan kartu debat tidak pernah tampak.
        scene_frames[-1] += int(round(DEBATE_CARD_DURATION * FPS))
    else:
        total = narration_end

    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for i, s_frames in enumerate(scene_frames):
        plate = plates[i % len(plates)]
        inputs += ["-i", str(plate)]
        label = f"[plt{i}]"
        labels.append(label)
        seg_frames = s_frames + (fade_frames if i < len(scene_frames) - 1 else 0)
        filters.append(_ken_burns_segment(i, seg_frames, width, height, label))

    join_filters, joined = _join_with_crossfades(labels, scene_frames, fade_frames)
    filters += join_filters
    base_label = joined

    next_idx = len(scene_frames)
    inputs += ["-i", str(narration)]
    narration_idx = next_idx
    next_idx += 1
    music_idx = None
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        music_idx = next_idx
        next_idx += 1

    inputs += ["-i", str(scrim)]
    scrim_idx = next_idx
    next_idx += 1
    filters.append(f"{base_label}[{scrim_idx}:v]overlay=0:0[berscrim]")
    filters.append(
        f"[berscrim]ass='{_escape_filter_path(ass_file)}'"
        f":fontsdir='{_escape_filter_path(FONTS_DIR)}'[vsub]"
    )
    current = "[vsub]"

    for chip in chips or []:
        start = max(0.0, float(chip["start"]))
        end = min(narration_end, float(chip["end"]))
        if end - start < 0.6:
            continue
        fade_d = min(0.30, (end - start) * 0.25)
        inputs += [
            "-loop", "1", "-framerate", str(FPS),
            "-t", f"{end + 0.15:.3f}", "-i", str(chip["path"]),
        ]
        idx = next_idx
        next_idx += 1
        filters.append(
            f"[{idx}:v]format=rgba,"
            f"fade=t=in:st={start:.3f}:d={fade_d:.3f}:alpha=1,"
            f"fade=t=out:st={max(start, end - fade_d):.3f}:d={fade_d:.3f}:alpha=1[chip{idx}]"
        )
        chip_x = "(W-w)/2"
        chip_y = int(height * 0.55) if fmt == "9:16" else int(height * 0.56)
        filters.append(
            f"{current}[chip{idx}]overlay=x='{chip_x}':y={chip_y}"
            f":enable='between(t,{start:.3f},{end:.3f})':eof_action=pass[vchip{idx}]"
        )
        current = f"[vchip{idx}]"

    if wordmark is not None:
        inputs += ["-i", str(wordmark)]
        idx = next_idx
        next_idx += 1
        wm_x, wm_y = (44, 40) if fmt == "9:16" else (56, 36)
        filters.append(f"{current}[{idx}:v]overlay={wm_x}:{wm_y}[vwm]")
        current = "[vwm]"

    if debate_card is not None:
        inputs += [
            "-loop", "1", "-framerate", str(FPS),
            "-t", f"{total + 0.15:.3f}", "-i", str(debate_card),
        ]
        idx = next_idx
        next_idx += 1
        filters.append(
            f"[{idx}:v]format=rgba,"
            f"fade=t=in:st={debat_start:.3f}:d=0.40:alpha=1[kartu{idx}]"
        )
        filters.append(
            f"{current}[kartu{idx}]overlay=0:0"
            f":enable='between(t,{debat_start:.3f},{total:.3f})':eof_action=pass[vout]"
        )
    else:
        filters.append(f"{current}null[vout]")

    audio_filters, audio_label = _audio_filters(
        narration_idx, music_idx, total, pad_to_total=(debate_card is not None)
    )
    filters += audio_filters
    _run_ffmpeg(_encode_cmd(inputs, filters, out_path, total, audio_label))
    return out_path