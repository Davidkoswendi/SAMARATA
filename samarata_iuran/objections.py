"""Keberatan dan koreksi transaksi.
Koreksi selalu transaksi baru; catatan lama tidak diubah atau dihapus."""
from samarata import db
from samarata.groups import _group, _member
from samarata.rules import format_rupiah, parse_rupiah

from . import payments as pay

OB_TERBUKA = "terbuka"
OB_DIKOREKSI = "dikoreksi"
OB_DITOLAK = "ditolak"
KIND_KOREKSI = "koreksi"


def _email(data, uid):
    """Fungsi internal untuk mendukung email."""
    u = next((x for x in data["users"] if x["id"] == uid), None)
    return u["email"] if u else "?"


def _kind(p):
    """Fungsi internal untuk mendukung kind."""
    return p.get("kind", "iuran")


def _corrections(data, payment_id):
    """Fungsi internal untuk mendukung corrections."""
    return [p for p in data["payments"] if p.get("corrects") == payment_id]


def effective_amount(data, p) -> int:
    """Nominal berlaku = koreksi terakhir bila ada, else nominal awal."""
    cs = _corrections(data, p["id"])
    return cs[-1]["amount"] if cs else p["amount"]


def _find_payment(data, group_id, payment_id):
    """Fungsi internal untuk mendukung find payment."""
    return next((p for p in data["payments"]
                 if p["id"] == payment_id and p["group_id"] == group_id), None)


def list_transactions(user, group_id):
    """Seluruh transaksi iuran dan koreksi. Sama untuk semua anggota."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    rows = []
    for p in data["payments"]:
        if p["group_id"] != group_id:
            continue
        d = pay._detail(data, p)
        d["kind"] = _kind(p)
        d["fine_text"] = format_rupiah(p["fine"]) if p.get("fine") else ""
        d["corrects"] = p.get("corrects")
        d["corrected_by_ids"] = [c["id"] for c in _corrections(data, p["id"])]
        rows.append(d)
    return rows


def file_objection(user, group_id, payment_id, reason):
    """. Mengembalikan (ok, pesan, keberatan)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if _member(data, group_id, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini.", None
    p = _find_payment(data, group_id, payment_id)
    if p is None:
        return False, "Transaksi tidak ditemukan.", None
    if _kind(p) == KIND_KOREKSI:
        return False, "Pilih transaksi iuran aslinya, bukan catatan koreksi.", None
    if p["status"] != pay.ST_LUNAS:
        return False, "Keberatan hanya untuk transaksi yang sudah berstatus lunas.", None
    if not str(reason or "").strip():
        return False, "Alasan keberatan wajib diisi.", None
    if any(o["payment_id"] == payment_id and o["user_id"] == user["id"]
           and o["status"] == OB_TERBUKA for o in data["objections"]):
        return False, "Anda sudah mengajukan keberatan atas transaksi ini.", None

    ob = {"id": db.next_id(data, "objections"), "group_id": group_id,
          "payment_id": payment_id, "user_id": user["id"],
          "reason": str(reason).strip(), "status": OB_TERBUKA,
          "created_at": db.now(), "resolved_by": None, "resolved_at": None,
          "correction_id": None, "resolution_note": None}
    data["objections"].append(ob)
    db.add_log(data, user["id"], "AJUKAN_KEBERATAN",
               f"Keberatan atas transaksi #{payment_id}: {ob['reason']}",
               old=format_rupiah(effective_amount(data, p)))
    db.save(data)
    return True, "Keberatan terkirim dan tercatat. Bendahara akan menindaklanjuti.", ob


def list_objections(user, group_id):
    """Bendahara melihat semua; anggota lain hanya miliknya. None bila bukan anggota."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    semua = pay.is_treasurer(data, user["id"], group_id)
    hasil = []
    for o in data["objections"]:
        if o["group_id"] != group_id or (not semua and o["user_id"] != user["id"]):
            continue
        p = _find_payment(data, group_id, o["payment_id"])
        hasil.append({
            "id": o["id"], "payment_id": o["payment_id"],
            "email": _email(data, o["user_id"]), "reason": o["reason"],
            "status": o["status"], "created_at": o["created_at"],
            "amount_text": format_rupiah(effective_amount(data, p)) if p else "?",
            "note": o["resolution_note"],
        })
    return hasil


def create_correction(user, group_id, objection_id, new_amount, note=""):
    """. Koreksi = transaksi baru. Mengembalikan (ok, pesan, transaksi_koreksi)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if not pay.is_treasurer(data, user["id"], group_id):
        return False, pay._deny(data, user, group_id, "bendahara",
                                "membuat koreksi transaksi"), None
    ob = next((o for o in data["objections"]
               if o["id"] == objection_id and o["group_id"] == group_id), None)
    if ob is None:
        return False, "Keberatan tidak ditemukan.", None
    if ob["status"] != OB_TERBUKA:
        return False, "Keberatan ini sudah ditindaklanjuti.", None
    p = _find_payment(data, group_id, ob["payment_id"])
    nominal = parse_rupiah(new_amount)
    if not nominal:
        return False, "Nominal koreksi tidak valid. Contoh: Rp100.000.", None
    lama = effective_amount(data, p)
    if nominal == lama:
        return False, (f"Nominal koreksi sama dengan nominal tercatat "
                       f"({format_rupiah(lama)})."), None

    k = {"id": db.next_id(data, "payments"), "group_id": group_id,
         "user_id": p["user_id"], "round_no": p["round_no"], "amount": nominal,
         "expected": p["expected"], "paid_date": p["paid_date"],
         "method": p["method"], "proof": None, "status": pay.ST_LUNAS,
         "kind": KIND_KOREKSI, "corrects": p["id"], "fine": 0,
         "note": str(note or "").strip(), "recorded_by": user["id"],
         "decided_by": user["id"], "decided_at": db.now(),
         "reject_reason": None, "created_at": db.now()}
    data["payments"].append(k)
    ob.update(status=OB_DIKOREKSI, resolved_by=user["id"],
              resolved_at=db.now(), correction_id=k["id"])
    db.add_log(data, user["id"], "KOREKSI_TRANSAKSI",
               f"Koreksi #{k['id']} atas transaksi #{p['id']} "
               f"(keberatan #{ob['id']})",
               old=format_rupiah(lama), new=format_rupiah(nominal))
    db.save(data)
    return True, (f"Koreksi tercatat sebagai transaksi baru #{k['id']}. "
                  f"Catatan lama #{p['id']} tetap tersimpan."), k


def dismiss_objection(user, group_id, objection_id, reason):
    """Bendahara menolak keberatan (alasan wajib)."""
    data = db.load()
    if _group(data, group_id) is None:
        return False, "Kelompok tidak ditemukan."
    if not pay.is_treasurer(data, user["id"], group_id):
        return False, pay._deny(data, user, group_id, "bendahara",
                                "menolak keberatan")
    ob = next((o for o in data["objections"]
               if o["id"] == objection_id and o["group_id"] == group_id), None)
    if ob is None:
        return False, "Keberatan tidak ditemukan."
    if ob["status"] != OB_TERBUKA:
        return False, "Keberatan ini sudah ditindaklanjuti."
    if not str(reason or "").strip():
        return False, "Alasan penolakan wajib diisi."
    ob.update(status=OB_DITOLAK, resolved_by=user["id"], resolved_at=db.now(),
              resolution_note=str(reason).strip())
    db.add_log(data, user["id"], "TOLAK_KEBERATAN",
               f"Keberatan #{ob['id']} atas transaksi #{ob['payment_id']} - "
               f"alasan: {ob['resolution_note']}", old=OB_TERBUKA, new=OB_DITOLAK)
    db.save(data)
    return True, f"Keberatan #{ob['id']} ditolak."


def _entry(data, p):
    """Fungsi internal untuk mendukung entry."""
    return {"id": p["id"], "kind": _kind(p),
            "amount_text": format_rupiah(p["amount"]),
            "date_text": pay.format_date(p["paid_date"]),
            "status": p["status"],
            "by": _email(data, p.get("recorded_by") or p["user_id"]),
            "at": p["created_at"], "note": p.get("note") or ""}


def trace(user, group_id, payment_id):
    """Jejak transaksi: catatan lama, koreksi, dan keberatan terkait ()."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    p = _find_payment(data, group_id, payment_id)
    if p is not None and p.get("corrects"):
        p = _find_payment(data, group_id, p["corrects"])
    if p is None:
        return None
    chain = [_entry(data, p)] + [_entry(data, c) for c in _corrections(data, p["id"])]
    obs = [{"email": _email(data, o["user_id"]), "reason": o["reason"],
            "status": o["status"]}
           for o in data["objections"] if o["payment_id"] == p["id"]]
    return {"payment_id": p["id"], "chain": chain, "objections": obs}
