# SAMARATA

Platform pencatatan **arisan dan tabungan bersama**, berbasis terminal dan ditulis dengan Python.

## Daftar Isi

- [Ringkasan Fitur](#ringkasan-fitur)
- [Struktur Proyek](#struktur-proyek)
- [Persiapan dan Menjalankan](#persiapan-dan-menjalankan)
- [Detail Fitur](#detail-fitur)
- [Pengujian](#pengujian)
- [Akun Uji Coba](#akun-uji-coba)

## Ringkasan Fitur

| No | Fitur | Folder | Cakupan |
|----|-------|--------|---------|
| 1 | Akun & Kelompok | `samarata/` | Pendaftaran, login, kelompok, undangan, aturan |
| 2 | Iuran & Verifikasi | `samarata_iuran/` | Pembayaran, verifikasi, denda, tabungan, keberatan |
| 3 | Undian & Giliran | `samarata_undian/` | Undian, penyerahan dana, pertukaran giliran, lelang |
| 4 | Laporan & Notifikasi | `samarata_laporan/` | Pengingat, notifikasi, dasbor, riwayat, log, ekspor |

Fitur 1 adalah inti aplikasi. Fitur 2, 3, dan 4 berupa plugin yang dimuat otomatis oleh `samarata/plugins.py`.

## Struktur Proyek

```text
SAMARATA/
├── data/
│   ├── laporan/               # Folder laporan
│   └── samarata.json          # Penyimpanan data aplikasi
│
├── samarata/                  # Fitur 1: Akun & Kelompok (inti)
│   ├── __init__.py
│   ├── auth.py                # Pendaftaran dan login
│   ├── db.py                  # Pengelolaan data
│   ├── groups.py              # Kelompok dan undangan
│   ├── plugins.py             # Pemuat fitur tambahan
│   ├── rules.py               # Aturan kelompok
│   └── ui.py                  # Tampilan terminal
│
├── samarata_iuran/            # Fitur 2: Iuran & Verifikasi
│   ├── __init__.py
│   ├── objections.py          # Keberatan dan koreksi
│   ├── payments.py            # Pembayaran iuran
│   ├── plugin.py              # Pendaftaran plugin
│   ├── savings.py             # Tabungan
│   ├── treasury.py            # Fungsi bendahara
│   ├── ui_lanjut.py           # Tampilan lanjutan
│   └── ui.py                  # Tampilan utama iuran
│
├── samarata_laporan/          # Fitur 4: Laporan & Notifikasi
│   ├── __init__.py
│   ├── activity.py            # Log aktivitas
│   ├── dashboard.py           # Dasbor
│   ├── exporter.py            # Ekspor data
│   ├── history.py             # Riwayat
│   ├── notify.py              # Pengingat dan notifikasi
│   ├── plugin.py              # Pendaftaran plugin
│   ├── report.py              # Penyusunan laporan
│   └── ui.py                  # Tampilan laporan
│
├── samarata_undian/           # Fitur 3: Undian & Giliran
│   ├── __init__.py
│   ├── auction.py             # Lelang nomor urut
│   ├── common.py              # Fungsi bersama
│   ├── draws.py               # Undian
│   ├── exchange.py            # Pertukaran giliran
│   ├── payout.py              # Penyerahan dana
│   ├── plugin.py              # Pendaftaran plugin
│   └── ui.py                  # Tampilan undian
│
├── tests/                     # Tes otomatis
│   ├── test_auth.py
│   ├── test_groups.py
│   ├── test_lanjutan.py
│   ├── test_laporan.py
│   ├── test_payments.py
│   ├── test_plugins.py
│   ├── test_rules.py
│   └── test_undian.py
│
├── .gitignore
├── main.py                    # Titik masuk aplikasi
├── README.md
└── requirements.txt           # Daftar dependensi
```

## Persiapan dan Menjalankan

Pastikan Python sudah terpasang (disarankan versi 3.12). Jalankan semua perintah dari folder utama `SAMARATA/`.

1. Pasang dependensi:

   ```bash
   pip install -r requirements.txt
   ```

2. Jalankan aplikasi:

   ```bash
   python main.py
   ```

3. Masuk dengan salah satu [akun uji coba](#akun-uji-coba), atau daftar akun baru.

## Detail Fitur

### Fitur 1: Akun & Kelompok

- Pendaftaran dan login
- Pembuatan kelompok dengan 4 jenis pilihan
- Undangan melalui kode, tautan, atau nomor HP
- Bergabung ke kelompok
- Aturan kelompok
- Biaya administrasi berupa nominal atau persentase
- Aturan dan biaya ditampilkan sebelum anggota bergabung

### Fitur 2: Iuran & Verifikasi

Menu iuran muncul otomatis di dalam kelompok.

- Konfirmasi pembayaran dengan unggah bukti (JPG/PNG)
- Verifikasi atau penolakan oleh bendahara
- Status pembayaran
- Pencatatan pembayaran atas nama anggota
- Denda keterlambatan
- Tabungan: setoran, penarikan, dan saldo terhadap target
- Pengajuan keberatan, dengan koreksi dicatat sebagai transaksi baru

### Fitur 3: Undian & Giliran

- Undian acak hanya untuk anggota yang belum menang
- Hasil undian bersifat permanen
- Animasi undian
- Mode urutan tetap
- Penyerahan dana dengan potongan biaya administrasi
- Pertukaran giliran dengan persetujuan anggota tujuan dan ketua
- Lelang nomor urut
- Pembatasan peran ketua

### Fitur 4: Laporan & Notifikasi

- Pengingat dan notifikasi
- Dasbor
- Riwayat
- Log aktivitas
- Ekspor data

## Pengujian

Jalankan seluruh tes:

```bash
python -m unittest discover tests -v
```

Jalankan satu berkas tes saja, misalnya tes undian:

```bash
python -m unittest tests.test_undian -v
```

## Akun Uji Coba

Gunakan email atau nomor HP untuk masuk.

| No | Nomor HP | Email | Kata Sandi |
|----|----------|-------|------------|
| 1 | 082114479342 | - | 12345678 |
| 2 | 08112205439 | - | 12345678 |
| 3 | 08112275439 | rina@gmail.com | 12345678 |
| 4 | 08112225439 | budi@gmail.com | 12345678 |
| 5 | 08112295439 | siti@gmail.com | 12345678 |

> **Catatan:** Akun di atas hanya untuk uji coba. Jangan gunakan kata sandi ini untuk akun asli.