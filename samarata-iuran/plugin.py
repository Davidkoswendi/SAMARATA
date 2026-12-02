"""Titik masuk: dipanggil otomatis oleh main.py repo samarata-akun-kelompok."""
from samarata import groups

from . import payments, ui

NAMA = "Iuran"


def group_menu(user, group):
    """Menu tambahan di dalam kelompok: [(label, fungsi(user, group))]."""
    if group.get("mode") != "arisan":  # kelompok tabungan: Push 5
        return []
    gid = group["id"]
    items = [
        ("Konfirmasi Pembayaran", ui.menu_konfirmasi),
        ("Status Pembayaran Anggota", ui.menu_status),
        ("Riwayat Pembayaran Saya", ui.menu_saya),
    ]
    if payments.can_verify(user, gid):  # TC30: anggota biasa tidak melihat ini
        items.append(("Verifikasi Pembayaran (bendahara)", ui.menu_verifikasi))
    if groups.get_role(user["id"], gid) == groups.ROLE_KETUA:
        items.append(("Atur Bendahara", ui.menu_bendahara))
    return items