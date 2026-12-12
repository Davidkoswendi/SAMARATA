import contextlib
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path

from samarata import plugins


class TestPlugins(unittest.TestCase):
    def test_group_items(self):
        """Menjalankan pengujian untuk skenario group items."""
        ok = types.SimpleNamespace(group_menu=lambda u, g: [("A", print)])
        rusak = types.SimpleNamespace(group_menu=lambda u, g: 1 / 0)
        tanpa = types.SimpleNamespace()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            items = plugins.group_items([ok, rusak, tanpa], {}, {})
        self.assertEqual([i[0] for i in items], ["A"])
        self.assertIn("[PERINGATAN]", buf.getvalue())

    def test_folder_kosong(self):
        """Menjalankan pengujian untuk skenario folder kosong."""
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(plugins.load_plugins(d), [])

    def test_muat_dari_folder(self):
        """Menjalankan pengujian untuk skenario muat dari folder."""
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d) / "samarata-contoh" / "samarata_contoh"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text("")
            (pkg / "plugin.py").write_text("NAMA = 'Contoh'\n")
            self.addCleanup(lambda: sys.path.remove(str(pkg.parent)))
            hasil = plugins.load_plugins(d)
            self.assertEqual(hasil[0].NAMA, "Contoh")


if __name__ == "__main__":
    unittest.main()
