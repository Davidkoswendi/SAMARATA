"""Log aktivitas: siapa mengubah apa dan kapan (SKPL 3.1.5c, TC61).

Tabel logs tidak menyimpan id kelompok, jadi kelompoknya ditentukan dari isi
detail (id kelompok, nama kelompok, atau id transaksi/pertukaran/lelang).
Log yang tidak bisa ditentukan dimasukkan ke kelompok milik pelakunya."""
import re

from samarata import db
from samarata.groups import _group, _member

LABEL = {
    "BUAT_KELOMPOK": "Membuat kelompok", "GABUNG_KELOMPOK": "Bergabung ke kelompok",
    "BUAT_UNDANGAN": "Membuat undangan", "UNDANG_NOMOR_HP": "Mengundang lewat nomor HP",
    "ATUR_KELOMPOK": "Mengubah aturan kelompok",
    "ATUR_BIAYA_ADMIN": "Mengubah biaya administrasi",
    "PUTARAN_SELESAI": "Putaran selesai",
    "KONFIRMASI_PEMBAYARAN": "Konfirmasi pembayaran",
    "VERIFIKASI_PEMBAYARAN": "Verifikasi pembayaran",
    "TOLAK_PEMBAYARAN": "Menolak pembayaran",
    "CATAT_ATAS_NAMA": "Mencatat pembayaran atas nama anggota",
    "ATUR_BENDAHARA": "Mengubah bendahara", "ATUR_DENDA": "Mengatur denda",
    "SETORAN": "Setoran tabungan", "PENARIKAN": "Penarikan tabungan",
    "ATUR_TARGET": "Mengatur target dana",
    "AJUKAN_KEBERATAN": "Mengajukan keberatan",
    "KOREKSI_TRANSAKSI": "Koreksi transaksi", "TOLAK_KEBERATAN": "Menolak keberatan",
    "UNDIAN": "Menjalankan undian", "PENYERAHAN_DANA": "Penyerahan dana",
    "ATUR_MODE_GILIRAN": "Mengubah mode giliran",
    "TUKAR_GILIRAN": "Pertukaran giliran", "BUKA_LELANG": "Membuka lelang",
    "TAWAR_LELANG": "Penawaran lelang", "LELANG_DITETAPKAN": "Hasil lelang ditetapkan",
    "ATUR_INTERVAL_PENGINGAT": "Mengubah interval pengingat",
    "EKSPOR_LAPORAN": "Mengekspor laporan", "AKSES_DITOLAK": "Akses ditolak",
}

_REF = {
    "VERIFIKASI_PEMBAYARAN": ("payments", r"Pembayaran #(\d+)"),
    "TOLAK_PEMBAYARAN": ("payments", r"Pembayaran #(\d+)"),
    "KOREKSI_TRANSAKSI": ("payments", r"atas transaksi #(\d+)"),
    "AJUKAN_KEBERATAN": ("payments", r"transaksi #(\d+)"),
    "TOLAK_KEBERATAN": ("payments", r"transaksi #(\d+)"),
    "SETUJUI_TUKAR_GILIRAN": ("swaps", r"Pertukaran #(\d+)"),
    "TOLAK_TUKAR_GILIRAN": ("swaps", r"Pertukaran #(\d+)"),
    "BATAL_TUKAR_GILIRAN": ("swaps", r"Pertukaran #(\d+)"),
    "TAWAR_LELANG": ("auctions", r"lelang #(\d+)"),
}


def _gids(data, lg):
    act, det = lg["action"], lg.get("detail") or ""
    if act in ("LOGIN", "REGISTER"):
        return set()
    m = re.search(r"kelompok #(\d+)", det)
    if m:
        return {int(m.group(1))}
    if act in _REF:
        tabel, pola = _REF[act]
        m = re.search(pola, det)
        if m:
            row = next((x for x in data[tabel] if x["id"] == int(m.group(1))), None)
            if row:
                return {row["group_id"]}
    m = re.search(r"'([^']+)'", det)
    if m:
        cand = [g["id"] for g in data["groups"] if g["name"] == m.group(1)]
        mine = {gid for gid in cand if _member(data, gid, lg["actor_id"])}
        if mine:
            return mine
    return {m["group_id"] for m in data["members"] if m["user_id"] == lg["actor_id"]}


def list_logs(user, gid, limit=None):
    """Log aktivitas kelompok, terbaru dulu. Terlihat semua anggota.
    None bila bukan anggota."""
    data = db.load()
    if _group(data, gid) is None or _member(data, gid, user["id"]) is None:
        return None
    emails = {u["id"]: u["email"] for u in data["users"]}
    rows = [{
        "id": lg["id"], "time": lg["time"],
        "actor": emails.get(lg["actor_id"], "?"), "action": lg["action"],
        "label": LABEL.get(lg["action"], lg["action"].replace("_", " ").capitalize()),
        "detail": lg.get("detail") or "", "old": lg.get("old"), "new": lg.get("new"),
    } for lg in data["logs"] if gid in _gids(data, lg)]
    rows.sort(key=lambda r: r["id"], reverse=True)
    return rows[:limit] if limit else rows