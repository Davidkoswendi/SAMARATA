"""Pertukaran giliran antar dua anggota.
Alur: A mengajukan, B menyetujui, ketua menyetujui."""
from samarata import db
from samarata.groups import _group, _member

from . import common as c


def _find(data, gid, sid):
    """Fungsi internal untuk mendukung find."""
    return next((s for s in data["swaps"]
                 if s["id"] == sid and s["group_id"] == gid), None)


def request_swap(user, gid, partner_id):
    """A mengajukan pertukaran dengan B. Mengembalikan (ok, pesan, rekaman)."""
    data = db.load()
    g = _group(data, gid)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if _member(data, gid, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini.", None
    if g.get("mode") != "arisan":
        return False, "Pertukaran giliran hanya untuk kelompok arisan.", None
    if c.mode_of(g) != c.MODE_TETAP:
        return False, "Pertukaran giliran hanya untuk mode urutan tetap.", None
    if partner_id == user["id"]:
        return False, "Pilih anggota lain.", None
    if _member(data, gid, partner_id) is None:
        return False, "Anggota tujuan tidak ditemukan di kelompok ini.", None
    sa, sb = c.slot_of(g, user["id"]), c.slot_of(g, partner_id)
    if sa is None or sb is None:
        return False, "Salah satu anggota belum mendapat nomor giliran.", None
    if min(sa, sb) <= c.done(g):
        return False, "Giliran yang sudah berjalan tidak dapat ditukar.", None
    if c.open_auctions(data, gid):
        return False, "Ada lelang yang sedang terbuka. Tunggu hingga selesai.", None
    for s in c.pending_swaps(data, gid):
        if {user["id"], partner_id} & {s["a_id"], s["b_id"]}:
            return False, "Salah satu anggota masih punya pertukaran yang menunggu.", None

    s = {"id": db.next_id(data, "swaps"), "group_id": gid,
         "a_id": user["id"], "b_id": partner_id, "a_slot": sa, "b_slot": sb,
         "status": c.SW_B, "created_at": db.now(), "b_at": None,
         "decided_by": None, "decided_at": None, "note": None}
    data["swaps"].append(s)
    db.add_log(data, user["id"], "AJUKAN_TUKAR_GILIRAN",
               f"{c.email_of(data, user['id'])} (giliran {sa}) dengan "
               f"{c.email_of(data, partner_id)} (giliran {sb})", new=c.SW_B)
    db.save(data)
    return True, (f"Pengajuan tukar giliran terkirim. Menunggu persetujuan "
                  f"{c.email_of(data, partner_id)}."), s


def respond_swap(user, gid, sid, approve):
    """B menyetujui atau menolak. Mengembalikan (ok, pesan, rekaman)."""
    data = db.load()
    s = _find(data, gid, sid)
    if s is None:
        return False, "Pengajuan tidak ditemukan.", None
    if user["id"] != s["b_id"]:
        db.add_log(data, user["id"], "AKSES_DITOLAK",
                   f"Mencoba menanggapi pertukaran #{sid} di kelompok #{gid}")
        db.save(data)
        return False, ("Akses ditolak: hanya anggota yang dituju yang dapat "
                       "menanggapi pertukaran."), None
    if s["status"] != c.SW_B:
        return False, f"Pengajuan ini berstatus '{s['status']}'.", None
    s["b_at"] = db.now()
    s["status"] = c.SW_KETUA if approve else c.SW_NO
    if not approve:
        s["decided_by"], s["decided_at"] = user["id"], db.now()
        s["note"] = "ditolak oleh anggota tujuan"
    db.add_log(data, user["id"],
               "SETUJUI_TUKAR_GILIRAN" if approve else "TOLAK_TUKAR_GILIRAN",
               f"Pertukaran #{sid}", old=c.SW_B, new=s["status"])
    db.save(data)
    if approve:
        return True, "Anda menyetujui. Menunggu persetujuan ketua.", s
    return True, "Anda menolak pertukaran.", s


def decide_swap(user, gid, sid, approve, note=""):
    """Ketua memutuskan. Bila disetujui, giliran kedua anggota tertukar."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "memutuskan pertukaran giliran")
    if err:
        return False, err, None
    g = _group(data, gid)
    s = _find(data, gid, sid)
    if s is None:
        return False, "Pengajuan tidak ditemukan.", None
    if s["status"] != c.SW_KETUA:
        return False, (f"Pengajuan berstatus '{s['status']}', belum bisa "
                       "diputuskan ketua."), None
    ea, eb = c.email_of(data, s["a_id"]), c.email_of(data, s["b_id"])
    if not approve:
        s.update(status=c.SW_NO, decided_by=user["id"], decided_at=db.now(),
                 note=str(note or "").strip() or "ditolak ketua")
        db.add_log(data, user["id"], "TOLAK_TUKAR_GILIRAN",
                   f"Ketua menolak pertukaran {ea} dengan {eb}",
                   old=c.SW_KETUA, new=c.SW_NO)
        db.save(data)
        return True, "Pertukaran ditolak. Giliran tidak berubah.", s

    order = c.order_of(g)
    sa, sb = s["a_slot"], s["b_slot"]
    if (len(order) < max(sa, sb) or order[sa - 1] != s["a_id"]
            or order[sb - 1] != s["b_id"] or min(sa, sb) <= c.done(g)):
        s.update(status=c.SW_BATAL, decided_by=user["id"], decided_at=db.now(),
                 note="batal otomatis: urutan sudah berubah")
        db.save(data)
        return False, "Urutan sudah berubah. Pengajuan dibatalkan otomatis.", s
    order[sa - 1], order[sb - 1] = order[sb - 1], order[sa - 1]
    g["turn_order"] = order
    s.update(status=c.SW_OK, decided_by=user["id"], decided_at=db.now())
    db.add_log(data, user["id"], "TUKAR_GILIRAN",
               f"{ea} (giliran {sa}) <-> {eb} (giliran {sb}) di kelompok '{g['name']}'",
               old=f"{ea}:{sa}, {eb}:{sb}", new=f"{ea}:{sb}, {eb}:{sa}")
    db.save(data)
    return True, f"Pertukaran disetujui. {ea} kini giliran {sb}, {eb} giliran {sa}.", s


def cancel_swap(user, gid, sid):
    """A membatalkan pengajuannya selama belum diputuskan."""
    data = db.load()
    s = _find(data, gid, sid)
    if s is None:
        return False, "Pengajuan tidak ditemukan.", None
    if user["id"] != s["a_id"]:
        return False, "Hanya pengaju yang dapat membatalkan.", None
    if s["status"] not in (c.SW_B, c.SW_KETUA):
        return False, f"Pengajuan sudah berstatus '{s['status']}'.", None
    s.update(status=c.SW_BATAL, decided_by=user["id"], decided_at=db.now(),
             note="dibatalkan pengaju")
    db.add_log(data, user["id"], "BATAL_TUKAR_GILIRAN", f"Pertukaran #{sid}")
    db.save(data)
    return True, "Pengajuan dibatalkan.", s


def list_swaps(user, gid):
    """Riwayat pertukaran, terlihat semua anggota. None bila bukan anggota."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    return [{
        "id": s["id"], "a_id": s["a_id"], "b_id": s["b_id"],
        "a_email": c.email_of(data, s["a_id"]),
        "b_email": c.email_of(data, s["b_id"]),
        "a_slot": s["a_slot"], "b_slot": s["b_slot"], "status": s["status"],
        "created_at": s["created_at"], "note": s["note"],
    } for s in data["swaps"] if s["group_id"] == gid]
