"""Pemuat fitur dari repo lain (samarata-iuran, samarata-undian, dst.)."""
import importlib
import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent


def _temukan(root=None):
    """Hasilkan (folder_untuk_sys_path, nama_paket) untuk setiap plugin.

    Tata letak yang didukung:
    1. <CORE>/samarata_*/plugin.py             (plugin di dalam repo ini)
    2. <root>/samarata-*/samarata_*/plugin.py  (repo terpisah, sejajar)
    'root' bawaan = folder induk repo ini; tata letak 1 hanya dipakai
    saat root tidak diberikan.
    """
    if root is None:
        for berkas in sorted(CORE_DIR.glob("samarata_*/plugin.py")):
            yield CORE_DIR, berkas.parent.name
        root = CORE_DIR.parent
    root = Path(root)
    for folder in sorted(root.glob("samarata-*")):
        if not folder.is_dir() or folder.resolve() == CORE_DIR:
            continue
        for berkas in sorted(folder.glob("samarata_*/plugin.py")):
            yield folder, berkas.parent.name


def load_plugins(root=None):
    """Muat semua plugin yang ditemukan oleh _temukan()."""
    modul = []
    for folder, paket in _temukan(root):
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