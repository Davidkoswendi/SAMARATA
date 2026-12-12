"""Pendaftaran dan login."""
import hashlib
import hmac
import os
import re

from . import db

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
)
PHONE_RE = re.compile(r"^08\d{8,11}$")
MIN_PASSWORD = 8


def normalize_phone(phone: str) -> str:
    """Menormalkan nilai untuk keperluan phone."""
    p = re.sub(r"[\s\-]", "", phone or "")
    if p.startswith("+62"):
        p = "0" + p[3:]
    elif p.startswith("62"):
        p = "0" + p[2:]
    return p


def hash_password(password: str) -> str:
    """Menjalankan fungsi hash password."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    """Menjalankan fungsi verify password."""
    salt_hex, digest_hex = stored.split("$")
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), 200_000
    )
    return hmac.compare_digest(digest.hex(), digest_hex)


def register(phone: str, email: str, password: str):
    """Mengembalikan (berhasil: bool, pesan: str)."""
    phone = (phone or "").strip()
    email = (email or "").strip().lower()
    password = password or ""

    # : kolom wajib kosong
    kosong = []
    if not phone:
        kosong.append("nomor HP")
    if not email:
        kosong.append("email")
    if not password:
        kosong.append("kata sandi")
    if kosong:
        return False, "Kolom wajib diisi: " + ", ".join(kosong) + "."

    phone = normalize_phone(phone)
    if not PHONE_RE.match(phone):
        return False, "Format nomor HP tidak valid. Contoh: 081234567890."
    # : format email
    if not EMAIL_RE.match(email):
        return False, "Format email tidak valid. Contoh: nama@email.com."
    if len(password) < MIN_PASSWORD:
        return False, f"Kata sandi minimal {MIN_PASSWORD} karakter."

    data = db.load()
    # : nomor HP / email sudah terdaftar
    for u in data["users"]:
        if u["phone"] == phone or u["email"] == email:
            return False, "Nomor HP atau email sudah digunakan."

    user = {
        "id": db.next_id(data, "users"),
        "phone": phone,
        "email": email,
        "password_hash": hash_password(password),
        "created_at": db.now(),
    }
    data["users"].append(user)
    db.add_log(data, user["id"], "REGISTER", f"Akun baru: {email}")
    db.save(data)
    return True, "Akun berhasil dibuat. Silakan login."


def login(identifier: str, password: str):
    """identifier = email atau nomor HP. Mengembalikan (ok, pesan, user)."""
    identifier = (identifier or "").strip()
    if not identifier or not password:
        return False, "Akun dan kata sandi wajib diisi.", None

    data = db.load()
    key_email = identifier.lower()
    key_phone = normalize_phone(identifier)
    user = next(
        (u for u in data["users"]
         if u["email"] == key_email or u["phone"] == key_phone),
        None,
    )
    # : akun belum terdaftar
    if user is None:
        return False, "Akun tidak ditemukan.", None
    # : kata sandi salah
    if not verify_password(password, user["password_hash"]):
        return False, "Akun atau kata sandi salah.", None

    db.add_log(data, user["id"], "LOGIN", "Login berhasil")
    db.save(data)
    return True, "Login berhasil.", user
