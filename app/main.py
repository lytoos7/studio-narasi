"""Server Studio Narasi Indonesia.

Satu proses FastAPI melayani UI web dan tiga tahap kerja:
narasi (Piper, lokal), subtitle (Faster-Whisper), dan render (FFmpeg).
Setiap tahap berjalan sebagai pekerjaan latar dengan status yang
dapat ditanya lewat /api/jobs/<id>.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .engines import narasi as narasi_engine
from .engines import render as render_engine
from .engines import subtitle as subtitle_engine

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
STATIC = Path(__file__).resolve().parent / "static"
OUTPUTS.mkdir(exist_ok=True)

app = FastAPI(title="Studio Narasi Indonesia", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

_jobs: dict[str, dict] = {}


def _new_job(kind: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    _jobs[job_id] = {"kind": kind, "status": "queued", "step": "", "result": None, "error": None}
    return job_id


def _run_job(job_id: str, fn) -> None:
    job = _jobs[job_id]
    job["status"] = "running"
    try:
        job["result"] = fn(job)
        job["status"] = "done"
    except Exception as exc:  # dilaporkan apa adanya ke pengguna
        job["status"] = "error"
        job["error"] = str(exc)


class NarrateRequest(BaseModel):
    text: str
    voice: str = "piper-id-news"
    rate: int = 0
    # Tingkat ketepatan subtitle: fast (Whisper base), balanced (small,
    # bawaan), best (medium). SNI_WHISPER_MODEL tetap menang bila diatur.
    accuracy: str = "balanced"


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/voices")
def voices():
    return {"voices": narasi_engine.VOICES}


@app.get("/api/themes")
def themes():
    return {
        "themes": [
            {"id": key, "label": value["label"]}
            for key, value in render_engine.THEMES.items()
        ]
    }


@app.post("/api/narrate")
def narrate(req: NarrateRequest):
    if req.accuracy not in subtitle_engine.ACCURACY_LEVELS:
        raise HTTPException(
            400,
            "Tingkat ketepatan tidak dikenal. Pilih fast, balanced, atau best. / "
            "Unknown accuracy level. Choose fast, balanced, or best.",
        )
    job_id = _new_job("narasi")
    take_id = job_id

    def work(job):
        job["step"] = "narrating"
        mp3 = OUTPUTS / f"{take_id}.mp3"
        narasi_engine.synthesize(
            req.text, req.voice, req.rate, mp3,
            progress=lambda step: job.__setitem__("step", step),
        )
        duration = narasi_engine.probe_duration(mp3)
        job["step"] = "subtitling"
        cues = subtitle_engine.build_cues(
            mp3,
            language=narasi_engine.voice_language(req.voice),
            model_size=subtitle_engine.ACCURACY_LEVELS[req.accuracy],
        )
        subtitle_engine.write_srt(cues, OUTPUTS / f"{take_id}.srt")
        subtitle_engine.write_ass(cues, OUTPUTS / f"{take_id}.ass")
        # Simpan isyarat apa adanya agar tahap render dapat menulis ulang
        # ASS sesuai format video yang dipilih (9:16 atau 16:9).
        (OUTPUTS / f"{take_id}.cues.json").write_text(
            json.dumps(cues), encoding="utf-8"
        )
        return {
            "take_id": take_id,
            "audio_url": f"/files/{take_id}.mp3",
            "srt_url": f"/files/{take_id}.srt",
            "duration": round(duration, 2),
            "cues": cues,
        }

    threading.Thread(target=_run_job, args=(job_id, work), daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/render")
async def render(
    take_id: str = Form(...),
    title: str = Form(""),
    theme: str = Form("tinta"),
    format: str = Form("9:16"),
    bg_image: UploadFile | None = File(None),
    music: UploadFile | None = File(None),
):
    if not re.fullmatch(r"[a-f0-9]{12}", take_id):
        raise HTTPException(400, "take_id tidak sah. / Invalid take_id.")
    if format not in render_engine.FORMATS:
        raise HTTPException(400, "Format tidak dikenal. Pilih 9:16 atau 16:9. / Unknown format. Choose 9:16 or 16:9.")
    mp3 = OUTPUTS / f"{take_id}.mp3"
    ass = OUTPUTS / f"{take_id}.ass"
    if not mp3.exists() or not ass.exists():
        raise HTTPException(404, "Hasil narasi tidak ditemukan. Buat narasi dulu. / Narration not found. Create the narration first.")

    # Tulis ulang ASS dari isyarat tersimpan agar tata letaknya mengikuti
    # format yang dipilih. Take lama tanpa berkas isyarat memakai ASS
    # bawaan 9:16 apa adanya.
    cues_path = OUTPUTS / f"{take_id}.cues.json"
    if cues_path.exists():
        cues = json.loads(cues_path.read_text(encoding="utf-8"))
        ass = OUTPUTS / f"{take_id}-{format.replace(':', 'x')}.ass"
        subtitle_engine.write_ass(cues, ass, fmt=format)

    bg_path = None
    if bg_image is not None and bg_image.filename:
        suffix = Path(bg_image.filename).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(400, "Gambar latar harus JPG, PNG, atau WebP. / The background image must be JPG, PNG, or WebP.")
        bg_path = OUTPUTS / f"{take_id}-bg{suffix}"
        bg_path.write_bytes(await bg_image.read())

    music_path = None
    if music is not None and music.filename:
        suffix = Path(music.filename).suffix.lower()
        if suffix not in {".mp3", ".wav", ".m4a", ".ogg"}:
            raise HTTPException(400, "Musik harus MP3, WAV, M4A, atau OGG. / The music must be MP3, WAV, M4A, or OGG.")
        music_path = OUTPUTS / f"{take_id}-music{suffix}"
        music_path.write_bytes(await music.read())

    job_id = _new_job("render")
    out_mp4 = OUTPUTS / f"{take_id}-video.mp4"

    def work(job):
        job["step"] = "rendering"
        render_engine.render_video(
            mp3, ass, out_mp4,
            title=title, theme=theme,
            bg_image=bg_path, music=music_path,
            fmt=format,
        )
        return {"video_url": f"/files/{take_id}-video.mp4"}

    threading.Thread(target=_run_job, args=(job_id, work), daemon=True).start()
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
    path = OUTPUTS / name
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Berkas tidak ditemukan. / File not found.")
    return FileResponse(path)


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")
