"""Titik masuk: dipanggil otomatis oleh main.py repo samarata-akun-kelompok."""
from samarata import groups

from . import payments, ui, ui_lanjut

NAMA = "Iuran"


def group_menu(user, group):
    """Menu tambahan di dalam kelompok: [(label, fungsi(user, group))]."""
    gid = group["id"]
    bendahara = payments.can_verify(user, gid)  # : anggota biasa tidak melihat
    ketua = groups.get_role(user["id"], gid) == groups.ROLE_KETUA
    items = []
    if group.get("mode") == "arisan":
        items += [
            ("Konfirmasi Pembayaran", ui.menu_konfirmasi),
            ("Status Pembayaran Anggota", ui.menu_status),
            ("Riwayat Pembayaran Saya", ui.menu_saya),
            ("Riwayat Transaksi dan Keberatan", ui_lanjut.menu_transaksi),
        ]
        if bendahara:
            items += [
                ("Verifikasi Pembayaran (bendahara atau ketua)", ui.menu_verifikasi),
                ("Catat Pembayaran atas Nama Anggota (bendahara atau ketua)",
                 ui_lanjut.menu_catat_atas_nama),
                ("Tindak Lanjut Keberatan (bendahara atau ketua)",
                 ui_lanjut.menu_keberatan_bendahara),
            ]
        if ketua:
            items.append(("Denda Keterlambatan", ui_lanjut.menu_denda))
    else:
        items.append(("Tabungan (Saldo, Setoran, Penarikan)", ui_lanjut.menu_tabungan))
    if ketua:
        items.append(("Atur Bendahara", ui.menu_bendahara))
    return items