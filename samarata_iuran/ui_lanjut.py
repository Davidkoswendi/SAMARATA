"""Menu terminal lanjutan: atas nama anggota, denda, tabungan, keberatan."""
from samarata import groups
from samarata.rules import format_rupiah

from . import objections, savings, treasury
from . import payments as pay
from .ui import garis, tampil


def _pilih_anggota(user, gid, judul="Pilih anggota"):
    """Fungsi internal untuk mendukung pilih anggota."""
    anggota = pay.member_list(user, gid) or []
    for i, m in enumerate(anggota, 1):
        print(f"{i}. {m['email']} - {m['role']}")
    no = input(f"{judul} (nomor): ").strip()
    if no.isdigit() and 1 <= int(no) <= len(anggota):
        return anggota[int(no) - 1]["user_id"]
    print("Nomor tidak valid.")
    return None


# ----------  ----------
def menu_catat_atas_nama(user, group):
    """Menangani menu catat atas nama."""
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


# ----------  ----------
def menu_denda(user, group):
    """Menangani menu denda."""
    gid = group["id"]
    while True:
        garis()
        print(f"DENDA KETERLAMBATAN - {group['name']}")
        info = treasury.get_late_fee(user, gid)
        print(f"Denda otomatis: {'Aktif' if info and info['enabled'] else 'Nonaktif'}")
        print(f"Nominal otomatis: {format_rupiah(info['amount']) if info and info['amount'] else 'Rp0'}")
        print(f"Masa tenggang: {info['grace_days'] if info else 0} hari dari jatuh tempo")
        print("\n1. Aktifkan / ubah denda otomatis")
        print("2. Nonaktifkan denda otomatis")
        print("3. Tambah / ubah denda manual anggota")
        print("4. Bebaskan denda")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            nominal = input("Nominal denda otomatis (contoh Rp25.000): ").strip()
            tenggang = input("Masa tenggang hari (contoh 3): ").strip() or "0"
            ok, pesan = treasury.set_late_fee(user, gid, True, nominal, tenggang)
            tampil(ok, pesan)
        elif pil == "2":
            ok, pesan = treasury.set_late_fee(user, gid, False)
            tampil(ok, pesan)
        elif pil == "3":
            from samarata import db
            data = db.load()
            anggota = [m for m in data["members"]
                       if m["group_id"] == gid and m["user_id"] != user["id"]]
            if not anggota:
                print("Belum ada anggota lain.")
                continue
            for no, member in enumerate(anggota, 1):
                target = next(u for u in data["users"] if u["id"] == member["user_id"])
                print(f"{no}. {target['email']}")
            pilihan = input("Pilih anggota: ").strip()
            nominal = input("Nominal denda manual (contoh Rp10.000): ").strip()
            if pilihan.isdigit() and 1 <= int(pilihan) <= len(anggota):
                uid = anggota[int(pilihan) - 1]["user_id"]
                ok, pesan = treasury.set_manual_late_fee(user, gid, uid, nominal)
                tampil(ok, pesan)
            else:
                print("Pilihan anggota tidak valid.")
        elif pil == "4":
            ok, pesan = treasury.clear_manual_late_fee(user, gid)
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")


# ----------  ----------
def menu_tabungan(user, group):
    """Menangani menu tabungan."""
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
        nomor = {}
        berikut = 1
        if bendahara:
            nomor["setoran"] = berikut
            print(f"\n{berikut}. Catat Setoran")
            berikut += 1
            nomor["penarikan"] = berikut
            print(f"{berikut}. Catat Penarikan")
            berikut += 1
        if ketua:
            nomor["target"] = berikut
            print(f"{berikut}. Atur Target Dana")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if bendahara and pil in (str(nomor["setoran"]), str(nomor["penarikan"])):
            uid = _pilih_anggota(user, gid)
            if uid is None:
                continue
            nominal = input("Nominal (contoh Rp500.000)            : ")
            tanggal = input("Tanggal (contoh 4 Desember 2026)      : ")
            fn = (savings.deposit
                  if pil == str(nomor["setoran"])
                  else savings.withdraw)
            ok, pesan, _ = fn(user, gid, uid, nominal, tanggal)
            tampil(ok, pesan)
        elif ketua and pil == str(nomor["target"]):
            ok, pesan = savings.set_target(user, gid, input("Target dana (contoh Rp5.000.000): "))
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ----------  ----------
def _cetak_transaksi(r):
    """Fungsi internal untuk mendukung cetak transaksi."""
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
    """Fungsi internal untuk mendukung cetak jejak."""
    print(f"Jejak transaksi #{t['payment_id']}:")
    for e in t["chain"]:
        label = "ASLI" if e["kind"] != "koreksi" else "KOREKSI"
        cat = f" - {e['note']}" if e["note"] else ""
        print(f"  [{label}] #{e['id']} {e['amount_text']} ({e['date_text']}) "
              f"oleh {e['by']} pada {e['at']}{cat}")
    for o in t["objections"]:
        print(f"  Keberatan dari {o['email']}: {o['reason']} [{o['status']}]")


def _id_input(label):
    """Fungsi internal untuk mendukung id input."""
    no = input(label).strip().lstrip("#")
    if no.isdigit():
        return int(no)
    print("Nomor tidak valid.")
    return None


def menu_transaksi(user, group):
    """Menangani menu transaksi."""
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
    """Menangani menu keberatan bendahara."""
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
