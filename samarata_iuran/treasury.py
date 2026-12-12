"""Pencatatan atas nama anggota dan denda keterlambatan."""
from samarata import db
from samarata.groups import ROLE_KETUA, _group, _member
from samarata.rules import format_rupiah, parse_rupiah

from . import payments as pay

# Asumsi: tunai untuk anggota tanpa E-Money, metode lain tetap boleh dicatat.
ON_BEHALF_METHODS = ["Tunai", "Transfer bank", "E-Money"]


def record_for_member(user, group_id, member_user_id, amount, paid_date, method):
    """. Bendahara mencatat pembayaran atas nama anggota; langsung lunas.
    Mengembalikan (ok, pesan, pembayaran)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if not pay.is_treasurer(data, user["id"], group_id):
        return False, pay._deny(data, user, group_id, "bendahara",
                                "mencatat pembayaran atas nama anggota"), None
    if g.get("mode") != "arisan":
        return False, "Kelompok tabungan memakai pencatatan setoran.", None
    if _member(data, group_id, member_user_id) is None:
        return False, "Anggota tidak ditemukan di kelompok ini.", None

    kosong = [n for n, v in (("nominal", amount), ("tanggal", paid_date),
                             ("metode", method)) if not str(v or "").strip()]
    if kosong:
        return False, "Kolom wajib diisi: " + ", ".join(kosong) + ".", None
    atur = g.get("rules")
    if not atur:
        return False, "Ketua belum mengatur aturan iuran kelompok ini.", None
    rnd = pay.current_round(g)
    if rnd > atur["rounds"]:
        return False, "Semua putaran sudah selesai.", None

    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Nominal tidak valid. Isi dengan angka, contoh: Rp100.000.", None
    tgl = pay.parse_date(paid_date)
    if tgl is None:
        return False, "Format tanggal tidak valid. Contoh: 4 Desember 2026.", None
    metode = {m.lower(): m for m in ON_BEHALF_METHODS}.get(str(method).strip().lower())
    if metode is None:
        return False, "Metode tidak tersedia. Pilih: " + ", ".join(ON_BEHALF_METHODS) + ".", None

    ada = next((p for p in data["payments"]
                if p["group_id"] == group_id and p["user_id"] == member_user_id
                and p["round_no"] == rnd and p.get("kind", "iuran") == "iuran"
                and p["status"] in (pay.ST_MENUNGGU, pay.ST_LUNAS)), None)
    if ada:
        return False, (f"Anggota tersebut sudah punya pembayaran putaran {rnd} "
                       f"(status: {ada['status']})."), None

    target = next(u for u in data["users"] if u["id"] == member_user_id)
    rec = {
        "id": db.next_id(data, "payments"), "group_id": group_id,
        "user_id": member_user_id, "round_no": rnd, "amount": nominal,
        "expected": atur["iuran"], "paid_date": tgl.isoformat(),
        "method": metode, "proof": None, "status": pay.ST_LUNAS,
        "kind": "iuran", "fine": pay.late_fine(g, tgl, member_user_id),
        "recorded_by": user["id"], "decided_by": user["id"],
        "decided_at": db.now(), "reject_reason": None, "created_at": db.now(),
    }
    data["payments"].append(rec)
    db.add_log(data, user["id"], "CATAT_ATAS_NAMA",
               f"Pembayaran {target['email']} putaran {rnd} kelompok "
               f"'{g['name']}': {format_rupiah(nominal)} via {metode}",
               new=pay.ST_LUNAS)
    db.save(data)
    pesan = (f"Pembayaran {target['email']} sebesar {format_rupiah(nominal)} "
             f"tercatat dan dikonfirmasi bendahara. Status: {pay.ST_LUNAS}.")
    if rec["fine"]:
        pesan += f" Denda keterlambatan {format_rupiah(rec['fine'])} dicatat."
    return True, pesan, rec


# ---------- denda keterlambatan () ----------
def describe_late_fee(g) -> str:
    """Menjalankan fungsi describe late fee."""
    lf = g.get("late_fee") or {}
    if not lf.get("enabled"):
        return "Nonaktif"
    return f"Aktif: {format_rupiah(lf['amount'])} per keterlambatan"


def get_late_fee(user, group_id):
    """Mengambil dan mengembalikan late fee."""
    data = db.load()
    g = _group(data, group_id)
    if g is None or _member(data, group_id, user["id"]) is None:
        return None
    lf = g.get("late_fee") or {}
    manual = []
    for uid_text, amount in lf.get("manual_fines", {}).items():
        uid = int(uid_text)
        member = _member(data, group_id, uid)
        if member:
            target = next((u for u in data["users"] if u["id"] == uid), None)
            if target:
                manual.append({"user_id": uid, "email": target["email"],
                               "amount": amount})
    return {"enabled": bool(lf.get("enabled")), "amount": lf.get("amount", 0),
            "grace_days": lf.get("grace_days", 0), "manual_fines": manual,
            "text": describe_late_fee(g)}


def set_late_fee(user, group_id, enabled, amount=None, grace_days=None):
    """Ketua mengatur denda otomatis. Mengembalikan (ok, pesan)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    me = _member(data, group_id, user["id"])
    if me is None or me["role"] != ROLE_KETUA:
        return False, pay._deny(data, user, group_id, "ketua",
                                "mengatur denda keterlambatan")
    if g.get("mode") != "arisan":
        return False, "Denda keterlambatan hanya untuk kelompok arisan."
    lama_teks = describe_late_fee(g)
    if enabled:
        nominal = parse_rupiah(amount)
        if not nominal:
            return False, "Nominal denda tidak valid. Contoh: Rp5.000."
    else:
        nominal = (g.get("late_fee") or {}).get("amount", 0)

    lama_lf = g.get("late_fee") or {}
    if grace_days is None:
        tenggang = lama_lf.get("grace_days", 0)
    else:
        try:
            tenggang = int(grace_days)
        except (TypeError, ValueError):
            return False, "Masa tenggang harus berupa angka hari."
        if tenggang < 0:
            return False, "Masa tenggang tidak boleh negatif."

    g["late_fee"] = {"enabled": bool(enabled), "amount": nominal,
                      "grace_days": tenggang,
                      "manual_fines": lama_lf.get("manual_fines", {})}
    db.add_log(data, user["id"], "ATUR_DENDA",
               f"Denda keterlambatan kelompok '{g['name']}'",
               old=lama_teks, new=describe_late_fee(g))
    db.save(data)
    return True, f"Denda keterlambatan: {describe_late_fee(g)}."


def set_manual_late_fee(user, group_id, member_user_id, amount):
    """Mengubah atau menetapkan manual late fee."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    me = _member(data, group_id, user["id"])
    if me is None or me["role"] != ROLE_KETUA:
        return False, pay._deny(data, user, group_id, "ketua",
                                "mengatur denda manual")
    if g.get("mode") != "arisan":
        return False, "Denda manual hanya untuk kelompok arisan."
    if _member(data, group_id, member_user_id) is None:
        return False, "Anggota tidak ditemukan di kelompok ini."
    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Nominal denda tidak valid. Contoh: Rp10.000."

    lf = g.setdefault("late_fee", {"enabled": False, "amount": 0,
                                   "grace_days": 0, "manual_fines": {}})
    lf.setdefault("manual_fines", {})[str(member_user_id)] = nominal
    target = next(u for u in data["users"] if u["id"] == member_user_id)
    db.add_log(data, user["id"], "ATUR_DENDA_MANUAL",
               f"Denda manual {target['email']} di kelompok '{g['name']}': "
               f"{format_rupiah(nominal)}")
    db.save(data)
    return True, f"Denda manual {target['email']} sebesar {format_rupiah(nominal)} disimpan."


def clear_manual_late_fee(user, group_id, member_user_id=None):
    """Membebaskan atau mengosongkan manual late fee."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    me = _member(data, group_id, user["id"])
    if me is None or me["role"] != ROLE_KETUA:
        return False, pay._deny(data, user, group_id, "ketua",
                                "menghapus denda manual")
    lf = g.setdefault("late_fee", {"enabled": False, "amount": 0,
                                   "grace_days": 0, "manual_fines": {}})
    manual = lf.setdefault("manual_fines", {})
    if member_user_id is None:
        manual.clear()
        pesan = "Semua denda manual dibebaskan."
    else:
        manual.pop(str(member_user_id), None)
        target = next((u for u in data["users"] if u["id"] == member_user_id), None)
        pesan = f"Denda manual {target['email'] if target else 'anggota'} dibebaskan."
    db.add_log(data, user["id"], "HAPUS_DENDA_MANUAL",
               f"Denda manual kelompok '{g['name']}': {pesan}")
    db.save(data)
    return True, pesan
