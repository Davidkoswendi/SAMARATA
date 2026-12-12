import os
import tempfile
import unittest

from samarata import auth, db, groups, rules


class TestRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")
        auth.register("081234567890", "rina@email.com", "Samarata#123")
        auth.register("081298765432", "budi@email.com", "Samarata#123")
        auth.register("081211112222", "siti@email.com", "Samarata#123")
        self.rina = auth.login("rina@email.com", "Samarata#123")[2]
        self.budi = auth.login("budi@email.com", "Samarata#123")[2]
        self.siti = auth.login("siti@email.com", "Samarata#123")[2]
        g = groups.create_group(self.rina, "Arisan Keluarga", "Arisan Keluarga")[2]
        self.gid = g["id"]
        self.kode = groups.invite_by_code(self.rina, self.gid)[2]
        groups.join(self.budi, self.kode)

    def tearDown(self):
        self.tmp.cleanup()

    def atur(self, **kw):
        p = dict(contribution="Rp100.000", fee_type=rules.FEE_NOMINAL,
                 fee_value="Rp10.000", period="Bulanan", due_day="5", rounds="10")
        p.update(kw)
        return rules.set_rules(self.rina, self.gid, **p)

    # ---- TC16 ----
    def test_tc16_aturan_valid(self):
        ok, _, _ = self.atur()
        self.assertTrue(ok)
        a = rules.get_rules(self.rina, self.gid)
        self.assertTrue(a["diatur"])
        self.assertEqual(a["iuran"], 100000)
        self.assertEqual(a["period"], "Bulanan")
        self.assertEqual(a["due_day"], 5)
        self.assertEqual(a["rounds"], 10)

    def test_tc16_kolom_kosong(self):
        ok, pesan, _ = self.atur(contribution="")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)

    def test_tc16_nominal_tidak_valid(self):
        for buruk in ("abc", "-100000", "0"):
            self.assertFalse(self.atur(contribution=buruk)[0], buruk)

    def test_tc16_tanggal_tidak_valid(self):
        for buruk in ("0", "32", "x"):
            self.assertFalse(self.atur(due_day=buruk)[0], buruk)

    def test_tc16_periode_tidak_dikenal(self):
        self.assertFalse(self.atur(period="Harian")[0])

    def test_tc16_putaran_tidak_valid(self):
        for buruk in ("0", "abc", "51"):
            self.assertFalse(self.atur(rounds=buruk)[0], buruk)

    def test_tc16_anggota_biasa_ditolak(self):
        ok, pesan, _ = rules.set_rules(self.budi, self.gid, "Rp100.000",
                                       rules.FEE_NOMINAL, "Rp10.000",
                                       "Bulanan", "5", "10")
        self.assertFalse(ok)
        self.assertIn("ketua", pesan)
        ok, _, _ = rules.set_admin_fee(self.budi, self.gid,
                                       rules.FEE_NOMINAL, "Rp10.000")
        self.assertFalse(ok)
        self.assertFalse(rules.get_rules(self.rina, self.gid)["diatur"])

    # ---- TC18 / TC19 ----
    def test_tc18_biaya_administrasi_dinonaktifkan(self):
        ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                       rules.FEE_NOMINAL, "Rp10.000")
        self.assertFalse(ok)

    def test_tc19_biaya_persentase_dinonaktifkan(self):
        ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                       rules.FEE_PERSEN, "2%")
        self.assertFalse(ok)


    # ---- TC20 / TC21 ----
    def test_tc20_tampil_sebelum_bergabung(self):
        self.atur()
        ok, _, info = rules.preview_invitation(self.siti, self.kode)
        self.assertTrue(ok)
        self.assertEqual(info["name"], "Arisan Keluarga")
        self.assertIsNone(groups.get_role(self.siti["id"], self.gid))  # belum gabung

    def test_tc20_kode_salah(self):
        self.assertFalse(rules.preview_invitation(self.siti, "XXXXXX")[0])

    def test_tc21_tampil_ke_anggota(self):
        self.atur()
        a = rules.get_rules(self.budi, self.gid)
        self.assertTrue(a["diatur"])

    def test_aturan_tidak_terlihat_non_anggota(self):
        self.atur()
        self.assertIsNone(rules.get_rules(self.siti, self.gid))

    # ---- TC22 ----
    def test_tc22_biaya_tidak_diterapkan(self):
        self.atur()
        self.assertTrue(rules.complete_round(self.rina, self.gid)[0])
        ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                       rules.FEE_NOMINAL, "Rp15.000")
        self.assertFalse(ok)
        self.assertIsNone(rules.fee_for_round(self.gid, 1))


    # ---- pendukung TC61 dan lainnya ----
    def test_ubah_iuran_tercatat_di_log(self):
        self.atur()
        self.atur(contribution="Rp120.000")
        logs = [l for l in db.load()["logs"]
                if l["action"] == "ATUR_KELOMPOK" and l["old"] == "Rp100.000"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["new"], "Rp120.000")

    def test_parse_rupiah(self):
        self.assertEqual(rules.parse_rupiah("Rp100.000"), 100000)
        self.assertEqual(rules.parse_rupiah("100000"), 100000)
        self.assertEqual(rules.parse_rupiah(" Rp 10.000 "), 10000)
        for buruk in ("abc", "-100000", ""):
            self.assertIsNone(rules.parse_rupiah(buruk))


    def test_tandai_putaran_hanya_ketua(self):
        ok, _ = rules.complete_round(self.budi, self.gid)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()