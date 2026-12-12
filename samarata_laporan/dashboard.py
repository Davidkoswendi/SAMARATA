"""Dasbor kelompok."""
import hashlib
import json

from samarata import db
from samarata.groups import _group, _member
from samarata.rules import format_rupiah
from samarata_iuran import payments as pay


def _email(data, uid):
    """Fungsi internal untuk mendukung email."""
    u = next((x for x in data["users"] if x["id"] == uid), None)
    return u["email"] if u else "?"


def _efektif(data, p):
    """Nominal berlaku: koreksi terakhir bila ada."""
    k = [x for x in data["payments"] if x.get("corrects") == p["id"]]
    return k[-1]["amount"] if k else p["amount"]


def _giliran(data, g, rnd, total):
    """Fungsi internal untuk mendukung giliran."""
    if total and rnd > total:
        return "Semua putaran selesai"
    if g.get("turn_mode") == "urutan_tetap":
        order = g.get("turn_order", [])
        if rnd <= len(order):
            return f"{_email(data, order[rnd - 1])} (urutan tetap, putaran {rnd})"
        return "Belum ada nomor giliran"
    d = next((x for x in data["draws"]
              if x["group_id"] == g["id"] and x["round_no"] == rnd), None)
    if d:
        return f"{_email(data, d['winner_id'])} (hasil undian putaran {rnd})"
    return "Belum diundi"


def build(user, gid, today_=None):
    """Ringkasan dasbor. None bila bukan anggota. Isinya sama untuk semua anggota."""
    data = db.load()
    g = _group(data, gid)
    if g is None or _member(data, gid, user["id"]) is None:
        return None
    n = sum(1 for m in data["members"] if m["group_id"] == gid)
    d = {"group": g["name"], "type": g["type"], "mode": g["mode"], "members": n}

    if g["mode"] == "tabungan":
        saldo = sum(s["amount"] if s["kind"] == "setoran" else -s["amount"]
                    for s in data["savings"] if s["group_id"] == gid)
        target = g.get("target") or 0
        d.update(
            balance=saldo, balance_text=format_rupiah(saldo), target=target,
            target_text=format_rupiah(target) if target else "Belum ditetapkan",
            percent=round(saldo * 100 / target, 1) if target else None,
            chart=[("Terkumpul", saldo)]
                  + ([("Sisa target", max(target - saldo, 0))] if target else []),
            chart_total=max(target, saldo, 1), chart_unit="rupiah")
        return d

    atur = g.get("rules")
    d["diatur"] = bool(atur)
    if not atur:
        return d
    st = pay.payment_statuses(user, gid, today_)
    rows = st["rows"]
    hitung = lambda s: sum(1 for r in rows if r["status"] == s)
    lunas, menunggu = hitung(pay.ST_LUNAS), hitung(pay.ST_MENUNGGU)
    belum, terlambat = hitung(pay.ST_BELUM), hitung(pay.ST_TERLAMBAT)
    rnd = st["round"]
    kumpul = sum(_efektif(data, p) for p in data["payments"]
                 if p["group_id"] == gid and p["round_no"] == rnd
                 and p.get("kind", "iuran") == "iuran"
                 and p["status"] == pay.ST_LUNAS)
    due = st["due"].isoformat() if st["due"] else None
    d.update(
        round=rnd, total_rounds=atur["rounds"], due=due,
        due_text=pay.format_date(due) if due else "-",
        collected=kumpul, collected_text=format_rupiah(kumpul),
        expected_text=format_rupiah(atur["iuran"] * n),
        lunas=lunas, menunggu=menunggu, belum=belum, terlambat=terlambat,
        belum_bayar=belum + terlambat,
        next_turn=_giliran(data, g, rnd, atur["rounds"]),
        chart=[("Lunas", lunas), ("Menunggu verifikasi", menunggu),
               ("Belum bayar", belum + terlambat)],
        chart_total=max(n, 1), chart_unit="anggota")
    return d


def fingerprint(d):
    """Sidik isi dasbor, dipakai mode pantau untuk mendeteksi perubahan ()."""
    return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()
