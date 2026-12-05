"""Titik masuk: dipanggil otomatis oleh samarata/plugins.py."""
from samarata import groups

from . import notify, ui

NAMA = "Laporan & Notifikasi"


def group_menu(user, group):
    """Membuka menu kelompok juga menjalankan penjadwal pengingat (simulasi)."""
    try:
        notify.tick()
    except Exception:
        pass
    baru = notify.unread_count(user)
    items = [
        ("Dasbor Kelompok", ui.menu_dasbor),
        ("Riwayat Transaksi Lengkap (filter)", ui.menu_riwayat),
        ("Log Aktivitas", ui.menu_log),
        ("Laporan dan Ekspor PDF/Excel", ui.menu_laporan),
        "Notifikasi Saya" + (f" ({baru} baru)" if baru else ""),
    ]
    items[-1] = (items[-1], ui.menu_notifikasi)
    if groups.get_role(user["id"], group["id"]) == groups.ROLE_KETUA:
        items.append(("Pengingat Pembayaran (ketua)", ui.menu_pengingat))
    return items