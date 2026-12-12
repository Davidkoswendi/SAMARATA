"""Titik masuk: dipanggil otomatis oleh main.py repo samarata-akun-kelompok."""
from . import ui

NAMA = "Undian & Giliran"


def group_menu(user, group):
    """Menu tambahan di dalam kelompok arisan: [(label, fungsi(user, group))].
    Opsi khusus ketua (jalankan undian, buka lelang) disembunyikan di dalam
    menu bagi anggota biasa ()."""
    if group.get("mode") != "arisan":
        return []
    return [
        ("Giliran dan Undian", ui.menu_giliran),
        ("Tukar Giliran", ui.menu_tukar),
        ("Lelang Nomor Urut", ui.menu_lelang),
    ]