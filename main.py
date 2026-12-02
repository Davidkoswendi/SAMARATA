"""SAMARATA - aplikasi terminal. Jalankan: python main.py"""
from samarata import auth, groups
from samarata.ui import baca_sandi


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


# ---------- kelompok ----------
def menu_buat_kelompok(user):
    garis()
    print("BUAT KELOMPOK")
    jenis = list(groups.GROUP_TYPES)
    print("Jenis kelompok:")
    for i, j in enumerate(jenis, 1):
        print(f"  {i}. {j}")
    nama = input("Nama kelompok       : ")
    pil = input("Pilih jenis (nomor) : ").strip()
    tipe = jenis[int(pil) - 1] if pil.isdigit() and 1 <= int(pil) <= len(jenis) else ""
    ok, pesan, _ = groups.create_group(user, nama, tipe)
    tampil(ok, pesan)


def menu_gabung(user):
    garis()
    print("GABUNG KELOMPOK")
    kode = input("Masukkan kode atau tautan undangan: ")
    ok, pesan, _ = groups.join(user, kode)
    tampil(ok, pesan)


def menu_undangan_masuk(user):
    garis()
    print("UNDANGAN MASUK")
    pending = groups.pending_invitations(user)
    if not pending:
        print("Tidak ada undangan yang menunggu.")
        return
    for i, p in enumerate(pending, 1):
        print(f"{i}. {p['group']['name']} ({p['group']['type']})")
    pil = input("Nomor undangan yang diterima (Enter = kembali): ").strip()
    if pil.isdigit() and 1 <= int(pil) <= len(pending):
        kode = pending[int(pil) - 1]["invitation"]["code"]
        ok, pesan, _ = groups.join(user, kode)
        tampil(ok, pesan)


def menu_undang(user, group):
    while True:
        garis()
        print(f"UNDANG ANGGOTA - {group['name']}")
        print("1. Kode Undangan")
        print("2. Tautan")
        print("3. Nomor HP")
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
        elif pil == "3":
            phone = input("Nomor HP calon anggota: ")
            ok, pesan, _ = groups.invite_by_phone(user, group["id"], phone)
            tampil(ok, pesan)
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
        print("0. Kembali")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            for m in groups.list_members(user, group["id"]):
                print(f"- {m['email']} ({m['phone']}) - {m['role']}")
        elif pil == "2" and groups.can_invite(user, group["id"]):
            menu_undang(user, group)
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
        pending = groups.pending_invitations(user)
        if pending:
            print(f"\n* Anda punya {len(pending)} undangan menunggu (menu 3).")
        print("\n1. Buat Kelompok")
        print("2. Gabung Kelompok")
        print("3. Undangan Masuk")
        print("4. Buka Kelompok")
        print("0. Logout")
        pil = input("Pilih menu: ").strip()
        if pil == "1":
            menu_buat_kelompok(user)
        elif pil == "2":
            menu_gabung(user)
        elif pil == "3":
            menu_undangan_masuk(user)
        elif pil == "4":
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