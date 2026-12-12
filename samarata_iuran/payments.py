"""Pencatatan dan verifikasi iuran."""
import calendar
import os
import re
import shutil
from datetime import date, timedelta
from pathlib import Path

from samarata import db
from samarata.groups import (ROLE_ANGGOTA, ROLE_BENDAHARA, ROLE_KETUA,
                             _group, _member)
from samarata.rules import format_rupiah, parse_rupiah

ST_MENUNGGU = "menunggu verifikasi"
ST_LUNAS = "lunas"
ST_DITOLAK = "ditolak"
ST_BELUM = "belum bayar"
ST_TERLAMBAT = "terlambat"

# Asumsi: anggota mengonfirmasi lewat transfer/E-Money. Tunai dicatat
# bendahara atas nama anggota (Push 5, ).
METHODS = ["Transfer bank", "E-Money"]

MAX_PROOF_BYTES = 5 * 1024 * 1024  # contoh batas 5 MB
_JPEG = b"\xff\xd8\xff"
_PNG = b"\x89PNG\r\n\x1a\n"
PROOF_EXT = {".jpg": _JPEG, ".jpeg": _JPEG, ".png": _PNG}

MONTH_NAMES = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
               "Agustus", "September", "Oktober", "November", "Desember"]
MONTHS = {n.lower(): i for i, n in enumerate(MONTH_NAMES, 1)}


# ---------- tanggal ----------
def parse_date(text):
    """'4 Desember 2026', '04-12-2026', '4/12/2026', '2026-12-04' -> date / None."""
    s = str(text or "").strip().lower()
    try:
        m = re.fullmatch(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", s)
        if m and m.group(2) in MONTHS:
            return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def format_date(iso) -> str:
    """Memformat data untuk date."""
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTH_NAMES[d.month - 1]} {d.year}"


def today() -> date:
    """Hari ini. Bisa disimulasikan lewat env SAMARATA_TODAY (untuk )."""
    d = parse_date(os.environ.get("SAMARATA_TODAY", ""))
    return d or date.today()


# ---------- hak akses ----------
def is_treasurer(data, user_id, group_id) -> bool:
    """Bendahara = anggota berperan bendahara. Selama belum ada bendahara
    yang ditunjuk, ketua merangkap bendahara."""
    m = _member(data, group_id, user_id)
    if m is None:
        return False
    if m["role"] == ROLE_BENDAHARA:
        return True
    if m["role"] == ROLE_KETUA:
        return not any(x["group_id"] == group_id and x["role"] == ROLE_BENDAHARA
                       for x in data["members"])
    return False


def can_verify(user, group_id) -> bool:
    """Memeriksa hak atau kemampuan untuk verify."""
    return is_treasurer(db.load(), user["id"], group_id)


def _deny(data, user, group_id, peran, aksi):
    """Upaya di luar peran ditolak dan dicatat."""
    db.add_log(data, user["id"], "AKSES_DITOLAK",
               f"Mencoba {aksi} di kelompok #{group_id}")
    db.save(data)
    return f"Akses ditolak: hanya {peran} yang dapat {aksi}."


# ---------- bukti pembayaran ----------
def _cek_bukti(path_text):
    """. Mengembalikan (ok, pesan, Path)."""
    p = Path(str(path_text).strip().strip('"').strip("'"))
    ext = p.suffix.lower()
    if ext not in PROOF_EXT:
        return False, ("Format berkas tidak didukung. Hanya foto atau "
                       "tangkapan layar (JPG atau PNG) yang diterima."), None
    if not p.is_file():
        return False, f"Berkas tidak ditemukan: {p}", None
    if p.stat().st_size > MAX_PROOF_BYTES:
        return False, "Ukuran foto maksimal 5 MB, silakan pilih foto lain.", None
    with open(p, "rb") as f:
        kepala = f.read(8)
    if not kepala.startswith(PROOF_EXT[ext]):
        return False, "Isi berkas bukan gambar yang valid. Pilih foto lain.", None
    return True, "", p


# ---------- konfirmasi pembayaran ----------
def current_round(group) -> int:
    """Menjalankan fungsi current round."""
    return group.get("completed_rounds", 0) + 1

def late_fine(group, paid, user_id=None) -> int:
    """Denda manual per anggota atau denda otomatis setelah masa tenggang."""
    lf = group.get("late_fee") or {}
    manual = lf.get("manual_fines", {})
    if user_id is not None:
        manual_amount = manual.get(str(user_id))
        if manual_amount:
            return int(manual_amount)
    if not lf.get("enabled"):
        return 0
    due = due_date(group, paid)
    grace = lf.get("grace_days", 0)
    return lf["amount"] if due and paid > due + timedelta(days=grace) else 0


def confirm_payment(user, group_id, amount, paid_date, method, proof_path=None):
    """. Mengembalikan (ok, pesan, pembayaran)."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan.", None
    if _member(data, group_id, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini.", None
    if g.get("mode") != "arisan":
        return False, ("Kelompok tabungan memakai pencatatan setoran, "
                       "bukan konfirmasi iuran."), None

    # : kolom wajib
    kosong = [n for n, v in (("nominal", amount), ("tanggal", paid_date),
                             ("metode", method)) if not str(v or "").strip()]
    if kosong:
        return False, "Kolom wajib diisi: " + ", ".join(kosong) + ".", None

    atur = g.get("rules")
    if not atur:
        return False, "Ketua belum mengatur aturan iuran kelompok ini.", None
    rnd = current_round(g)
    if rnd > atur["rounds"]:
        return False, "Semua putaran sudah selesai.", None

    # : nominal harus angka positif
    nominal = parse_rupiah(amount)
    if not nominal:
        return False, "Nominal tidak valid. Isi dengan angka, contoh: Rp100.000.", None
    tgl = parse_date(paid_date)
    if tgl is None:
        return False, ("Format tanggal tidak valid. "
                       "Contoh: 4 Desember 2026 atau 04-12-2026."), None
    metode = {m.lower(): m for m in METHODS}.get(str(method).strip().lower())
    if metode is None:
        return False, "Metode pembayaran tidak tersedia. Pilih: " + ", ".join(METHODS) + ".", None

    ada = next((p for p in data["payments"]
                if p["group_id"] == group_id and p["user_id"] == user["id"]
                and p["round_no"] == rnd
                and p["status"] in (ST_MENUNGGU, ST_LUNAS)), None)
    if ada:
        return False, (f"Anda sudah mengonfirmasi pembayaran putaran {rnd} "
                       f"(status: {ada['status']})."), None

    sumber = None
    if str(proof_path or "").strip():
        ok, pesan, sumber = _cek_bukti(proof_path)
        if not ok:
            return False, pesan, None

    pid = db.next_id(data, "payments")
    bukti = None
    if sumber is not None:
        folder = db.get_path().parent / "bukti"
        folder.mkdir(parents=True, exist_ok=True)
        nama = f"{pid}{sumber.suffix.lower()}"
        shutil.copyfile(sumber, folder / nama)
        bukti = f"bukti/{nama}"

    pay = {
        "id": pid, "group_id": group_id, "user_id": user["id"],
        "round_no": rnd, "amount": nominal, "expected": atur["iuran"],
        "paid_date": tgl.isoformat(), "method": metode, "proof": bukti,
        "status": ST_MENUNGGU, "recorded_by": None, "kind": "iuran",
        "fine": late_fine(g, tgl, user["id"]),
        "decided_by": None, "decided_at": None, "reject_reason": None,
        "created_at": db.now(),
    }
    data["payments"].append(pay)
    db.add_log(data, user["id"], "KONFIRMASI_PEMBAYARAN",
               f"Putaran {rnd} kelompok '{g['name']}': "
               f"{format_rupiah(nominal)} via {metode}", new=ST_MENUNGGU)
    db.save(data)
    pesan = f"Konfirmasi tersimpan. Status: {ST_MENUNGGU}."
    if nominal != atur["iuran"]:
        pesan += f" Catatan: nominal berbeda dari iuran {format_rupiah(atur['iuran'])}."
    if pay["fine"]:
        pesan += f" Denda keterlambatan {format_rupiah(pay['fine'])} dicatat."
    return True, pesan, pay


# ---------- verifikasi bendahara ----------
def _detail(data, p):
    """Fungsi internal untuk mendukung detail."""
    u = next((x for x in data["users"] if x["id"] == p["user_id"]), None)
    d = dict(p)
    d["email"] = u["email"] if u else "?"
    d["amount_text"] = format_rupiah(p["amount"])
    d["expected_text"] = format_rupiah(p["expected"])
    d["date_text"] = format_date(p["paid_date"])
    d["proof_abs"] = str(db.get_path().parent / p["proof"]) if p.get("proof") else None
    return d


def pending_payments(user, group_id):
    """Pembayaran menunggu verifikasi. None bila bukan bendahara."""
    data = db.load()
    if not is_treasurer(data, user["id"], group_id):
        return None
    return [_detail(data, p) for p in data["payments"]
            if p["group_id"] == group_id and p["status"] == ST_MENUNGGU]


def _decide(user, group_id, payment_id, status_baru, alasan, aksi, log_aksi):
    """Fungsi internal untuk mendukung decide."""
    data = db.load()
    if _group(data, group_id) is None:
        return False, "Kelompok tidak ditemukan.", None
    if not is_treasurer(data, user["id"], group_id):
        return False, _deny(data, user, group_id, "bendahara", aksi), None
    p = next((x for x in data["payments"]
              if x["id"] == payment_id and x["group_id"] == group_id), None)
    if p is None:
        return False, "Pembayaran tidak ditemukan.", None
    if p["status"] != ST_MENUNGGU:
        return False, f"Pembayaran sudah berstatus '{p['status']}'.", None
    if status_baru == ST_DITOLAK and not str(alasan or "").strip():
        return False, "Alasan penolakan wajib diisi.", None
    p["status"] = status_baru
    p["decided_by"] = user["id"]
    p["decided_at"] = db.now()
    p["reject_reason"] = str(alasan).strip() if status_baru == ST_DITOLAK else None
    db.add_log(data, user["id"], log_aksi,
               f"Pembayaran #{p['id']} putaran {p['round_no']}"
               + (f" - alasan: {p['reject_reason']}" if p["reject_reason"] else ""),
               old=ST_MENUNGGU, new=status_baru)
    db.save(data)
    return True, f"Pembayaran #{p['id']} berstatus '{status_baru}'.", p


def verify_payment(user, group_id, payment_id):
    """."""
    return _decide(user, group_id, payment_id, ST_LUNAS, None,
                   "memverifikasi pembayaran", "VERIFIKASI_PEMBAYARAN")


def reject_payment(user, group_id, payment_id, reason):
    """."""
    return _decide(user, group_id, payment_id, ST_DITOLAK, reason,
                   "menolak pembayaran", "TOLAK_PEMBAYARAN")


# ---------- status () ----------
def due_date(group, ref=None):
    """Asumsi: jatuh tempo = tanggal jatuh tempo pada bulan berjalan."""
    atur = group.get("rules")
    if not atur:
        return None
    ref = ref or today()
    terakhir = calendar.monthrange(ref.year, ref.month)[1]
    return date(ref.year, ref.month, min(atur["due_day"], terakhir))


def payment_statuses(user, group_id, today_=None):
    """Status setiap anggota pada putaran berjalan. Sama untuk semua anggota.
    None bila bukan anggota."""
    data = db.load()
    g = _group(data, group_id)
    if g is None or _member(data, group_id, user["id"]) is None:
        return None
    rnd = current_round(g)
    t = today_ or today()
    due = due_date(g, t)
    rows = []
    for m in data["members"]:
        if m["group_id"] != group_id:
            continue
        u = next(x for x in data["users"] if x["id"] == m["user_id"])
        ps = [p for p in data["payments"]
              if p["group_id"] == group_id and p["user_id"] == m["user_id"]
              and p["round_no"] == rnd]
        catatan = ""
        if any(p["status"] == ST_LUNAS for p in ps):
            status = ST_LUNAS
        elif any(p["status"] == ST_MENUNGGU for p in ps):
            status = ST_MENUNGGU
        else:
            status = ST_TERLAMBAT if (due and t > due) else ST_BELUM
            if ps and ps[-1]["status"] == ST_DITOLAK:
                catatan = "bukti terakhir ditolak"
        rows.append({"user_id": u["id"], "email": u["email"],
                     "role": m["role"], "status": status, "catatan": catatan})
    return {"round": rnd, "due": due, "rows": rows}


def my_payments(user, group_id):
    """Riwayat pembayaran milik sendiri (termasuk alasan penolakan)."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    return [_detail(data, p) for p in data["payments"]
            if p["group_id"] == group_id and p["user_id"] == user["id"]]


# ---------- penunjukan bendahara (oleh ketua) ----------
def member_list(user, group_id):
    """Menjalankan fungsi member list."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    hasil = []
    for m in data["members"]:
        if m["group_id"] == group_id:
            u = next(x for x in data["users"] if x["id"] == m["user_id"])
            hasil.append({"user_id": u["id"], "email": u["email"], "role": m["role"]})
    return hasil


def set_treasurer(user, group_id, member_user_id, jadikan=True):
    """Ketua menunjuk/mencabut bendahara. Hanya satu bendahara per kelompok."""
    data = db.load()
    g = _group(data, group_id)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    me = _member(data, group_id, user["id"])
    if me is None or me["role"] != ROLE_KETUA:
        return False, _deny(data, user, group_id, "ketua", "mengubah bendahara")
    target = _member(data, group_id, member_user_id)
    if target is None:
        return False, "Pengguna bukan anggota kelompok."
    if target["role"] == ROLE_KETUA:
        return False, ("Ketua otomatis menjadi bendahara selama belum ada "
                       "bendahara yang ditunjuk.")
    if jadikan:
        for x in data["members"]:
            if x["group_id"] == group_id and x["role"] == ROLE_BENDAHARA:
                x["role"] = ROLE_ANGGOTA
        target["role"] = ROLE_BENDAHARA
        pesan, lama, baru = "Bendahara berhasil ditunjuk.", ROLE_ANGGOTA, ROLE_BENDAHARA
    else:
        if target["role"] != ROLE_BENDAHARA:
            return False, "Anggota tersebut bukan bendahara."
        target["role"] = ROLE_ANGGOTA
        pesan, lama, baru = "Bendahara dicabut. Ketua kembali merangkap bendahara.", ROLE_BENDAHARA, ROLE_ANGGOTA
    db.add_log(data, user["id"], "ATUR_BENDAHARA",
               f"Anggota #{member_user_id} di kelompok '{g['name']}'",
               old=lama, new=baru)
    db.save(data)
    return True, pesan
