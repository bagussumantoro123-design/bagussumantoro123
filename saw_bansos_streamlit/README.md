# SPK Bantuan Sosial — Metode SAW

Aplikasi desktop-style berbasis Streamlit dengan SQLite.

## Fitur
- Login dan register dengan hash password PBKDF2-HMAC-SHA256
- Dashboard
- Input, edit, hapus, dan lihat data calon penerima
- Perhitungan SAW: matriks keputusan, normalisasi, bobot, dan peringkat
- Pengaturan bobot kriteria
- Profil pengguna, riwayat perhitungan, ekspor CSV, logout
- CSS tombol hover animation dan skeleton shimmer class

## Menjalankan aplikasi
1. Install Python 3.10 atau lebih baru.
2. Buka terminal di folder proyek.
3. Jalankan:
   ```bash
   python -m venv .venv
   ```
4. Aktifkan environment:
   - Windows: `.venv\Scripts\activate`
   - macOS/Linux: `source .venv/bin/activate`
5. Install dependensi:
   ```bash
   pip install -r requirements.txt
   ```
6. Jalankan:
   ```bash
   streamlit run app.py
   ```

Database `spk_bansos.db` dibuat otomatis saat aplikasi pertama dijalankan.

## Struktur folder
- `app.py` — tampilan, navigasi, form, dashboard
- `database.py` — SQLite, akun, CRUD, pengaturan
- `saw.py` — pemetaan nilai, bobot, normalisasi, perhitungan SAW
- `requirements.txt` — dependensi

## Penting sebelum digunakan
Bobot dan pemetaan nilai di `saw.py` adalah contoh untuk pembelajaran, bukan standar pemerintah atau dasar hukum kelayakan. Validasi bersama instansi berwenang dan dokumentasikan alasan setiap kriteria, bobot, ambang, serta sumber data. Pertimbangkan apakah umur, status perkawinan, pendidikan, dan disabilitas benar-benar relevan dan proporsional. Hindari penggunaan data sensitif yang tidak diperlukan.

SAW menghasilkan urutan skor relatif terhadap data yang dimasukkan, bukan keputusan otomatis kelayakan. Lakukan verifikasi lapangan, pemeriksaan aturan program, mekanisme koreksi/keberatan, serta peninjauan manusia. Lindungi data pribadi: gunakan kode keluarga, batasi akses, jangan masukkan NIK lengkap bila tidak diperlukan, dan jangan membuka database ke publik.
