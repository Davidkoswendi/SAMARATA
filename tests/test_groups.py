import os
import tempfile
import unittest

from samarata import auth, db, groups


class TestGroups(unittest.TestCase):
    def setUp(self):
        """Menjalankan fungsi setUp."""
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")
        auth.register("081234567890", "rina@email.com", "Samarata#123")
        auth.register("081298765432", "budi@email.com", "Samarata#123")
        auth.register("081211112222", "siti@email.com", "Samarata#123")
        self.rina = auth.login("rina@email.com", "Samarata#123")[2]
        self.budi = auth.login("budi@email.com", "Samarata#123")[2]
        self.siti = auth.login("siti@email.com", "Samarata#123")[2]

    def tearDown(self):
        """Menjalankan fungsi tearDown."""
        self.tmp.cleanup()

    def buat(self):
        """Menjalankan fungsi buat."""
        return groups.create_group(self.rina, "Arisan Keluarga",
                                   "Arisan Keluarga")[2]

    # ---- : membuat kelompok ----
    def test_08_ketua_otomatis(self):
        """Menjalankan pengujian untuk skenario ketua otomatis."""
        ok, _, g = groups.create_group(self.rina, "Arisan Keluarga",
                                       "Arisan Keluarga")
        self.assertTrue(ok)
        self.assertEqual(groups.get_role(self.rina["id"], g["id"]), "ketua")

    def test_08_muncul_di_beranda(self):
        """Menjalankan pengujian untuk skenario muncul di beranda."""
        g = self.buat()
        daftar = groups.my_groups(self.rina)
        self.assertEqual([x["group"]["id"] for x in daftar], [g["id"]])

    def test_09_dua_jenis(self):
        """Menjalankan pengujian untuk skenario dua jenis."""
        self.assertEqual(set(groups.GROUP_TYPES), {"Arisan", "Tabungan"})
        for jenis in groups.GROUP_TYPES:
            ok, _, g = groups.create_group(self.rina, f"Grup {jenis}", jenis)
            self.assertTrue(ok)
            self.assertEqual(g["type"], jenis)

    def test_10_nama_kosong(self):
        """Menjalankan pengujian untuk skenario nama kosong."""
        ok, pesan, _ = groups.create_group(self.rina, "", "Arisan Keluarga")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)
        self.assertEqual(groups.my_groups(self.rina), [])

    def test_10_jenis_belum_dipilih(self):
        """Menjalankan pengujian untuk skenario jenis belum dipilih."""
        ok, pesan, _ = groups.create_group(self.rina, "Arisan", "")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)

    def test_10_jenis_tidak_dikenal(self):
        """Menjalankan pengujian untuk skenario jenis tidak dikenal."""
        ok, _, _ = groups.create_group(self.rina, "Arisan", "Jenis Palsu")
        self.assertFalse(ok)

    # ---- : mengundang ----
    def test_11_kode_undangan(self):
        """Menjalankan pengujian untuk skenario kode undangan."""
        g = self.buat()
        ok, _, kode = groups.invite_by_code(self.rina, g["id"])
        self.assertTrue(ok)
        ok, _, _ = groups.join(self.budi, kode)
        self.assertTrue(ok)
        self.assertEqual(groups.get_role(self.budi["id"], g["id"]), "anggota")

    def test_11_kode_dipakai_ulang(self):
        """Menjalankan pengujian untuk skenario kode dipakai ulang."""
        g = self.buat()
        kode1 = groups.invite_by_code(self.rina, g["id"])[2]
        kode2 = groups.invite_by_code(self.rina, g["id"])[2]
        self.assertEqual(kode1, kode2)

    def test_12_tautan(self):
        """Menjalankan pengujian untuk skenario tautan."""
        g = self.buat()
        ok, _, link = groups.invite_by_link(self.rina, g["id"])
        self.assertTrue(ok)
        self.assertTrue(link.startswith(groups.LINK_BASE))
        ok, _, _ = groups.join(self.budi, link)
        self.assertTrue(ok)

    def test_13_nomor_hp(self):
        """Menjalankan pengujian untuk skenario nomor hp."""
        g = self.buat()
        ok, _, _ = groups.invite_by_phone(self.rina, g["id"], "0812-9876-5432")
        self.assertTrue(ok)
        pending = groups.pending_invitations(self.budi)
        self.assertEqual(len(pending), 1)
        ok, _, _ = groups.join(self.budi, pending[0]["invitation"]["code"])
        self.assertTrue(ok)
        self.assertEqual(groups.pending_invitations(self.budi), [])
        self.assertEqual(len(db.load()["notifications"]), 1)

    def test_13_nomor_hp_tidak_valid(self):
        """Menjalankan pengujian untuk skenario nomor hp tidak valid."""
        g = self.buat()
        ok, _, _ = groups.invite_by_phone(self.rina, g["id"], "123")
        self.assertFalse(ok)

    def test_13_undangan_hanya_untuk_nomor_tujuan(self):
        """Menjalankan pengujian untuk skenario undangan hanya untuk nomor tujuan."""
        g = self.buat()
        inv = groups.invite_by_phone(self.rina, g["id"], "081298765432")[2]
        ok, _, _ = groups.join(self.siti, inv["code"])  # bukan nomor Siti
        self.assertFalse(ok)
        ok, _, _ = groups.join(self.budi, inv["code"])
        self.assertTrue(ok)

    # ---- : kode salah ----
    def test_14_kode_salah(self):
        """Menjalankan pengujian untuk skenario kode salah."""
        self.buat()
        ok, pesan, _ = groups.join(self.budi, "XXXXXX")
        self.assertFalse(ok)
        self.assertIn("tidak valid", pesan)

    # ---- : anggota biasa tidak boleh mengundang ----
    def test_15_anggota_biasa_ditolak(self):
        """Menjalankan pengujian untuk skenario anggota biasa ditolak."""
        g = self.buat()
        kode = groups.invite_by_code(self.rina, g["id"])[2]
        groups.join(self.budi, kode)
        self.assertFalse(groups.can_invite(self.budi, g["id"]))
        self.assertFalse(groups.invite_by_code(self.budi, g["id"])[0])
        self.assertFalse(groups.invite_by_link(self.budi, g["id"])[0])
        self.assertFalse(
            groups.invite_by_phone(self.budi, g["id"], "081211112222")[0])

    def test_15_penolakan_tercatat(self):
        """Menjalankan pengujian untuk skenario penolakan tercatat."""
        g = self.buat()
        groups.invite_by_code(self.budi, g["id"])  # Budi bukan anggota
        aksi = [l["action"] for l in db.load()["logs"]]
        self.assertIn("AKSES_DITOLAK", aksi)

    # ---- tambahan ----
    def test_sudah_anggota_tidak_bisa_gabung_lagi(self):
        """Menjalankan pengujian untuk skenario sudah anggota tidak bisa gabung lagi."""
        g = self.buat()
        kode = groups.invite_by_code(self.rina, g["id"])[2]
        groups.join(self.budi, kode)
        ok, pesan, _ = groups.join(self.budi, kode)
        self.assertFalse(ok)
        self.assertIn("sudah menjadi anggota", pesan)

    def test_daftar_anggota_hanya_untuk_anggota(self):
        """Menjalankan pengujian untuk skenario daftar anggota hanya untuk anggota."""
        g = self.buat()
        self.assertIsNone(groups.list_members(self.siti, g["id"]))
        self.assertEqual(len(groups.list_members(self.rina, g["id"])), 1)


if __name__ == "__main__":
    unittest.main()
