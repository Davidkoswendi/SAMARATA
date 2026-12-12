"""SAMARATA - aplikasi terminal. Jalankan: python main.py"""
from samarata import auth, groups, plugins, rules
from samarata.ui import baca_sandi
from samarata_iuran import savings
from samarata_undian import common as undian_common
from samarata_undian import draws

PLUGINS = plugins.load_plugins()  # fitur dari repo lain, kalau foldernya ada

def garis():
    print("=" * 50)


def tampil(ok, pesan):
    print(("[OK] " if ok else "[GAGAL] ") + pesan)


# ---------- akun ----------
def menu_daftar():
    garis()
    print("PENDAFTARAN AKUN")
    phone = input("Nomor HP    : ")
    email = input("Email       : ")
    password = baca_sandi("Kata sandi  : ")
    ok, pesan = auth.register(phone, email, password)
    tampil(ok, pesan)
    return ok


def menu_login():
    garis()
    print("LOGIN")
    ident = input("Email / No. HP : ")
    password = baca_sandi("Kata sandi     : ")
    ok, pesan, user = auth.login(ident, password)
    tampil(ok, pesan)
    return user


# ---------- tampilan aturan ----------
def cetak_aturan(a):
    if a["diatur"]:
        print(f"Nominal iuran       : {rules.format_rupiah(a['iuran'])}")
        print(f"Periode             : {a['period']}")
        print(f"Tanggal jatuh tempo : {a['due_day']}")
        print(f"Jumlah putaran      : {a['rounds']}")
    else:
        print("Aturan iuran belum diatur oleh ketua.")
    print(f"Biaya administrasi  : {a['fee_text']}")
    print(f"Putaran selesai     : {a['completed_rounds']}")


def gabung_dengan_pratinjau(user, kode):
    """Tampilkan biaya administrasi SEBELUM bergabung (TC20)."""
    ok, pesan, info = rules.preview_invitation(user, kode)
    if not ok:
        tampil(False, pesan)
        return
    garis()
    print(f"Anda diundang ke: {info['name']} ({info['type']})")
    print(f"Jumlah anggota  : {info['members']}")
    cetak_aturan(info["aturan"])
    garis()
    if input("Gabung ke kelompok ini? (y/n): ").strip().lower() != "y":
        print("Dibatalkan.")
        return
    ok, pesan, _ = groups.join(user, kode)
    tampil(ok, pesan)


# ---------- aturan kelompok ----------
def _tanya(label, lama=None, teks=None):
    """Tanya satu kolom. Saat mengedit, Enter kosong = pakai nilai lama."""
    petunjuk = f" [{teks}]" if lama is not None else ""
    nilai = input(f"{label}{petunjuk}: ").strip()
    if nilai:
        return nilai
    return str(lama) if lama is not None else ""


def pilih_biaya(lama_tipe=None, lama_nilai=None):
    print("Jenis biaya administrasi:")
    print("  1. Nominal tetap")
    print("  2. Persentase dari dana yang diterima penerima")
    nama = {rules.FEE_NOMINAL: "1", rules.FEE_PERSEN: "2"}
    pil = input("Pilih jenis (nomor)"
                + (f" [{nama[lama_tipe]}]" if lama_tipe else "") + ": ").strip()
    tipe = {"1": rules.FEE_NOMINAL, "2": rules.FEE_PERSEN}.get(pil, lama_tipe or "")
    # nilai lama hanya dipakai bila jenisnya tidak diganti
    lama = lama_nilai if (lama_tipe == tipe and lama_nilai is not None) else None
    if tipe == rules.FEE_PERSEN:
        teks = f"{lama:g}%" if lama is not None else None
        nilai = _tanya("Persentase (contoh 2)", lama, teks)
    else:
        teks = rules.format_rupiah(lama) if lama is not None else None
        nilai = _tanya("Nominal (contoh Rp10.000)", lama, teks)
    return tipe, nilai


def menu_atur_lengkap(user, group, baru=False):
    """Isi/ubah aturan. baru=True: dipanggil tepat setelah kelompok dibuat."""
    gid = group["id"]
    while True:
        a = rules.get_rules(user, gid) or {}
        ada = bool(a.get("diatur"))
        garis()
        print("ISI ATURAN KELOMPOK" if baru else "ATUR ATURAN KELOMPOK")
        if ada:
            print("(Kosongkan lalu Enter untuk memakai nilai saat ini)")

        iuran = _tanya("Nominal iuran (contoh Rp100.000)",
                       a.get("iuran") if ada else None,
                       rules.format_rupiah(a["iuran"]) if ada else None)
        tipe, nilai = pilih_biaya(a.get("fee_type") if ada else None,
                                  a.get("fee_value") if ada else None)
        print("Periode: " + ", ".join(f"{i}. {p}"
                                      for i, p in enumerate(rules.PERIODS, 1)))
        lama_periode = a.get("period") if ada else None
        pp = input("Pilih periode (nomor)"
                   + (f" [{lama_periode}]" if lama_periode else "") + ": ").strip()
        if pp.isdigit() and 1 <= int(pp) <= len(rules.PERIODS):
            periode = rules.PERIODS[int(pp) - 1]
        else:
            periode = lama_periode or ""
        tanggal = _tanya("Tanggal jatuh tempo (1-31)",
                         a.get("due_day") if ada else None,
                         a.get("due_day") if ada else None)
        putaran = _tanya("Jumlah putaran",
                         a.get("rounds") if ada else None,
                         a.get("rounds") if ada else None)

        ok, pesan, hasil = rules.set_rules(user, gid, iuran, tipe, nilai,
                                           periode, tanggal, putaran)
        tampil(ok, pesan)
        if ok:
            garis()
            cetak_aturan(hasil)
            return
        if input("Coba isi ulang? (y/n): ").strip().lower() != "y":
            if baru:
                print("Aturan bisa diatur nanti: Buka Kelompok > Aturan Kelompok.")
            return


def menu_aturan(user, group):
    gid = group["id"]
    while True:
        ketua = groups.get_role(user["id"], gid) == groups.ROLE_KETUA
        garis()
        print(f"ATURAN KELOMPOK - {group['name']}")
        cetak_aturan(rules.get_rules(user, gid))
        if ketua:
            print("\n1. Atur Aturan Lengkap")
            print("2. Ubah Biaya Administrasi")
            print("3. Tandai Putaran Selesai (simulasi)")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1" and ketua:
            menu_atur_lengkap(user, group)
        elif pil == "2" and ketua:
            garis()
            a = rules.get_rules(user, gid)
            tipe, nilai = pilih_biaya(a.get("fee_type"), a.get("fee_value"))
            ok, pesan, _ = rules.set_admin_fee(user, gid, tipe, nilai)
            tampil(ok, pesan)
        elif pil == "3" and ketua:
            ok, pesan = rules.complete_round(user, gid)
            tampil(ok, pesan)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


# ---------- kelompok ----------
def menu_buat_kelompok(user):
    garis()
    print("BUAT KELOMPOK")
    jenis = list(groups.GROUP_TYPES)
    print("Jenis kelompok:")
    for i, j in enumerate(jenis, 1):
        print(f"  {i}. {j}")
    pil = input("Pilih jenis (nomor) : ").strip()
    tipe = jenis[int(pil) - 1] if pil.isdigit() and 1 <= int(pil) <= len(jenis) else ""

    if tipe == "Tabungan":
        garis()
        print("BUAT TABUNGAN")
        nama = input("Nama tabungan       : ").strip()
        target = input("Target dana         : ").strip()
        setoran = input("Setoran per bulan   : ").strip()

        if not nama or not target or not setoran:
            tampil(False, "Nama, target dana, dan setoran wajib diisi.")
            return
        if not rules.parse_rupiah(target):
            tampil(False, "Target dana tidak valid. Contoh: Rp5.000.000.")
            return
        if not rules.parse_rupiah(setoran):
            tampil(False, "Setoran per bulan tidak valid. Contoh: Rp100.000.")
            return

        ok, pesan, group = groups.create_group(user, nama, tipe)
        tampil(ok, pesan)
        if ok:
            ok_target, pesan_target = savings.set_target(user, group["id"], target)
            tampil(ok_target, pesan_target)
            ok_aturan, pesan_aturan, _ = rules.set_rules(
                user, group["id"], setoran, rules.FEE_NOMINAL,
                "Rp0", "Bulanan", "1", "1",
            )
            tampil(ok_aturan, pesan_aturan)
        return

    if tipe == "Arisan":
        garis()
        print("BUAT ARISAN")
        nama = input("Nama kelompok       : ").strip()
        iuran = input("Nominal iuran       : ").strip()
        print("Periode:")
        for no, periode in enumerate(rules.PERIODS, 1):
            print(f"  {no}. {periode}")
        periode_pilihan = input("Pilih periode (nomor): ").strip()
        periode = rules.PERIODS[int(periode_pilihan) - 1] if periode_pilihan.isdigit() and 1 <= int(periode_pilihan) <= len(rules.PERIODS) else ""
        tanggal = input("Tanggal jatuh tempo : ").strip()
        putaran = input("Jumlah putaran      : ").strip()
        print("Mode giliran:")
        print("  1. Undian acak")
        print("  2. Urutan tetap")
        mode_pilihan = input("Pilih mode (nomor)  : ").strip() or "1"

        if not nama or not iuran or not periode or not tanggal or not putaran:
            tampil(False, "Nama, nominal iuran, periode, tanggal jatuh tempo, dan jumlah putaran wajib diisi.")
            return
        if not rules.parse_rupiah(iuran):
            tampil(False, "Nominal iuran tidak valid. Contoh: Rp100.000.")
            return
        if not tanggal.isdigit() or not 1 <= int(tanggal) <= 31:
            tampil(False, "Tanggal jatuh tempo harus angka 1 sampai 31.")
            return
        if not putaran.isdigit() or not 1 <= int(putaran) <= groups.MAX_MEMBERS:
            tampil(False, f"Jumlah putaran harus angka 1 sampai {groups.MAX_MEMBERS}.")
            return
        if mode_pilihan not in ("1", "2"):
            tampil(False, "Pilihan mode giliran tidak valid.")
            return

        ok, pesan, group = groups.create_group(user, nama, tipe)
        tampil(ok, pesan)
        if ok:
            ok_aturan, pesan_aturan, _ = rules.set_rules(
                user, group["id"], iuran, rules.FEE_NOMINAL,
                "Rp0", periode, tanggal, putaran,
            )
            tampil(ok_aturan, pesan_aturan)
            mode = undian_common.MODE_TETAP if mode_pilihan == "2" else undian_common.MODE_UNDIAN
            urutan = [user["id"]] if mode == undian_common.MODE_TETAP else None
            ok_mode, pesan_mode = draws.set_mode(user, group["id"], mode, urutan)
            tampil(ok_mode, pesan_mode)
        return

    nama = input("Nama kelompok       : ").strip()
    ok, pesan, group = groups.create_group(user, nama, tipe)
    tampil(ok, pesan)
    if ok:
        menu_atur_lengkap(user, group, baru=True)  # langsung isi aturan


def menu_gabung(user):
    garis()
    print("GABUNG KELOMPOK")
    kode = input("Masukkan kode atau tautan undangan: ")
    gabung_dengan_pratinjau(user, kode)


def menu_undang(user, group):
    while True:
        garis()
        print(f"UNDANG ANGGOTA - {group['name']}")
        print("1. Kode Undangan")
        print("2. Tautan")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            ok, pesan, kode = groups.invite_by_code(user, group["id"])
            tampil(ok, pesan)
            if ok:
                print("Bagikan kode ini ke calon anggota:", kode)
        elif pil == "2":
            ok, pesan, link = groups.invite_by_link(user, group["id"])
            tampil(ok, pesan)
            if ok:
                print("Bagikan tautan ini ke calon anggota:", link)
        elif pil == "0":
            return
        else:
            print("Pilihan tidak dikenal.")


def menu_kelompok(user, group):
    while True:
        peran = groups.get_role(user["id"], group["id"])
        garis()
        print(f"KELOMPOK: {group['name']} ({group['type']})")
        print(f"Peran Anda: {peran}")
        print("1. Lihat Anggota")
        if groups.can_invite(user, group["id"]):  # TC15: hanya ketua
            print("2. Undang Anggota")
        print("3. Aturan Kelompok")
        tambahan = plugins.group_items(PLUGINS, user, group)  # menu dari repo lain
        for i, (label, _) in enumerate(tambahan, 4):
            print(f"{i}. {label}")
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            for m in groups.list_members(user, group["id"]):
                print(f"- {m['email']} ({m['phone']}) - {m['role']}")
        elif pil == "2" and groups.can_invite(user, group["id"]):
            menu_undang(user, group)
        elif pil == "3":
            menu_aturan(user, group)
        elif pil.isdigit() and 4 <= int(pil) < 4 + len(tambahan):
            tambahan[int(pil) - 4][1](user, group)
        elif pil == "0":
            return
        else:
            print("Menu tidak tersedia.")


def beranda(user):
    while True:
        garis()
        print(f"BERANDA - {user['email']}")
        daftar = groups.my_groups(user)
        if not daftar:
            print("Anda belum mengikuti kelompok apa pun.")
        else:
            for i, item in enumerate(daftar, 1):
                g = item["group"]
                print(f"{i}. {g['name']} ({g['type']}) - {item['role']}")
        print("\n1. Buat Kelompok")
        print("2. Gabung Kelompok")
        print("3. Buka Kelompok")
        print("0. Logout")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            menu_buat_kelompok(user)
        elif pil == "2":
            menu_gabung(user)
        elif pil == "3":
            if not daftar:
                print("Anda belum punya kelompok.")
                continue
            no = input("Nomor kelompok: ").strip()
            if no.isdigit() and 1 <= int(no) <= len(daftar):
                menu_kelompok(user, daftar[int(no) - 1]["group"])
            else:
                print("Nomor tidak valid.")
        elif pil == "0":
            print("Anda telah logout.")
            return
        else:
            print("Pilihan tidak dikenal.")


def main():
    while True:
        garis()
        print("SAMARATA - Satuan Masalah Arisan Bersara & Tabungan")
        if PLUGINS:
            print("Fitur tambahan: " + ", ".join(
                getattr(m, "NAMA", getattr(m, "__name__", "?")) for m in PLUGINS))
        print("1. Daftar")
        print("2. Login")
        print("0. Keluar")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            if menu_daftar():
                print("Silakan login untuk melanjutkan.")
        elif pil == "2":
            user = menu_login()
            if user:
                beranda(user)
        elif pil == "0":
            print("Sampai jumpa!")
            break
        else:
            print("Pilihan tidak dikenal.")


if __name__ == "__main__":
    main()