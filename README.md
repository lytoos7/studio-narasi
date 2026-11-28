# Studio Narasi Indonesia

Tempel naskah, dapatkan video vertikal bernarasi Bahasa Indonesia lengkap dengan subtitle.

Studio Narasi Indonesia adalah aplikasi web lokal untuk kreator Indonesia: ubah naskah teks menjadi video vertikal 1080 x 1920 yang siap diunggah ke Reels, YouTube Shorts, atau TikTok. Tanpa akun, tanpa kunci API, tanpa biaya per video. Semua tahap berjalan di komputer sendiri, termasuk suaranya.

![Tampilan aplikasi Studio Narasi Indonesia](docs/tampilan.png)

Contoh hasil render dari naskah Krakatau di folder `examples/`:

![Pratinjau hasil video Studio Narasi Indonesia](docs/pratinjau.gif)

## Cara kerja

1. **Narasi**: naskah dibacakan oleh suara Bahasa Indonesia dari Piper TTS yang berjalan lokal dan luring, dengan tempo yang bisa diatur.
2. **Subtitle**: suara narasi ditranskrip otomatis di komputer sendiri memakai Faster-Whisper, lalu disusun menjadi subtitle SRT dan subtitle terbakar di video.
3. **Render**: FFmpeg merakit video vertikal: latar tema atau gambar sendiri, judul kait di layar, musik latar opsional, dan audio narasi yang dinormalisasi ke -14 LUFS.

Hasil yang bisa diunduh: MP3 narasi, berkas subtitle SRT, dan video MP4.

## Kebutuhan

- Python 3.10 atau lebih baru
- FFmpeg (di Ubuntu: `sudo apt install ffmpeg`; di Windows unduh dari ffmpeg.org)
- Internet hanya saat pemasangan pertama, untuk mengunduh kebutuhan Python, biner Piper, model suara (sekitar 63 MB), dan model Whisper (sekitar 500 MB). Sesudah itu semua tahap berjalan luring.

## Mulai cepat

Linux dan macOS:

```bash
git clone https://github.com/lytoos7/studio-narasi-indonesia.git
cd studio-narasi-indonesia
./run.sh
```

Windows: unduh repo ini, lalu klik dua kali `run.bat`. Pemakaian pertama memasang kebutuhan Python dan mengunduh aset suara secara otomatis, sama seperti di Linux.

Buka `http://127.0.0.1:8000` di peramban. Pemakaian pertama memasang kebutuhan Python ke folder `.venv`, mengunduh aset suara lewat `scripts/ambil-aset.ps1` (Windows) atau `scripts/ambil-aset.sh` (Linux dan macOS), dan mengunduh model Whisper saat subtitle pertama dibuat.

## Pengaturan

| Variabel lingkungan | Fungsi | Bawaan |
| --- | --- | --- |
| `SNI_WHISPER_MODEL` | Ukuran model Whisper: `base` lebih cepat, `small` lebih akurat | `small` |
| `SNI_PIPER_BIN` | Lokasi biner Piper bila tidak memakai pencarian otomatis di `tools/` | dicari otomatis |

Contoh: `SNI_WHISPER_MODEL=base ./run.sh`

## Struktur proyek

```text
app/
  main.py            Server FastAPI dan API pekerjaan
  engines/
    narasi.py        Teks menjadi suara (Piper, lokal)
    subtitle.py      Suara menjadi subtitle (Faster-Whisper)
    render.py        Rakit video vertikal (FFmpeg)
  static/index.html  Antarmuka web satu halaman
scripts/
  ambil-aset.sh      Unduh biner Piper dan model suara (Linux dan macOS)
  ambil-aset.ps1     Unduh biner Piper dan model suara (Windows)
docs/                Tangkapan layar dan pratinjau hasil
examples/            Naskah contoh
outputs/             Hasil kerja (tidak ikut Git)
tools/, models/      Aset unduhan (tidak ikut Git)
```

Mesin narasi dirancang agar mudah diganti: modul baru di `app/engines/` cukup menyediakan `VOICES`, `synthesize`, dan `probe_duration` yang sama. Mesin daring seperti Edge-TTS bisa ditambahkan dengan cara itu tanpa mengubah server dan UI.

## Tentang suara

Suara bawaan adalah `id_ID-news_tts-medium` dari katalog Piper (rhasspy/piper-voices), suara pembaca berita Bahasa Indonesia. Kualitasnya di bawah suara neural daring seperti Edge-TTS, tetapi sepenuhnya lokal: tanpa internet, tanpa antrean server, dan tanpa batas jumlah video. Ganti berkas model di folder `models/` dengan suara Piper Bahasa Indonesia lain bila ingin karakter suara berbeda.

## Batasan saat ini

- Suara bawaan hanya satu. Pilihan suara lain perlu mengganti berkas model secara manual.
- Satu pekerjaan diproses dalam satu waktu antrean sederhana di memori; aplikasi ini ditujukan untuk pemakaian pribadi dan tim kecil, bukan server publik.
- Judul kait dan tema latar masih sederhana; tidak ada penyunting garis waktu.

## Rencana pengembangan

- Mesin suara daring opsional (Edge-TTS) untuk suara neural Gadis dan Ardi.
- Kloning suara dari rekaman referensi pengguna sendiri.
- Pilihan rasio 16:9 dan 1:1 selain 9:16.
- Antrean banyak naskah sekaligus (mode borong).

## Lisensi

MIT. Lihat berkas `LICENSE`. Model suara Piper memiliki lisensinya sendiri di repositori rhasspy/piper-voices.

Dibuat oleh [Lytoos](https://github.com/LYTOOS).

---

## English summary

Studio Narasi Indonesia is a free, fully local web app that turns an Indonesian script into a narrated vertical video (1080 x 1920) with automatic subtitles. Narration runs offline with Piper TTS (Indonesian voice id_ID-news_tts-medium), transcription runs locally with Faster-Whisper, and FFmpeg assembles the final MP4. No account, no API key, MIT licensed.
