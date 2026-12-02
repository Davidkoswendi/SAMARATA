import os
import tempfile
import unittest

from samarata import auth, db


class TestAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")

    def tearDown(self):
        self.tmp.cleanup()

    def daftar(self):
        return auth.register("081234567890", "rina@email.com", "Samarata#123")

    def test_tc01_daftar_valid(self):
        ok, _ = self.daftar()
        self.assertTrue(ok)

    def test_tc02_email_tidak_valid(self):
        ok, pesan = auth.register("081234567890", "rina@", "Samarata#123")
        self.assertFalse(ok)
        self.assertIn("email", pesan.lower())

    def test_tc03_duplikat(self):
        self.daftar()
        ok, pesan = self.daftar()
        self.assertFalse(ok)
        self.assertIn("sudah digunakan", pesan)

    def test_tc04_kolom_kosong(self):
        ok, pesan = auth.register("", "", "")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)

    def test_tc05_login_benar(self):
        self.daftar()
        ok, _, user = auth.login("rina@email.com", "Samarata#123")
        self.assertTrue(ok)
        self.assertEqual(user["email"], "rina@email.com")

    def test_tc06_sandi_salah(self):
        self.daftar()
        ok, pesan, user = auth.login("rina@email.com", "salah123")
        self.assertFalse(ok)
        self.assertIsNone(user)
        self.assertIn("salah", pesan)

    def test_tc07_akun_tidak_ada(self):
        ok, pesan, _ = auth.login("tidakada@email.com", "Samarata#123")
        self.assertFalse(ok)
        self.assertIn("tidak ditemukan", pesan)

    def test_sandi_disimpan_hash(self):
        self.daftar()
        data = db.load()
        self.assertNotIn("Samarata#123", data["users"][0]["password_hash"])


if __name__ == "__main__":
    unittest.main()