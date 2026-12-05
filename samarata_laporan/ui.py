"""Menu terminal: notifikasi, pengingat, dasbor, riwayat, log, laporan."""
import time

from samarata import groups
from samarata.rules import format_rupiah

from . import activity, dashboard, history, notify, report


def garis():
    print("=" * 50)


def tampil(ok, pesan):
    print(("[OK] " if ok else "[GAGAL] ") + pesan)


def _ketua(user, gid):
    return groups.get_role(user["id"], gid) == groups.ROLE_KETUA


def _tick():
    try:
        notify.tick()
    except Exception as e:
        print(f"[PERINGATAN] Penjadwal gagal: {e}")


# ---------- notifikasi ----------
def menu_notifikasi(user, group):
    _tick()
    garis()
    print("NOTIFIKASI SAYA")
    rows = notify.inbox(user)
    if not rows:
        print("Belum ada notifikasi.")
        return
    for r in rows[:30]:
        tanda = " " if r["read"] else "*"
        via = "Dalam aplikasi, WhatsApp gagal" if r["in_app"] else "WhatsApp"
        print(f"{tanda} #{r['id']} [{r['time']}] [{via}] {r['message']}")
    print("(* = baru)")
    notify.mark_all_read(user)


def menu_pengingat(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"PENGINGAT PEMBAYARAN - {group['name']}")
        print("Otomatis: H-3, H-1, dan hari H jatuh tempo, via WhatsApp (simulasi)")
        print(f"Pengingat tunggakan: setiap {notify.get_interval(user, gid)} hari")
        print("1. Ubah interval pengingat tunggakan")
        print("2. Jalankan pengingat sekarang (simulasi penjadwal)")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            tampil(*notify.set_overdue_interval(user, gid, input("Interval (hari, 1-30): ")))
        elif pil == "2":
            baru = notify.run_reminders()
            print(f"{len(baru)} pengingat dikirim.")
            for n in baru:
                print(f"- ke {n['to_phone']} [{n['status']}]: {n['message']}")
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")


# ---------- dasbor ----------
def _grafik(d, lebar=30):
    for label, v in d["chart"]:
        n = round(v * lebar / d["chart_total"])
        nilai = format_rupiah(v) if d["chart_unit"] == "rupiah" else str(v)
        print(f"  {label:<20}| {'#' * n:<{lebar}} {nilai}")


def cetak_dasbor(d):
    garis()
    print(f"DASBOR - {d['group']} ({d['type']})")
    print(f"Jumlah anggota       : {d['members']}")
    if d["mode"] == "tabungan":
        print(f"Saldo total          : {d['balance_text']}")
        print(f"Target dana          : {d['target_text']}")
        if d["percent"] is not None:
            print(f"Tercapai             : {d['percent']:g}%")
    elif not d["diatur"]:
        print("Ketua belum mengatur aturan iuran.")
        return
    else:
        print(f"Putaran berjalan     : {d['round']} dari {d['total_rounds']}")
        print(f"Jatuh tempo          : {d['due_text']}")
        print(f"Total dana terkumpul : {d['collected_text']} dari {d['expected_text']}")
        print(f"Anggota lunas        : {d['lunas']}")
        print(f"Anggota belum bayar  : {d['belum_bayar']} (terlambat: {d['terlambat']})")
        print(f"Menunggu verifikasi  : {d['menunggu']}")
        print(f"Giliran berikutnya   : {d['next_turn']}")
    print("Grafik:")
    _grafik(d)


def _pantau(user, gid, jeda=2.0):
    """TC58: dasbor digambar ulang otomatis saat data berubah."""
    print("Mode pantau aktif. Tekan Ctrl+C untuk berhenti.")
    terakhir = None
    try:
        while True:
            d = dashboard.build(user, gid)
            sidik = dashboard.fingerprint(d)
            if sidik != terakhir:
                if terakhir is not None:
                    print(f"\n>> Data berubah, dasbor diperbarui {time.strftime('%H:%M:%S')}")
                cetak_dasbor(d)
                terakhir = sidik
            time.sleep(jeda)
    except KeyboardInterrupt:
        print("\nMode pantau dihentikan.")


def menu_dasbor(user, group):
    gid = group["id"]
    while True:
        d = dashboard.build(user, gid)
        if d is None:
            print("Anda bukan anggota kelompok ini.")
            return
        cetak_dasbor(d)
        print("\n1. Segarkan")
        print("2. Pantau otomatis (real-time)")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "2":
            _pantau(user, gid)
        elif pil == "0":
            return
        elif pil != "1":
            print("Pilihan tidak dikenal.")


# ---------- riwayat ----------
def menu_riwayat(user, group):
    gid = group["id"]
    f = {"member": "", "start": "", "end": "", "jenis": ""}
    while True:
        garis()
        print(f"RIWAYAT TRANSAKSI LENGKAP - {group['name']}")
        aktif = ", ".join(f"{k}={v}" for k, v in f.items() if v) or "tanpa filter"
        print(f"Filter: {aktif}")
        ok, pesan, rows = history.list_history(user, gid, **f)
        if not ok:
            tampil(False, pesan)
            f = {"member": "", "start": "", "end": "", "jenis": ""}
        elif not rows:
            print("Tidak ada transaksi.")
        else:
            for r in rows:
                print(f"{r['date']} | {r['type']:<18} | {r['member']} | "
                      f"{r['desc']} | {r['amount_text']}")
        print("\n1. Atur filter   2. Hapus filter   0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            f["member"] = input("Anggota (sebagian email, Enter=semua): ").strip()
            f["start"] = input("Dari tanggal (contoh 1 Desember 2026): ").strip()
            f["end"] = input("Sampai tanggal: ").strip()
            print("Jenis: " + ", ".join(history.TYPES))
            f["jenis"] = input("Jenis transaksi (Enter=semua): ").strip().lower()
        elif pil == "2":
            f = {"member": "", "start": "", "end": "", "jenis": ""}
        elif pil == "0":
            return


# ---------- log ----------
def menu_log(user, group):
    garis()
    print(f"LOG AKTIVITAS - {group['name']}")
    rows = activity.list_logs(user, group["id"], limit=50)
    if rows is None:
        print("Anda bukan anggota kelompok ini.")
        return
    if not rows:
        print("Belum ada aktivitas.")
    for r in rows:
        ubah = f" ({r['old']} -> {r['new']})" if r["old"] or r["new"] else ""
        print(f"{r['time']} | {r['actor']} | {r['label']} | {r['detail']}{ubah}")


# ---------- laporan ----------
def cetak_laporan(rep):
    garis()
    print(rep["title"].upper())
    for k, v in rep["info"]:
        print(f"{k:<34}: {v}")
    for t in rep["tables"]:
        print(f"\n{t['title']}")
        print("  " + " | ".join(t["columns"]))
        if not t["rows"]:
            print("  (belum ada data)")
        for r in t["rows"]:
            print("  " + " | ".join(str(c) for c in r))


def menu_laporan(user, group):
    gid = group["id"]
    while True:
        rep = report.build_report(user, gid)
        if rep is None:
            print("Anda bukan anggota kelompok ini.")
            return
        cetak_laporan(rep)
        print("\n1. Ekspor PDF")
        print("2. Ekspor Excel")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil in ("1", "2"):
            ok, pesan, _ = report.export_report(user, gid, "pdf" if pil == "1" else "excel")
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")