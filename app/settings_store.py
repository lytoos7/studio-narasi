"""Penyimpanan pengaturan lokal aplikasi (kunci API milik pengguna).

Kunci API penyedia suara eksternal disimpan HANYA di berkas
`settings.json` di folder aplikasi pada komputer pengguna sendiri.
Berkas ini tidak masuk Git (gitignore), tidak masuk paket ZIP, dan
kuncinya tidak pernah ditulis ke log atau pesan galat. API hanya
pernah menampilkan kunci dalam bentuk tersamar.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT / "settings.json"

KEY_FIELDS = ("elevenlabs_api_key", "gemini_api_key")


def load() -> dict:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save(data: dict) -> None:
    tmp_path = SETTINGS_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    try:
        os.chmod(tmp_path, 0o600)
    except Exception:
        pass
    tmp_path.replace(SETTINGS_PATH)
    try:
        os.chmod(SETTINGS_PATH, 0o600)
    except Exception:
        pass


def get_key(provider: str) -> str | None:
    """Ambil kunci API tersimpan untuk penyedia ('elevenlabs' / 'gemini')."""
    field = f"{provider}_api_key"
    value = load().get(field)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _mask_secret(value: str) -> str:
    clean = value.strip()
    if len(clean) <= 4:
        return "••••"
    return "••••" + clean[-4:]


def masked_view() -> dict:
    """Ringkasan aman untuk API: kunci hanya tampil tersamar."""
    data = load()
    view: dict = {}
    for field in KEY_FIELDS:
        value = data.get(field)
        if isinstance(value, str) and value.strip():
            view[field + "_set"] = True
            view[field + "_masked"] = _mask_secret(value)
        else:
            view[field + "_set"] = False
            view[field + "_masked"] = ""
    return view


def sanitize_text(text: str) -> str:
    """Pastikan tidak ada kunci API tersimpan yang muncul dalam teks galat."""
    if not text:
        return text
    cleaned = text
    data = load()
    for field in KEY_FIELDS:
        value = data.get(field)
        if isinstance(value, str) and len(value.strip()) >= 4:
            cleaned = cleaned.replace(value.strip(), "[KUNCI-TERSEMBUNYI]")
    return cleaned


def update(fields: dict) -> dict:
    """Terapkan perubahan kunci: string non-kosong menyimpan, string
    kosong menghapus, field yang tidak dikirim dibiarkan apa adanya."""
    data = load()
    for field in KEY_FIELDS:
        if field in fields:
            value = fields[field]
            if isinstance(value, str) and value.strip():
                data[field] = value.strip()
            else:
                data.pop(field, None)
    save(data)
    return masked_view()