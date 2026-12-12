"""Kelompok dan undangan."""
import secrets

from . import db
from .auth import PHONE_RE, normalize_phone

# Jenis kelompok yang tersedia untuk pilihan pengguna.
GROUP_TYPES = {
    "Arisan": "arisan",
    "Tabungan": "tabungan",
}

# Nama lama dipertahankan agar data lama dan panggilan API lama tetap berlaku.
LEGACY_GROUP_TYPES = {
    "Arisan Keluarga": "Arisan",
    "Dana Kurban": "Tabungan",
    "Dana Liburan": "Tabungan",
    "Kegiatan Lingkungan": "Arisan",
}

ROLE_KETUA = "ketua"
ROLE_BENDAHARA = "bendahara"
ROLE_ANGGOTA = "anggota"

MAX_NAME = 50
MAX_MEMBERS = 50  #  3.2.4a
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # tanpa 0/O/1/I
LINK_BASE = "https://samarata.id/gabung/"


# ---------- helper internal ----------
def _group(data, group_id):
    """Fungsi internal untuk mendukung group."""
    return next((g for g in data["groups"] if g["id"] == group_id), None)


def _member(data, group_id, user_id):
    """Fungsi internal untuk mendukung member."""
    return next(
        (m for m in data["members"]
         if m["group_id"] == group_id and m["user_id"] == user_id),
        None,
    )


def _add_member(data, group_id, user_id, role):
    """Fungsi internal untuk mendukung add member."""
    m = {
        "id": db.next_id(data, "members"),
        "group_id": group_id,
        "user_id": user_id,
        "role": role,
        "joined_at": db.now(),
    }
    data["members"].append(m)
    return m


def _new_code(data, length):
    """Fungsi internal untuk mendukung new code."""
    used = {i["code"] for i in data["invitations"]}
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))
        if code not in used:
            return code


def _cek_hak_undang(data, user, group_id):
    """Mengembalikan pesan error jika tidak boleh mengundang, else None.
    Upaya di luar peran ditolak dan dicatat."""
    if _group(data, group_id) is None:
        return "Kelompok tidak ditemukan."
    m = _member(data, group_id, user["id"])
    if m is None or m["role"] != ROLE_KETUA:
        db.add_log(data, user["id"], "AKSES_DITOLAK",
                   f"Mencoba mengundang anggota di kelompok #{group_id}")
        db.save(data)
        return "Akses ditolak: hanya ketua yang dapat mengundang anggota."
    return None


# ---------- kelompok ----------
def get_role(user_id, group_id):
    """Mengambil dan mengembalikan role."""
    data = db.load()
    m = _member(data, group_id, user_id)
    return m["role"] if m else None


def can_invite(user, group_id) -> bool:
    """Memeriksa hak atau kemampuan untuk invite."""
    return get_role(user["id"], group_id) == ROLE_KETUA


def create_group(user, name: str, type_name: str):
    """. Mengembalikan (ok, pesan, kelompok)."""
    name = (name or "").strip()
    type_name = (type_name or "").strip()
    if not name or not type_name:
        return False, "Nama dan jenis kelompok wajib diisi.", None
    if len(name) > MAX_NAME:
        return False, f"Nama kelompok maksimal {MAX_NAME} karakter.", None

    canon = {t.lower(): t for t in {**LEGACY_GROUP_TYPES, **GROUP_TYPES}}
    if type_name.lower() not in canon:
        daftar = ", ".join(GROUP_TYPES)
        return False, f"Jenis kelompok tidak tersedia. Pilih: {daftar}.", None
    type_name = canon[type_name.lower()]
    if type_name in LEGACY_GROUP_TYPES:
        type_name = LEGACY_GROUP_TYPES[type_name]

    data = db.load()
    group = {
        "id": db.next_id(data, "groups"),
        "name": name,
        "type": type_name,
        "mode": GROUP_TYPES[type_name],
        "owner_id": user["id"],
        "created_at": db.now(),
    }
    data["groups"].append(group)
    _add_member(data, group["id"], user["id"], ROLE_KETUA)  # pembuat = ketua
    db.add_log(data, user["id"], "BUAT_KELOMPOK",
               f"Kelompok '{name}' ({type_name})", new=name)
    db.save(data)
    return True, f"Kelompok '{name}' berhasil dibuat. Anda menjadi ketua.", group


def my_groups(user):
    """Daftar kelompok yang diikuti pengguna beserta perannya (, )."""
    data = db.load()
    hasil = []
    for m in data["members"]:
        if m["user_id"] == user["id"]:
            g = _group(data, m["group_id"])
            if g:
                hasil.append({"group": g, "role": m["role"]})
    return hasil


def list_members(user, group_id):
    """Daftar anggota. Hanya anggota kelompok yang boleh melihat (None jika bukan)."""
    data = db.load()
    if _member(data, group_id, user["id"]) is None:
        return None
    hasil = []
    for m in data["members"]:
        if m["group_id"] == group_id:
            u = next(x for x in data["users"] if x["id"] == m["user_id"])
            hasil.append({"email": u["email"], "phone": u["phone"],
                          "role": m["role"], "joined_at": m["joined_at"]})
    return hasil


# ---------- undangan (hanya ketua) ----------
def _shared_invite(user, group_id, kind, length, label):
    """Fungsi internal untuk mendukung shared invite."""
    data = db.load()
    err = _cek_hak_undang(data, user, group_id)
    if err:
        return False, err, None
    inv = next((i for i in data["invitations"]
                if i["group_id"] == group_id and i["kind"] == kind
                and i["status"] == "aktif"), None)
    if inv is None:
        inv = {
            "id": db.next_id(data, "invitations"),
            "group_id": group_id,
            "kind": kind,
            "code": _new_code(data, length),
            "phone": None,
            "status": "aktif",
            "created_by": user["id"],
            "created_at": db.now(),
        }
        data["invitations"].append(inv)
        db.add_log(data, user["id"], "BUAT_UNDANGAN",
                   f"{label} untuk kelompok #{group_id}")
        db.save(data)
    return True, f"{label} berhasil dibuat.", inv["code"]


def invite_by_code(user, group_id):
    """. Mengembalikan (ok, pesan, kode)."""
    return _shared_invite(user, group_id, "code", 6, "Kode undangan")


def invite_by_link(user, group_id):
    """. Mengembalikan (ok, pesan, tautan)."""
    ok, pesan, code = _shared_invite(user, group_id, "link", 10, "Tautan undangan")
    return ok, pesan, (LINK_BASE + code) if ok else None


def invite_by_phone(user, group_id, phone):
    """. Undangan dikirim lewat WhatsApp (disimulasikan di tabel notifications)."""
    data = db.load()
    err = _cek_hak_undang(data, user, group_id)
    if err:
        return False, err, None

    phone = normalize_phone(phone)
    if not phone:
        return False, "Nomor HP wajib diisi.", None
    if not PHONE_RE.match(phone):
        return False, "Format nomor HP tidak valid. Contoh: 081298765432.", None

    target = next((u for u in data["users"] if u["phone"] == phone), None)
    if target and _member(data, group_id, target["id"]):
        return False, "Nomor tersebut sudah menjadi anggota kelompok.", None
    if any(i["group_id"] == group_id and i["kind"] == "phone"
           and i["phone"] == phone and i["status"] == "menunggu"
           for i in data["invitations"]):
        return False, "Undangan untuk nomor tersebut sudah dikirim.", None

    group = _group(data, group_id)
    inv = {
        "id": db.next_id(data, "invitations"),
        "group_id": group_id,
        "kind": "phone",
        "code": _new_code(data, 8),
        "phone": phone,
        "status": "menunggu",
        "created_by": user["id"],
        "created_at": db.now(),
    }
    data["invitations"].append(inv)
    data["notifications"].append({
        "id": db.next_id(data, "notifications"),
        "to_phone": phone,
        "channel": "whatsapp (simulasi)",
        "message": (f"Anda diundang ke kelompok '{group['name']}'. "
                    f"Kode undangan: {inv['code']}"),
        "status": "terkirim",
        "created_at": db.now(),
    })
    db.add_log(data, user["id"], "UNDANG_NOMOR_HP",
               f"Undangan ke {phone} untuk kelompok #{group_id}")
    db.save(data)
    return True, f"Undangan terkirim ke {phone}.", inv


# ---------- bergabung ----------
def pending_invitations(user):
    """Undangan nomor HP yang menunggu untuk pengguna ini."""
    data = db.load()
    hasil = []
    for inv in data["invitations"]:
        if (inv["kind"] == "phone" and inv["status"] == "menunggu"
                and inv["phone"] == user["phone"]):
            g = _group(data, inv["group_id"])
            if g:
                hasil.append({"invitation": inv, "group": g})
    return hasil


def join(user, text):
    """. text = kode undangan ATAU tautan undangan.
    Mengembalikan (ok, pesan, kelompok)."""
    token = (text or "").strip()
    if not token:
        return False, "Kode undangan wajib diisi.", None
    token = token.rstrip("/").split("/")[-1].upper()

    data = db.load()
    inv = next((i for i in data["invitations"]
                if i["code"] == token
                and i["status"] in ("aktif", "menunggu")), None)
    # : kode salah. Undangan nomor HP hanya berlaku untuk nomor tujuannya.
    if inv is None or (inv["kind"] == "phone" and inv["phone"] != user["phone"]):
        return False, "Kode undangan tidak valid.", None

    group = _group(data, inv["group_id"])
    if group is None:
        return False, "Kode undangan tidak valid.", None
    if _member(data, group["id"], user["id"]):
        return False, "Anda sudah menjadi anggota kelompok ini.", None
    if sum(1 for m in data["members"] if m["group_id"] == group["id"]) >= MAX_MEMBERS:
        return False, f"Kelompok sudah penuh (maksimal {MAX_MEMBERS} anggota).", None

    _add_member(data, group["id"], user["id"], ROLE_ANGGOTA)
    for i in data["invitations"]:  # tutup undangan nomor HP milik pengguna ini
        if (i["kind"] == "phone" and i["group_id"] == group["id"]
                and i["phone"] == user["phone"] and i["status"] == "menunggu"):
            i["status"] = "diterima"
    db.add_log(data, user["id"], "GABUNG_KELOMPOK",
               f"Bergabung ke '{group['name']}' lewat {inv['kind']}")
    db.save(data)
    return True, f"Berhasil bergabung ke kelompok '{group['name']}'.", group
