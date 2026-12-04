"""Penyerahan dana kepada penerima beserta biaya administrasi
(SKPL 3.1.3 c, TC41)."""
from samarata import db
from samarata.groups import _group, _member
from samarata.rules import describe_fee, fee_amount, format_rupiah

from . import common as c


def compute_payout(fee, collected):
    """Mengembalikan (potongan_biaya_admin, jumlah_bersih)."""
    potongan = fee_amount(fee, collected)
    return potongan, collected - potongan


def _fee_for(g, rnd):
    hasil = None
    for e in g.get("fee_history", []):
        if e["from_round"] <= rnd:
            hasil = e
    return hasil


def _collected(data, gid, rnd):
    """Total iuran lunas putaran rnd (memakai nominal koreksi bila ada)
    dan jumlah anggota yang lunas. Denda tidak ikut dihitung."""
    total, lunas = 0, set()
    for p in data["payments"]:
        if (p["group_id"] != gid or p["round_no"] != rnd
                or p.get("kind", "iuran") != "iuran" or p["status"] != "lunas"):
            continue
        koreksi = [x for x in data["payments"] if x.get("corrects") == p["id"]]
        total += koreksi[-1]["amount"] if koreksi else p["amount"]
        lunas.add(p["user_id"])
    return total, len(lunas)


def _siapkan(data, user, gid):
    """Mengembalikan (pesan_error, info, kelompok)."""
    err = c.check_ketua(data, user, gid, "mencatat penyerahan dana")
    if err:
        return err, None, None
    g = _group(data, gid)
    if g.get("mode") != "arisan":
        return "Penyerahan dana hanya untuk kelompok arisan.", None, None
    rnd = c.done(g) + 1
    total = c.total_rounds(g)
    if total and rnd > total:
        return "Semua putaran sudah selesai.", None, None
    uid = c.round_winner(data, g, rnd)
    if uid is None:
        tambah = (" Jalankan undian dulu." if c.mode_of(g) == c.MODE_UNDIAN
                  else " Urutan tetap belum mencakup putaran ini.")
        return "Belum ada penerima untuk putaran ini." + tambah, None, None
    blok = c.blocking(data, gid, rnd)
    if blok:
        return blok, None, None
    collected, lunas = _collected(data, gid, rnd)
    fee = _fee_for(g, rnd)
    potongan, bersih = compute_payout(fee, collected)
    return None, {
        "round": rnd, "recipient_id": uid,
        "recipient_email": c.email_of(data, uid),
        "collected": collected, "paid_count": lunas,
        "member_count": len(c.member_ids(data, gid)),
        "fee_text": describe_fee(fee), "fee_amount": potongan, "net": bersih,
    }, g


def preview(user, gid):
    """Rincian sebelum dicatat. Mengembalikan (ok, pesan, info)."""
    data = db.load()
    err, info, _ = _siapkan(data, user, gid)
    return (False, err, None) if err else (True, "", info)


def record_handover(user, gid):
    """TC41. Mencatat penyerahan dana, memotong biaya administrasi, lalu
    menandai putaran selesai. Mengembalikan (ok, pesan, rekaman)."""
    data = db.load()
    err, info, g = _siapkan(data, user, gid)
    if err:
        return False, err, None
    if info["collected"] <= 0:
        return False, ("Belum ada dana terkumpul. Belum ada iuran berstatus "
                       "lunas pada putaran ini."), None
    if info["fee_amount"] >= info["collected"]:
        return False, "Biaya administrasi tidak boleh melebihi dana terkumpul.", None

    rec = {
        "id": db.next_id(data, "handovers"), "group_id": gid,
        "round_no": info["round"], "recipient_id": info["recipient_id"],
        "collected": info["collected"], "fee_text": info["fee_text"],
        "fee_amount": info["fee_amount"], "net": info["net"],
        "paid_count": info["paid_count"], "member_count": info["member_count"],
        "recorded_by": user["id"], "time": db.now(),
    }
    data.setdefault("handovers", []).append(rec)
    g["completed_rounds"] = info["round"]  # putaran selesai (juga untuk TC22)
    db.add_log(data, user["id"], "PENYERAHAN_DANA",
               f"Putaran {info['round']} kelompok '{g['name']}' kepada "
               f"{info['recipient_email']}: dana {format_rupiah(rec['collected'])}, "
               f"biaya administrasi {format_rupiah(rec['fee_amount'])}, "
               f"bersih {format_rupiah(rec['net'])}",
               new=format_rupiah(rec["net"]))
    db.add_log(data, user["id"], "PUTARAN_SELESAI",
               f"Putaran {info['round']} kelompok '{g['name']}' selesai")
    db.save(data)
    return True, (f"Penyerahan dana kepada {info['recipient_email']} tercatat. "
                  f"Dana {format_rupiah(rec['collected'])} - biaya administrasi "
                  f"{format_rupiah(rec['fee_amount'])} = bersih "
                  f"{format_rupiah(rec['net'])}. Putaran {info['round']} selesai."), rec


def list_handovers(user, gid):
    """Riwayat penerima (dilihat semua anggota). None bila bukan anggota."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    return [{
        "round_no": h["round_no"], "email": c.email_of(data, h["recipient_id"]),
        "collected": h["collected"], "fee_amount": h["fee_amount"],
        "net": h["net"], "time": h["time"], "fee_text": h["fee_text"],
    } for h in data.get("handovers", []) if h["group_id"] == gid]