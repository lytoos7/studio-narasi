# Studio Narasi Indonesia

Tempel naskah, dapatkan video vertikal bernarasi Bahasa Indonesia lengkap dengan subtitle.

Studio Narasi Indonesia adalah aplikasi web lokal untuk kreator Indonesia: ubah naskah teks menjadi video 9:16 (1080 x 1920) yang siap diunggah ke Reels, YouTube Shorts, atau TikTok, atau video 16:9 (1920 x 1080) untuk YouTube biasa. Tanpa akun, tanpa kunci API, tanpa biaya per video. Semua tahap berjalan di komputer sendiri, termasuk suaranya.

![Tampilan aplikasi Studio Narasi Indonesia](docs/tampilan.png)

Contoh hasil render dari naskah Krakatau di folder `examples/`:

![Pratinjau hasil video Studio Narasi Indonesia](docs/pratinjau.gif)

## Cara kerja

1. **Narasi**: naskah dibacakan oleh suara Piper TTS yang berjalan lokal dan luring, dengan tempo yang bisa diatur. Ada tiga pilihan suara: Pembaca Berita Bahasa Indonesia (bawaan) dan dua narator Inggris AS, English Narrator dan English Narrator, Female (keduanya opsional, modelnya diunduh otomatis saat pertama kali dipilih). Antarmuka web tersedia dalam Bahasa Indonesia dan English, dapat diganti dari pilihan bahasa di bagian atas halaman.
2. **Subtitle**: suara narasi ditranskrip otomatis di komputer sendiri memakai Faster-Whisper dengan bahasa yang mengikuti suara narasi (Bahasa Indonesia atau Inggris), lalu disusun menjadi subtitle SRT dan subtitle terbakar di video. Ketepatan transkripsi dapat dipilih: Cepat (Whisper base), Seimbang (small, bawaan), atau Terbaik (medium); model yang lebih besar lebih tepat tetapi lebih lambat dan diunduh saat pertama kali dipakai.
3. **Render**: FFmpeg merakit video dalam format 9:16 (1080 x 1920) atau 16:9 (1920 x 1080): tujuh tema latar (dengan vignette halus dan grain tipis) atau gambar sendiri yang bergerak zoom perlahan (efek Ken Burns), judul kait di layar yang muncul dengan pudar masuk, bilah kemajuan tipis di tepi bawah yang melebar mengikuti waktu putar, musik latar opsional, dan audio narasi yang dinormalisasi ke -14 LUFS. Judul, subtitle, dan bilah kemajuan menyesuaikan format yang dipilih.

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

Bila ada tahap yang gagal, jalankan dulu pemeriksa sistem: `cek-sistem.bat` di Windows atau `./cek-sistem.sh` di Linux dan macOS. Pemeriksa itu melaporkan Python 3.10+, FFmpeg, folder `.venv`, biner Piper, dan model suara sebagai OK atau BELUM ADA, lengkap dengan satu petunjuk perbaikan untuk setiap yang kurang.

## English quickstart

1. Install Python 3.10 or newer from python.org (on Windows, tick "Add Python to PATH" during setup) and FFmpeg from ffmpeg.org.
2. Clone or download this repository, then open its folder.
3. Windows: double-click `run.bat`. Linux and macOS: run `./run.sh` from a terminal.
4. Wait for the first run to finish: it installs the Python packages and downloads the voice assets (about 63 MB). The first subtitle job also downloads the Whisper model once (about 500 MB). Everything works offline after that.
5. Open http://127.0.0.1:8000 in your browser, paste a script, and generate. If anything fails, run `cek-sistem.bat` or `./cek-sistem.sh` first.

## Masalah umum

- **Python tidak ditemukan**: pasang Python dari python.org, bukan Microsoft Store, dan centang "Add Python to PATH". Tutup lalu buka lagi jendela run setelah memasang.
- **FFmpeg tidak ditemukan**: pasang FFmpeg dan pastikan perintah `ffmpeg` berjalan dari terminal. Di Windows, tambahkan folder `bin` dari paket rilis FFmpeg ke PATH, lalu buka lagi jendela run.
- **Port 8000 sudah dipakai**: tutup jendela run Studio Narasi lain yang masih berjalan. Menutup jendela run menghentikan server dan membebaskan port 8000.
- **Unduhan model suara tidak lengkap**: jalankan pemeriksa sistem. Bila baris model suara ditandai belum lengkap, hapus isi folder `models/` lalu jalankan lagi. Pengunduh memeriksa ukuran berkas (sekitar 63 MB) dan mengulang sekali secara otomatis.
- **Piper tidak menghasilkan suara**: jalankan pemeriksa sistem dan pastikan biner Piper dan model suara berstatus OK. Pastikan juga teks naskah tidak kosong.
- **Render pertama lambat**: wajar, Faster-Whisper berjalan di CPU dan pemakaian pertama mengunduh modelnya (sekitar 500 MB). Pilih tingkat Cepat pada pilihan Ketepatan subtitle untuk subtitle yang lebih cepat dengan ketepatan sedikit lebih rendah, atau atur `SNI_WHISPER_MODEL=base`.
- **Lokasi hasil**: semua hasil (MP3, SRT, MP4) ada di folder `outputs/` dan di panel hasil halaman web.

## Pengaturan

| Variabel lingkungan | Fungsi | Bawaan |
| --- | --- | --- |
| `SNI_WHISPER_MODEL` | Ukuran model Whisper (`base`, `small`, `medium`); bila diatur, pilihan Ketepatan subtitle di UI dan API diabaikan | tidak diatur (pilihan UI berlaku, bawaan Seimbang/small) |
| `SNI_PIPER_BIN` | Lokasi biner Piper bila tidak memakai pencarian otomatis di `tools/` | dicari otomatis |

Contoh: `SNI_WHISPER_MODEL=base ./run.sh`

## Struktur proyek

```text
app/
  main.py            Server FastAPI dan API pekerjaan
  engines/
    narasi.py        Teks menjadi suara (Piper, lokal)
    subtitle.py      Suara menjadi subtitle (Faster-Whisper)
    render.py        Rakit video 9:16 dan 16:9 (FFmpeg)
  static/index.html  Antarmuka web satu halaman
scripts/
  ambil-aset.sh      Unduh biner Piper dan model suara (Linux dan macOS)
  ambil-aset.ps1     Unduh biner Piper dan model suara (Windows)
  ambil-aset.py      Unduh model suara dengan Python murni (semua platform)
cek-sistem.bat       Pemeriksa sistem untuk Windows
cek-sistem.sh        Pemeriksa sistem untuk Linux dan macOS
docs/                Tangkapan layar dan pratinjau hasil
examples/            Naskah contoh
outputs/             Hasil kerja (tidak ikut Git)
tools/, models/      Aset unduhan (tidak ikut Git)
```

Mesin narasi dirancang agar mudah diganti: modul baru di `app/engines/` cukup menyediakan `VOICES`, `synthesize`, dan `probe_duration` yang sama. Mesin daring seperti Edge-TTS bisa ditambahkan dengan cara itu tanpa mengubah server dan UI.

## Tentang suara

Suara bawaan adalah `id_ID-news_tts-medium` dari katalog Piper (rhasspy/piper-voices), suara pembaca berita Bahasa Indonesia. Kualitasnya di bawah suara neural daring seperti Edge-TTS, tetapi sepenuhnya lokal: tanpa internet, tanpa antrean server, dan tanpa batas jumlah video.

Dua suara lagi tersedia sebagai pilihan: `en_US-lessac-medium` dan `en_US-amy-medium` (perempuan), keduanya narator berbahasa Inggris (AS). Kedua suara ini opsional dan malas (lazy): modelnya (sekitar 63 MB per suara) tidak ikut unduhan pemakaian pertama, melainkan diunduh oleh aplikasi sendiri saat suara itu pertama kali dipilih, lengkap dengan pemeriksaan ukuran berkas. Setelah terunduh, suara Inggris berjalan luring sama seperti suara bawaan. Subtitle otomatis mengikuti bahasa suara yang dipilih. Khusus Amy: modelnya diambil dari revisi katalog piper-voices yang konfigurasinya masih cocok dengan biner Piper bawaan, karena berkas Amy terbaru di katalog memakai simbol fonem yang tidak dapat dimuat biner tersebut.

Ganti berkas model di folder `models/` dengan suara Piper lain bila ingin karakter suara berbeda.

## Batasan saat ini

- Suara bawaan tiga pilihan: satu Bahasa Indonesia dan dua Inggris (AS). Suara Piper lain perlu mengganti berkas model secara manual.
- Satu pekerjaan diproses dalam satu waktu antrean sederhana di memori; aplikasi ini ditujukan untuk pemakaian pribadi dan tim kecil, bukan server publik.
- Format keluaran 9:16 dan 16:9; belum ada rasio 1:1 dan belum ada penyunting garis waktu.

## Rencana pengembangan

- Mesin suara daring opsional (Edge-TTS) untuk suara neural Gadis dan Ardi.
- Kloning suara dari rekaman referensi pengguna sendiri.
- Pilihan rasio 1:1 selain 9:16 dan 16:9.
- Antrean banyak naskah sekaligus (mode borong).

## Lisensi

MIT. Lihat berkas `LICENSE`. Model suara Piper memiliki lisensinya sendiri di repositori rhasspy/piper-voices.

Dibuat oleh [Lytoos](https://github.com/LYTOOS).

---

## English summary

Studio Narasi Indonesia is a free, fully local web app that turns a script into a narrated video, 9:16 (1080 x 1920) or 16:9 (1920 x 1080), with automatic subtitles. Narration runs offline with Piper TTS: the Indonesian voice id_ID-news_tts-medium is built in, and two optional US English voices (en_US-lessac-medium and the female en_US-amy-medium) download themselves the first time they are selected. Subtitles follow the narration language and are transcribed locally with Faster-Whisper at a selectable accuracy level, and FFmpeg assembles the final MP4, with a slow Ken Burns zoom on supplied background images. The web interface speaks Indonesian and English. No account, no API key, MIT licensed.
