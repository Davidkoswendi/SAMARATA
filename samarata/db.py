"""Penyimpanan data bersama (JSON). Dipakai oleh semua repo SAMARATA."""
import json
import os
from datetime import datetime
from pathlib import Path

TABLES = [
    "users", "groups", "members", "invitations", "payments",
    "savings", "draws", "swaps", "auctions", "notifications",
    "objections", "logs",
]


def get_path() -> Path:
    """Mengambil dan mengembalikan path."""
    default = Path(__file__).resolve().parent.parent / "data" / "samarata.json"
    return Path(os.environ.get("SAMARATA_DB", default))


def load() -> dict:
    """Menjalankan fungsi load."""
    path = get_path()
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    for table in TABLES:
        data.setdefault(table, [])
    data.setdefault("counters", {})
    return data


def save(data: dict) -> None:
    """Menjalankan fungsi save."""
    path = get_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # penulisan atomik agar data tidak rusak


def next_id(data: dict, table: str) -> int:
    """Menjalankan fungsi next id."""
    data["counters"][table] = data["counters"].get(table, 0) + 1
    return data["counters"][table]


def now() -> str:
    """Menjalankan fungsi now."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def add_log(data: dict, actor_id, action: str, detail: str,
            old=None, new=None) -> None:
    """Log aktivitas (audit trail): siapa, apa, kapan, nilai lama/baru.
    Hanya menambah, tidak pernah mengubah/menghapus."""
    data["logs"].append({
        "id": next_id(data, "logs"),
        "actor_id": actor_id,
        "action": action,
        "detail": detail,
        "old": old,
        "new": new,
        "time": now(),
    })
