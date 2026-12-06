# BRIEF PEMBANGUNAN STUDIO NARASI INDONESIA v2.0
## Untuk Gemini Neon High. Satu sesi kerja penuh. Bahasa kerja: Bahasa Indonesia.

Kamu adalah pembangun kode untuk proyek ini. Kepala produksi (Muse) akan memeriksa hasilmu bingkai demi bingkai terhadap standar video kanal Lytoos sebelum dinyatakan selesai. Kerjakan seluruh brief ini sampai tuntas, lalu laporkan dengan format di bagian akhir.

## 1. Konteks produk

Studio Narasi Indonesia adalah aplikasi lokal (FastAPI) yang dijual sebagai skill berbayar di Agensi.io: pembeli menempel naskah, aplikasi membuat narasi suara, subtitle, dan video jadi, semua berjalan di komputer pembeli. Versi 1.3.2 sudah lulus uji fungsi di Windows asli, tetapi pemilik menilai KELAS HASILNYA kurang: latar hanya gradasi warna, satu gambar diam, suara lokal robotik, tulisan polos. Versi 2.0 menaikkan kelas hasil menjadi sekelas video produksi kanal Lytoos (gaya Panggung Plat AI / Ep.041: plat ilustrasi per adegan, gerakan kamera, hook kata per kata, chip fakta, subtitle karaoke, kartu debat, wordmark kanal), dengan render tetap 100 persen lokal.

## 2. Keadaan repo saat kamu mulai (WAJIB dibaca dulu)

- Repo: ~/workspace/studio-narasi-indonesia, commit terakhir 4e2a47a (v1.3.2), publik di github.com/lytoos7/studio-narasi-indonesia.
- Ada pekerjaan v2.0 BELUM TERCOMMIT dari pembangun sebelumnya yang dihentikan di tengah jalan, sekitar 996 baris berubah: app/engines/narasi.py, render.py, subtitle.py, app/main.py, app/static/index.html, requirements.txt, .gitignore, plus berkas baru app/engines/narasi_api.py, app/engines/produksi.py, app/settings_store.py, dan app/assets/fonts/ (Montserrat-ExtraBold.ttf, Montserrat-SemiBold.ttf, LICENSE-Montserrat.txt).
- Tugas pertamamu: AUDIT pekerjaan itu. Jalankan aplikasinya, baca setiap berkas baru dan yang berubah, putuskan mana yang sehat dan sesuai brief ini (pertahankan), mana yang setengah jadi atau menyimpang (perbaiki atau tulis ulang). Jangan menghapus membabi buta dan jangan menumpuk di atas kode yang tidak kamu pahami. Keadaan akhir harus koheren dan seluruh pengujian di bagian 6 lulus.

## 3. Pilar 1: Adegan bergambar

- Naskah dipecah menjadi ADEGAN: pisah pada baris kosong (paragraf) lebih dulu; bila naskah satu blok utuh, kelompokkan kalimat menjadi adegan berisi 2 sampai 3 kalimat.
- Narasi disintesis PER ADEGAN untuk semua penyedia suara, lalu digabung dengan jeda tetap yang sudah ada, supaya durasi tiap adegan diketahui persis dari audionya sendiri. Subtitle tetap dari Faster-Whisper atas audio gabungan.
- UI: unggahan banyak gambar (maksimal 10, JPG/PNG) berlabel gambar adegan, dengan catatan gambar dipasangkan ke adegan berurutan dan dipakai bergiliran bila lebih sedikit dari jumlah adegan.
- Render: tiap adegan adalah segmen gambar dengan gerak Ken Burns (zoom masuk dan keluar bergantian per adegan), segmen digabung crossfade 0,5 detik, total durasi video tetap persis durasi narasi (perhitungkan tumpang tindih crossfade dengan benar). Judul, subtitle, bilah progres dilapiskan seperti sekarang. Bila TIDAK ada gambar adegan, perilaku lama dipertahankan persis (tema gradasi atau satu gambar latar). Kedua format wajib jalan; gambar lanskap di 9:16 dan potret di 16:9 harus cover-crop tanpa distorsi.

## 4. Pilar 2: Suara API kunci milik pembeli

- Pilihan sumber suara di UI: "Piper lokal (gratis)" / "ElevenLabs (kunci API sendiri)" / "Google AI Studio (kunci API sendiri)".
- Kunci API dimasukkan lewat kolom kata sandi di UI, disimpan aplikasi ke berkas settings.json di folder aplikasi (WAJIB gitignore, WAJIB tidak masuk ZIP paket, kunci tidak pernah ditulis ke log atau pesan kesalahan). Catatan dwibahasa di UI: kunci hanya tersimpan di komputer ini, biaya pemakaian adalah urusan pemilik kunci. Endpoint pengaturan (mis. GET/POST /api/settings) mengembalikan kunci dalam keadaan tersamar.
- ElevenLabs: POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}, header xi-api-key, JSON {text, model_id "eleven_multilingual_v2", voice_settings {stability 0.5, similarity_boost 0.75}}, respons MP3. Pilihan suara: 4 preset narasi umum (Rachel, Adam, Bella, Antoni, pakai ID suara publik mereka yang dikenal) plus kolom ID suara kustom yang menimpa preset.
- Google AI Studio (Gemini TTS): POST https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent, header x-goog-api-key, JSON {contents [{parts [{text}]}], generationConfig {responseModalities ["AUDIO"], speechConfig {voiceConfig {prebuiltVoiceConfig {voiceName}}}}}. Respons berisi audio PCM base64 (24 kHz, 16-bit, mono) yang dibungkus menjadi WAV. Preset suara: Charon, Kore, Puck, Aoede, Enceladus, Zephyr. Ada kolom instruksi gaya opsional yang didahulukan ke teks adegan bila diisi.
- Sintesis per adegan untuk kedua penyedia. Kegagalan satu adegan menggagalkan pekerjaan dengan pesan dwibahasa yang menyebut status HTTP penyedia, tanpa pernah menampilkan kunci.
- Tambahkan kait uji berupa variabel lingkungan SNI_ELEVENLABS_BASE_URL dan SNI_GEMINI_BASE_URL untuk menimpa alamat dasar penyedia (didokumentasikan sebagai kait pengujian).
- Piper tetap bawaan dan sepenuhnya luring. Sediakan struktur penyedia/suara yang bersih untuk UI (endpoint /api/voice-providers diperbolehkan) dan dokumentasikan di SKILL.md paket.

## 5. Pilar 3: Tipografi dan Mode Produksi

Tipografi:
- Font tampilan Montserrat untuk judul (sudah ada di app/assets/fonts/, pakai lewat fontsdir libass), subtitle memakai Montserrat SemiBold dari folder yang sama. Judul: huruf besar tegas, sedikit jarak antar huruf, aksen emas (garis atau pita), masuk dengan pudar plus gerak naik atau skala memakai tag ASS \fad dan \t.
- Subtitle KARAOKE: Faster-Whisper dengan word_timestamps=True, ASS memakai tag \k durasi kata sehingga kata yang sedang diucapkan tersorot. Pilihan UI "Gaya subtitle": Karaoke (bawaan) / Klasik (gaya sekarang). Karaoke jatuh kembali ke Klasik otomatis bila cap waktu kata tidak ada. Aturan keterbacaan tetap: maksimal dua baris, ukuran masuk akal per format.

Mode Produksi (pilihan "Mode video": Sederhana / Produksi, bawaan Sederhana):
- Masukan tambahan: Nama kanal (wordmark di layar dan di kartu penutup), Pertanyaan debat (terisi awal dari templat sesuai bahasa UI, bisa disunting), sakelar Chip fakta.
- Plat adegan: dari unggahan Pilar 1 ATAU digenerate dengan kunci Google Gemini pembeli: model gambar gemini-2.5-flash-image lewat generateContent keluaran gambar, satu plat per adegan. Prompt plat: pertama coba SATU panggilan gabungan ke gemini-2.5-flash dengan kunci yang sama untuk menulis ulang semua teks adegan menjadi prompt ilustrasi sinematik (gaya konsisten: ilustrasi sinematik datar, proporsi dewasa, tanpa teks, orientasi mengikuti format); bila panggilan itu gagal, jatuh ke prompt templat bawaan dari teks adegan. Plat disimpan ke folder pekerjaan. Jalur ini memakai kait SNI_GEMINI_BASE_URL yang sama untuk pengujian.
- Komposisi lokal deterministik (Python + FFmpeg, PNG lapisan dari Pillow memakai font terbundel):
  * Per adegan: plat layar penuh dengan push-in perlahan, scrim gradasi gelap di bagian bawah demi keterbacaan subtitle, adegan digabung crossfade Pilar 1.
  * Hook: selama adegan pertama, judul hook muncul KATA PER KATA mengikuti cap waktu kata narasi pertama, huruf tampilan besar dengan aksen emas.
  * Chip fakta: bila teks adegan mengandung angka atau frasa kunci yang jelas, buat PNG chip pil emas (Pillow, ukuran pil mengikuti panjang teks, teks tidak boleh meluber) dan lapiskan di tengah adegan dengan pudar masuk dan keluar. Bisa dimatikan.
  * Wordmark: PNG nama kanal kecil di sudut atas, tampil sepanjang video.
  * Kartu debat: 3 detik terakhir, kartu penuh berisi pertanyaan debat besar dan nama kanal, di atas plat terakhir yang digelapkan.
  * Subtitle karaoke tetap tampil. TANPA bilah progres tipis di Mode Produksi. Loudnorm -14 LUFS seperti sekarang.
  * Batas jujur yang ditulis di dokumentasi: versi ini tanpa subjek potongan berakting; gerak berasal dari plat, kamera, dan tipografi.
- Kedua format (9:16 dan 16:9) wajib jalan di Mode Produksi dengan tata letak yang disesuaikan (posisi wordmark, chip, ukuran kartu debat).

## 6. Pengujian wajib (laporkan buktinya)

1. Pekerjaan Piper penuh DENGAN 3 gambar adegan dan gaya Karaoke, 9:16: ffprobe sehat; ekstrak bingkai adegan 1, 2, 3 dan satu momen crossfade ke ~/workspace/agensi-galeri/v20-adegan1.png, v20-adegan2.png, v20-adegan3.png; tiga gambar berbeda terlihat, gaya karaoke terlihat, judul memakai font tampilan dengan aksen emas.
2. Pekerjaan yang sama bentuknya di 16:9: ffprobe 1920x1080, satu bingkai dibaca.
3. Regresi: pekerjaan tanpa gambar (tema gradasi) dan gaya Klasik tetap merender.
4. Mode Produksi dengan 3 plat unggahan, Piper Indonesia, karaoke aktif, chip aktif, nama kanal dan pertanyaan debat terisi, 9:16: ekstrak dan baca bingkai momen hook (judul sedang muncul), bingkai tengah adegan dengan chip terlihat, dan bingkai kartu debat; simpan ke ~/workspace/agensi-galeri/v20-produksi-hook.png, v20-produksi-chip.png, v20-produksi-debat.png. Ulangi satu bingkai untuk 16:9.
5. Integrasi penyedia TANPA kunci asli: jalankan server tiruan lokal yang menangkap permintaan dan mengembalikan audio contoh (MP3 kecil untuk ElevenLabs; JSON berisi PCM base64 untuk Gemini; gambar JPEG base64 untuk model gambar Gemini; JSON teks untuk penulisan prompt). Selesaikan satu pekerjaan narasi per penyedia suara lewat server tiruan dan satu pekerjaan Mode Produksi yang platnya dari server tiruan. Tunjukkan bentuk permintaan yang tertangkap (jalur URL, header ada dengan kunci tersamar, kolom JSON) dan durasi audio hasil yang wajar. Nyatakan tegas di laporan bahwa panggilan awan asli TIDAK terverifikasi karena tidak ada kunci di lingkungan ini.
6. cek-sistem tidak berubah kecuali ada berkas baru yang perlu diketahuinya. settings.json terverifikasi tidak masuk git dan tidak masuk ZIP.

## 7. Aturan keras

- Berkas .bat dan .ps1 WAJIB akhir baris CRLF (sudah ada .gitattributes eol=crlf, jangan langgar). Skrip Windows tidak boleh rusak lagi: tidak ada tanda kurung di dalam echo yang berada di dalam blok if bertanda kurung pada berkas batch.
- Identitas publik: hanya nama "Lytoos". Penulis commit Lytoos <lytoos7@users.noreply.github.com>. Nama asli pemilik tidak boleh muncul di mana pun.
- Tidak ada karakter em dash di salinan teks mana pun (UI, dokumentasi, pesan commit). Gunakan koma atau titik.
- UI dwibahasa penuh (Indonesia bawaan, Inggris), pilihan klasik (select bawaan), tata letak profesional navy dan emas mengikuti rancangan v1.1, prinsip antislop: tanpa gradasi ungu murahan, tanpa teks meluber dari panelnya.
- Jangan mengubah harga, listing, atau apa pun di Agensi. Wilayahmu hanya kode, dokumentasi, paket, dan repo.

## 8. Penyelesaian dan laporan

- Perbarui README-PAKET.md (blok perubahan "Versi 2.0" dwibahasa di atas 1.3.2, mencakup tiga pilar, Mode Produksi, dan batas jujurnya), README.md repo, SKILL.md paket, dan docs/tampilan.png. Simpan tangkapan UI baru ke ~/workspace/agensi-galeri/tampilan-v20.png dan tampilan-v20-inggris.png.
- Segarkan paket berbayar di ~/workspace/agensi-studio-narasi dari repo (pengecualian seperti sebelumnya, ditambah settings.json, keluaran uji, dan berkas BRIEF-V20.md ini), bangun ulang ~/workspace/your_files/studio-narasi-indonesia-agensi.zip dengan SKILL.md di akar, laporkan ukuran dan jumlah berkasnya.
- Commit dengan penulis Lytoos, pesan Bahasa Indonesia untuk v2.0, lalu push.
- Laporan akhir wajib berisi: hasil audit pekerjaan lama (apa yang dipertahankan, diperbaiki, ditulis ulang), berkas berubah satu baris per berkas, bukti uji per nomor di bagian 6, jalur bingkai QC, ukuran ZIP, hash commit, hasil push, dan daftar belum terverifikasi.
