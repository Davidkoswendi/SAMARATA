# SAMARATA - Akun & Kelompok
Fitur SKPL 3.1.1 (Pendaftaran, login, pengelolaan kelompok).

## Fitur saat ini
- Pendaftaran dan login (TC01-TC07)
- Buat kelompok 4 jenis, undangan lewat kode/tautan/nomor HP, bergabung (TC08-TC15)
- Aturan kelompok, biaya administrasi (nominal/persentase), tampil sebelum bergabung (TC16-TC22)

## Menjalankan
    python main.py

## Tes
    python -m unittest discover tests -v

## Akun aktif
Email / No. HP : 082114479342
Kata sandi     : 12345678

Email / No. HP : 08112205439
Kata Sandi     : 12345678

# SAMARATA - Iuran & Verifikasi
Fitur SKPL 3.1.2 (Pencatatan dan verifikasi iuran). Repo ini adalah plugin
untuk `samarata-akun-kelompok`.

## Pemasangan
Letakkan folder ini **sejajar** dengan `samarata-akun-kelompok`, lalu jalankan
`python main.py` dari repo tersebut. Menu iuran muncul otomatis di dalam kelompok.

## Fitur saat ini
- Konfirmasi pembayaran + unggah bukti JPG/PNG (TC23-TC27)
- Verifikasi/tolak oleh bendahara, status pembayaran (TC28-TC32)

## Tes
    python -m unittest discover tests -v