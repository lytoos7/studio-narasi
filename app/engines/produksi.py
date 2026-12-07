"""Mesin mode produksi: lapisan gambar PNG untuk gaya video kanal.

Semua lapisan digambar lokal dan deterministik dengan Pillow memakai
huruf tampilan yang dibundel aplikasi (Montserrat, lisensi OFL):
wordmark kanal, chip fakta berbentuk pil emas yang ukurannya mengikuti
teks tanpa meluber, kartu debat penutup, dan scrim gradasi gelap untuk
keterbacaan subtitle dan hook. Versi ini tanpa subjek potongan berakting;
gerak berasal dari plat, kamera, dan tipografi.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_XBOLD = FONTS_DIR / "Montserrat-ExtraBold.ttf"
FONT_SEMIBOLD = FONTS_DIR / "Montserrat-SemiBold.ttf"

GOLD = (217, 164, 65)
GOLD_DARK_TEXT = (12, 20, 37)
NAVY = (11, 17, 32)
PANEL = (19, 31, 56)
WHITE = (245, 247, 252)


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size)


def _text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if _text_size(draw, candidate, font)[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def make_wordmark(channel: str, out_path: Path, fmt: str = "9:16") -> Path:
    """Wordmark kanal kecil di sudut atas: pil gelap tipis + bilah emas + nama kanal."""
    size = 36 if fmt == "9:16" else 40
    font = _font(FONT_XBOLD, size)
    probe = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    draw = ImageDraw.Draw(probe)
    name = " ".join(channel.split())[:36].upper()
    tw, th = _text_size(draw, name, font)
    pad_x, pad_y, bar_w, gap = 20, 14, 10, 14
    width = pad_x * 2 + bar_w + gap + tw
    height = pad_y * 2 + th + 6
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, width - 1, height - 1],
        radius=16,
        fill=NAVY + (165,),
        outline=GOLD + (140,),
        width=2,
    )
    bar_top = pad_y
    bar_bottom = height - pad_y
    draw.rounded_rectangle(
        [pad_x, bar_top, pad_x + bar_w, bar_bottom],
        radius=5,
        fill=GOLD + (255,),
    )
    draw.text(
        (pad_x + bar_w + gap, height / 2),
        name,
        font=font,
        fill=WHITE + (255,),
        anchor="lm",
    )
    img.save(out_path)
    return out_path


# Pola fakta kunci: prioritaskan angka bersatuan, nilai mata uang, lalu tahun/abad.
_CHIP_PATTERNS = [
    re.compile(
        r"\b(?:Rp\.?\s*\d[\d.,]*(?:\s*(?:ribu|juta|miliar|triliun))?"
        r"|\$\s*\d[\d.,]*(?:\s*(?:thousand|million|billion|trillion|K|M|B))?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b\d[\d.,]*\s*(?:kilometer|km/jam|km/h|mph|km|meter|m|hektare|ha|"
        r"tahun|abad|bulan|hari|jam|menit|detik|derajat|persen|%|"
        r"triliun|miliar|juta|ribu|ton|kilogram|kg|gram|liter|kali|orang|"
        r"pasukan|tentara|kapal|prajurit|SM|Masehi|BCE|CE|"
        r"years|meters|miles|percent|million|billion|thousand|people|days|hours|tons|degrees)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:abad\s+ke-\d{1,2}|tahun\s+\d{3,4}(?:\s*(?:SM|M))?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:seribu|sejuta|semiliar)\b[^.!?]{0,24}?\b(?:kilometer|meter|tahun|orang|ton)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b"),
]


def extract_chip_text(scene_text: str) -> str | None:
    """Cari fakta singkat dari teks adegan untuk chip: angka bersatuan,
    nilai, atau tahun. Kembalikan None bila tidak ada yang layak tampil."""
    for pattern in _CHIP_PATTERNS:
        match = pattern.search(scene_text)
        if match:
            text = " ".join(match.group(0).split()).strip(".,;:!?")
            if 3 <= len(text) <= 36:
                return text.upper()
    return None


def make_chip(
    text: str, out_path: Path, fmt: str = "9:16", frame_width: int = 1080
) -> Path:
    """Chip pil emas; lebar pil mengikuti panjang teks, menyusut dan
    memotong rapi bila perlu agar teks tidak pernah meluber."""
    label = " ".join(text.split())
    size = 52 if fmt == "9:16" else 46
    max_width = int(frame_width * 0.84)
    probe = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    draw = ImageDraw.Draw(probe)

    while size > 24:
        font = _font(FONT_XBOLD, size)
        tw, _ = _text_size(draw, label, font)
        pad_x = int(size * 0.65)
        if tw + pad_x * 2 <= max_width:
            break
        size -= 4

    font = _font(FONT_XBOLD, size)
    pad_x = int(size * 0.65)
    pad_y = int(size * 0.38)
    tw, th = _text_size(draw, label, font)
    while tw + pad_x * 2 > max_width and len(label) > 6:
        label = label[:-4].rstrip() + "..."
        tw, th = _text_size(draw, label, font)

    width = min(max_width, tw + pad_x * 2)
    height = th + pad_y * 2 + 8
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, width - 1, height - 1],
        radius=height // 2,
        fill=GOLD + (250,),
        outline=(255, 232, 175, 210),
        width=2,
    )
    draw.text(
        (width / 2, height / 2),
        label,
        font=font,
        fill=GOLD_DARK_TEXT + (255,),
        anchor="mm",
    )
    img.save(out_path)
    return out_path


def make_scrim(width: int, height: int, out_path: Path) -> Path:
    """Scrim gradasi gelap transparan di bawah (45%) untuk subtitle dan
    lapisan tipis di atas (22%) untuk keterbacaan hook dan wordmark."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    top_h = int(height * 0.22)
    top_grad = Image.new("L", (1, top_h))
    for y in range(top_h):
        ratio = 1.0 - (y / max(1, top_h - 1))
        top_grad.putpixel((0, y), int(135 * (ratio ** 1.5)))
    top_grad = top_grad.resize((width, top_h))
    black_top = Image.new("RGBA", (width, top_h), (0, 0, 0, 255))
    img.paste(black_top, (0, 0), top_grad)

    bot_h = int(height * 0.45)
    bot_grad = Image.new("L", (1, bot_h))
    for y in range(bot_h):
        ratio = y / max(1, bot_h - 1)
        bot_grad.putpixel((0, y), int(188 * (ratio ** 1.35)))
    bot_grad = bot_grad.resize((width, bot_h))
    black_bot = Image.new("RGBA", (width, bot_h), (0, 0, 0, 255))
    img.paste(black_bot, (0, height - bot_h), bot_grad)

    img.save(out_path)
    return out_path


def make_debate_card(
    channel: str, question: str, width: int, height: int, out_path: Path
) -> Path:
    """Kartu debat layar penuh di atas plat terakhir yang digelapkan:
    pertanyaan besar dan nama kanal dengan tata letak adaptif 9:16 dan 16:9."""
    alpha = 218
    strip = Image.new("RGBA", (1, height))
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(
            int(NAVY[i] + (PANEL[i] - NAVY[i]) * ratio) for i in range(3)
        ) + (alpha,)
        strip.putpixel((0, y), color)
    img = strip.resize((width, height))
    draw = ImageDraw.Draw(img)

    inset = int(min(width, height) * 0.045)
    draw.rounded_rectangle(
        [inset, inset, width - inset, height - inset],
        radius=28,
        outline=GOLD + (185,),
        width=3,
    )

    name = " ".join(channel.split())[:36]
    is_vertical = height > width

    # Nama kanal berhuruf kapital di bagian atas, hanya bila nama kanal
    # diisi; tanpa nama, garis aksen emasnya pun tidak digambar agar
    # tidak ada garis melayang tanpa label.
    if name:
        label_size = 34 if is_vertical else 36
        label_font = _font(FONT_SEMIBOLD, label_size)
        label_y = int(height * (0.12 if is_vertical else 0.14))
        draw.text(
            (width / 2, label_y),
            name.upper(),
            font=label_font,
            fill=GOLD + (255,),
            anchor="mm",
        )

        # Garis aksen emas pendek di bawah label.
        rule_w = int(width * (0.18 if is_vertical else 0.12))
        rule_y = label_y + int(label_size * 0.95)
        draw.rounded_rectangle(
            [(width - rule_w) / 2, rule_y, (width + rule_w) / 2, rule_y + 8],
            radius=4,
            fill=GOLD + (255,),
        )

    # Pertanyaan besar, menyusut sampai muat baik lebar maupun tinggi.
    q = " ".join(question.split()) or "Bagaimana menurutmu?"
    size = 92 if is_vertical else 88
    max_text_w = int(width * 0.80)
    max_text_h = int(height * (0.50 if is_vertical else 0.48))
    while size > 36:
        font = _font(FONT_XBOLD, size)
        lines = _wrap(draw, q, font, max_text_w)
        line_h = int(size * 1.24)
        widest = max((_text_size(draw, ln, font)[0] for ln in lines), default=0)
        if line_h * len(lines) <= max_text_h and widest <= max_text_w:
            break
        size -= 6

    font = _font(FONT_XBOLD, size)
    lines = _wrap(draw, q, font, max_text_w)
    line_h = int(size * 1.24)
    total_h = line_h * len(lines)
    y_center = height * 0.50 - total_h / 2 + line_h / 2
    for line in lines:
        draw.text(
            (width / 2, y_center),
            line,
            font=font,
            fill=WHITE + (255,),
            anchor="mm",
        )
        y_center += line_h

    # Tanda tangan nama kanal di bawah.
    sign_size = 40 if is_vertical else 42
    sign_font = _font(FONT_XBOLD, sign_size)
    draw.text(
        (width / 2, height * (0.87 if is_vertical else 0.85)),
        name.upper(),
        font=sign_font,
        fill=GOLD + (255,),
        anchor="mm",
    )

    img.save(out_path)
    return out_path