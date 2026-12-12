# SAMARATA

Aplikasi terminal Python untuk mengelola kelompok arisan dan tabungan bersama.
Data disimpan dalam JSON dan fitur dipuat sebagai plugin lokal.

## Fitur Aktif

- Pendaftaran dan login pengguna dengan hash kata sandi.
- Pembentukan kelompok Arisan atau Tabungan.
- Undangan anggota melalui kode atau tautan.
- Pengaturan iuran, periode, jatuh tempo, dan jumlah putaran.
- Konfirmasi, verifikasi, penolakan, riwayat, dan koreksi pembayaran.
- Pencatatan pembayaran atas nama anggota oleh bendahara atau ketua.
- Tabungan dengan target, setoran, penarikan, dan ringkasan saldo.
- Denda otomatis dengan masa tenggang serta denda manual per anggota.
- Undian acak atau urutan tetap, pertukaran giliran, dan lelang.
- Dasbor, riwayat transaksi, aktivitas, dan notifikasi dalam aplikasi.

## Struktur Modul

- `main.py`: menu terminal utama dan alur penggunaan aplikasi.
- `samarata/`: akun, penyimpanan JSON, kelompok, undangan, dan aturan dasar.
- `samarata_iuran/`: iuran, pembayaran, tabungan, denda, dan keberatan.
- `samarata_undian/`: undian, giliran, pertukaran giliran, penyerahan dana, dan lelang.
- `samarata_laporan/`: dasbor, riwayat transaksi, log aktivitas, dan notifikasi.
- `tests/`: pengujian unit untuk setiap area fitur.
- `data/samarata.json`: database JSON runtime.

## Pemeliharaan Kode

Setiap fungsi memiliki docstring yang menjelaskan tujuan singkatnya. Nama internal
yang diawali `_` umumnya merupakan fungsi pembantu untuk validasi, penyimpanan,
atau pemrosesan data.

Saat menambah fungsi baru:

1. Tambahkan docstring ringkas yang menjelaskan tujuan dan perilaku fungsi.
2. Pertahankan pemisahan tanggung jawab antara modul data, aturan bisnis, dan UI.
3. Tambahkan atau perbarui test case pada folder `tests/`.
4. Jalankan seluruh tes sebelum perubahan dianggap selesai.

## Persiapan

```powershell
python -m pip install -r requirements.txt
```

## Menjalankan

```powershell
python main.py
```

## Pengujian

```powershell
python -m unittest discover tests -v
```

## Penyimpanan Data

Database default ada di `data/samarata.json`. Untuk memakai database JSON lain
atau database sementara saat pengujian, set variabel lingkungan:

```powershell
$env:SAMARATA_DB = "C:\path\to\database.json"
```
