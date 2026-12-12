"""Pengingat dan notifikasi.
WhatsApp disimulasikan. Bila gagal, dicoba ulang 3 kali lalu tampil di
dalam aplikasi sebagai cadangan."""
import os

from samarata import db
from samarata.rules import format_rupiah
from samarata_iuran import payments as pay

MAX_RETRY = 3
K_MASUK = "pembayaran_masuk"
K_VERIF = "pembayaran_diverifikasi"
K_TOLAK = "pembayaran_ditolak"
K_UNDIAN = "undian_selesai"
K_SERAH = "dana_diserahkan"


def whatsapp_send(phone, message):
    """Simulasi WhatsApp API. Set SAMARATA_WA_FAIL=1 untuk mensimulasikan gagal."""
    return os.environ.get("SAMARATA_WA_FAIL", "") != "1"


def _kirim(phone, message):
    """Fungsi internal untuk mendukung kirim."""
    for i in range(1, MAX_RETRY + 1):
        try:
            if whatsapp_send(phone, message):
                return True, i
        except Exception:
            pass
    return False, MAX_RETRY


def _email(data, uid):
    """Fungsi internal untuk mendukung email."""
    u = next((x for x in data["users"] if x["id"] == uid), None)
    return u["email"] if u else "?"


def _members(data, gid):
    """Fungsi internal untuk mendukung members."""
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


# ---------- notifikasi aktivitas () ----------
def _bendahara_ids(data, gid):
    """Fungsi internal untuk mendukung bendahara ids."""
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
    """Membuat notifikasi dari kejadian di data: pembayaran masuk (),
    diverifikasi/ditolak (), undian selesai dan penyerahan dana ().
    Aman dipanggil berulang. Mengembalikan notifikasi baru."""
    data = db.load()
    baru = []
    gmap = {g["id"]: g for g in data["groups"]}

    def kirim(uid, gid, kind, pesan, key):
        """Menjalankan fungsi kirim."""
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
    """Sinkronisasi notifikasi kejadian tanpa pengingat pembayaran."""
    return len(sync_events())


# ---------- kotak masuk ----------
def _milik(n, user):
    """Fungsi internal untuk mendukung milik."""
    if n.get("user_id") is not None:
        return n["user_id"] == user["id"]
    return n.get("to_phone") == user["phone"]  # undangan nomor HP (Push 2)


def inbox(user):
    """Menjalankan fungsi inbox."""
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
    """Menjalankan fungsi unread count."""
    return sum(1 for r in inbox(user) if not r["read"])


def mark_all_read(user):
    """Menjalankan fungsi mark all read."""
    data = db.load()
    ubah = False
    for n in data["notifications"]:
        if _milik(n, user) and not n.get("read"):
            n["read"] = True
            ubah = True
    if ubah:
        db.save(data)
