"""Menu terminal untuk undian, giliran, pertukaran, dan lelang."""
import time

from samarata import groups
from samarata.rules import format_rupiah

from . import auction, draws, exchange, payout
from . import common as c


def garis():
    print("=" * 50)


def tampil(ok, pesan):
    print(("[OK] " if ok else "[GAGAL] ") + pesan)


def _ketua(user, gid):
    return groups.get_role(user["id"], gid) == groups.ROLE_KETUA


def _pilih_anggota(user, gid, judul, kecuali=None):
    rows = [r for r in (draws.members(user, gid) or []) if r["user_id"] != kecuali]
    for i, r in enumerate(rows, 1):
        print(f"{i}. {r['email']} - {r['role']}")
    no = input(f"{judul} (nomor): ").strip()
    if no.isdigit() and 1 <= int(no) <= len(rows):
        return rows[int(no) - 1]["user_id"]
    print("Nomor tidak valid.")
    return None


def _angka(teks):
    t = str(teks).strip().lstrip("#")
    return int(t) if t.isdigit() else None


# ---------- giliran dan undian ----------
def cetak_overview(o):
    nama = "Urutan Tetap" if o["mode"] == c.MODE_TETAP else "Undian Acak"
    print(f"Mode giliran     : {nama}")
    putaran = f"{o['round']}" + (f" dari {o['total_rounds']}" if o["total_rounds"] else "")
    print(f"Putaran berjalan : {putaran}")
    for r in o["rows"]:
        print(f"  Giliran {r['no']}: {r['email']} - {r['status']}")
    if o["belum_menang"]:
        print("Belum menang     : " + ", ".join(o["belum_menang"]))
    if o["tanpa_nomor"]:
        print("Belum bernomor   : " + ", ".join(o["tanpa_nomor"]))


def _animasi(names, winner):
    for i, f in enumerate(draws.animation_frames(names, winner, steps=25)):
        print("\r  >> " + f.ljust(40), end="", flush=True)
        time.sleep(0.05 + i * 0.006)
    print()


def menu_jalankan_undian(user, group):
    gid = group["id"]
    o = draws.overview(user, gid)
    if o and o["mode"] == c.MODE_TETAP:
        print("Kelompok memakai mode urutan tetap. Tidak ada undian.")
        return
    garis()
    print(f"JALANKAN UNDIAN - putaran {o['round'] if o else '?'}")
    print("Peserta (belum menang): " + ", ".join(draws.eligible(user, gid) or []))
    if input("Mulai undian? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    animasi = input("Tampilkan animasi? (y/n): ").strip().lower() == "y"
    ok, pesan, rec = draws.run_draw(user, gid, animated=animasi)
    if not ok:
        tampil(False, pesan)
        return
    if animasi:
        hasil = draws.list_draws(user, gid)[-1]
        _animasi(hasil["participant_emails"], hasil["winner_email"])
    tampil(True, pesan)


def menu_riwayat_undian(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"RIWAYAT HASIL UNDIAN - {group['name']}")
        rows = draws.list_draws(user, gid) or []
        if not rows:
            print("Belum ada undian.")
            return
        for r in rows:
            seg = "" if r["valid"] else "  [PERINGATAN: data tidak sesuai sidik]"
            print(f"#{r['id']} putaran {r['round_no']} - pemenang {r['winner_email']} "
                  f"({r['time']}){seg}")
        no = _angka(input("Nomor hasil untuk detail (Enter = kembali): ") or "x")
        if no is None:
            return
        d = next((x for x in rows if x["id"] == no), None)
        if d is None:
            print("Nomor tidak ditemukan.")
            continue
        print(f"Waktu pelaksanaan : {d['time']}")
        print(f"Tampilan          : {d['display']}")
        print("Daftar peserta    : " + ", ".join(d["participant_emails"]))
        print(f"Pemenang          : {d['winner_email']}")
        pil = input("1. Coba ubah  2. Coba hapus  0. Kembali: ").strip()
        if pil == "1":
            tampil(*draws.change_draw(user, gid, no))
        elif pil == "2":
            tampil(*draws.delete_draw(user, gid, no))


def menu_riwayat_penerima(user, group):
    garis()
    print(f"RIWAYAT PENERIMA DANA - {group['name']}")
    rows = payout.list_handovers(user, group["id"]) or []
    if not rows:
        print("Belum ada penyerahan dana.")
    for r in rows:
        print(f"Putaran {r['round_no']}: {r['email']} - dana "
              f"{format_rupiah(r['collected'])} - biaya admin "
              f"{format_rupiah(r['fee_amount'])} - bersih {format_rupiah(r['net'])}")


def menu_penyerahan(user, group):
    gid = group["id"]
    ok, pesan, p = payout.preview(user, gid)
    if not ok:
        tampil(False, pesan)
        return
    garis()
    print(f"CATAT PENYERAHAN DANA - putaran {p['round']}")
    print(f"Penerima            : {p['recipient_email']}")
    print(f"Dana terkumpul      : {format_rupiah(p['collected'])} "
          f"({p['paid_count']} dari {p['member_count']} anggota lunas)")
    print(f"Biaya administrasi  : {p['fee_text']} = {format_rupiah(p['fee_amount'])}")
    print(f"Jumlah bersih       : {format_rupiah(p['net'])}")
    if p["paid_count"] < p["member_count"]:
        print("PERHATIAN: belum semua anggota lunas.")
    if input("Catat penyerahan ini? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    ok, pesan, _ = payout.record_handover(user, gid)
    tampil(ok, pesan)


def menu_atur_mode(user, group):
    gid = group["id"]
    garis()
    print("ATUR MODE GILIRAN")
    print("1. Undian Acak")
    print("2. Urutan Tetap")
    pil = input("Pilih mode: ").strip()
    if pil == "1":
        tampil(*draws.set_mode(user, gid, c.MODE_UNDIAN))
    elif pil == "2":
        rows = draws.members(user, gid) or []
        for i, r in enumerate(rows, 1):
            print(f"{i}. {r['email']}")
        teks = input("Urutan penerima (nomor dipisah koma, contoh 2,1,3): ")
        try:
            ids = [rows[int(x) - 1]["user_id"] for x in teks.split(",")
                   if x.strip()]
        except (ValueError, IndexError):
            print("Urutan tidak valid.")
            return
        tampil(*draws.set_mode(user, gid, c.MODE_TETAP, ids))
    else:
        print("Pilihan tidak dikenal.")


def menu_giliran(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"GILIRAN DAN UNDIAN - {group['name']}")
        o = draws.overview(user, gid)
        if o is None:
            print("Anda bukan anggota kelompok ini.")
            return
        cetak_overview(o)
        ketua = _ketua(user, gid)
        print("\n1. Riwayat Hasil Undian")
        print("2. Riwayat Penerima Dana")
        if ketua:  # TC49: anggota biasa tidak melihat menu ini
            print("3. Jalankan Undian")
            print("4. Atur Mode Giliran")
            print("5. Catat Penyerahan Dana")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            menu_riwayat_undian(user, group)
        elif pil == "2":
            menu_riwayat_penerima(user, group)
        elif pil == "3" and ketua:
            menu_jalankan_undian(user, group)
        elif pil == "4" and ketua:
            menu_atur_mode(user, group)
        elif pil == "5" and ketua:
            menu_penyerahan(user, group)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ---------- pertukaran giliran ----------
def menu_tukar(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"TUKAR GILIRAN - {group['name']}")
        rows = exchange.list_swaps(user, gid)
        if rows is None:
            print("Anda bukan anggota kelompok ini.")
            return
        if not rows:
            print("Belum ada pengajuan.")
        for s in rows:
            cat = f" ({s['note']})" if s["note"] else ""
            print(f"#{s['id']} {s['a_email']} (giliran {s['a_slot']}) <-> "
                  f"{s['b_email']} (giliran {s['b_slot']}) - {s['status'].upper()}{cat}")
        ketua = _ketua(user, gid)
        print("\n1. Ajukan Pertukaran")
        print("2. Tanggapi Pengajuan (anggota tujuan)")
        print("3. Batalkan Pengajuan Saya")
        if ketua:
            print("4. Putuskan Pertukaran (ketua)")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            uid = _pilih_anggota(user, gid, "Tukar dengan", kecuali=user["id"])
            if uid is not None:
                tampil(*exchange.request_swap(user, gid, uid)[:2])
        elif pil in ("2", "3") or (pil == "4" and ketua):
            n = _angka(input("Nomor pengajuan (#): "))
            if n is None:
                print("Nomor tidak valid.")
                continue
            if pil == "2":
                setuju = input("1. Setuju  2. Tolak: ").strip() == "1"
                tampil(*exchange.respond_swap(user, gid, n, setuju)[:2])
            elif pil == "3":
                tampil(*exchange.cancel_swap(user, gid, n)[:2])
            else:
                setuju = input("1. Setujui  2. Tolak: ").strip() == "1"
                cat = "" if setuju else input("Alasan penolakan (boleh kosong): ")
                tampil(*exchange.decide_swap(user, gid, n, setuju, cat)[:2])
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ---------- lelang ----------
def menu_lelang(user, group):
    gid = group["id"]
    while True:
        garis()
        print(f"LELANG NOMOR URUT - {group['name']}")
        rows = auction.list_auctions(user, gid)
        if rows is None:
            print("Anda bukan anggota kelompok ini.")
            return
        if not rows:
            print("Belum ada lelang.")
        for a in rows:
            print(f"Lelang #{a['id']} nomor urut {a['slot']} "
                  f"(pemegang {a['holder_email']}) - {a['status'].upper()}")
            for b in a["bids"]:
                print(f"    {b['email']} menawar {b['amount_text']} ({b['time']})")
            if a["winner_email"]:
                print(f"    Pemenang: {a['winner_email']} ({a['winning_text']})")
            if a["valid"] is False:
                print("    [PERINGATAN: data tidak sesuai sidik]")
        ketua = _ketua(user, gid)
        print("\n1. Pasang Penawaran")
        print("2. Coba Ubah Hasil Lelang")
        if ketua:  # TC49
            print("3. Buka Lelang")
            print("4. Tutup Lelang dan Tetapkan Pemenang")
            print("5. Batalkan Lelang")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil in ("1", "2") or (pil in ("4", "5") and ketua):
            n = _angka(input("Nomor lelang (#): "))
            if n is None:
                print("Nomor tidak valid.")
                continue
            if pil == "1":
                tampil(*auction.place_bid(user, gid, n,
                                          input("Penawaran (contoh Rp50.000): "))[:2])
            elif pil == "2":
                tampil(*auction.change_auction_result(user, gid, n))
            elif pil == "4":
                tampil(*auction.close_auction(user, gid, n)[:2])
            else:
                tampil(*auction.cancel_auction(user, gid, n)[:2])
        elif pil == "3" and ketua:
            tampil(*auction.open_auction(user, gid, input("Nomor urut yang dilelang: "))[:2])
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")