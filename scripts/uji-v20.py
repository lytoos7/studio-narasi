#!/usr/bin/env python3
"""Skrip otomasi pengujian wajib Studio Narasi Indonesia v2.0 (Bagian 6 BRIEF-V20)."""

from __future__ import annotations

import base64
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GALERI = Path.home() / "workspace" / "agensi-galeri"
GALERI.mkdir(parents=True, exist_ok=True)

SCRIPT_3_SCENES = (
    "Tahukah kamu, Gunung Krakatau pernah meletus begitu dahsyat hingga "
    "suaranya terdengar sampai ke Australia, sejauh 3.000 kilometer.\n\n"
    "Letusan tahun 1883 itu menghancurkan sebagian besar pulau dan memicu "
    "tsunami setinggi 30 meter yang menyapu pesisir.\n\n"
    "Dari sisa letusan besar itu lahir gunung baru yang kini kita kenal "
    "sebagai Anak Krakatau."
)

# Pakai model Whisper base saat uji otomatis agar cepat kecuali sudah diatur.
os.environ.setdefault("SNI_WHISPER_MODEL", "base")


def ffprobe_info(path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    vstream = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    astream = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
    return {
        "duration": float(data["format"]["duration"]),
        "width": int(vstream.get("width", 0)),
        "height": int(vstream.get("height", 0)),
        "vcodec": vstream.get("codec_name", ""),
        "acodec": astream.get("codec_name", ""),
    }


def extract_frame(video: Path, timestamp: float, out_png: Path) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", f"{max(0.0, timestamp):.3f}",
            "-i", str(video), "-frames:v", "1", str(out_png),
        ],
        check=True,
        capture_output=True,
    )
    assert out_png.exists() and out_png.stat().st_size > 1000, f"Gagal ekstrak {out_png}"
    return out_png


def avg_rgb(img_path: Path) -> tuple[float, float, float]:
    im = Image.open(img_path).convert("RGB").resize((64, 64))
    px = list(im.getdata())
    n = len(px)
    return (
        sum(p[0] for p in px) / n,
        sum(p[1] for p in px) / n,
        sum(p[2] for p in px) / n,
    )


def rgb_distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def make_test_plate(
    path: Path,
    size: tuple[int, int],
    bg: tuple[int, int, int],
    accent: tuple[int, int, int],
    shape: str,
) -> Path:
    w, h = size
    im = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(im)
    for y in range(0, h, 4):
        shade = int(30 * (y / max(1, h)))
        col = tuple(max(0, min(255, c - shade)) for c in bg)
        draw.rectangle([0, y, w, y + 4], fill=col)
    if shape == "circle":
        draw.ellipse([w * 0.2, h * 0.25, w * 0.8, h * 0.55], fill=accent)
    elif shape == "triangle":
        draw.polygon([(w * 0.5, h * 0.2), (w * 0.15, h * 0.65), (w * 0.85, h * 0.65)], fill=accent)
    else:
        draw.rectangle([w * 0.18, h * 0.24, w * 0.82, h * 0.58], fill=accent)
    im.save(path, format="JPEG", quality=90)
    return path


def make_sample_pcm(duration: float = 1.6, rate: int = 24000, freq: float = 440.0) -> bytes:
    n = int(rate * duration)
    buf = bytearray()
    for i in range(n):
        val = int(12000 * math.sin(2 * math.pi * freq * i / rate))
        buf += struct.pack("<h", val)
    return bytes(buf)


def make_sample_mp3(tmp_dir: Path, duration: float = 1.6) -> bytes:
    mp3 = tmp_dir / "sample-mock.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"sine=frequency=520:duration={duration}",
            "-codec:a", "libmp3lame", "-q:a", "4", str(mp3),
        ],
        check=True,
        capture_output=True,
    )
    return mp3.read_bytes()


def poll_job(client: TestClient, job_id: str, timeout: float = 240.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200, res.text
        job = res.json()
        if job["status"] == "done":
            return job["result"]
        if job["status"] == "error":
            raise RuntimeError(f"Job {job_id} gagal: {job['error']}")
        time.sleep(0.4)
    raise TimeoutError(f"Job {job_id} melewati batas waktu.")


def mask_header_value(val: str | None) -> str:
    if not val:
        return ""
    return "••••" + val[-4:] if len(val) > 4 else "••••"


def start_mock_server(mp3_bytes: bytes, pcm_bytes: bytes, plate_jpegs: list[bytes]):
    captured: list[dict] = []
    plate_counter = {"n": 0}
    fail_mode = {"elevenlabs_401": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}
            entry = {
                "path": self.path,
                "headers": {
                    k.lower(): mask_header_value(v)
                    for k, v in self.headers.items()
                    if k.lower() in ("xi-api-key", "x-goog-api-key")
                },
                "json_keys": sorted(body.keys()),
                "body_sample": body,
            }
            captured.append(entry)

            if self.path.startswith("/v1/text-to-speech/"):
                if fail_mode["elevenlabs_401"]:
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"detail":"unauthorized"}')
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.end_headers()
                self.wfile.write(mp3_bytes)
                return

            if "gemini-2.5-flash-preview-tts:generateContent" in self.path:
                resp = {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "inlineData": {
                                            "mimeType": "audio/L16;rate=24000",
                                            "data": base64.b64encode(pcm_bytes).decode("ascii"),
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
                payload = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
                return

            if "gemini-2.5-flash:generateContent" in self.path:
                prompts = [
                    "Vertical 9:16 flat cinematic illustration of Krakatoa erupting across the sea, no text.",
                    "Vertical 9:16 flat cinematic illustration of a giant wave approaching coastal cliffs, no text.",
                    "Vertical 9:16 flat cinematic illustration of Anak Krakatau rising from calm mist, no text.",
                ]
                resp = {
                    "candidates": [
                        {"content": {"parts": [{"text": json.dumps(prompts)}]}}
                    ]
                }
                payload = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
                return

            if "gemini-2.5-flash-image:generateContent" in self.path:
                idx = plate_counter["n"] % len(plate_jpegs)
                plate_counter["n"] += 1
                resp = {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "inlineData": {
                                            "mimeType": "image/jpeg",
                                            "data": base64.b64encode(plate_jpegs[idx]).decode("ascii"),
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
                payload = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)
                return

            self.send_response(404)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", captured, fail_mode


def main() -> None:
    from app import main as app_main
    from app import settings_store

    client = TestClient(app_main.app)
    tmp = Path(tempfile.mkdtemp(prefix="sni-uji-v20-"))
    backup_settings = (
        settings_store.SETTINGS_PATH.read_bytes()
        if settings_store.SETTINGS_PATH.exists()
        else None
    )

    state: dict = {"nar1": None, "take1": None, "scenes1": None}
    results: list[tuple[str, bool, str]] = []

    def run_test(name: str, fn) -> None:
        print(f"\n=== {name} ===")
        try:
            detail = fn()
            results.append((name, True, detail or "OK"))
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"
            print(f"GAGAL {name}: {msg}")
            results.append((name, False, msg))

    try:
        # Siapkan 3 gambar uji kontras berbeda (1 lanskap, 1 persegi, 1 potret) untuk uji cover-crop.
        img1 = make_test_plate(tmp / "adegan1.jpg", (1600, 900), (140, 32, 24), (240, 175, 60), "circle")
        img2 = make_test_plate(tmp / "adegan2.jpg", (1080, 1080), (16, 72, 110), (110, 210, 235), "triangle")
        img3 = make_test_plate(tmp / "adegan3.jpg", (900, 1600), (22, 92, 54), (210, 235, 120), "rect")

        def uji_1() -> str:
            r = client.post(
                "/api/narrate",
                json={
                    "text": SCRIPT_3_SCENES,
                    "provider": "piper",
                    "voice": "piper-id-news",
                    "rate": 0,
                    "accuracy": "fast",
                    "subtitle_style": "karaoke",
                },
            )
            assert r.status_code == 200, r.text
            nar1 = poll_job(client, r.json()["job_id"])
            take1 = nar1["take_id"]
            scenes1 = nar1["scenes"]
            state["nar1"] = nar1
            state["take1"] = take1
            state["scenes1"] = scenes1

            assert len(scenes1) == 3, f"Harusnya 3 adegan, dapat {len(scenes1)}"
            ass1_text = (app_main.OUTPUTS / f"{take1}.ass").read_text(encoding="utf-8")
            assert "\\k" in ass1_text and "Style: Karaoke" in ass1_text, "Tag karaoke tidak ditemukan di ASS"

            with open(img1, "rb") as f1, open(img2, "rb") as f2, open(img3, "rb") as f3:
                r = client.post(
                    "/api/render",
                    data={
                        "take_id": take1,
                        "title": "Letusan Krakatau 1883",
                        "theme": "tinta",
                        "format": "9:16",
                        "mode": "sederhana",
                        "subtitle_style": "karaoke",
                    },
                    files=[
                        ("scene_images", ("adegan1.jpg", f1, "image/jpeg")),
                        ("scene_images", ("adegan2.jpg", f2, "image/jpeg")),
                        ("scene_images", ("adegan3.jpg", f3, "image/jpeg")),
                    ],
                )
            assert r.status_code == 200, r.text
            poll_job(client, r.json()["job_id"])
            vid1 = app_main.OUTPUTS / f"{take1}-video.mp4"
            info1 = ffprobe_info(vid1)
            assert (info1["width"], info1["height"]) == (1080, 1920), info1
            assert abs(info1["duration"] - nar1["duration"]) <= 0.35, (info1["duration"], nar1["duration"])

            f_a1 = extract_frame(vid1, scenes1[0]["start"] + scenes1[0]["duration"] * 0.5, GALERI / "v20-adegan1.png")
            f_a2 = extract_frame(vid1, scenes1[1]["start"] + scenes1[1]["duration"] * 0.5, GALERI / "v20-adegan2.png")
            f_a3 = extract_frame(vid1, scenes1[2]["start"] + scenes1[2]["duration"] * 0.5, GALERI / "v20-adegan3.png")
            f_xf = extract_frame(vid1, scenes1[1]["start"] + 0.25, GALERI / "v20-crossfade.png")

            c1, c2, c3 = avg_rgb(f_a1), avg_rgb(f_a2), avg_rgb(f_a3)
            d12 = rgb_distance(c1, c2)
            d23 = rgb_distance(c2, c3)
            d13 = rgb_distance(c1, c3)
            min_rgb_dist = 30.0
            assert d12 > min_rgb_dist and d23 > min_rgb_dist and d13 > min_rgb_dist, (
                f"Jarak warna RGB terlalu dekat: d12={d12:.1f}, d23={d23:.1f}, d13={d13:.1f}, "
                f"c1={c1}, c2={c2}, c3={c3}"
            )
            print(
                f"OK Uji 1: {info1}, durasi narasi={nar1['duration']}s, "
                f"jarak RGB (d12={d12:.1f}, d23={d23:.1f}, d13={d13:.1f})"
            )
            print(f"   Bingkai: {f_a1}, {f_a2}, {f_a3}, {f_xf}")
            return f"1080x1920, durasi={info1['duration']:.2f}s, dRGB=({d12:.1f}, {d23:.1f}, {d13:.1f})"

        def uji_2() -> str:
            take1 = state["take1"]
            scenes1 = state["scenes1"]
            assert take1 and scenes1, "Narasi Uji 1 belum tersedia."
            vid1 = app_main.OUTPUTS / f"{take1}-video.mp4"
            with open(img1, "rb") as f1, open(img2, "rb") as f2, open(img3, "rb") as f3:
                r = client.post(
                    "/api/render",
                    data={
                        "take_id": take1,
                        "title": "Letusan Krakatau 1883",
                        "theme": "tinta",
                        "format": "16:9",
                        "mode": "sederhana",
                        "subtitle_style": "karaoke",
                    },
                    files=[
                        ("scene_images", ("adegan1.jpg", f1, "image/jpeg")),
                        ("scene_images", ("adegan2.jpg", f2, "image/jpeg")),
                        ("scene_images", ("adegan3.jpg", f3, "image/jpeg")),
                    ],
                )
            assert r.status_code == 200, r.text
            poll_job(client, r.json()["job_id"])
            info2 = ffprobe_info(vid1)
            assert (info2["width"], info2["height"]) == (1920, 1080), info2
            f_169 = extract_frame(vid1, scenes1[1]["start"] + scenes1[1]["duration"] * 0.5, GALERI / "v20-16x9.png")
            print(f"OK Uji 2: {info2}, bingkai={f_169}")
            return f"1920x1080, durasi={info2['duration']:.2f}s"

        def uji_3() -> str:
            take1 = state["take1"]
            assert take1, "Narasi Uji 1 belum tersedia."
            vid1 = app_main.OUTPUTS / f"{take1}-video.mp4"
            r = client.post(
                "/api/render",
                data={
                    "take_id": take1,
                    "title": "Regresi Tema Gradasi",
                    "theme": "laut",
                    "format": "9:16",
                    "mode": "sederhana",
                    "subtitle_style": "klasik",
                },
            )
            assert r.status_code == 200, r.text
            poll_job(client, r.json()["job_id"])
            info3 = ffprobe_info(vid1)
            assert (info3["width"], info3["height"]) == (1080, 1920), info3
            ass3_text = (app_main.OUTPUTS / f"{take1}-9x16.ass").read_text(encoding="utf-8")
            assert "Style: Narasi" in ass3_text and "\\k" not in ass3_text, "Regresi klasik masih mengandung tag \\k"
            print(f"OK Uji 3: {info3}, ASS klasik terverifikasi tanpa tag karaoke")
            return f"1080x1920, durasi={info3['duration']:.2f}s, ASS klasik bersih"

        def uji_4() -> str:
            nar1 = state["nar1"]
            take1 = state["take1"]
            scenes1 = state["scenes1"]
            assert nar1 and take1 and scenes1, "Narasi Uji 1 belum tersedia."
            vid1 = app_main.OUTPUTS / f"{take1}-video.mp4"

            with open(img1, "rb") as f1, open(img2, "rb") as f2, open(img3, "rb") as f3:
                r = client.post(
                    "/api/render",
                    data={
                        "take_id": take1,
                        "title": "Letusan Terdahsyat Krakatau",
                        "format": "9:16",
                        "mode": "produksi",
                        "subtitle_style": "karaoke",
                        "channel_name": "LYTOOS",
                        "debate_question": "Menurutmu, apakah bencana alam bisa diprediksi lebih cepat?",
                        "chips": "true",
                        "plate_source": "upload",
                    },
                    files=[
                        ("scene_images", ("adegan1.jpg", f1, "image/jpeg")),
                        ("scene_images", ("adegan2.jpg", f2, "image/jpeg")),
                        ("scene_images", ("adegan3.jpg", f3, "image/jpeg")),
                    ],
                )
            assert r.status_code == 200, r.text
            poll_job(client, r.json()["job_id"])
            info4 = ffprobe_info(vid1)
            assert (info4["width"], info4["height"]) == (1080, 1920), info4
            assert info4["duration"] >= nar1["duration"] + 2.5, f"Kartu debat 3 detik tidak masuk durasi: {info4}"

            f_hook = extract_frame(vid1, min(0.8, scenes1[0]["duration"] * 0.35), GALERI / "v20-produksi-hook.png")
            f_chip = extract_frame(vid1, scenes1[1]["start"] + scenes1[1]["duration"] * 0.52, GALERI / "v20-produksi-chip.png")
            f_debat = extract_frame(vid1, info4["duration"] - 1.2, GALERI / "v20-produksi-debat.png")
            print(f"OK Uji 4 (9:16): {info4}")
            print(f"   Bingkai: {f_hook}, {f_chip}, {f_debat}")

            with open(img1, "rb") as f1, open(img2, "rb") as f2, open(img3, "rb") as f3:
                r = client.post(
                    "/api/render",
                    data={
                        "take_id": take1,
                        "title": "Letusan Terdahsyat Krakatau",
                        "format": "16:9",
                        "mode": "produksi",
                        "subtitle_style": "karaoke",
                        "channel_name": "LYTOOS",
                        "debate_question": "Menurutmu, apakah bencana alam bisa diprediksi lebih cepat?",
                        "chips": "true",
                        "plate_source": "upload",
                    },
                    files=[
                        ("scene_images", ("adegan1.jpg", f1, "image/jpeg")),
                        ("scene_images", ("adegan2.jpg", f2, "image/jpeg")),
                        ("scene_images", ("adegan3.jpg", f3, "image/jpeg")),
                    ],
                )
            assert r.status_code == 200, r.text
            poll_job(client, r.json()["job_id"])
            info4w = ffprobe_info(vid1)
            assert (info4w["width"], info4w["height"]) == (1920, 1080), info4w
            f_p169 = extract_frame(vid1, scenes1[1]["start"] + scenes1[1]["duration"] * 0.52, GALERI / "v20-produksi-16x9.png")
            print(f"OK Uji 4 (16:9): {info4w}, bingkai={f_p169}")
            return f"9:16 ({info4['duration']:.2f}s) dan 16:9 ({info4w['duration']:.2f}s)"

        def uji_5() -> str:
            mp3_sample = make_sample_mp3(tmp, duration=1.6)
            pcm_sample = make_sample_pcm(duration=1.6, rate=24000)
            plate_bytes = [img1.read_bytes(), img2.read_bytes(), img3.read_bytes()]
            mock_srv, mock_url, captured, fail_mode = start_mock_server(mp3_sample, pcm_sample, plate_bytes)
            os.environ["SNI_ELEVENLABS_BASE_URL"] = mock_url
            os.environ["SNI_GEMINI_BASE_URL"] = mock_url

            try:
                dummy_el_key = "el_test_secret_9876"
                dummy_gm_key = "AIza_test_secret_4321"
                r = client.post(
                    "/api/settings",
                    json={"elevenlabs_api_key": dummy_el_key, "gemini_api_key": dummy_gm_key},
                )
                assert r.status_code == 200, r.text
                masked = r.json()
                assert masked["elevenlabs_api_key_set"] and masked["elevenlabs_api_key_masked"] == "••••9876", masked
                assert masked["gemini_api_key_set"] and masked["gemini_api_key_masked"] == "••••4321", masked
                assert dummy_el_key not in json.dumps(masked) and dummy_gm_key not in json.dumps(masked)

                # 5a. Narasi ElevenLabs (3 adegan)
                r = client.post(
                    "/api/narrate",
                    json={
                        "text": SCRIPT_3_SCENES,
                        "provider": "elevenlabs",
                        "voice": "21m00Tcm4TlvDq8ikWAM",
                        "custom_voice": "customVoiceMock99",
                        "rate": 0,
                        "accuracy": "fast",
                        "subtitle_style": "karaoke",
                    },
                )
                assert r.status_code == 200, r.text
                nar_el = poll_job(client, r.json()["job_id"])
                assert nar_el["duration"] >= 4.0, nar_el

                # 5b. Narasi Gemini TTS (3 adegan) + gaya
                r = client.post(
                    "/api/narrate",
                    json={
                        "text": SCRIPT_3_SCENES,
                        "provider": "gemini",
                        "voice": "Charon",
                        "style": "Baca tenang dan berwibawa",
                        "rate": 0,
                        "accuracy": "fast",
                        "subtitle_style": "karaoke",
                    },
                )
                assert r.status_code == 200, r.text
                nar_gm = poll_job(client, r.json()["job_id"])
                assert nar_gm["duration"] >= 4.0, nar_gm

                # 5c. Mode Produksi dengan plat dari server tiruan Gemini
                r = client.post(
                    "/api/render",
                    data={
                        "take_id": nar_gm["take_id"],
                        "title": "Plat Gemini Tiruan",
                        "format": "9:16",
                        "mode": "produksi",
                        "subtitle_style": "karaoke",
                        "channel_name": "LYTOOS",
                        "debate_question": "Apakah sejarah bisa terulang?",
                        "chips": "true",
                        "plate_source": "gemini",
                    },
                )
                assert r.status_code == 200, r.text
                poll_job(client, r.json()["job_id"])
                vid_gm = app_main.OUTPUTS / f"{nar_gm['take_id']}-video.mp4"
                info_gm = ffprobe_info(vid_gm)
                assert (info_gm["width"], info_gm["height"]) == (1080, 1920), info_gm
                plates_dir = app_main.OUTPUTS / f"{nar_gm['take_id']}-plates"
                assert len(list(plates_dir.glob("plat-*"))) == 3, "3 plat Gemini harus tersimpan di folder pekerjaan"

                # 5d. Uji kegagalan HTTP 401 tidak pernah membocorkan kunci
                fail_mode["elevenlabs_401"] = True
                r = client.post(
                    "/api/narrate",
                    json={"text": "Satu kalimat uji gagal.", "provider": "elevenlabs", "voice": "21m00Tcm4TlvDq8ikWAM"},
                )
                job_err_id = r.json()["job_id"]
                st = {}
                for _ in range(40):
                    st = client.get(f"/api/jobs/{job_err_id}").json()
                    if st["status"] in ("done", "error"):
                        break
                    time.sleep(0.2)
                assert st.get("status") == "error" and "HTTP 401" in st.get("error", ""), st
                assert dummy_el_key not in st.get("error", ""), "KUNCI BOCOR DI PESAN GALAT!"

                print(
                    f"OK Uji 5: ElevenLabs durasi={nar_el['duration']}s, "
                    f"Gemini TTS durasi={nar_gm['duration']}s, Video Produksi Plat Gemini={info_gm}"
                )
                print("   Ringkasan permintaan tertangkap (kunci tersamar):")
                seen_paths = set()
                for req in captured:
                    if req["path"] in seen_paths:
                        continue
                    seen_paths.add(req["path"])
                    print(f"   - POST {req['path']} | headers={req['headers']} | json_keys={req['json_keys']}")
                print(
                    "   CATATAN WAJIB: Panggilan awan asli TIDAK terverifikasi "
                    "karena tidak ada kunci API asli di lingkungan ini."
                )
                return f"ElevenLabs={nar_el['duration']}s, GeminiTTS={nar_gm['duration']}s, 3 plat mock OK"
            finally:
                mock_srv.shutdown()
                os.environ.pop("SNI_ELEVENLABS_BASE_URL", None)
                os.environ.pop("SNI_GEMINI_BASE_URL", None)

        def uji_6() -> str:
            chk = subprocess.run(["git", "check-ignore", "settings.json"], cwd=ROOT, capture_output=True, text=True)
            assert chk.returncode == 0, "settings.json belum masuk .gitignore!"

            for bat_name in ("cek-sistem.bat", "run.bat"):
                bat_path = ROOT / bat_name
                if bat_path.exists():
                    raw_bat = bat_path.read_bytes()
                    assert b"\r\n" in raw_bat and b"\n" not in raw_bat.replace(b"\r\n", b""), (
                        f"{bat_name} bukan CRLF murni!"
                    )

            for rel in ("app/static/index.html", "README.md"):
                p = ROOT / rel
                if p.exists():
                    assert "\u2014" not in p.read_text(encoding="utf-8"), f"Ditemukan em dash di {rel}!"

            print("OK Uji 6: settings.json terabaikan git, berkas .bat CRLF murni, nol em dash di UI & README.")
            return "gitignore, CRLF .bat, dan nol em dash terverifikasi"

        run_test("UJI 1: Piper + 3 gambar adegan + Karaoke (9:16)", uji_1)
        run_test("UJI 2: Sama bentuknya di 16:9 (1920x1080)", uji_2)
        run_test("UJI 3: Regresi tanpa gambar (tema gradasi) + gaya Klasik", uji_3)
        run_test("UJI 4: Mode Produksi (9:16 dan 16:9)", uji_4)
        run_test("UJI 5: Server tiruan lokal (ElevenLabs, Gemini TTS, Plat Gemini)", uji_5)
        run_test("UJI 6: Audit gitignore, CRLF, batch safety, dan nol em dash", uji_6)
    finally:
        if backup_settings is not None:
            settings_store.SETTINGS_PATH.write_bytes(backup_settings)
        else:
            settings_store.SETTINGS_PATH.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n============================================================")
    print(" RINGKASAN HASIL UJI WAJIB v2.0")
    print("============================================================")
    failed = 0
    for name, ok, detail in results:
        status = "LULUS" if ok else "GAGAL"
        if not ok:
            failed += 1
        print(f"[{status}] {name} -> {detail}")
    print("============================================================")
    print(f"Total: {len(results) - failed}/{len(results)} lulus, {failed} gagal.")
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()