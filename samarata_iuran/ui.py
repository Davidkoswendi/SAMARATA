"""Menu terminal untuk fitur iuran (dipanggil lewat plugin.py)."""
import webbrowser
from pathlib import Path

from samarata import rules

from . import payments as pay


def garis():
    """Menjalankan fungsi garis."""
    print("=" * 50)


def tampil(ok, pesan):
    """Menampilkan pesan hasil operasi kepada pengguna."""
    print(("[OK] " if ok else "[GAGAL] ") + pesan)


def menu_konfirmasi(user, group):
    """Menangani menu konfirmasi."""
    garis()
    print(f"KONFIRMASI PEMBAYARAN - {group['name']}")
    a = rules.get_rules(user, group["id"])
    if a and a["diatur"]:
        print(f"Iuran putaran {a['completed_rounds'] + 1}: "
              f"{rules.format_rupiah(a['iuran'])}")
    nominal = input("Nominal (contoh Rp100.000)            : ")
    tanggal = input("Tanggal bayar (contoh 4 Desember 2026): ")
    print("Metode: " + ", ".join(f"{i}. {m}" for i, m in enumerate(pay.METHODS, 1)))
    pil = input("Pilih metode (nomor)                  : ").strip()
    metode = (pay.METHODS[int(pil) - 1]
              if pil.isdigit() and 1 <= int(pil) <= len(pay.METHODS) else pil)
    while True:
        bukti = input("Lokasi foto bukti JPG/PNG: ").strip()
        if not bukti:
            tampil(False, "Foto bukti wajib diisi.")
            continue
        valid, pesan_bukti, _ = pay._cek_bukti(bukti)
        if valid:
            break
        tampil(False, pesan_bukti)

    ok, pesan, _ = pay.confirm_payment(user, group["id"], nominal, tanggal,
                                       metode, bukti)
    tampil(ok, pesan)


def menu_status(user, group):
    """Menangani menu status."""
    garis()
    print(f"STATUS PEMBAYARAN - {group['name']}")
    s = pay.payment_statuses(user, group["id"])
    if s is None:
        print("Anda bukan anggota kelompok ini.")
        return
    print(f"Putaran berjalan: {s['round']}")
    if s["due"]:
        print(f"Jatuh tempo     : {pay.format_date(s['due'].isoformat())}")
    for r in s["rows"]:
        cat = f" ({r['catatan']})" if r["catatan"] else ""
        print(f"- {r['email']} [{r['role']}]: {r['status'].upper()}{cat}")


def menu_saya(user, group):
    """Menangani menu saya."""
    garis()
    print(f"RIWAYAT PEMBAYARAN SAYA - {group['name']}")
    rows = pay.my_payments(user, group["id"]) or []
    if not rows:
        print("Belum ada pembayaran.")
    for r in rows:
        print(f"#{r['id']} putaran {r['round_no']} - {r['amount_text']} - "
              f"{r['date_text']} - {r['method']} - {r['status'].upper()}")
        if r["reject_reason"]:
            print(f"    Alasan ditolak: {r['reject_reason']}")


def menu_verifikasi(user, group):
    """Menangani menu verifikasi."""
    gid = group["id"]
    while True:
        garis()
        print(f"VERIFIKASI PEMBAYARAN - {group['name']}")
        rows = pay.pending_payments(user, gid)
        if rows is None:
            tampil(False, "Akses ditolak: hanya bendahara yang dapat memverifikasi pembayaran.")
            return
        if not rows:
            print("Tidak ada pembayaran yang menunggu verifikasi.")
            return
        for i, r in enumerate(rows, 1):
            print(f"{i}. {r['email']} - {r['amount_text']} - {r['date_text']} - {r['method']}")
        no = input("Nomor pembayaran (Enter = kembali): ").strip()
        if not no:
            return
        if not (no.isdigit() and 1 <= int(no) <= len(rows)):
            print("Nomor tidak valid.")
            continue
        r = rows[int(no) - 1]
        garis()
        print(f"Anggota          : {r['email']}")
        print(f"Nominal dibayar  : {r['amount_text']} (iuran {r['expected_text']})")
        print(f"Tanggal / metode : {r['date_text']} / {r['method']}")
        if r["proof_abs"]:
            print(f"Bukti            : {r['proof_abs']}")
            if input("Buka foto bukti? (y/n): ").strip().lower() == "y":
                webbrowser.open(Path(r["proof_abs"]).as_uri())
        else:
            print("Bukti            : tidak dilampirkan")
        pil = input("1. Verifikasi   2. Tolak   0. Batal: ").strip()
        if pil == "1":
            ok, pesan, _ = pay.verify_payment(user, gid, r["id"])
            tampil(ok, pesan)
        elif pil == "2":
            alasan = input("Alasan penolakan: ")
            ok, pesan, _ = pay.reject_payment(user, gid, r["id"], alasan)
            tampil(ok, pesan)


def menu_bendahara(user, group):
    """Menangani menu bendahara."""
    gid = group["id"]
    while True:
        garis()
        print(f"ATUR BENDAHARA - {group['name']}")
        anggota = pay.member_list(user, gid) or []
        for i, m in enumerate(anggota, 1):
            print(f"{i}. {m['email']} - {m['role']}")
        print("\n1. Tunjuk bendahara")
        print("2. Cabut bendahara")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil in ("1", "2"):
            no = input("Nomor anggota: ").strip()
            if no.isdigit() and 1 <= int(no) <= len(anggota):
                ok, pesan = pay.set_treasurer(user, gid, anggota[int(no) - 1]["user_id"],
                                              jadikan=(pil == "1"))
                tampil(ok, pesan)
            else:
                print("Nomor tidak valid.")
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")
