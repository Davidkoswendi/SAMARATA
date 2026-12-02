"""SAMARATA - aplikasi terminal. Jalankan: python main.py"""
from getpass import getpass

from samarata import auth, db


def garis():
    print("=" * 50)


def menu_daftar():
    garis()
    print("PENDAFTARAN AKUN")
    phone = input("Nomor HP    : ")
    email = input("Email       : ")
    password = getpass("Kata sandi  : ")
    ok, pesan = auth.register(phone, email, password)
    print(("[OK] " if ok else "[GAGAL] ") + pesan)
    return ok  # sukses -> kembali ke menu login (TC01)


def menu_login():
    garis()
    print("LOGIN")
    ident = input("Email / No. HP : ")
    password = getpass("Kata sandi     : ")
    ok, pesan, user = auth.login(ident, password)
    print(("[OK] " if ok else "[GAGAL] ") + pesan)
    return user


def daftar_kelompok_pengguna(user):
    """Daftar kelompok yang diikuti pengguna (TC05, TC56)."""
    data = db.load()
    ids = [m["group_id"] for m in data["members"] if m["user_id"] == user["id"]]
    return [g for g in data["groups"] if g["id"] in ids]


def beranda(user):
    while True:
        garis()
        print(f"BERANDA - {user['email']}")
        kelompok = daftar_kelompok_pengguna(user)
        if not kelompok:
            print("Anda belum mengikuti kelompok apa pun.")
        else:
            for i, g in enumerate(kelompok, 1):
                print(f"{i}. {g['name']} ({g['type']})")
        print("\n0. Logout")
        pilihan = input("Pilih menu: ").strip()
        if pilihan == "0":
            print("Anda telah logout.")
            return
        print("Menu belum tersedia.")


def main():
    while True:
        garis()
        print("SAMARATA - Satuan Masalah Arisan Bersara & Tabungan")
        print("1. Daftar")
        print("2. Login")
        print("0. Keluar")
        pilihan = input("Pilih menu: ").strip()
        if pilihan == "1":
            if menu_daftar():
                print("Silakan login untuk melanjutkan.")
        elif pilihan == "2":
            user = menu_login()
            if user:
                beranda(user)
        elif pilihan == "0":
            print("Sampai jumpa!")
            break
        else:
            print("Pilihan tidak dikenal.")


if __name__ == "__main__":
    main()