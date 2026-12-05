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

Email / No. HP : 08112275439 / rina@gmail.com
Kata Sandi     : 12345678

Email / No. HP : 08112225439 / budi@gmail.com
Kata Sandi     : 12345678

Email / No. HP : 08112295439 / siti@gmail.com
Kata Sandi     : 12345678

# SAMARATA - Iuran & Verifikasi
Fitur SKPL 3.1.2 dan 3.1.6. Repo ini adalah plugin untuk `samarata-akun-kelompok`.

## Pemasangan
Letakkan folder ini **sejajar** dengan `samarata-akun-kelompok`, lalu jalankan
`python main.py` dari repo tersebut. Menu iuran muncul otomatis di dalam kelompok.

## Fitur saat ini
- Konfirmasi pembayaran + unggah bukti JPG/PNG (TC23-TC27)
- Verifikasi/tolak oleh bendahara, status pembayaran (TC28-TC32)
- Pencatatan atas nama anggota (TC33), denda keterlambatan (TC37)
- Tabungan: setoran, penarikan, saldo terhadap target (TC34-TC36)
- Keberatan dan koreksi sebagai transaksi baru (TC65-TC67)

## Tes
    python -m unittest discover tests -v

# SAMARATA - Undian & Giliran
Fitur SKPL 3.1.3. Repo ini adalah plugin untuk `samarata-akun-kelompok`.

## Pemasangan
Letakkan folder ini **sejajar** dengan `samarata-akun-kelompok` (dan
`samarata-iuran`), lalu jalankan `python main.py` dari repo inti.

## Fitur
- Undian acak hanya untuk anggota yang belum menang, hasil permanen (TC38-TC40)
- Penyerahan dana dengan potongan biaya administrasi (TC41)
- Mode urutan tetap (TC43), animasi undian (TC44)
- Pertukaran giliran dengan persetujuan anggota tujuan dan ketua (TC45-TC46)
- Lelang nomor urut (TC47-TC48), pembatasan peran ketua (TC49)

## Tes
    python -m unittest discover tests -v

# SAMARATA
Platform pencatatan arisan dan tabungan bersama (versi terminal Python).

## Struktur
- `samarata/`          inti: akun, kelompok, undangan, aturan (SKPL 3.1.1)
- `samarata_iuran/`    iuran, verifikasi, tabungan, keberatan (SKPL 3.1.2, 3.1.6)
- `samarata_undian/`   undian, giliran, pertukaran, lelang (SKPL 3.1.3)
- `samarata_laporan/`  pengingat, notifikasi, dasbor, riwayat, log, ekspor (SKPL 3.1.4-3.1.5)
- `tests/`             tes otomatis

Fitur tambahan dimuat otomatis oleh `samarata/plugins.py`.

## Persiapan
    pip install -r requirements.txt

## Menjalankan
    python main.py

## Tes
    python -m unittest discover tests -v