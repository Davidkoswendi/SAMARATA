"""Laporan kelompok yang sama untuk semua anggota."""

from samarata import db, rules
from samarata.groups import _group, _member
from samarata_iuran import payments as pay

from . import dashboard, history


def build_report(user, gid):
    """Isi laporan tidak bergantung pada siapa yang membuka ().
    Mengembalikan {'title', 'info', 'tables'} atau None bila bukan anggota."""
    data = db.load()
    g = _group(data, gid)
    if g is None or _member(data, gid, user["id"]) is None:
        return None
    dash = dashboard.build(user, gid)
    info = [("Kelompok", g["name"]), ("Jenis", g["type"]),
            ("Jumlah anggota", str(dash["members"]))]
    tables = []
    if g["mode"] == "tabungan":
        persen = f"{dash['percent']:g}%" if dash["percent"] is not None else "-"
        info += [("Saldo total", dash["balance_text"]),
                 ("Target dana", dash["target_text"]), ("Tercapai", persen)]
    else:
        a = rules._ringkasan(g)
        if a["diatur"]:
            info += [("Nominal iuran", rules.format_rupiah(a["iuran"])),
                     ("Periode", a["period"]),
                     ("Tanggal jatuh tempo", str(a["due_day"])),
                     ("Jumlah putaran", str(a["rounds"]))]
        info += [("Putaran selesai", str(a["completed_rounds"]))]
        if dash.get("diatur"):
            info += [
                ("Putaran berjalan", f"{dash['round']} dari {dash['total_rounds']}"),
                ("Dana terkumpul putaran berjalan",
                 f"{dash['collected_text']} dari {dash['expected_text']}"),
                ("Anggota lunas", str(dash["lunas"])),
                ("Anggota belum bayar", str(dash["belum_bayar"])),
                ("Menunggu verifikasi", str(dash["menunggu"])),
                ("Giliran berikutnya", dash["next_turn"])]
            st = pay.payment_statuses(user, gid)
            tables.append({"title": "Status Pembayaran Anggota",
                           "columns": ["Anggota", "Peran", "Status"],
                           "rows": [[r["email"], r["role"], r["status"]]
                                    for r in st["rows"]]})
        emails = {u["id"]: u["email"] for u in data["users"]}
        tables.append({
            "title": "Riwayat Penerima Dana",
            "columns": ["Putaran", "Penerima", "Dana Terkumpul",
                        "Jumlah Bersih", "Waktu"],
            "rows": [[h["round_no"], emails.get(h["recipient_id"], "?"),
                      rules.format_rupiah(h["collected"]),
                      rules.format_rupiah(h["net"]), h["time"]]
                     for h in data.get("handovers", []) if h["group_id"] == gid]})
    rows = history.entries(data, gid)
    tables.append({
        "title": "Riwayat Transaksi",
        "columns": ["Tanggal", "Jenis", "Anggota", "Keterangan", "Nominal"],
        "rows": [[r["date"], r["type"], r["member"], r["desc"], r["amount_text"]]
                 for r in rows]})
    return {"title": f"Laporan Kelompok {g['name']}", "info": info, "tables": tables}


