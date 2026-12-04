"""Undian acak, mode giliran, hasil permanen (SKPL 3.1.3 a, b, d, e;
TC38-TC40, TC43, TC44)."""
import hashlib
import json
import random
import secrets

from samarata import db
from samarata.groups import _group, _member

from . import common as c


def _digest(rec):
    """Sidik hasil undian: bila data diubah lewat berkas, sidik tidak cocok."""
    isi = {k: rec[k] for k in ("group_id", "round_no", "winner_id",
                                "participants", "time")}
    return hashlib.sha256(json.dumps(isi, sort_keys=True).encode()).hexdigest()


def members(user, gid):
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    return c.member_rows(data, gid)


def _winners(data, gid):
    return {d["winner_id"] for d in data["draws"] if d["group_id"] == gid}


def eligible(user, gid):
    """Email peserta undian berikutnya (yang belum menang). None bila bukan anggota."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    menang = _winners(data, gid)
    return [c.email_of(data, u) for u in c.member_ids(data, gid) if u not in menang]


# ---------- mode giliran ----------
def describe_mode(g):
    return "Urutan Tetap" if c.mode_of(g) == c.MODE_TETAP else "Undian Acak"


def set_mode(user, gid, mode, ordered_ids=None):
    """TC43. Ketua memilih mode undian acak atau urutan tetap.
    Mengembalikan (ok, pesan)."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "mengatur mode giliran")
    if err:
        return False, err
    g = _group(data, gid)
    if g.get("mode") != "arisan":
        return False, "Mode giliran hanya untuk kelompok arisan."
    if mode not in (c.MODE_UNDIAN, c.MODE_TETAP):
        return False, "Mode tidak dikenal."
    if c.done(g) > 0 or any(d["group_id"] == gid for d in data["draws"]):
        return False, "Mode dan urutan tidak dapat diubah setelah putaran berjalan."
    if c.pending_swaps(data, gid) or c.open_auctions(data, gid):
        return False, "Selesaikan dulu pertukaran atau lelang yang masih berjalan."
    lama = describe_mode(g)
    if mode == c.MODE_TETAP:
        anggota = c.member_ids(data, gid)
        if (not ordered_ids or len(ordered_ids) != len(set(ordered_ids))
                or sorted(ordered_ids) != sorted(anggota)):
            return False, "Urutan harus memuat semua anggota tepat satu kali."
        g["turn_order"] = list(ordered_ids)
    else:
        g["turn_order"] = []
    g["turn_mode"] = mode
    db.add_log(data, user["id"], "ATUR_MODE_GILIRAN",
               f"Mode giliran kelompok '{g['name']}'",
               old=lama, new=describe_mode(g))
    db.save(data)
    if mode == c.MODE_TETAP:
        urut = ", ".join(f"{i}. {c.email_of(data, u)}"
                         for i, u in enumerate(g["turn_order"], 1))
        return True, f"Mode Urutan Tetap aktif. Urutan: {urut}."
    return True, "Mode Undian Acak aktif."


# ---------- undian ----------
def run_draw(user, gid, animated=False):
    """TC38, TC39, TC44. Mengembalikan (ok, pesan, rekaman)."""
    data = db.load()
    err = c.check_ketua(data, user, gid, "menjalankan undian")
    if err:
        return False, err, None
    g = _group(data, gid)
    if g.get("mode") != "arisan":
        return False, "Undian hanya untuk kelompok arisan.", None
    if c.mode_of(g) != c.MODE_UNDIAN:
        return False, "Kelompok memakai mode urutan tetap, tidak ada undian.", None
    rnd = c.done(g) + 1
    total = c.total_rounds(g)
    if total and rnd > total:
        return False, "Semua putaran sudah selesai.", None
    ada = next((d for d in data["draws"]
                if d["group_id"] == gid and d["round_no"] == rnd), None)
    if ada:
        return False, (f"Undian putaran {rnd} sudah dijalankan "
                       f"(pemenang: {c.email_of(data, ada['winner_id'])}). "
                       "Catat penyerahan dana dulu."), None
    menang = _winners(data, gid)
    peserta = [u for u in c.member_ids(data, gid) if u not in menang]
    if not peserta:
        return False, "Semua anggota sudah pernah menang.", None

    rec = {
        "id": db.next_id(data, "draws"), "group_id": gid, "round_no": rnd,
        "winner_id": secrets.choice(peserta), "participants": peserta,
        "display": "animasi" if animated else "biasa",
        "by": user["id"], "time": db.now(),
    }
    rec["digest"] = _digest(rec)
    data["draws"].append(rec)
    db.add_log(data, user["id"], "UNDIAN",
               f"Undian putaran {rnd} kelompok '{g['name']}': "
               f"{len(peserta)} peserta, pemenang {c.email_of(data, rec['winner_id'])}",
               new=c.email_of(data, rec["winner_id"]))
    db.save(data)
    return True, (f"Undian putaran {rnd} selesai. Pemenang: "
                  f"{c.email_of(data, rec['winner_id'])}."), rec


def list_draws(user, gid):
    """Riwayat hasil undian (dilihat semua anggota). None bila bukan anggota."""
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return None
    hasil = []
    for d in data["draws"]:
        if d["group_id"] != gid:
            continue
        hasil.append({
            "id": d["id"], "round_no": d["round_no"], "time": d["time"],
            "winner_email": c.email_of(data, d["winner_id"]),
            "participant_emails": [c.email_of(data, u) for u in d["participants"]],
            "display": d["display"], "valid": _digest(d) == d.get("digest"),
        })
    return hasil


def _tolak_ubah(user, gid, draw_id, aksi):
    data = db.load()
    if _member(data, gid, user["id"]) is None:
        return False, "Anda bukan anggota kelompok ini."
    d = next((x for x in data["draws"]
              if x["id"] == draw_id and x["group_id"] == gid), None)
    if d is None:
        return False, "Hasil undian tidak ditemukan."
    db.add_log(data, user["id"], "UBAH_UNDIAN_DITOLAK",
               f"Mencoba {aksi} hasil undian #{draw_id} kelompok #{gid}")
    db.save(data)
    return False, "Hasil undian tersimpan permanen dan tidak dapat diubah atau dihapus."


def change_draw(user, gid, draw_id, *_):
    """TC40. Selalu ditolak (SKPL 3.2.5f)."""
    return _tolak_ubah(user, gid, draw_id, "mengubah")


def delete_draw(user, gid, draw_id):
    """TC40. Selalu ditolak."""
    return _tolak_ubah(user, gid, draw_id, "menghapus")


def animation_frames(names, winner, steps=20, rng=None):
    """TC44. Urutan nama untuk animasi; bingkai terakhir selalu pemenang."""
    if not names:
        return [winner]
    rng = rng or random.Random()
    frames = [rng.choice(names) for _ in range(max(steps, 0))]
    frames.append(winner)
    return frames


# ---------- ikhtisar giliran ----------
def overview(user, gid):
    data = db.load()
    g = _group(data, gid)
    if g is None or _member(data, gid, user["id"]) is None:
        return None
    rnd = c.done(g) + 1
    rows = []
    belum, tanpa = [], []
    if c.mode_of(g) == c.MODE_TETAP:
        order = c.order_of(g)
        for i, uid in enumerate(order, 1):
            st = ("sudah menerima" if i <= c.done(g)
                  else "giliran sekarang" if i == rnd else "menunggu")
            rows.append({"no": i, "user_id": uid,
                         "email": c.email_of(data, uid), "status": st})
        tanpa = [c.email_of(data, u) for u in c.member_ids(data, gid)
                 if u not in order]
    else:
        menang = {}
        for d in data["draws"]:
            if d["group_id"] == gid:
                menang[d["round_no"]] = d["winner_id"]
        for r in sorted(menang):
            st = ("sudah menerima" if r <= c.done(g)
                  else "terpilih, menunggu penyerahan dana")
            rows.append({"no": r, "user_id": menang[r],
                         "email": c.email_of(data, menang[r]), "status": st})
        belum = [c.email_of(data, u) for u in c.member_ids(data, gid)
                 if u not in menang.values()]
    return {"mode": c.mode_of(g), "round": rnd, "total_rounds": c.total_rounds(g),
            "rows": rows, "belum_menang": belum, "tanpa_nomor": tanpa}