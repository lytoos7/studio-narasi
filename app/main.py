"""Server Studio Narasi.

Satu proses FastAPI melayani UI web dan tiga tahap kerja:
narasi (Piper lokal, ElevenLabs, atau Google AI Studio), subtitle
(Faster-Whisper), dan render (FFmpeg lokal). Setiap tahap berjalan
sebagai pekerjaan latar dengan status di /api/jobs/<id>.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import settings_store
from .engines import narasi as narasi_engine
from .engines import narasi_api as api_engine
from .engines import produksi as produksi_engine
from .engines import render as render_engine
from .engines import subtitle as subtitle_engine

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
STATIC = Path(__file__).resolve().parent / "static"
OUTPUTS.mkdir(exist_ok=True)

app = FastAPI(title="Studio Narasi", version="2.0.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

_jobs: dict[str, dict] = {}

# Kunci pekerjaan global: hanya satu pekerjaan narasi/render berjalan
# pada satu waktu, sesuai janji dokumentasi "jobs run one at a time".
_job_lock = threading.Lock()


def _check_origin(request: Request) -> None:
    """Tolak POST yang membawa header Origin dari situs lain.

    Permintaan tanpa header Origin (curl, agen lokal, klien uji) tetap
    diizinkan; yang ditolak hanya Origin yang host-nya berbeda dari
    host server ini, untuk mencegah pemicuan lintas situs dari browser.
    """
    origin = request.headers.get("origin")
    if not origin:
        return
    host = request.headers.get("host", "")
    if host and origin.rstrip("/").lower().endswith("://" + host.lower()):
        return
    raise HTTPException(403, "Origin tidak diizinkan. / Origin not allowed.")


def _new_job(kind: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    _jobs[job_id] = {
        "kind": kind,
        "status": "queued",
        "step": "",
        "result": None,
        "error": None,
    }
    return job_id


def _run_job(job_id: str, fn) -> None:
    job = _jobs[job_id]
    job["status"] = "running"
    try:
        job["result"] = fn(job)
        job["status"] = "done"
    except Exception as exc:
        job["status"] = "error"
        job["error"] = settings_store.sanitize_text(str(exc))


def _claim_job_slot() -> None:
    """Ambil kunci pekerjaan global di awal alur permintaan.

    Dipanggil SEBELUM berkas apa pun ditulis ke outputs/ dan SEBELUM
    entri pekerjaan dibuat, jadi penolakan 409 tidak meninggalkan
    berkas yatim maupun entri _jobs yatim. Bila kunci berhasil diambil,
    kepemilikannya berpindah ke benang pekerjaan lewat _start_job;
    jalur keluar lain wajib melepasnya kembali.
    """
    if not _job_lock.acquire(blocking=False):
        raise HTTPException(
            409,
            "Masih ada pekerjaan yang berjalan. Tunggu sampai selesai, "
            "lalu coba lagi. / Another job is still running. Wait for "
            "it to finish, then try again.",
        )


def _start_job(job_id: str, fn) -> None:
    """Mulai pekerjaan latar; kunci pekerjaan global harus sudah dipegang
    pemanggil lewat _claim_job_slot dan dilepas benang ini saat selesai."""

    def runner() -> None:
        try:
            _run_job(job_id, fn)
        finally:
            _job_lock.release()

    threading.Thread(target=runner, daemon=True).start()


class NarrateRequest(BaseModel):
    text: str
    # Penyedia suara: piper (lokal, bawaan), elevenlabs, atau gemini.
    provider: str = "piper"
    voice: str = "piper-id-news"
    custom_voice: str = ""
    style: str = ""
    rate: int = 0
    # Tingkat ketepatan subtitle: fast (base), balanced (small), best (medium).
    accuracy: str = "balanced"
    # Gaya subtitle terbakar: karaoke (bawaan) atau klasik.
    subtitle_style: str = "karaoke"


class SettingsRequest(BaseModel):
    elevenlabs_api_key: str | None = None
    gemini_api_key: str | None = None


@app.get("/api/health")
def health():
    return {"ok": True, "version": "2.0.0"}


@app.get("/api/voices")
def voices():
    return {"voices": narasi_engine.VOICES}


@app.get("/api/voice-providers")
def voice_providers():
    return {"providers": api_engine.voice_providers(narasi_engine.VOICES)}


@app.get("/api/settings")
def get_settings():
    return settings_store.masked_view()


@app.post("/api/settings")
def post_settings(req: SettingsRequest, request: Request):
    _check_origin(request)
    return settings_store.update(req.model_dump(exclude_unset=True))


@app.get("/api/themes")
def themes():
    return {
        "themes": [
            {"id": key, "label": value["label"]}
            for key, value in render_engine.THEMES.items()
        ]
    }


@app.post("/api/narrate")
def narrate(req: NarrateRequest, request: Request):
    _check_origin(request)
    if req.accuracy not in subtitle_engine.ACCURACY_LEVELS:
        raise HTTPException(
            400,
            "Tingkat ketepatan tidak dikenal. Pilih fast, balanced, atau best. / "
            "Unknown accuracy level. Choose fast, balanced, or best.",
        )
    if req.provider not in ("piper", "elevenlabs", "gemini"):
        raise HTTPException(
            400,
            "Penyedia suara tidak dikenal. / Unknown voice provider.",
        )
    if req.subtitle_style not in subtitle_engine.SUBTITLE_STYLES:
        raise HTTPException(
            400,
            "Gaya subtitle tidak dikenal. Pilih karaoke atau klasik. / "
            "Unknown subtitle style. Choose karaoke or klasik.",
        )
    # Kunci diambil sebelum entri pekerjaan dibuat: penolakan 409 di
    # sini tidak meninggalkan entri _jobs yatim.
    _claim_job_slot()
    try:
        job_id = _new_job("narasi")
    except BaseException:
        _job_lock.release()
        raise
    take_id = job_id

    def work(job):
        scenes = narasi_engine.split_scenes(req.text)
        if not scenes:
            raise ValueError("Naskah kosong. / The script is empty.")
        if len(req.text) > narasi_engine.MAX_CHARS:
            raise ValueError(
                f"Naskah terlalu panjang (maksimum {narasi_engine.MAX_CHARS} karakter). / "
                f"The script is too long (maximum {narasi_engine.MAX_CHARS} characters)."
            )
        job["step"] = "narrating"
        workdir = OUTPUTS / f"{take_id}-parts"
        progress = lambda step: job.__setitem__("step", step)  # noqa: E731
        if req.provider == "piper":
            scene_results = narasi_engine.synthesize_scenes(
                scenes, req.voice, req.rate, workdir, progress=progress
            )
            language: str | None = narasi_engine.voice_language(req.voice)
        else:
            api_key = settings_store.get_key(req.provider)
            voice_id = req.voice
            if req.provider == "elevenlabs" and req.custom_voice.strip():
                voice_id = req.custom_voice.strip()
            scene_results = api_engine.synthesize_scenes_api(
                req.provider,
                scenes,
                voice_id,
                api_key or "",
                req.rate,
                req.style,
                workdir,
                progress=progress,
            )
            language = None

        mp3 = OUTPUTS / f"{take_id}.mp3"
        merged_scenes = narasi_engine.concat_scenes_to_mp3(
            scene_results, mp3, workdir
        )
        duration = narasi_engine.probe_duration(mp3)
        scenes_meta = [
            {
                "index": s["index"],
                "start": round(s["start"], 3),
                "duration": round(s["duration"], 3),
                "text": s["text"],
            }
            for s in merged_scenes
        ]
        (OUTPUTS / f"{take_id}.scenes.json").write_text(
            json.dumps(
                {"scenes": scenes_meta, "provider": req.provider, "voice": req.voice},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        job["step"] = "subtitling"
        cues = subtitle_engine.build_cues(
            mp3,
            language=language,
            model_size=subtitle_engine.ACCURACY_LEVELS[req.accuracy],
        )
        subtitle_engine.write_srt(cues, OUTPUTS / f"{take_id}.srt")
        subtitle_engine.write_ass(
            cues, OUTPUTS / f"{take_id}.ass", style=req.subtitle_style
        )
        (OUTPUTS / f"{take_id}.cues.json").write_text(
            json.dumps(
                {"cues": cues, "subtitle_style": req.subtitle_style},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return {
            "take_id": take_id,
            "audio_url": f"/files/{take_id}.mp3",
            "srt_url": f"/files/{take_id}.srt",
            "duration": round(duration, 2),
            "cues": cues,
            "scenes": scenes_meta,
        }

    _start_job(job_id, work)
    return {"job_id": job_id}


def _compute_hook_schedule(
    hook_words: list[str], cues: list[dict], scene0_end: float
) -> tuple[list[float], float]:
    """Hitung cap waktu kata hook di dalam adegan pertama agar selalu valid."""
    safe_scene0 = max(1.0, float(scene0_end))
    flat_words = [
        w
        for cue in cues
        for w in (cue.get("words") or [])
        if w.get("s") is not None and float(w["s"]) < max(0.4, safe_scene0 - 0.35)
    ]
    starts = [float(w["s"]) for w in flat_words[: len(hook_words)]]
    if len(starts) < len(hook_words):
        if starts:
            base = starts[-1]
            rem = len(hook_words) - len(starts)
            avail = max(0.3, (safe_scene0 - 0.35) - base)
            step = min(0.28, avail / (rem + 1))
            starts += [base + step * (k + 1) for k in range(rem)]
        else:
            step = min(0.28, max(0.12, (safe_scene0 - 0.45) / max(1, len(hook_words))))
            starts = [0.08 + step * k for k in range(len(hook_words))]
    last_start = starts[-1] if starts else 0.1
    hook_end = min(safe_scene0, max(last_start + 0.65, last_start + 1.8))
    return starts, max(0.8, hook_end)


@app.post("/api/render")
async def render(
    request: Request,
    take_id: str = Form(...),
    title: str = Form(""),
    theme: str = Form("tinta"),
    format: str = Form("9:16"),
    mode: str = Form("sederhana"),
    subtitle_style: str = Form(""),
    channel_name: str = Form(""),
    debate_question: str = Form(""),
    chips: str = Form("false"),
    plate_source: str = Form("upload"),
    bg_image: UploadFile | None = File(None),
    scene_images: list[UploadFile] | None = File(None),
    music: UploadFile | None = File(None),
):
    _check_origin(request)
    # Kunci pekerjaan diambil paling awal, sebelum validasi dan sebelum
    # berkas apa pun ditulis ke outputs/: penolakan 409 tidak menyentuh
    # berkas dan tidak membuat entri _jobs yatim. Bila alur di
    # _render_locked gagal di titik mana pun, kunci dilepas di sini;
    # bila berhasil, kepemilikan kunci berpindah ke benang pekerjaan.
    _claim_job_slot()
    try:
        return await _render_locked(
            take_id=take_id,
            title=title,
            theme=theme,
            format=format,
            mode=mode,
            subtitle_style=subtitle_style,
            channel_name=channel_name,
            debate_question=debate_question,
            chips=chips,
            plate_source=plate_source,
            bg_image=bg_image,
            scene_images=scene_images,
            music=music,
        )
    except BaseException:
        _job_lock.release()
        raise


async def _render_locked(
    take_id: str,
    title: str,
    theme: str,
    format: str,
    mode: str,
    subtitle_style: str,
    channel_name: str,
    debate_question: str,
    chips: str,
    plate_source: str,
    bg_image: UploadFile | None,
    scene_images: list[UploadFile] | None,
    music: UploadFile | None,
):
    if not re.fullmatch(r"[a-f0-9]{12}", take_id):
        raise HTTPException(400, "take_id tidak sah. / Invalid take_id.")
    if format not in render_engine.FORMATS:
        raise HTTPException(
            400,
            "Format tidak dikenal. Pilih 9:16 atau 16:9. / "
            "Unknown format. Choose 9:16 or 16:9.",
        )
    if mode not in ("sederhana", "produksi"):
        raise HTTPException(
            400,
            "Mode tidak dikenal. Pilih sederhana atau produksi. / "
            "Unknown mode. Choose sederhana or produksi.",
        )
    if plate_source not in ("upload", "gemini"):
        raise HTTPException(400, "Sumber plat tidak dikenal. / Unknown plate source.")
    if subtitle_style and subtitle_style not in subtitle_engine.SUBTITLE_STYLES:
        raise HTTPException(
            400,
            "Gaya subtitle tidak dikenal. Pilih karaoke atau klasik. / "
            "Unknown subtitle style. Choose karaoke or klasik.",
        )

    mp3 = OUTPUTS / f"{take_id}.mp3"
    ass = OUTPUTS / f"{take_id}.ass"
    if not mp3.exists() or not ass.exists():
        raise HTTPException(
            404,
            "Hasil narasi tidak ditemukan. Buat narasi dulu. / "
            "Narration not found. Create the narration first.",
        )

    scenes_meta: list[dict] = []
    scenes_path = OUTPUTS / f"{take_id}.scenes.json"
    if scenes_path.exists():
        scenes_meta = json.loads(scenes_path.read_text(encoding="utf-8")).get("scenes", [])
    if not scenes_meta:
        scenes_meta = [
            {
                "index": 0,
                "start": 0.0,
                "duration": round(narasi_engine.probe_duration(mp3), 3),
                "text": "",
            }
        ]
    scene_durations = [float(s["duration"]) for s in scenes_meta]

    cues: list[dict] = []
    resolved_style = "klasik"
    cues_path = OUTPUTS / f"{take_id}.cues.json"
    if cues_path.exists():
        saved = json.loads(cues_path.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            cues = saved.get("cues", [])
            resolved_style = saved.get("subtitle_style", "karaoke")
        else:
            cues = saved
    if subtitle_style:
        resolved_style = subtitle_style

    if cues_path.exists():
        ass = OUTPUTS / f"{take_id}-{format.replace(':', 'x')}.ass"
        subtitle_engine.write_ass(cues, ass, fmt=format, style=resolved_style)

    bg_path = None
    if bg_image is not None and bg_image.filename:
        suffix = Path(bg_image.filename).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(
                400,
                "Gambar latar harus JPG, PNG, atau WebP. / "
                "The background image must be JPG, PNG, or WebP.",
            )
        bg_path = OUTPUTS / f"{take_id}-bg{suffix}"
        bg_path.write_bytes(await bg_image.read())

    scene_paths: list[Path] = []
    for i, upload in enumerate(scene_images or []):
        if upload is None or not upload.filename:
            continue
        if len(scene_paths) >= 10:
            break
        suffix = Path(upload.filename).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(
                400,
                "Gambar adegan harus JPG, PNG, atau WebP. / "
                "Scene images must be JPG, PNG, or WebP.",
            )
        path = OUTPUTS / f"{take_id}-scene-{i:02d}{suffix}"
        path.write_bytes(await upload.read())
        scene_paths.append(path)

    if mode == "produksi" and plate_source == "upload" and not scene_paths:
        raise HTTPException(
            400,
            "Mode produksi butuh gambar plat. Unggah gambar adegan, atau pilih "
            "sumber plat Gemini. / Production mode needs plate images. Upload "
            "scene images, or choose the Gemini plate source.",
        )
    if mode == "produksi" and plate_source == "gemini" and not settings_store.get_key("gemini"):
        raise HTTPException(
            400,
            "Kunci API Google AI Studio belum diisi, jadi plat tidak dapat "
            "dibuat. Isi kunci dulu di bagian suara. / The Google AI Studio API "
            "key is not set, so plates cannot be generated. Save the key in the "
            "voice section first.",
        )

    music_path = None
    if music is not None and music.filename:
        suffix = Path(music.filename).suffix.lower()
        if suffix not in {".mp3", ".wav", ".m4a", ".ogg"}:
            raise HTTPException(
                400,
                "Musik harus MP3, WAV, M4A, atau OGG. / "
                "The music must be MP3, WAV, M4A, or OGG.",
            )
        music_path = OUTPUTS / f"{take_id}-music{suffix}"
        music_path.write_bytes(await music.read())

    chips_on = chips.lower() in ("1", "true", "on", "ya")
    job_id = _new_job("render")
    out_mp4 = OUTPUTS / f"{take_id}-video.mp4"
    width, height = render_engine.FORMATS[format]

    def work(job):
        job["step"] = "rendering"
        if mode == "produksi":
            plates = list(scene_paths)
            if plate_source == "gemini":
                api_key = settings_store.get_key("gemini") or ""
                scene_texts = [s.get("text", "") for s in scenes_meta]
                job["step"] = "plate_prompts"
                try:
                    prompts = api_engine.rewrite_plate_prompts(scene_texts, api_key, format)
                except Exception:
                    prompts = [
                        api_engine.template_plate_prompt(t, format) for t in scene_texts
                    ]
                job["step"] = "plates"
                plates_dir = OUTPUTS / f"{take_id}-plates"
                plates_dir.mkdir(parents=True, exist_ok=True)
                plates = [
                    api_engine.generate_plate(p, api_key, format, plates_dir, i)
                    for i, p in enumerate(prompts)
                ]
                job["step"] = "rendering"

            prod_ass = OUTPUTS / f"{take_id}-produksi-{format.replace(':', 'x')}.ass"
            subtitle_engine.write_ass(cues, prod_ass, fmt=format, style=resolved_style)

            hook_source = title.strip()
            if hook_source:
                hook_words = hook_source.split()
            else:
                hook_words = (
                    scenes_meta[0].get("text", "").split()[:7] if scenes_meta else []
                )
            scene0_end = scene_durations[0] if scene_durations else 3.0
            starts, hook_end = _compute_hook_schedule(hook_words, cues, scene0_end)
            prod_ass = subtitle_engine.append_hook_events(
                prod_ass,
                hook_words,
                starts,
                hook_end,
                OUTPUTS / f"{take_id}-produksi-hook-{format.replace(':', 'x')}.ass",
                fmt=format,
            )

            scrim = produksi_engine.make_scrim(
                width, height, OUTPUTS / f"{take_id}-scrim.png"
            )
            wordmark = None
            if channel_name.strip():
                wordmark = produksi_engine.make_wordmark(
                    channel_name, OUTPUTS / f"{take_id}-wordmark.png", fmt=format
                )

            chip_items: list[dict] = []
            if chips_on:
                for s in scenes_meta:
                    fact = produksi_engine.extract_chip_text(s.get("text", ""))
                    if not fact or float(s["duration"]) < 1.8:
                        continue
                    chip_path = produksi_engine.make_chip(
                        fact,
                        OUTPUTS / f"{take_id}-chip-{s['index']:02d}.png",
                        fmt=format,
                        frame_width=width,
                    )
                    start = float(s["start"]) + 0.28 * float(s["duration"])
                    end = float(s["start"]) + 0.78 * float(s["duration"])
                    if end - start >= 0.8:
                        chip_items.append({"path": chip_path, "start": start, "end": end})

            debate = None
            if debate_question.strip():
                debate = produksi_engine.make_debate_card(
                    channel_name,
                    debate_question,
                    width,
                    height,
                    OUTPUTS / f"{take_id}-debat.png",
                )

            render_engine.render_production(
                mp3,
                prod_ass,
                out_mp4,
                plates=plates,
                scene_durations=scene_durations,
                scrim=scrim,
                wordmark=wordmark,
                chips=chip_items,
                debate_card=debate,
                music=music_path,
                fmt=format,
            )
        elif scene_paths:
            render_engine.render_scenes_video(
                mp3,
                ass,
                out_mp4,
                title=title,
                theme=theme,
                scene_images=scene_paths,
                scene_durations=scene_durations,
                music=music_path,
                fmt=format,
            )
        else:
            render_engine.render_video(
                mp3,
                ass,
                out_mp4,
                title=title,
                theme=theme,
                bg_image=bg_path,
                music=music_path,
                fmt=format,
            )
        return {"video_url": f"/files/{take_id}-video.mp4"}

    _start_job(job_id, work)
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Pekerjaan tidak ditemukan. / Job not found.")
    return job


@app.get("/files/{name}")
def files(name: str):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise HTTPException(400, "Nama berkas tidak sah. / Invalid file name.")
    # Berkas metadata internal pekerjaan (daftar adegan dan isyarat
    # subtitle) bukan hasil unduhan; jangan pernah disajikan.
    if name.startswith(".") or name.endswith((".scenes.json", ".cues.json")):
        raise HTTPException(404, "Berkas tidak ditemukan. / File not found.")
    path = OUTPUTS / name
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Berkas tidak ditemukan. / File not found.")
    return FileResponse(path)


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")