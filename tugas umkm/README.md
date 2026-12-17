# Baefee POS — Sistem Kasir UMKM (Angkringan Kopi)

Aplikasi kasir desktop berbasis Python (OOP) dengan tema warna #996633.

## Menjalankan
1. Pasang Python 3.10+ (di Windows sudah termasuk Tkinter).
2. `pip install -r requirements.txt`
3. `python main.py`

Akun pertama yang didaftarkan otomatis menjadi **Admin**; akun berikutnya menjadi **Kasir**
(Admin bisa mengubah peran di menu Pengaturan).

## Fitur
- Login & Register (kata sandi di-hash PBKDF2)
- Dashboard: omzet, transaksi, item terjual, laba kotor, grafik 7 hari, menu terlaris, stok menipis
- Kasir: scan barcode / cari menu, keranjang, diskon, pajak, pembayaran (Tunai/QRIS/Transfer/Debit), kembalian
- Resi: pratinjau, PDF thermal 80 mm dengan logo + barcode nomor resi, cetak ulang dari Riwayat
- Produk: tambah/ubah/hapus, barcode otomatis, stok
- Barcode: pratinjau Code128, simpan PNG, cetak label PDF (per produk / semua), uji scanner
- Riwayat & Laporan: filter tanggal, ekspor CSV (Excel)
- Pengaturan: profil toko & resi, pajak, batas stok, ganti sandi, manajemen pengguna

Pintasan: **F2** fokus ke pencarian/scan, **F12** bayar.

## Struktur
- `core/` database (SQLite), layanan resi & barcode, konfigurasi
- `ui/` tema, login, kerangka, halaman, dialog
- `assets/` logo baefee (versi transparan) — ganti file PNG di sini bila logo berubah
- `data/` dibuat otomatis: `baefee.db`, folder `resi/`, `barcode/`, `export/`
