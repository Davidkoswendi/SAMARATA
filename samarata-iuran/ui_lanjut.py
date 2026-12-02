"""Menu terminal lanjutan: atas nama anggota, denda, tabungan, keberatan."""
from samarata import groups

from . import objections, savings, treasury
from . import payments as pay
from .ui import garis, tampil


def _pilih_anggota(user, gid, judul="Pilih anggota"):
    anggota = pay.member_list(user, gid) or []
    for i, m in enumerate(anggota, 1):
        print(f"{i}. {m['email']} - {m['role']}")
    no = input(f"{judul} (nomor): ").strip()
    if no.isdigit() and 1 <= int(no) <= len(anggota):
        return anggota[int(no) - 1]["user_id"]
    print("Nomor tidak valid.")
    return None


# ---------- TC33 ----------
def menu_catat_atas_nama(user, group):
    gid = group["id"]
    garis()
    print(f"CATAT PEMBAYARAN ATAS NAMA ANGGOTA - {group['name']}")
    uid = _pilih_anggota(user, gid)
    if uid is None:
        return
    nominal = input("Nominal (contoh Rp100.000)            : ")
    tanggal = input("Tanggal bayar (contoh 4 Desember 2026): ")
    daftar = treasury.ON_BEHALF_METHODS
    print("Metode: " + ", ".join(f"{i}. {m}" for i, m in enumerate(daftar, 1)))
    pil = input("Pilih metode (nomor)                  : ").strip()
    metode = daftar[int(pil) - 1] if pil.isdigit() and 1 <= int(pil) <= len(daftar) else pil
    ok, pesan, _ = treasury.record_for_member(user, gid, uid, nominal, tanggal, metode)
    tampil(ok, pesan)


# ---------- TC37 ----------
def menu_denda(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"DENDA KETERLAMBATAN - {group['name']}")
        info = treasury.get_late_fee(user, gid)
        print(f"Status: {info['text'] if info else '-'}")
        print("1. Aktifkan / ubah nominal denda")
        print("2. Nonaktifkan")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            nominal = input("Nominal denda (contoh Rp5.000): ")
            ok, pesan = treasury.set_late_fee(user, gid, True, nominal)
            tampil(ok, pesan)
        elif pil == "2":
            ok, pesan = treasury.set_late_fee(user, gid, False)
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")


# ---------- TC34-TC36 ----------
def menu_tabungan(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"TABUNGAN - {group['name']}")
        s = savings.summary(user, gid)
        if s is None:
            print("Anda bukan anggota kelompok ini.")
            return
        print(f"Saldo total : {s['balance_text']}")
        print(f"Target dana : {s['target_text']}")
        if s["percent"] is not None:
            print(f"Tercapai    : {s['percent']:g}%")
        print("Riwayat:")
        if not s["rows"]:
            print("  (belum ada)")
        for r in s["rows"]:
            tanda = "+" if r["kind"] == "setoran" else "-"
            print(f"  #{r['id']} {r['date_text']} {r['email']} "
                  f"{r['kind']} {tanda}{r['amount_text']}")
        bendahara = pay.can_verify(user, gid)
        ketua = groups.get_role(user["id"], gid) == groups.ROLE_KETUA
        if bendahara:
            print("\n1. Catat Setoran")
            print("2. Catat Penarikan")
        if ketua:
            print("3. Atur Target Dana")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil in ("1", "2") and bendahara:
            uid = _pilih_anggota(user, gid)
            if uid is None:
                continue
            nominal = input("Nominal (contoh Rp500.000)            : ")
            tanggal = input("Tanggal (contoh 4 Desember 2026)      : ")
            fn = savings.deposit if pil == "1" else savings.withdraw
            ok, pesan, _ = fn(user, gid, uid, nominal, tanggal)
            tampil(ok, pesan)
        elif pil == "3" and ketua:
            ok, pesan = savings.set_target(user, gid, input("Target dana (contoh Rp5.000.000): "))
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ---------- TC65-TC67 ----------
def _cetak_transaksi(r):
    baris = (f"#{r['id']} {r['kind'].upper()} putaran {r['round_no']} - "
             f"{r['email']} - {r['amount_text']} - {r['date_text']} - "
             f"{r['status'].upper()}")
    if r["fine_text"]:
        baris += f" (denda {r['fine_text']})"
    if r["corrects"]:
        baris += f" [koreksi atas #{r['corrects']}]"
    if r["corrected_by_ids"]:
        baris += " [dikoreksi oleh " + ", ".join(f"#{i}" for i in r["corrected_by_ids"]) + "]"
    print(baris)


def _cetak_jejak(t):
    print(f"Jejak transaksi #{t['payment_id']}:")
    for e in t["chain"]:
        label = "ASLI" if e["kind"] != "koreksi" else "KOREKSI"
        cat = f" - {e['note']}" if e["note"] else ""
        print(f"  [{label}] #{e['id']} {e['amount_text']} ({e['date_text']}) "
              f"oleh {e['by']} pada {e['at']}{cat}")
    for o in t["objections"]:
        print(f"  Keberatan dari {o['email']}: {o['reason']} [{o['status']}]")


def _id_input(label):
    no = input(label).strip().lstrip("#")
    if no.isdigit():
        return int(no)
    print("Nomor tidak valid.")
    return None


def menu_transaksi(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"RIWAYAT TRANSAKSI - {group['name']}")
        rows = objections.list_transactions(user, gid)
        if rows is None:
            print("Anda bukan anggota kelompok ini.")
            return
        if not rows:
            print("Belum ada transaksi.")
        for r in rows:
            _cetak_transaksi(r)
        print("\n1. Ajukan Keberatan")
        print("2. Telusuri Transaksi")
        print("3. Daftar Keberatan")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            n = _id_input("Nomor transaksi (#): ")
            if n is None:
                continue
            alasan = input("Alasan keberatan: ")
            ok, pesan, _ = objections.file_objection(user, gid, n, alasan)
            tampil(ok, pesan)
        elif pil == "2":
            n = _id_input("Nomor transaksi (#): ")
            if n is None:
                continue
            t = objections.trace(user, gid, n)
            _cetak_jejak(t) if t else print("Transaksi tidak ditemukan.")
        elif pil == "3":
            daftar = objections.list_objections(user, gid) or []
            if not daftar:
                print("Belum ada keberatan.")
            for o in daftar:
                print(f"K#{o['id']} transaksi #{o['payment_id']} ({o['amount_text']}) "
                      f"- {o['email']}: {o['reason']} [{o['status']}]")
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")


def menu_keberatan_bendahara(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"TINDAK LANJUT KEBERATAN - {group['name']}")
        daftar = [o for o in (objections.list_objections(user, gid) or [])
                  if o["status"] == objections.OB_TERBUKA]
        if not daftar:
            print("Tidak ada keberatan yang menunggu.")
            return
        for i, o in enumerate(daftar, 1):
            print(f"{i}. K#{o['id']} transaksi #{o['payment_id']} "
                  f"({o['amount_text']}) - {o['email']}: {o['reason']}")
        no = input("Nomor keberatan (Enter = kembali): ").strip()
        if not no:
            return
        if not (no.isdigit() and 1 <= int(no) <= len(daftar)):
            print("Nomor tidak valid.")
            continue
        o = daftar[int(no) - 1]
        pil = input("1. Buat koreksi   2. Tolak keberatan   0. Batal: ").strip()
        if pil == "1":
            nominal = input("Nominal koreksi (contoh Rp100.000): ")
            cat = input("Catatan koreksi (boleh kosong): ")
            ok, pesan, _ = objections.create_correction(user, gid, o["id"], nominal, cat)
            tampil(ok, pesan)
        elif pil == "2":
            ok, pesan = objections.dismiss_objection(user, gid, o["id"], input("Alasan penolakan: "))
            tampil(ok, pesan)