"""Pengingat dan notifikasi (SKPL 3.1.4, TC50-TC55).
WhatsApp disimulasikan. Bila gagal, dicoba ulang 3 kali lalu tampil di
dalam aplikasi sebagai cadangan (SKPL 3.1.4c, 3.2.7b)."""
import os
from datetime import date

from samarata import db
from samarata.groups import ROLE_KETUA, _group, _member
from samarata.rules import format_rupiah
from samarata_iuran import payments as pay

MAX_RETRY = 3
DEFAULT_INTERVAL = 3          # hari, pengingat tunggakan
PRE_DAYS = (3, 1, 0)          # H-3, H-1, hari H

K_PRA = "pengingat"
K_TUNGGAKAN = "tunggakan"
K_MASUK = "pembayaran_masuk"
K_VERIF = "pembayaran_diverifikasi"
K_TOLAK = "pembayaran_ditolak"
K_UNDIAN = "undian_selesai"
K_SERAH = "dana_diserahkan"


def whatsapp_send(phone, message):
    """Simulasi WhatsApp API. Set SAMARATA_WA_FAIL=1 untuk mensimulasikan gagal."""
    return os.environ.get("SAMARATA_WA_FAIL", "") != "1"


def _kirim(phone, message):
    for i in range(1, MAX_RETRY + 1):
        try:
            if whatsapp_send(phone, message):
                return True, i
        except Exception:
            pass
    return False, MAX_RETRY


def _email(data, uid):
    u = next((x for x in data["users"] if x["id"] == uid), None)
    return u["email"] if u else "?"


def _members(data, gid):
    return [m["user_id"] for m in data["members"] if m["group_id"] == gid]


def deliver(data, uid, gid, kind, message, key, sent_on=None):
    """Simpan dan kirim satu notifikasi. Kunci yang sama tidak dikirim dua kali.
    Mengembalikan catatan notifikasi atau None."""
    if any(n.get("key") == key and n.get("user_id") == uid
           for n in data["notifications"]):
        return None
    u = next((x for x in data["users"] if x["id"] == uid), None)
    if u is None:
        return None
    ok, tries = _kirim(u["phone"], message)
    n = {
        "id": db.next_id(data, "notifications"), "user_id": uid,
        "to_phone": u["phone"], "group_id": gid, "kind": kind, "key": key,
        "channel": "whatsapp (simulasi)", "message": message,
        "status": "terkirim" if ok else "gagal", "attempts": tries,
        "in_app": not ok, "read": False, "sent_on": sent_on,
        "created_at": db.now(),
    }
    data["notifications"].append(n)
    return n


# ---------- pengingat pembayaran (TC50-TC52) ----------
def get_interval(user, gid):
    data = db.load()
    g = _group(data, gid)
    if g is None or _member(data, gid, user["id"]) is None:
        return None
    return g.get("reminder_interval", DEFAULT_INTERVAL)


def set_overdue_interval(user, gid, days):
    """TC51. Ketua mengatur interval pengingat tunggakan (hari)."""
    data = db.load()
    g = _group(data, gid)
    if g is None:
        return False, "Kelompok tidak ditemukan."
    m = _member(data, gid, user["id"])
    if m is None or m["role"] != ROLE_KETUA:
        db.add_log(data, user["id"], "AKSES_DITOLAK",
                   f"Mencoba mengatur interval pengingat di kelompok #{gid}")
        db.save(data)
        return False, "Akses ditolak: hanya ketua yang dapat mengatur interval pengingat."
    s = str(days or "").strip()
    if not s.isdigit() or not 1 <= int(s) <= 30:
        return False, "Interval harus angka 1 sampai 30 hari."
    lama = g.get("reminder_interval", DEFAULT_INTERVAL)
    g["reminder_interval"] = int(s)
    db.add_log(data, user["id"], "ATUR_INTERVAL_PENGINGAT",
               f"Interval pengingat tunggakan kelompok '{g['name']}'",
               old=f"{lama} hari", new=f"{int(s)} hari")
    db.save(data)
    return True, f"Pengingat tunggakan dikirim setiap {int(s)} hari."


def run_reminders(today_=None):
    """Satu putaran penjadwal. H-3, H-1, dan hari H bagi yang belum bayar;
    setelah jatuh tempo, pengingat lanjutan sesuai interval bagi yang terlambat.
    Anggota berstatus lunas atau menunggu verifikasi tidak menerima pengingat.
    Mengembalikan daftar notifikasi yang baru dikirim."""
    t = today_ or pay.today()
    data = db.load()
    baru = []
    for g in data["groups"]:
        atur = g.get("rules")
        if g.get("mode") != "arisan" or not atur:
            continue
        rnd = pay.current_round(g)
        if rnd > atur["rounds"]:
            continue
        due = pay.due_date(g, t)
        sisa = (due - t).days
        st = pay.payment_statuses({"id": g["owner_id"]}, g["id"], t)
        if st is None:
            continue
        interval = g.get("reminder_interval", DEFAULT_INTERVAL)
        for r in st["rows"]:
            uid = r["user_id"]
            if sisa in PRE_DAYS and r["status"] == pay.ST_BELUM:
                kapan = "hari ini" if sisa == 0 else f"{sisa} hari lagi"
                n = deliver(
                    data, uid, g["id"], K_PRA,
                    f"Pengingat: iuran '{g['name']}' putaran {rnd} sebesar "
                    f"{format_rupiah(atur['iuran'])} jatuh tempo {kapan} "
                    f"({pay.format_date(due.isoformat())}). Segera bayar dan "
                    f"konfirmasi di SAMARATA.",
                    f"pra:{g['id']}:{due.isoformat()}:H{sisa}", t.isoformat())
            elif sisa < 0 and r["status"] == pay.ST_TERLAMBAT:
                terakhir = [date.fromisoformat(n["sent_on"])
                            for n in data["notifications"]
                            if n.get("kind") == K_TUNGGAKAN
                            and n.get("user_id") == uid
                            and n.get("group_id") == g["id"] and n.get("sent_on")]
                if terakhir and (t - max(terakhir)).days < interval:
                    continue
                n = deliver(
                    data, uid, g["id"], K_TUNGGAKAN,
                    f"Tunggakan: iuran '{g['name']}' putaran {rnd} terlambat "
                    f"{-sisa} hari. Segera lakukan pembayaran.",
                    f"tunggak:{g['id']}:{due.isoformat()}:{t.isoformat()}",
                    t.isoformat())
            else:
                continue
            if n:
                baru.append(n)
    if baru:
        db.save(data)
    return baru


# ---------- notifikasi aktivitas (TC53-TC55) ----------
def _bendahara_ids(data, gid):
    return [u for u in _members(data, gid) if pay.is_treasurer(data, u, gid)]


def _giliran_setelah(data, g, rnd):
    """Teks penerima giliran setelah putaran rnd."""
    total = (g.get("rules") or {}).get("rounds")
    if total and rnd >= total:
        return "Semua putaran selesai."
    if g.get("turn_mode") == "urutan_tetap":
        order = g.get("turn_order", [])
        if rnd < len(order):
            return f"Giliran berikutnya: {_email(data, order[rnd])} (putaran {rnd + 1})."
        return "Giliran berikutnya belum ditentukan."
    return f"Giliran berikutnya ditentukan lewat undian putaran {rnd + 1}."


def sync_events():
    """Membuat notifikasi dari kejadian di data: pembayaran masuk (TC53),
    diverifikasi/ditolak (TC54), undian selesai dan penyerahan dana (TC55).
    Aman dipanggil berulang. Mengembalikan notifikasi baru."""
    data = db.load()
    baru = []
    gmap = {g["id"]: g for g in data["groups"]}

    def kirim(uid, gid, kind, pesan, key):
        n = deliver(data, uid, gid, kind, pesan, key)
        if n:
            baru.append(n)

    for p in data["payments"]:
        if p.get("kind", "iuran") != "iuran":
            continue
        g = gmap.get(p["group_id"])
        if g is None:
            continue
        email, jumlah = _email(data, p["user_id"]), format_rupiah(p["amount"])
        if p.get("recorded_by") is None:
            for tid in _bendahara_ids(data, g["id"]):
                kirim(tid, g["id"], K_MASUK,
                      f"Pembayaran masuk di '{g['name']}': {email} melaporkan "
                      f"{jumlah} (putaran {p['round_no']}). Mohon diverifikasi.",
                      f"masuk:{p['id']}")
        if p["status"] == pay.ST_LUNAS and p.get("decided_by"):
            kirim(p["user_id"], g["id"], K_VERIF,
                  f"Pembayaran Anda {jumlah} untuk putaran {p['round_no']} di "
                  f"'{g['name']}' telah diverifikasi (lunas).", f"verif:{p['id']}")
        elif p["status"] == pay.ST_DITOLAK:
            kirim(p["user_id"], g["id"], K_TOLAK,
                  f"Pembayaran Anda {jumlah} di '{g['name']}' ditolak. Alasan: "
                  f"{p.get('reject_reason') or '-'}.", f"tolak:{p['id']}")

    for d in data["draws"]:
        g = gmap.get(d["group_id"])
        if g is None:
            continue
        win = _email(data, d["winner_id"])
        for uid in _members(data, g["id"]):
            kirim(uid, g["id"], K_UNDIAN,
                  f"Undian putaran {d['round_no']} '{g['name']}' selesai. "
                  f"Pemenang: {win}. Giliran berikutnya: {win} menerima dana "
                  f"putaran {d['round_no']}.", f"undian:{d['id']}")

    for h in data.get("handovers", []):
        g = gmap.get(h["group_id"])
        if g is None:
            continue
        for uid in _members(data, g["id"]):
            kirim(uid, g["id"], K_SERAH,
                  f"Dana putaran {h['round_no']} '{g['name']}' diserahkan kepada "
                  f"{_email(data, h['recipient_id'])} (bersih "
                  f"{format_rupiah(h['net'])}). "
                  f"{_giliran_setelah(data, g, h['round_no'])}",
                  f"serah:{h['id']}")
    if baru:
        db.save(data)
    return baru


def tick(today_=None):
    """Simulasi penjadwal latar belakang: pengingat + notifikasi kejadian."""
    return len(run_reminders(today_)) + len(sync_events())


# ---------- kotak masuk ----------
def _milik(n, user):
    if n.get("user_id") is not None:
        return n["user_id"] == user["id"]
    return n.get("to_phone") == user["phone"]  # undangan nomor HP (Push 2)


def inbox(user):
    data = db.load()
    nama = {g["id"]: g["name"] for g in data["groups"]}
    rows = [{
        "id": n["id"], "time": n["created_at"], "kind": n.get("kind", "undangan"),
        "group": nama.get(n.get("group_id"), "-"), "message": n["message"],
        "channel": n.get("channel", ""), "status": n.get("status", ""),
        "in_app": bool(n.get("in_app")), "read": bool(n.get("read")),
    } for n in data["notifications"] if _milik(n, user)]
    rows.sort(key=lambda r: r["id"], reverse=True)
    return rows


def unread_count(user):
    return sum(1 for r in inbox(user) if not r["read"])


def mark_all_read(user):
    data = db.load()
    ubah = False
    for n in data["notifications"]:
        if _milik(n, user) and not n.get("read"):
            n["read"] = True
            ubah = True
    if ubah:
        db.save(data)