import os
import tempfile
import unittest

from samarata import auth, db


class TestAuth(unittest.TestCase):
    def setUp(self):
        """Menjalankan fungsi setUp."""
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")

    def tearDown(self):
        """Menjalankan fungsi tearDown."""
        self.tmp.cleanup()

    def daftar(self):
        """Menjalankan fungsi daftar."""
        return auth.register("081234567890", "rina@email.com", "Samarata#123")

    def test_01_daftar_valid(self):
        """Menjalankan pengujian untuk skenario daftar valid."""
        ok, _ = self.daftar()
        self.assertTrue(ok)

    def test_02_email_tidak_valid(self):
        """Menjalankan pengujian untuk skenario email tidak valid."""
        ok, pesan = auth.register("081234567890", "rina@", "Samarata#123")
        self.assertFalse(ok)
        self.assertIn("email", pesan.lower())

    def test_03_duplikat(self):
        """Menjalankan pengujian untuk skenario duplikat."""
        self.daftar()
        ok, pesan = self.daftar()
        self.assertFalse(ok)
        self.assertIn("sudah digunakan", pesan)

    def test_04_kolom_kosong(self):
        """Menjalankan pengujian untuk skenario kolom kosong."""
        ok, pesan = auth.register("", "", "")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)

    def test_05_login_benar(self):
        """Menjalankan pengujian untuk skenario login benar."""
        self.daftar()
        ok, _, user = auth.login("rina@email.com", "Samarata#123")
        self.assertTrue(ok)
        self.assertEqual(user["email"], "rina@email.com")

    def test_06_sandi_salah(self):
        """Menjalankan pengujian untuk skenario sandi salah."""
        self.daftar()
        ok, pesan, user = auth.login("rina@email.com", "salah123")
        self.assertFalse(ok)
        self.assertIsNone(user)
        self.assertIn("salah", pesan)

    def test_07_akun_tidak_ada(self):
        """Menjalankan pengujian untuk skenario akun tidak ada."""
        ok, pesan, _ = auth.login("tidakada@email.com", "Samarata#123")
        self.assertFalse(ok)
        self.assertIn("tidak ditemukan", pesan)

    def test_sandi_disimpan_hash(self):
        """Menjalankan pengujian untuk skenario sandi disimpan hash."""
        self.daftar()
        data = db.load()
        self.assertNotIn("Samarata#123", data["users"][0]["password_hash"])


if __name__ == "__main__":
    unittest.main()
