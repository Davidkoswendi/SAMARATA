"""Laporan kelompok yang sama untuk semua anggota, dan ekspor
(SKPL 3.1.5d-e, TC62-TC64)."""
import re
from pathlib import Path

from samarata import db, rules
from samarata.groups import ROLE_KETUA, _group, _member
from samarata_iuran import payments as pay

from . import dashboard, exporter, history


def build_report(user, gid):
    """Isi laporan tidak bergantung pada siapa yang membuka (TC62).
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
        info += [("Biaya administrasi", a["fee_text"]),
                 ("Putaran selesai", str(a["completed_rounds"]))]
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
                        "Biaya Administrasi", "Jumlah Bersih", "Waktu"],
            "rows": [[h["round_no"], emails.get(h["recipient_id"], "?"),
                      rules.format_rupiah(h["collected"]),
                      rules.format_rupiah(h["fee_amount"]),
                      rules.format_rupiah(h["net"]), h["time"]]
                     for h in data.get("handovers", []) if h["group_id"] == gid]})
    rows = history.entries(data, gid)
    tables.append({
        "title": "Riwayat Transaksi",
        "columns": ["Tanggal", "Jenis", "Anggota", "Keterangan", "Nominal"],
        "rows": [[r["date"], r["type"], r["member"], r["desc"], r["amount_text"]]
                 for r in rows]})
    return {"title": f"Laporan Kelompok {g['name']}", "info": info, "tables": tables}


def export_report(user, gid, fmt, folder=None):
    """TC63 (pdf) dan TC64 (excel). Hanya ketua atau bendahara.
    Mengembalikan (ok, pesan, path)."""
    data = db.load()
    g = _group(data, gid)
    m = _member(data, gid, user["id"]) if g else None
    if g is None or m is None:
        return False, "Anda bukan anggota kelompok ini.", None
    if m["role"] != ROLE_KETUA and not pay.is_treasurer(data, user["id"], gid):
        db.add_log(data, user["id"], "AKSES_DITOLAK",
                   f"Mencoba mengekspor laporan di kelompok #{gid}")
        db.save(data)
        return False, "Akses ditolak: hanya ketua atau bendahara yang dapat mengekspor laporan.", None
    jenis = {"pdf": "pdf", "excel": "xlsx", "xlsx": "xlsx"}.get(str(fmt).strip().lower())
    if jenis is None:
        return False, "Format tidak tersedia. Pilih PDF atau Excel.", None

    tgl = pay.today()
    slug = re.sub(r"[^a-z0-9]+", "-", g["name"].lower()).strip("-") or "kelompok"
    folder = Path(folder) if folder else db.get_path().parent / "laporan"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"laporan-{slug}-{tgl:%Y%m%d}.{jenis}"
    rep = build_report(user, gid)
    try:
        if jenis == "pdf":
            exporter.export_pdf(rep, path, tgl.isoformat())
        else:
            exporter.export_excel(rep, path, tgl.isoformat())
    except ImportError:
        return False, exporter.PESAN_LIB, None
    data = db.load()
    db.add_log(data, user["id"], "EKSPOR_LAPORAN",
               f"Ekspor {jenis.upper()} laporan kelompok '{g['name']}'", new=path.name)
    db.save(data)
    return True, f"Laporan {jenis.upper()} tersimpan di: {path}", str(path)