"""Lelang nomor urut giliran.
Pemenang lelang menempati nomor yang dilelang; pemegang lama menempati nomor
lama pemenang. Hasil yang sudah ditetapkan tidak dapat diubah."""
import hashlib
import json

from samarata import db
from samarata.groups import _group, _member
from samarata.rules import format_rupiah, parse_rupiah

from . import common as c


def _digest(a):
    """Fungsi internal untuk mendukung digest."""
    isi = {k: a[k] for k in ("group_id", "slot", "holder_id", "status",
                              "bids", "result")}
    return hashlib.sha256(json.dumps(isi, sort_keys=True).encode()).hexdigest()


def _find(data, gid, aid):
    """Fungsi internal untuk mendukung find."""
    return next((a for a in data["auctions"]
                 if a["id"] == aid and a["group_id"] == gid), None)


def open_auction(user, gid, slot_text):
    """. Ketua membuka lelang untuk satu nomor urut."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "membuka lelang nomor urut")
    if err:
        return False, err, None
    g = _group(data, gid)
    if g.get("mode") != "arisan":
        return False, "Lelang hanya untuk kelompok arisan.", None
    if c.mode_of(g) != c.MODE_TETAP:
        return False, "Lelang nomor urut hanya untuk mode urutan tetap.", None
    order = c.order_of(g)
    s = str(slot_text or "").strip()
    if not s.isdigit() or not c.done(g) < int(s) <= len(order):
        return False, (f"Nomor urut harus angka {c.done(g) + 1} sampai "
                       f"{len(order)}."), None
    slot = int(s)
    if c.open_auctions(data, gid):
        return False, "Masih ada lelang yang terbuka. Tutup atau batalkan dulu.", None
    if c.pending_swaps(data, gid):
        return False, "Masih ada pertukaran giliran yang menunggu keputusan.", None

    a = {"id": db.next_id(data, "auctions"), "group_id": gid, "slot": slot,
         "holder_id": order[slot - 1], "status": c.AU_BUKA, "bids": [],
         "opened_by": user["id"], "opened_at": db.now(), "closed_at": None,
         "result": None, "digest": None}
    data["auctions"].append(a)
    db.add_log(data, user["id"], "BUKA_LELANG",
               f"Lelang nomor urut {slot} (pemegang {c.email_of(data, a['holder_id'])}) "
               f"kelompok '{g['name']}'", new=c.AU_BUKA)
    db.save(data)
    return True, (f"Lelang nomor urut {slot} dibuka. Pemegang saat ini: "
                  f"{c.email_of(data, a['holder_id'])}."), a


def place_bid(user, gid, aid, amount):
    """. Anggota memasang penawaran; harus lebih tinggi dari penawaran terakhir."""
    data = db.load()
    g = _group(data, gid)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if _member(data, gid, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini.", None
    a = _find(data, gid, aid)
    if a is None:
        return False, "Lelang tidak ditemukan.", None
    if a["status"] != c.AU_BUKA:
        return False, f"Lelang sudah berstatus '{a['status']}'.", None
    if user["id"] == a["holder_id"]:
        return False, "Pemegang nomor urut tidak dapat menawar nomornya sendiri.", None
    slot_saya = c.slot_of(g, user["id"])
    if slot_saya is None or slot_saya <= c.done(g):
        return False, "Anda tidak memiliki giliran yang masih tersisa untuk ditukar.", None
    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Nominal penawaran tidak valid. Contoh: Rp50.000.", None
    if a["bids"] and nominal <= a["bids"][-1]["amount"]:
        return False, (f"Penawaran harus lebih tinggi dari penawaran tertinggi "
                       f"{format_rupiah(a['bids'][-1]['amount'])}."), None
    a["bids"].append({"user_id": user["id"], "amount": nominal, "time": db.now()})
    db.add_log(data, user["id"], "TAWAR_LELANG",
               f"Penawaran {format_rupiah(nominal)} untuk nomor urut {a['slot']} "
               f"(lelang #{aid})", new=format_rupiah(nominal))
    db.save(data)
    return True, (f"Penawaran {format_rupiah(nominal)} untuk nomor urut "
                  f"{a['slot']} tercatat."), a


def close_auction(user, gid, aid):
    """. Ketua menutup lelang dan menetapkan pemenang (penawaran tertinggi)."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "menutup lelang")
    if err:
        return False, err, None
    g = _group(data, gid)
    a = _find(data, gid, aid)
    if a is None:
        return False, "Lelang tidak ditemukan.", None
    if a["status"] != c.AU_BUKA:
        return False, f"Lelang sudah berstatus '{a['status']}'.", None

    if not a["bids"]:
        a.update(status=c.AU_KOSONG, closed_at=db.now(), result=None)
        a["digest"] = _digest(a)
        db.add_log(data, user["id"], "TUTUP_LELANG",
                   f"Lelang nomor urut {a['slot']} ditutup tanpa penawaran",
                   old=c.AU_BUKA, new=c.AU_KOSONG)
        db.save(data)
        return True, "Lelang ditutup tanpa penawaran. Urutan tidak berubah.", a

    top = a["bids"][-1]
    order = c.order_of(g)
    slot_menang = c.slot_of(g, top["user_id"])
    if (order[a["slot"] - 1] != a["holder_id"] or slot_menang is None
            or min(slot_menang, a["slot"]) <= c.done(g)):
        return False, ("Urutan berubah atau giliran sudah berjalan. "
                       "Batalkan lelang ini."), None
    order[a["slot"] - 1] = top["user_id"]
    order[slot_menang - 1] = a["holder_id"]
    g["turn_order"] = order
    a["result"] = {"winner_id": top["user_id"], "amount": top["amount"],
                   "holder_id": a["holder_id"], "winner_old_slot": slot_menang,
                   "winner_new_slot": a["slot"]}
    a.update(status=c.AU_TETAP, closed_at=db.now())
    a["digest"] = _digest(a)
    mail_m, mail_h = c.email_of(data, top["user_id"]), c.email_of(data, a["holder_id"])
    db.add_log(data, user["id"], "LELANG_DITETAPKAN",
               f"Lelang nomor urut {a['slot']}: pemenang {mail_m} "
               f"({format_rupiah(top['amount'])}); {mail_h} pindah ke giliran "
               f"{slot_menang}", old=c.AU_BUKA, new=c.AU_TETAP)
    db.save(data)
    return True, (f"Lelang ditetapkan. Pemenang {mail_m} dengan "
                  f"{format_rupiah(top['amount'])} kini giliran {a['slot']}; "
                  f"{mail_h} pindah ke giliran {slot_menang}."), a


def cancel_auction(user, gid, aid):
    """Ketua membatalkan lelang yang masih terbuka (belum ada hasil)."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "membatalkan lelang")
    if err:
        return False, err, None
    a = _find(data, gid, aid)
    if a is None:
        return False, "Lelang tidak ditemukan.", None
    if a["status"] != c.AU_BUKA:
        return False, "Hanya lelang yang masih terbuka yang dapat dibatalkan.", None
    a.update(status=c.AU_BATAL, closed_at=db.now())
    a["digest"] = _digest(a)
    db.add_log(data, user["id"], "BATAL_LELANG",
               f"Lelang nomor urut {a['slot']} dibatalkan",
               old=c.AU_BUKA, new=c.AU_BATAL)
    db.save(data)
    return True, "Lelang dibatalkan.", a


def change_auction_result(user, gid, aid, *_):
    """. Hasil lelang yang sudah ditetapkan tidak dapat diubah."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini."
    a = _find(data, gid, aid)
    if a is None:
        return False, "Lelang tidak ditemukan."
    if a["status"] == c.AU_BUKA:
        return False, "Lelang masih terbuka dan belum memiliki hasil."
    db.add_log(data, user["id"], "UBAH_LELANG_DITOLAK",
               f"Mencoba mengubah hasil lelang #{aid} kelompok #{gid}")
    db.save(data)
    return False, "Hasil lelang yang telah ditetapkan tersimpan permanen dan tidak dapat diubah."


def list_auctions(user, gid):
    """Semua lelang beserta penawaran, terlihat seluruh anggota."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    hasil = []
    for a in data["auctions"]:
        if a["group_id"] != gid:
            continue
        valid = None
        if a["status"] != c.AU_BUKA:
            valid = _digest(a) == a.get("digest")
        res = a["result"]
        hasil.append({
            "id": a["id"], "slot": a["slot"], "status": a["status"],
            "holder_email": c.email_of(data, a["holder_id"]),
            "bids": [{"email": c.email_of(data, b["user_id"]),
                      "amount_text": format_rupiah(b["amount"]),
                      "time": b["time"]} for b in a["bids"]],
            "winner_email": c.email_of(data, res["winner_id"]) if res else None,
            "winning_text": format_rupiah(res["amount"]) if res else None,
            "closed_at": a["closed_at"], "valid": valid,
        })
    return hasil
