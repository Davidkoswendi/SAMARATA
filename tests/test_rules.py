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
        self.assertEqual(a["fee_value"], 10000)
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
        aksi = [l["action"] for l in db.load()["logs"]]
        self.assertIn("AKSES_DITOLAK", aksi)
        self.assertFalse(rules.get_rules(self.rina, self.gid)["diatur"])

    # ---- TC18 / TC19 ----
    def test_tc18_nominal_tetap(self):
        ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                       rules.FEE_NOMINAL, "Rp10.000")
        self.assertTrue(ok)
        a = rules.get_rules(self.rina, self.gid)
        self.assertEqual(a["fee_type"], "nominal")
        self.assertEqual(a["fee_value"], 10000)
        self.assertIn("Rp10.000 per putaran", a["fee_text"])

    def test_tc19_persentase(self):
        ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                       rules.FEE_PERSEN, "2%")
        self.assertTrue(ok)
        a = rules.get_rules(self.rina, self.gid)
        self.assertEqual(a["fee_type"], "persentase")
        self.assertEqual(a["fee_value"], 2)
        self.assertEqual(a["fee_text"], "2% dari dana yang diterima penerima")

    def test_persentase_di_luar_batas(self):
        for buruk in ("101%", "-1", "abc"):
            ok, _, _ = rules.set_admin_fee(self.rina, self.gid,
                                           rules.FEE_PERSEN, buruk)
            self.assertFalse(ok, buruk)

    # ---- TC20 / TC21 ----
    def test_tc20_tampil_sebelum_bergabung(self):
        self.atur()
        ok, _, info = rules.preview_invitation(self.siti, self.kode)
        self.assertTrue(ok)
        self.assertEqual(info["name"], "Arisan Keluarga")
        self.assertIn("Rp10.000 per putaran", info["aturan"]["fee_text"])
        self.assertIsNone(groups.get_role(self.siti["id"], self.gid))  # belum gabung

    def test_tc20_kode_salah(self):
        self.assertFalse(rules.preview_invitation(self.siti, "XXXXXX")[0])

    def test_tc21_tampil_ke_anggota(self):
        self.atur()
        a = rules.get_rules(self.budi, self.gid)
        self.assertIn("Rp10.000 per putaran", a["fee_text"])

    def test_aturan_tidak_terlihat_non_anggota(self):
        self.atur()
        self.assertIsNone(rules.get_rules(self.siti, self.gid))

    # ---- TC22 ----
    def test_tc22_berlaku_putaran_berikutnya(self):
        self.atur()
        self.assertTrue(rules.complete_round(self.rina, self.gid)[0])  # putaran 1 selesai
        rules.set_admin_fee(self.rina, self.gid, rules.FEE_NOMINAL, "Rp15.000")
        self.assertEqual(rules.fee_for_round(self.gid, 1)["value"], 10000)
        self.assertEqual(rules.fee_for_round(self.gid, 2)["value"], 15000)
        self.assertEqual(rules.fee_for_round(self.gid, 3)["value"], 15000)

    def test_tc22_perubahan_tercatat_di_log(self):
        self.atur()
        rules.complete_round(self.rina, self.gid)
        rules.set_admin_fee(self.rina, self.gid, rules.FEE_NOMINAL, "Rp15.000")
        log = [l for l in db.load()["logs"] if l["action"] == "ATUR_BIAYA_ADMIN"][-1]
        self.assertEqual(log["actor_id"], self.rina["id"])
        self.assertEqual(log["old"], "Rp10.000 per putaran")
        self.assertEqual(log["new"], "Rp15.000 per putaran")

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

    def test_fee_amount(self):
        nominal = {"type": "nominal", "value": 10000}
        persen = {"type": "persentase", "value": 2.0}
        self.assertEqual(rules.fee_amount(nominal, 1_000_000), 10000)
        self.assertEqual(rules.fee_amount(persen, 1_000_000), 20000)
        self.assertEqual(rules.fee_amount(None, 1_000_000), 0)

    def test_tandai_putaran_hanya_ketua(self):
        ok, _ = rules.complete_round(self.budi, self.gid)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()