"""Fungsi bantu bersama untuk fitur undian dan giliran."""
from samarata import db
from samarata.groups import ROLE_KETUA, _group, _member

MODE_UNDIAN = "undian"
MODE_TETAP = "urutan_tetap"

SW_B = "menunggu anggota"
SW_KETUA = "menunggu ketua"
SW_OK = "disetujui"
SW_NO = "ditolak"
SW_BATAL = "dibatalkan"

AU_BUKA = "terbuka"
AU_TETAP = "ditetapkan"
AU_KOSONG = "ditutup tanpa penawaran"
AU_BATAL = "dibatalkan"


def email_of(data, uid):
    """Menjalankan fungsi email of."""
    u = next((x for x in data["users"] if x["id"] == uid), None)
    return u["email"] if u else "?"


def mode_of(g):
    """Menjalankan fungsi mode of."""
    return g.get("turn_mode", MODE_UNDIAN)


def order_of(g):
    """Menjalankan fungsi order of."""
    return list(g.get("turn_order", []))


def done(g):
    """Menjalankan fungsi done."""
    return g.get("completed_rounds", 0)


def total_rounds(g):
    """Menjalankan fungsi total rounds."""
    return (g.get("rules") or {}).get("rounds")


def member_ids(data, gid):
    """Menjalankan fungsi member ids."""
    return [m["user_id"] for m in data["members"] if m["group_id"] == gid]


def member_rows(data, gid):
    """Menjalankan fungsi member rows."""
    return [{"user_id": m["user_id"], "email": email_of(data, m["user_id"]),
             "role": m["role"]}
            for m in data["members"] if m["group_id"] == gid]


def slot_of(g, uid):
    """Menjalankan fungsi slot of."""
    order = g.get("turn_order", [])
    return order.index(uid) + 1 if uid in order else None


def deny(data, user, group_id, aksi, siapa="ketua"):
    """Upaya di luar peran ditolak dan dicatat."""
    db.add_log(data, user["id"], "AKSES_DITOLAK",
               f"Mencoba {aksi} di kelompok #{group_id}")
    db.save(data)
    return f"Akses ditolak: hanya {siapa} yang dapat {aksi}."


def check_ketua(data, user, group_id, aksi):
    """Pesan error bila bukan ketua, else None."""
    if _group(data, group_id) is None:
        return "Kelompok tidak ditemukan."
    m = _member(data, group_id, user["id"])
    if m is None or m["role"] != ROLE_KETUA:
        return deny(data, user, group_id, aksi)
    return None


def round_winner(data, g, rnd):
    """Penerima dana pada putaran rnd, atau None bila belum ditentukan."""
    if mode_of(g) == MODE_TETAP:
        order = g.get("turn_order", [])
        return order[rnd - 1] if 1 <= rnd <= len(order) else None
    d = next((x for x in data["draws"]
              if x["group_id"] == g["id"] and x["round_no"] == rnd), None)
    return d["winner_id"] if d else None


def pending_swaps(data, gid):
    """Menjalankan fungsi pending swaps."""
    return [s for s in data["swaps"]
            if s["group_id"] == gid and s["status"] in (SW_B, SW_KETUA)]


def open_auctions(data, gid):
    """Menjalankan fungsi open auctions."""
    return [a for a in data["auctions"]
            if a["group_id"] == gid and a["status"] == AU_BUKA]


def blocking(data, gid, rnd):
    """Pesan bila ada pertukaran/lelang yang belum selesai dan menghalangi
    penyerahan dana putaran rnd, else None."""
    if open_auctions(data, gid):
        return "Masih ada lelang yang terbuka. Tutup atau batalkan lelang dulu."
    for s in pending_swaps(data, gid):
        if rnd in (s["a_slot"], s["b_slot"]):
            return ("Ada pertukaran giliran yang menunggu keputusan "
                    "untuk putaran ini.")
    return None
