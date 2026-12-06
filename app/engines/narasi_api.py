"""Mesin suara dan gambar dari API eksternal (kunci milik pengguna sendiri).

Dua penyedia suara berbayar yang kuncinya diisi pengguna di pengaturan:

- ElevenLabs: text-to-speech per adegan, keluaran MP3.
- Google AI Studio (Gemini TTS): text-to-speech per adegan, keluaran
  PCM 24 kHz 16-bit mono yang dibungkus menjadi WAV di sini.

Gemini juga dipakai mode produksi untuk dua hal lain dengan kunci yang
sama: menulis ulang teks adegan menjadi prompt ilustrasi sinematik
(gemini-2.5-flash) dan membuat plat gambar tiap adegan
(gemini-2.5-flash-image).

Kunci API tidak pernah ditulis ke log, pesan galat, atau berkas selain
settings.json lokal. Untuk pengujian tersedia penimpaan alamat dasar
lewat variabel lingkungan SNI_ELEVENLABS_BASE_URL dan
SNI_GEMINI_BASE_URL (pengait pengujian, bukan untuk pemakaian normal).
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from .narasi import _concat_entry, _split_chunks, probe_duration

DEFAULT_ELEVENLABS_BASE = "https://api.elevenlabs.io"
DEFAULT_GEMINI_BASE = "https://generativelanguage.googleapis.com"

GEMINI_TTS_MODEL = "gemini-2.5-flash-preview-tts"
GEMINI_TEXT_MODEL = "gemini-2.5-flash"
GEMINI_IMAGE_MODEL = "gemini-2.5-flash-image"

# Suara ElevenLabs pilihan untuk narasi (ID publik yang umum dikenal).
ELEVENLABS_VOICES = [
    {"id": "21m00Tcm4TlvDq8ikWAM", "label": "Rachel (ElevenLabs)"},
    {"id": "pNInz6obpgDQGcFmaJgB", "label": "Adam (ElevenLabs)"},
    {"id": "EXAVITQu4vr4xnSDxMaL", "label": "Bella (ElevenLabs)"},
    {"id": "ErXwobaYiN019PkySvjV", "label": "Antoni (ElevenLabs)"},
]

# Suara bawaan Gemini TTS yang cocok untuk narasi.
GEMINI_VOICES = [
    {"id": "Charon", "label": "Charon (Google AI Studio)"},
    {"id": "Kore", "label": "Kore (Google AI Studio)"},
    {"id": "Puck", "label": "Puck (Google AI Studio)"},
    {"id": "Aoede", "label": "Aoede (Google AI Studio)"},
    {"id": "Enceladus", "label": "Enceladus (Google AI Studio)"},
    {"id": "Zephyr", "label": "Zephyr (Google AI Studio)"},
]


def _elevenlabs_base() -> str:
    return os.environ.get("SNI_ELEVENLABS_BASE_URL", DEFAULT_ELEVENLABS_BASE).rstrip("/")


def _gemini_base() -> str:
    return os.environ.get("SNI_GEMINI_BASE_URL", DEFAULT_GEMINI_BASE).rstrip("/")


def voice_providers(piper_voices: list[dict]) -> list[dict]:
    """Struktur penyedia suara untuk /api/voice-providers dan UI."""
    return [
        {
            "id": "piper",
            "label": "Piper lokal (gratis)",
            "label_en": "Local Piper (free)",
            "needs_key": False,
            "custom_voice": False,
            "style_field": False,
            "voices": piper_voices,
        },
        {
            "id": "elevenlabs",
            "label": "ElevenLabs (kunci API sendiri)",
            "label_en": "ElevenLabs (your own API key)",
            "needs_key": True,
            "custom_voice": True,
            "style_field": False,
            "voices": ELEVENLABS_VOICES,
        },
        {
            "id": "gemini",
            "label": "Google AI Studio (kunci API sendiri)",
            "label_en": "Google AI Studio (your own API key)",
            "needs_key": True,
            "custom_voice": False,
            "style_field": True,
            "voices": GEMINI_VOICES,
        },
    ]


def _http_post(
    url: str,
    headers: dict,
    payload: dict | None,
    provider_label: str,
    timeout: int = 180,
) -> bytes:
    """POST JSON dan kembalikan badan respons mentah.

    Galat HTTP menjadi RuntimeError dwibahasa yang menyebut status saja;
    kunci dan tajuk tidak pernah disertakan.
    """
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"{provider_label} menolak permintaan (HTTP {exc.code}). Periksa kunci API, "
            f"kuota, dan batas pemakaian Anda. / {provider_label} rejected the request "
            f"(HTTP {exc.code}). Check your API key, quota, and usage limits."
        ) from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError(
            f"Tidak dapat menghubungi {provider_label}. Periksa koneksi internet, "
            f"lalu coba lagi. / Could not reach {provider_label}. Check your "
            f"internet connection, then try again."
        ) from None


def _to_wav(src: Path, out_wav: Path) -> Path:
    """Seragamkan audio adegan menjadi WAV 44,1 kHz mono 16-bit."""
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-ar", "44100", "-ac", "1",
         "-c:a", "pcm_s16le", str(out_wav)],
        check=True, capture_output=True,
    )
    return out_wav


def _elevenlabs_scene(
    text: str, voice_id: str, api_key: str, rate_percent: int, workdir: Path, tag: str
) -> Path:
    voice_settings: dict = {"stability": 0.5, "similarity_boost": 0.75}
    if rate_percent != 0:
        voice_settings["speed"] = max(0.7, min(1.2, 1.0 + rate_percent / 100.0))
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": voice_settings,
    }
    safe_voice = urllib.parse.quote(voice_id.strip(), safe="")
    audio = _http_post(
        f"{_elevenlabs_base()}/v1/text-to-speech/{safe_voice}",
        {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        payload,
        provider_label="ElevenLabs",
    )
    if not audio:
        raise RuntimeError(
            "ElevenLabs mengembalikan audio kosong. / ElevenLabs returned empty audio."
        )
    mp3 = workdir / f"{tag}.mp3"
    mp3.write_bytes(audio)
    return _to_wav(mp3, workdir / f"{tag}.wav")


def _gemini_scene(
    text: str, voice_name: str, api_key: str, style: str, workdir: Path, tag: str
) -> Path:
    spoken = f"{style.strip()}: {text}" if style and style.strip() else text
    payload = {
        "contents": [{"parts": [{"text": spoken}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}
            },
        },
    }
    raw = _http_post(
        f"{_gemini_base()}/v1beta/models/{GEMINI_TTS_MODEL}:generateContent",
        {"x-goog-api-key": api_key, "Content-Type": "application/json"},
        payload,
        provider_label="Google AI Studio",
    )
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise RuntimeError(
            "Respons Google AI Studio tidak valid. / Invalid response from Google AI Studio."
        ) from None
    pcm_b64 = None
    rate = 24000
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData")
            if inline and inline.get("data"):
                pcm_b64 = inline["data"]
                m = re.search(r"rate=(\d+)", inline.get("mimeType", ""))
                if m:
                    rate = int(m.group(1))
                break
        if pcm_b64:
            break
    if not pcm_b64:
        raise RuntimeError(
            "Google AI Studio tidak mengembalikan audio. Coba lagi, atau periksa "
            "kuota Anda. / Google AI Studio returned no audio. Try again, or check "
            "your quota."
        )
    pcm = base64.b64decode(pcm_b64)
    raw_wav = workdir / f"{tag}-pcm.wav"
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return _to_wav(raw_wav, workdir / f"{tag}.wav")


def _merge_chunk_wavs(wavs: list[Path], workdir: Path, tag: str) -> Path:
    """Gabung WAV potongan-potongan satu adegan menjadi satu WAV adegan."""
    merged = workdir / f"{tag}.wav"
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


def synthesize_scenes_api(
    provider: str,
    scenes: list[str],
    voice_id: str,
    api_key: str,
    rate_percent: int,
    style: str,
    workdir: Path,
    progress=None,
) -> list[dict]:
    """Sintesis tiap adegan lewat penyedia eksternal; bentuk hasil sama
    dengan synthesize_scenes milik Piper (index, text, wav, start, duration).

    Adegan panjang dipecah dulu menjadi potongan aman di batas kalimat
    (batas yang sama seperti Piper, sekitar 700 karakter) agar penyedia
    eksternal tidak menolak atau kehabisan waktu pada satu permintaan
    raksasa; audio potongan lalu digabung kembali menjadi satu WAV
    per adegan."""
    if not api_key:
        name = "ElevenLabs" if provider == "elevenlabs" else "Google AI Studio"
        raise RuntimeError(
            f"Kunci API {name} belum diisi. Isi dan simpan dulu di bagian suara. / "
            f"The {name} API key is not set. Enter and save it in the voice section first."
        )
    if progress is not None:
        progress("narrating")
    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        tag = f"adegan-{i:02d}"
        chunks = _split_chunks(scene) or [scene]
        chunk_wavs: list[Path] = []
        for j, chunk in enumerate(chunks):
            chunk_tag = f"{tag}-{j:03d}" if len(chunks) > 1 else tag
            if provider == "elevenlabs":
                chunk_wavs.append(
                    _elevenlabs_scene(
                        chunk, voice_id, api_key, rate_percent, workdir, chunk_tag
                    )
                )
            elif provider == "gemini":
                chunk_wavs.append(
                    _gemini_scene(chunk, voice_id, api_key, style, workdir, chunk_tag)
                )
            else:
                raise ValueError("Penyedia tidak dikenal. / Unknown provider.")
        wav = (
            _merge_chunk_wavs(chunk_wavs, workdir, tag)
            if len(chunk_wavs) > 1
            else chunk_wavs[0]
        )
        duration = probe_duration(wav)
        results.append(
            {"index": i, "text": scene, "wav": wav, "start": cursor, "duration": duration}
        )
        cursor += duration
    return results


# ---------------------------------------------------------------------------
# Mode produksi: prompt plat dan plat gambar dari Gemini (kunci pengguna).
# ---------------------------------------------------------------------------

STYLE_SUFFIX = (
    "Style: flat cinematic illustration, adult proportions, rich muted "
    "colours, dramatic soft light, detailed environment, no text, no "
    "words, no letters, no watermark."
)


def template_plate_prompt(scene_text: str, fmt: str) -> str:
    """Prompt plat cadangan dari teks adegan, tanpa panggilan API."""
    orientation = (
        "Vertical composition, 9:16 portrait orientation."
        if fmt == "9:16"
        else "Wide composition, 16:9 landscape orientation."
    )
    clean = " ".join(scene_text.split())[:300]
    return f"{orientation} A cinematic scene illustrating this narration: \"{clean}\" {STYLE_SUFFIX}"


def _gemini_text(prompt: str, api_key: str, json_mode: bool = False) -> str:
    payload: dict = {"contents": [{"parts": [{"text": prompt}]}]}
    if json_mode:
        payload["generationConfig"] = {"responseMimeType": "application/json"}
    raw = _http_post(
        f"{_gemini_base()}/v1beta/models/{GEMINI_TEXT_MODEL}:generateContent",
        {"x-goog-api-key": api_key, "Content-Type": "application/json"},
        payload,
        provider_label="Google AI Studio",
    )
    data = json.loads(raw.decode("utf-8"))
    texts: list[str] = []
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            if part.get("text"):
                texts.append(part["text"])
    return "\n".join(texts).strip()


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def rewrite_plate_prompts(scenes: list[str], api_key: str, fmt: str) -> list[str]:
    """Satu panggilan Gemini Flash menulis ulang semua adegan menjadi
    prompt ilustrasi sinematik yang konsisten. Gagal berarti pengecualian;
    pemanggil memakai prompt templat sebagai cadangan."""
    orientation = "vertical 9:16 portrait" if fmt == "9:16" else "wide 16:9 landscape"
    joined = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(scenes))
    instruction = (
        "Rewrite each numbered narration scene below into ONE English image "
        "generation prompt for a flat cinematic illustration. Keep one "
        "consistent visual style across all prompts and end every prompt "
        f"with this exact suffix: \"{STYLE_SUFFIX}\" Every illustration is "
        f"a {orientation} composition, shows adult-proportioned characters "
        "when people appear, and contains no text. Answer with a JSON array "
        "of strings only, one prompt per scene, in order.\n\n" + joined
    )
    text = _strip_json_fences(_gemini_text(instruction, api_key, json_mode=True))
    parsed = json.loads(text)
    if isinstance(parsed, dict) and isinstance(parsed.get("prompts"), list):
        prompts = parsed["prompts"]
    else:
        prompts = parsed
    if (
        not isinstance(prompts, list)
        or len(prompts) != len(scenes)
        or not all(isinstance(p, str) and p.strip() for p in prompts)
    ):
        raise RuntimeError("Bentuk jawaban prompt Gemini tidak sesuai.")
    return [p.strip() for p in prompts]


def generate_plate(prompt: str, api_key: str, fmt: str, out_dir: Path, index: int) -> Path:
    """Buat satu plat gambar adegan dengan model gambar Gemini."""
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = "9:16" if fmt == "9:16" else "16:9"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect},
        },
    }
    raw = _http_post(
        f"{_gemini_base()}/v1beta/models/{GEMINI_IMAGE_MODEL}:generateContent",
        {"x-goog-api-key": api_key, "Content-Type": "application/json"},
        payload,
        provider_label="Google AI Studio",
        timeout=300,
    )
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise RuntimeError(
            "Respons gambar Google AI Studio tidak valid. / "
            "Invalid image response from Google AI Studio."
        ) from None
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData")
            if inline and inline.get("data"):
                mime = inline.get("mimeType", "image/png")
                suffix = ".jpg" if "jpeg" in mime or "jpg" in mime else ".png"
                out = out_dir / f"plat-{index:02d}{suffix}"
                out.write_bytes(base64.b64decode(inline["data"]))
                return out
    raise RuntimeError(
        "Google AI Studio tidak mengembalikan gambar plat. Coba lagi, atau "
        "periksa kuota Anda. / Google AI Studio returned no plate image. "
        "Try again, or check your quota."
    )