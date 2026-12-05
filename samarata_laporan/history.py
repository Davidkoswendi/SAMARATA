"""Riwayat transaksi lengkap dengan filter (SKPL 3.1.5b, TC60)."""
from samarata import db
from samarata.groups import _member
from samarata.rules import format_rupiah
from samarata_iuran import payments as pay

TYPES = ["iuran", "denda", "koreksi", "setoran", "penarikan",
         "penyerahan dana", "biaya administrasi", "undian",
         "tukar giliran", "lelang"]


def _row(ts, tgl, jenis, anggota, ket, nominal=None):
    return {"ts": ts, "date": tgl, "type": jenis, "member": anggota,
            "desc": ket, "amount": nominal,
            "amount_text": format_rupiah(nominal) if nominal is not None else "-"}


def entries(data, gid):
    em = lambda uid: next((u["email"] for u in data["users"] if u["id"] == uid), "?")
    rows = []
    for p in data["payments"]:
        if p["group_id"] != gid:
            continue
        ts = p.get("created_at") or f"{p['paid_date']} 00:00:00"
        r = p["round_no"]
        if p.get("kind", "iuran") == "koreksi":
            rows.append(_row(ts, p["paid_date"], "koreksi", em(p["user_id"]),
                             f"Koreksi atas transaksi #{p.get('corrects')}, putaran {r}",
                             p["amount"]))
            continue
        rows.append(_row(ts, p["paid_date"], "iuran", em(p["user_id"]),
                         f"Iuran putaran {r} via {p['method']} - {p['status']} (#{p['id']})",
                         p["amount"]))
        if p.get("fine"):
            rows.append(_row(ts, p["paid_date"], "denda", em(p["user_id"]),
                             f"Denda keterlambatan putaran {r} (#{p['id']})", p["fine"]))
    for s in data["savings"]:
        if s["group_id"] == gid:
            rows.append(_row(s["created_at"], s["date"], s["kind"], em(s["user_id"]),
                             f"{s['kind'].capitalize()} tabungan (#{s['id']})", s["amount"]))
    for h in data.get("handovers", []):
        if h["group_id"] != gid:
            continue
        who = em(h["recipient_id"])
        rows.append(_row(h["time"], h["time"][:10], "penyerahan dana", who,
                         f"Putaran {h['round_no']}: dana {format_rupiah(h['collected'])}, "
                         f"bersih {format_rupiah(h['net'])}", h["net"]))
        rows.append(_row(h["time"], h["time"][:10], "biaya administrasi", who,
                         f"Biaya administrasi putaran {h['round_no']} ({h['fee_text']}) "
                         f"dipotong dari dana", h["fee_amount"]))
    for d in data["draws"]:
        if d["group_id"] == gid:
            rows.append(_row(d["time"], d["time"][:10], "undian", em(d["winner_id"]),
                             f"Undian putaran {d['round_no']}: "
                             f"{len(d['participants'])} peserta"))
    for s in data["swaps"]:
        if s["group_id"] == gid:
            rows.append(_row(s["created_at"], s["created_at"][:10], "tukar giliran",
                             f"{em(s['a_id'])} & {em(s['b_id'])}",
                             f"Tukar giliran {s['a_slot']} <-> {s['b_slot']} - {s['status']}"))
    for a in data["auctions"]:
        if a["group_id"] != gid:
            continue
        for b in a["bids"]:
            rows.append(_row(b["time"], b["time"][:10], "lelang", em(b["user_id"]),
                             f"Penawaran nomor urut {a['slot']} (lelang #{a['id']})",
                             b["amount"]))
        res = a.get("result")
        ket = f"Lelang nomor urut {a['slot']} (#{a['id']}) - {a['status']}"
        if res:
            ket += f"; pemenang {em(res['winner_id'])}"
        ts = a.get("closed_at") or a["opened_at"]
        rows.append(_row(ts, ts[:10], "lelang", em(a["holder_id"]), ket,
                         res["amount"] if res else None))
    rows.sort(key=lambda r: r["ts"])
    return rows


def list_history(user, gid, member=None, start=None, end=None, jenis=None):
    """Mengembalikan (ok, pesan, baris). Filter: anggota, periode, jenis."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini.", None
    rows = entries(data, gid)
    if str(member or "").strip():
        m = member.strip().lower()
        rows = [r for r in rows if m in r["member"].lower()]
    if str(start or "").strip():
        d = pay.parse_date(start)
        if d is None:
            return False, "Tanggal mulai tidak valid. Contoh: 1 Desember 2026.", None
        rows = [r for r in rows if r["date"] >= d.isoformat()]
    if str(end or "").strip():
        d = pay.parse_date(end)
        if d is None:
            return False, "Tanggal akhir tidak valid. Contoh: 31 Desember 2026.", None
        rows = [r for r in rows if r["date"] <= d.isoformat()]
    if str(jenis or "").strip():
        rows = [r for r in rows if r["type"] == jenis.strip().lower()]
    return True, "", rows