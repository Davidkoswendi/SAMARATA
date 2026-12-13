"""Menu terminal untuk undian, giliran, pertukaran, dan lelang."""
from samarata import groups
from samarata.rules import format_rupiah

from . import auction, draws, exchange, payout
from . import common as c


def garis():
    """Menjalankan fungsi garis."""
    print("=" * 50)


def tampil(ok, pesan):
    """Menampilkan pesan hasil operasi kepada pengguna."""
    print(("[OK] " if ok else "[GAGAL] ") + pesan)


def _ketua(user, gid):
    """Fungsi internal untuk mendukung ketua."""
    return groups.get_role(user["id"], gid) == groups.ROLE_KETUA


def _pilih_anggota(user, gid, judul, kecuali=None):
    """Fungsi internal untuk mendukung pilih anggota."""
    rows = [r for r in (draws.members(user, gid) or []) if r["user_id"] != kecuali]
    for i, r in enumerate(rows, 1):
        print(f"{i}. {r['email']} - {r['role']}")
    no = input(f"{judul} (nomor): ").strip()
    if no.isdigit() and 1 <= int(no) <= len(rows):
        return rows[int(no) - 1]["user_id"]
    print("Nomor tidak valid.")
    return None


def _angka(teks):
    """Fungsi internal untuk mendukung angka."""
    t = str(teks).strip().lstrip("#")
    return int(t) if t.isdigit() else None


# ---------- giliran dan undian ----------
def cetak_overview(o):
    """Mencetak informasi overview."""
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


def menu_jalankan_undian(user, group):
    """Menangani menu jalankan undian."""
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
    ok, pesan, rec = draws.run_draw(user, gid)
    if not ok:
        tampil(False, pesan)
        return
    tampil(True, pesan)


def menu_atur_urutan(user, group):
    """Ketua menyusun ulang nomor giliran sebelum putaran pertama."""
    gid = group["id"]
    o = draws.overview(user, gid)
    if o is None:
        print("Anda bukan anggota kelompok ini.")
        return
    if not _ketua(user, gid):
        tampil(False, "Hanya ketua yang dapat mengatur nomor giliran.")
        return
    if o["mode"] != c.MODE_TETAP:
        tampil(False, "Pengaturan nomor hanya tersedia untuk mode urutan tetap.")
        return
    if o["round"] > 1:
        tampil(False, "Nomor giliran tidak dapat diubah setelah putaran berjalan.")
        return

    sisa = draws.members(user, gid) or []
    urutan = []
    while sisa:
        print(f"\nPilih anggota untuk nomor giliran {len(urutan) + 1}:")
        for i, anggota in enumerate(sisa, 1):
            print(f"{i}. {anggota['email']} - {anggota['role']}")
        pilihan = input("Nomor anggota (0 untuk batal): ").strip()
        if pilihan == "0":
            print("Pengaturan dibatalkan.")
            return
        if not pilihan.isdigit() or not 1 <= int(pilihan) <= len(sisa):
            print("Nomor tidak valid.")
            continue
        urutan.append(sisa.pop(int(pilihan) - 1)["user_id"])

    tampil(*draws.set_mode(user, gid, c.MODE_TETAP, urutan))


def menu_riwayat_undian(user, group):
    """Menangani menu riwayat undian."""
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
    """Menangani menu riwayat penerima."""
    garis()
    print(f"RIWAYAT PENERIMA DANA - {group['name']}")
    rows = payout.list_handovers(user, group["id"]) or []
    if not rows:
        print("Belum ada penyerahan dana.")
    for r in rows:
        print(f"Putaran {r['round_no']}: {r['email']} - dana "
              f"{format_rupiah(r['collected'])} - biaya admin "
              f"bersih {format_rupiah(r['net'])}")


def menu_penyerahan(user, group):
    """Menangani menu penyerahan."""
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
    print(f"Jumlah bersih       : {format_rupiah(p['net'])}")
    if p["paid_count"] < p["member_count"]:
        print("PERHATIAN: belum semua anggota lunas.")
    if input("Catat penyerahan ini? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    ok, pesan, _ = payout.record_handover(user, gid)
    tampil(ok, pesan)


def menu_giliran(user, group):
    """Menangani menu giliran."""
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
        if ketua:  # : anggota biasa tidak melihat menu ini
            print("3. Jalankan Undian")
            print("4. Catat Penyerahan Dana")
            if o["mode"] == c.MODE_TETAP and o["round"] == 1:
                print("5. Atur Nomor Giliran")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            menu_riwayat_undian(user, group)
        elif pil == "2":
            menu_riwayat_penerima(user, group)
        elif pil == "3" and ketua:
            menu_jalankan_undian(user, group)
        elif pil == "4" and ketua:
            menu_penyerahan(user, group)
        elif (pil == "5" and ketua and o["mode"] == c.MODE_TETAP
              and o["round"] == 1):
            menu_atur_urutan(user, group)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ---------- pertukaran giliran ----------
def menu_tukar(user, group):
    """Menangani menu tukar."""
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
    """Menangani menu lelang."""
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
        if ketua:  # 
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
