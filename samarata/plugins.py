"""Pemuat fitur dari repo lain (samarata-iuran, samarata-undian, dst.)."""
import importlib
import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent


def load_plugins(root=None):
    """Cari folder 'samarata-*' di samping repo ini yang berisi
    paket 'samarata_*/plugin.py', lalu muat."""
    root = Path(root) if root else CORE_DIR.parent
    modul = []
    for folder in sorted(root.glob("samarata-*")):
        if not folder.is_dir() or folder.resolve() == CORE_DIR:
            continue
        for berkas in sorted(folder.glob("samarata_*/plugin.py")):
            paket = berkas.parent.name
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            try:
                modul.append(importlib.import_module(f"{paket}.plugin"))
            except Exception as e:  # satu plugin rusak tidak boleh mematikan aplikasi
                print(f"[PERINGATAN] Fitur '{paket}' gagal dimuat: {e}")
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