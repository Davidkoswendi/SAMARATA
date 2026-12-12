"""Pemuat fitur tambahan (samarata_iuran, samarata_undian, dst.).

Mendukung dua susunan:
1. Gabungan: paket 'samarata_*' ada di dalam folder yang sama dengan 'samarata'.
2. Terpisah: repo 'samarata-*' diletakkan sejajar dengan repo inti.
"""
import importlib
import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent


def _muat(paket, folder, modul):
    """Fungsi internal untuk mendukung muat."""
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    try:
        modul.append(importlib.import_module(f"{paket}.plugin"))
    except Exception as e:  # satu plugin rusak tidak boleh mematikan aplikasi
        print(f"[PERINGATAN] Fitur '{paket}' gagal dimuat: {e}")


def load_plugins(root=None):
    """Cari paket 'samarata_*/plugin.py' di folder inti (gabungan) dan di
    repo 'samarata-*' yang sejajar (terpisah)."""
    modul, sudah = [], set()

    # susunan 1: gabungan, di dalam folder yang sama
    dasar = Path(root) if root else CORE_DIR
    for berkas in sorted(dasar.glob("samarata_*/plugin.py")):
        paket = berkas.parent.name
        if paket not in sudah:
            sudah.add(paket)
            _muat(paket, dasar, modul)

    # susunan 2: repo terpisah di folder induk
    induk = Path(root) if root else CORE_DIR.parent
    for folder in sorted(induk.glob("samarata-*")):
        if not folder.is_dir() or folder.resolve() == CORE_DIR:
            continue
        for berkas in sorted(folder.glob("samarata_*/plugin.py")):
            paket = berkas.parent.name
            if paket not in sudah:
                sudah.add(paket)
                _muat(paket, folder, modul)
    return modul


def group_items(modul, user, group):
    """Kumpulkan item menu kelompok dari semua plugin: [(label, fungsi)]."""
    items = []
    for m in modul:
        fn = getattr(m, "group_menu", None)
        if fn is None:
            continue
        try:
            items.extend(fn(user, group))
        except Exception as e:
            nama = getattr(m, "__name__", repr(m))
            print(f"[PERINGATAN] Menu dari '{nama}' gagal: {e}")
    return items
