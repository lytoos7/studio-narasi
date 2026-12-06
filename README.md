# Studio Narasi

Tempel naskah, dapatkan video bernarasi lengkap dengan subtitle dan visual per adegan, dalam Bahasa Indonesia atau Inggris.

Studio Narasi adalah aplikasi web lokal (FastAPI) untuk kreator: ubah naskah teks menjadi video 9:16 (1080 x 1920) untuk Reels, YouTube Shorts, dan TikTok, atau 16:9 (1920 x 1080) untuk YouTube biasa. Suara bawaan berjalan 100 persen luring dengan Piper TTS, atau gunakan kunci API milik sendiri untuk suara ElevenLabs, Google AI Studio (Gemini TTS), dan plat ilustrasi Gemini. Seluruh proses komposisi dan render video tetap berjalan lokal di komputer sendiri.

![Tampilan aplikasi Studio Narasi](docs/tampilan.png)

Contoh hasil render dari naskah Krakatau di folder `examples/`:

![Pratinjau hasil video Studio Narasi](docs/pratinjau.gif)

## Yang baru di versi 2.0

- **Adegan bergambar**: naskah dipecah otomatis menjadi adegan (berdasarkan baris kosong antarparagraf, atau kelompok 2 sampai 3 kalimat bila satu blok). Narasi disintesis per adegan agar durasi tiap adegan presisi. Unggah hingga 10 gambar adegan (JPG, PNG, WebP); gambar dipakai berurutan dan bergiliran bila lebih sedikit dari jumlah adegan, dengan gerak Ken Burns masuk dan keluar bergantian serta crossfade 0,5 detik yang menjaga total durasi video tepat mengikuti narasi. Gambar lanskap di 9:16 dan potret di 16:9 di-crop otomatis tanpa distorsi.
- **Suara API kunci milik sendiri**: selain Piper lokal gratis (bawaan, luring), kini tersedia pilihan **ElevenLabs** (4 preset narasi Rachel, Adam, Bella, Antoni plus kolom ID suara kustom, model `eleven_multilingual_v2`) dan **Google AI Studio / Gemini TTS** (6 preset Charon, Kore, Puck, Aoede, Enceladus, Zephyr plus instruksi gaya opsional, model `gemini-2.5-flash-preview-tts`). Kunci API disimpan hanya di `settings.json` pada komputer sendiri, tidak masuk Git atau ZIP, tidak ditulis ke log/galat, dan tampil tersamar di API.
- **Tipografi Montserrat dan subtitle Karaoke**: font tampilan Montserrat ExtraBold (judul) dan Montserrat SemiBold (subtitle) dibundel di `app/assets/fonts/` (lisensi OFL). Judul tampil huruf besar tegas dengan pita aksen emas dan animasi masuk. Subtitle Karaoke menyorot kata demi kata mengikuti waktu bicara dari Faster-Whisper (`word_timestamps=True`) dengan jatuh balik otomatis ke gaya Klasik bila cap waktu kata tidak tersedia.
- **Mode Produksi (gaya kanal)**: merakit plat adegan layar penuh (dari unggahan atau dibuat otomatis memakai kunci Gemini pembeli lewat `gemini-2.5-flash` untuk prompt dan `gemini-2.5-flash-image` untuk gambar) dengan push-in perlahan, scrim gradasi, hook judul muncul kata per kata di adegan pertama, chip fakta pil emas untuk angka kunci (bisa dimatikan), wordmark nama kanal di sudut atas, subtitle karaoke, dan kartu debat penuh di 3 detik terakhir tanpa bilah progres tipis. Berjalan di 9:16 maupun 16:9.

## Cara kerja

1. **Narasi**: naskah dipecah per adegan lalu dibacakan oleh Piper lokal (Bahasa Indonesia bawaan, ditambah dua narator Inggris AS yang diunduh otomatis saat pertama dipilih), atau oleh ElevenLabs / Google AI Studio dengan kunci API sendiri. Audio tiap adegan digabung dengan jeda tetap untuk durasi yang akurat.
2. **Subtitle**: audio gabungan ditranskrip lokal memakai Faster-Whisper dengan ketepatan yang dapat dipilih: Cepat (base), Seimbang (small, bawaan), atau Terbaik (medium). Hasil berupa berkas SRT serta subtitle ASS bergaya Karaoke (bawaan) atau Klasik.
3. **Render**: FFmpeg merakit video lokal dengan audio dinormalisasi ke -14 LUFS dan musik latar opsional:
   - **Mode Sederhana**: tanpa gambar adegan memakai 7 tema gradasi atau satu gambar latar; dengan gambar adegan memakai Ken Burns bergantian dan crossfade 0,5 detik, dilengkapi judul, subtitle, dan bilah progres bawah.
   - **Mode Produksi**: plat layar penuh dengan push-in dan crossfade, scrim gelap, hook kata per kata, chip fakta pil emas, wordmark kanal, subtitle karaoke, dan kartu debat 3 detik terakhir tanpa bilah progres tipis.

Hasil yang bisa diunduh: MP3 narasi, berkas subtitle SRT, dan video MP4.

## Kebutuhan

- Python 3.10 atau lebih baru
- FFmpeg (di Ubuntu: `sudo apt install ffmpeg`; di Windows unduh dari ffmpeg.org)
- Internet saat pemasangan pertama untuk paket Python, biner Piper, model suara Indonesia (sekitar 63 MB), dan model Whisper (sekitar 500 MB). Setelah itu mode Piper lokal berjalan sepenuhnya luring. Pemakaian penyedia API eksternal (ElevenLabs / Google AI Studio) memerlukan koneksi internet dan kunci API milik pengguna.

## Mulai cepat

Linux dan macOS:

```bash
git clone [https://github.com/lytoos7/studio-narasi-indonesia.git](https://github.com/lytoos7/studio-narasi-indonesia.git)
cd studio-narasi-indonesia
./run.sh