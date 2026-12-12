"""Aturan kelompok dan iuran."""
import re

from . import db
from .groups import MAX_MEMBERS, ROLE_KETUA, _group, _member

FEE_NOMINAL = "nominal"
FEE_PERSEN = "persentase"
PERIODS = ["Mingguan", "Dua Mingguan", "Bulanan"]  # Periode iuran yang didukung aplikasi.  hanya menyebut "periode"


# ---------- helper format ----------
def parse_rupiah(text):
    """'Rp100.000' / '100000' -> 100000. Angka negatif atau huruf -> None."""
    s = re.sub(r"(?i)rp\.?|[\s.]", "", str(text or ""))
    return int(s) if s.isdigit() else None


def parse_percent(text):
    """Menguraikan data untuk keperluan percent."""
    s = str(text or "").replace("%", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return None


def format_rupiah(n) -> str:
    """Memformat data untuk rupiah."""
    return "Rp" + f"{int(n):,}".replace(",", ".")


def describe_fee(fee) -> str:
    """Menjalankan fungsi describe fee."""
    if not fee:
        return "Belum ditetapkan"
    if fee["type"] == FEE_NOMINAL:
        return f"{format_rupiah(fee['value'])} per putaran"
    return f"{fee['value']:g}% dari dana yang diterima penerima"


def fee_amount(fee, received: int) -> int:
    """Potongan biaya administrasi dari dana yang diterima (dipakai di )."""
    if not fee:
        return 0
    if fee["type"] == FEE_NOMINAL:
        return int(fee["value"])
    return round(received * fee["value"] / 100)


def _parse_fee(tipe, raw):
    """Fungsi internal untuk mendukung parse fee."""
    if tipe == FEE_NOMINAL:
        v = parse_rupiah(raw)
        if v is None:
            return None, "Nominal biaya administrasi tidak valid. Contoh: Rp10.000."
        return v, None
    if tipe == FEE_PERSEN:
        v = parse_percent(raw)
        if v is None or not 0 <= v <= 100:
            return None, "Persentase harus berupa angka 0 sampai 100. Contoh: 2%."
        return v, None
    return None, "Jenis biaya administrasi wajib dipilih (nominal tetap atau persentase)."


def _teks(key, value):
    """Fungsi internal untuk mendukung teks."""
    if value is None:
        return None
    return format_rupiah(value) if key == "iuran" else str(value)


def _cek_ketua(data, user, group_id, aksi):
    """Pesan error bila bukan ketua, else None. Penolakan dicatat."""
    if _group(data, group_id) is None:
        return "Kelompok tidak ditemukan."
    m = _member(data, group_id, user["id"])
    if m is None or m["role"] != ROLE_KETUA:
        db.add_log(data, user["id"], "AKSES_DITOLAK",
                   f"Mencoba {aksi} di kelompok #{group_id}")
        db.save(data)
        return f"Akses ditolak: hanya ketua yang dapat {aksi}."
    return None


def _ringkasan(g) -> dict:
    """Fungsi internal untuk mendukung ringkasan."""
    r = g.get("rules") or {}
    return {
        "diatur": bool(r),
        "iuran": r.get("iuran"),
        "period": r.get("period"),
        "due_day": r.get("due_day"),
        "rounds": r.get("rounds"),
        "completed_rounds": g.get("completed_rounds", 0),
    }


def _apply_fee(g, tipe, value, user_id):
    """Biaya baru berlaku mulai putaran setelah putaran yang sudah selesai,
    sehingga putaran yang telah selesai tidak berubah.
    Mengembalikan (berubah, entri_lama, entri_baru)."""
    hist = g.setdefault("fee_history", [])
    lama = hist[-1] if hist else None
    if lama and lama["type"] == tipe and lama["value"] == value:
        return False, lama, lama
    frm = g.get("completed_rounds", 0) + 1
    entri = {"from_round": frm, "type": tipe, "value": value,
             "set_by": user_id, "set_at": db.now()}
    if hist and hist[-1]["from_round"] == frm:
        hist[-1] = entri  # putaran itu belum selesai, cukup ditimpa
    else:
        hist.append(entri)
    return True, lama, entri


def _log_fee(data, user_id, g, lama, baru):
    """Fungsi internal untuk mendukung log fee."""
    db.add_log(data, user_id, "ATUR_BIAYA_ADMIN",
               f"Biaya administrasi kelompok '{g['name']}' "
               f"(berlaku mulai putaran {baru['from_round']})",
               old=describe_fee(lama) if lama else None,
               new=describe_fee(baru))


# ---------- aturan ----------
def get_rules(user, group_id):
    """Aturan kelompok. Hanya anggota yang boleh melihat (None jika bukan)."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    return _ringkasan(_group(data, group_id))


def set_rules(user, group_id, contribution, fee_type, fee_value,
              period, due_day, rounds):
    """. Mengembalikan hasil penyimpanan aturan beserta ringkasannya."""
    data = db.load()
    err = _cek_ketua(data, user, group_id, "mengubah aturan kelompok")
    if err:
        return False, err, None

    if any(str(x or "").strip() == ""
           for x in (contribution, period, due_day, rounds)):
        return False, "Semua kolom aturan wajib diisi.", None

    iuran = parse_rupiah(contribution)
    if not iuran:
        return False, "Nominal iuran tidak valid. Contoh: Rp100.000.", None

    canon = {p.lower(): p for p in PERIODS}
    if str(period).strip().lower() not in canon:
        return False, "Periode tidak tersedia. Pilih: " + ", ".join(PERIODS) + ".", None
    period = canon[str(period).strip().lower()]

    due = str(due_day).strip()
    if not due.isdigit() or not 1 <= int(due) <= 31:
        return False, "Tanggal jatuh tempo harus angka 1 sampai 31.", None
    due = int(due)

    g = _group(data, group_id)
    selesai = g.get("completed_rounds", 0)
    putaran = str(rounds).strip()
    if not putaran.isdigit() or not max(1, selesai) <= int(putaran) <= MAX_MEMBERS:
        return False, (f"Jumlah putaran harus angka {max(1, selesai)} "
                       f"sampai {MAX_MEMBERS}."), None
    putaran = int(putaran)

    lama = g.get("rules") or {}
    baru = {"iuran": iuran, "period": period, "due_day": due, "rounds": putaran}
    label = {"iuran": "Nominal iuran", "period": "Periode",
             "due_day": "Tanggal jatuh tempo", "rounds": "Jumlah putaran"}
    for k, nama in label.items():
        if lama.get(k) != baru[k]:
            db.add_log(data, user["id"], "ATUR_KELOMPOK",
                       f"{nama} kelompok '{g['name']}'",
                       old=_teks(k, lama.get(k)), new=_teks(k, baru[k]))
    g["rules"] = baru

    g.pop("fee_history", None)
    db.save(data)
    return True, "Aturan kelompok tersimpan.", _ringkasan(g)


def set_admin_fee(user, group_id, fee_type, fee_value):
    """Fitur biaya administrasi telah dinonaktifkan."""
    return False, "Fitur biaya administrasi tidak tersedia.", None


def fee_for_round(group_id, round_no):
    """Biaya administrasi yang berlaku pada putaran tertentu."""
    return None


def complete_round(user, group_id):
    """Menandai satu putaran selesai. Untuk sekarang dipanggil manual oleh ketua
    (simulasi ); fitur undian/penyerahan dana nanti memanggil fungsi ini."""
    data = db.load()
    err = _cek_ketua(data, user, group_id, "menandai putaran selesai")
    if err:
        return False, err
    g = _group(data, group_id)
    total = (g.get("rules") or {}).get("rounds")
    if total and g.get("completed_rounds", 0) >= total:
        return False, "Semua putaran sudah selesai."
    g["completed_rounds"] = g.get("completed_rounds", 0) + 1
    db.add_log(data, user["id"], "PUTARAN_SELESAI",
               f"Putaran {g['completed_rounds']} kelompok '{g['name']}' selesai")
    db.save(data)
    return True, f"Putaran {g['completed_rounds']} ditandai selesai."


# ---------- halaman undangan () ----------
def preview_invitation(user, text):
    """Mengambil informasi kelompok sebelum calon anggota bergabung."""
    token = (text or "").strip()
    if not token:
        return False, "Kode undangan wajib diisi.", None
    token = token.rstrip("/").split("/")[-1].upper()
    data = db.load()
    inv = next((i for i in data["invitations"]
                if i["code"] == token and i["status"] in ("aktif", "menunggu")), None)
    if inv is None or (inv["kind"] == "phone" and inv["phone"] != user["phone"]):
        return False, "Kode undangan tidak valid.", None
    g = _group(data, inv["group_id"])
    if g is None:
        return False, "Kode undangan tidak valid.", None
    jumlah = sum(1 for m in data["members"] if m["group_id"] == g["id"])
    return True, "Undangan valid.", {
        "name": g["name"], "type": g["type"],
        "members": jumlah, "aturan": _ringkasan(g),
    }
