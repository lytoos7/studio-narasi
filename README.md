# Studio Narasi Indonesia

Tempel naskah, dapatkan video vertikal bernarasi Bahasa Indonesia lengkap dengan subtitle.

Studio Narasi Indonesia adalah aplikasi web lokal untuk kreator Indonesia: ubah naskah teks menjadi video vertikal 1080 x 1920 yang siap diunggah ke Reels, YouTube Shorts, atau TikTok. Tanpa akun, tanpa kunci API, tanpa biaya per video.

## Cara kerja

1. **Narasi**: naskah dibacakan oleh suara Bahasa Indonesia dari Edge-TTS (Gadis atau Ardi), dengan tempo yang bisa diatur.
2. **Subtitle**: suara narasi ditranskrip otomatis di komputer sendiri memakai Faster-Whisper, lalu disusun menjadi subtitle SRT dan subtitle terbakar di video.
3. **Render**: FFmpeg merakit video vertikal: latar tema atau gambar sendiri, judul kait di layar, musik latar opsional, dan audio narasi yang dinormalisasi ke -14 LUFS.

Hasil yang bisa diunduh: MP3 narasi, berkas subtitle SRT, dan video MP4.

## Kebutuhan

- Python 3.10 atau lebih baru
- FFmpeg (di Ubuntu: `sudo apt install ffmpeg`; di Windows unduh dari ffmpeg.org)
- Internet untuk suara narasi (layanan Edge-TTS dari Microsoft). Subtitle dan render berjalan luring di komputer sendiri.

## Mulai cepat

Linux dan macOS:

```bash
git clone https://github.com/LYTOOS/studio-narasi-indonesia.git
cd studio-narasi-indonesia
./run.sh
```

Windows: unduh repo ini, lalu klik dua kali `run.bat`.

Buka `http://127.0.0.1:8000` di peramban. Pemakaian pertama memasang kebutuhan Python ke folder `.venv` dan mengunduh model Whisper (sekitar 500 MB) saat subtitle pertama dibuat.

## Pengaturan

| Variabel lingkungan | Fungsi | Bawaan |
| --- | --- | --- |
| `SNI_WHISPER_MODEL` | Ukuran model Whisper: `base` lebih cepat, `small` lebih akurat | `small` |

Contoh: `SNI_WHISPER_MODEL=base ./run.sh`

## Struktur proyek

```text
app/
  main.py            Server FastAPI dan API pekerjaan
  engines/
    narasi.py        Teks menjadi suara (Edge-TTS)
    subtitle.py      Suara menjadi subtitle (Faster-Whisper)
    render.py        Rakit video vertikal (FFmpeg)
  static/index.html  Antarmuka web satu halaman
examples/            Naskah contoh
outputs/             Hasil kerja (tidak ikut Git)
```

Mesin narasi dirancang agar mudah diganti: modul baru di `app/engines/` cukup menyediakan fungsi `synthesize` dan `probe_duration` yang sama.

## Batasan saat ini

- Suara bawaan hanya dua (Gadis dan Ardi) karena bergantung pada Edge-TTS.
- Satu pekerjaan diproses dalam satu waktu antrean sederhana di memori; aplikasi ini ditujukan untuk pemakaian pribadi dan tim kecil, bukan server publik.
- Judul kait dan tema latar masih sederhana; tidak ada penyunting garis waktu.

## Rencana pengembangan

- Mesin suara lokal penuh (Piper atau sejenisnya) agar narasi juga bisa luring.
- Kloning suara dari rekaman referensi pengguna sendiri.
- Pilihan rasio 16:9 dan 1:1 selain 9:16.
- Antrean banyak naskah sekaligus (mode borong).

## Lisensi

MIT. Lihat berkas `LICENSE`.

Dibuat oleh [Lytoos](https://github.com/LYTOOS).

---

## English summary

Studio Narasi Indonesia is a free, local web app that turns an Indonesian script into a narrated vertical video (1080 x 1920) with automatic subtitles. Narration uses Microsoft Edge-TTS Indonesian voices (internet required), transcription runs locally with Faster-Whisper, and FFmpeg assembles the final MP4. No account, no API key, MIT licensed.
