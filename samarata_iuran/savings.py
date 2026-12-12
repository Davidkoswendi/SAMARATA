"""Tabungan bersama: setoran, penarikan, saldo, target."""
from samarata import db
from samarata.groups import ROLE_KETUA, _group, _member
from samarata.rules import format_rupiah, parse_rupiah

from . import payments as pay


def balance(data, group_id) -> int:
    """Menjalankan fungsi balance."""
    total = 0
    for s in data["savings"]:
        if s["group_id"] == group_id:
            total += s["amount"] if s["kind"] == "setoran" else -s["amount"]
    return total


def _progress(g, saldo):
    """Fungsi internal untuk mendukung progress."""
    target = g.get("target")
    return round(saldo * 100 / target, 1) if target else None


def _ringkas(g, saldo) -> str:
    """Fungsi internal untuk mendukung ringkas."""
    p = _progress(g, saldo)
    if p is None:
        return f"Saldo total: {format_rupiah(saldo)} (target dana belum ditetapkan)."
    return (f"Saldo total: {format_rupiah(saldo)} "
            f"({p:g}% dari target {format_rupiah(g['target'])}).")


def _record(user, group_id, member_user_id, kind, amount, tanggal):
    """Fungsi internal untuk mendukung record."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if g.get("mode") != "tabungan":
        return False, "Setoran dan penarikan hanya untuk kelompok tabungan.", None
    aksi = "mencatat setoran" if kind == "setoran" else "mencatat penarikan"
    if not pay.is_treasurer(data, user["id"], group_id):
        return False, pay._deny(data, user, group_id, "bendahara", aksi), None
    if _member(data, group_id, member_user_id) is None:
        return False, "Anggota tidak ditemukan di kelompok ini.", None

    kosong = [n for n, v in (("nominal", amount), ("tanggal", tanggal))
              if not str(v or "").strip()]
    if kosong:
        return False, "Kolom wajib diisi: " + ", ".join(kosong) + ".", None
    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Nominal tidak valid. Isi dengan angka, contoh: Rp500.000.", None
    tgl = pay.parse_date(tanggal)
    if tgl is None:
        return False, "Format tanggal tidak valid. Contoh: 4 Desember 2026.", None

    saldo = balance(data, group_id)
    if kind == "penarikan" and nominal > saldo:  # 
        return False, (f"Saldo tidak mencukupi. Saldo saat ini "
                       f"{format_rupiah(saldo)}."), None

    entry = {
        "id": db.next_id(data, "savings"), "group_id": group_id,
        "user_id": member_user_id, "kind": kind, "amount": nominal,
        "date": tgl.isoformat(), "recorded_by": user["id"],
        "created_at": db.now(),
    }
    data["savings"].append(entry)
    baru = balance(data, group_id)
    db.add_log(data, user["id"], "SETORAN" if kind == "setoran" else "PENARIKAN",
               f"{kind.capitalize()} {format_rupiah(nominal)} kelompok "
               f"'{g['name']}'", old=format_rupiah(saldo), new=format_rupiah(baru))
    db.save(data)
    return True, f"{kind.capitalize()} {format_rupiah(nominal)} tercatat. {_ringkas(g, baru)}", entry


def deposit(user, group_id, member_user_id, amount, tanggal):
    """."""
    return _record(user, group_id, member_user_id, "setoran", amount, tanggal)


def withdraw(user, group_id, member_user_id, amount, tanggal):
    """."""
    return _record(user, group_id, member_user_id, "penarikan", amount, tanggal)


def set_target(user, group_id, amount):
    """Ketua menetapkan target dana (asumsi:  hanya menyebut 'target dana')."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    me = _member(data, group_id, user["id"])
    if me is None or me["role"] != ROLE_KETUA:
        return False, pay._deny(data, user, group_id, "ketua", "mengatur target dana")
    if g.get("mode") != "tabungan":
        return False, "Target dana hanya untuk kelompok tabungan."
    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Target tidak valid. Contoh: Rp5.000.000."
    lama = g.get("target")
    g["target"] = nominal
    db.add_log(data, user["id"], "ATUR_TARGET", f"Target dana '{g['name']}'",
               old=format_rupiah(lama) if lama else None, new=format_rupiah(nominal))
    db.save(data)
    return True, f"Target dana: {format_rupiah(nominal)}."


def summary(user, group_id):
    """Saldo, target, persentase, riwayat. Hanya anggota (None jika bukan)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None or _member(data, group_id, user["id"]) is None:
        return None
    saldo = balance(data, group_id)
    rows = []
    for s in data["savings"]:
        if s["group_id"] != group_id:
            continue
        u = next((x for x in data["users"] if x["id"] == s["user_id"]), None)
        rows.append({"id": s["id"], "kind": s["kind"],
                     "email": u["email"] if u else "?", "amount": s["amount"],
                     "amount_text": format_rupiah(s["amount"]),
                     "date_text": pay.format_date(s["date"])})
    return {"balance": saldo, "balance_text": format_rupiah(saldo),
            "target": g.get("target"),
            "target_text": format_rupiah(g["target"]) if g.get("target") else "Belum ditetapkan",
            "percent": _progress(g, saldo), "rows": rows}
