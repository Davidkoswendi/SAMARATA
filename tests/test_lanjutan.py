import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _cari_core():
    """Fungsi internal untuk mendukung cari core."""
    env = os.environ.get("SAMARATA_CORE")
    if env:
        return Path(env)
    for d in sorted(ROOT.parent.iterdir()):
        if (d / "samarata" / "auth.py").is_file():
            return d
    raise SystemExit("Repo samarata-akun-kelompok tidak ditemukan. "
                     "Set variabel SAMARATA_CORE ke foldernya.")


for p in (ROOT, _cari_core()):
    sys.path.insert(0, str(p))

from samarata import auth, db, groups, rules
from samarata_iuran import objections, savings, treasury
from samarata_iuran import payments as pay


class TestLanjutan(unittest.TestCase):
    def setUp(self):
        """Menjalankan fungsi setUp."""
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")
        os.environ.pop("SAMARATA_TODAY", None)
        self.bukti = os.path.join(self.tmp.name, "bukti.jpg")
        with open(self.bukti, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0test")
        for hp, em in (("081234567890", "rina@email.com"),
                       ("081298765432", "budi@email.com"),
                       ("081211112222", "siti@email.com"),
                       ("081233334444", "dewi@email.com")):
            auth.register(hp, em, "Samarata#123")
        login = lambda em: auth.login(em, "Samarata#123")[2]
        self.rina, self.budi = login("rina@email.com"), login("budi@email.com")
        self.siti, self.dewi = login("siti@email.com"), login("dewi@email.com")
        # kelompok arisan
        self.gid = groups.create_group(self.rina, "Arisan Keluarga",
                                       "Arisan Keluarga")[2]["id"]
        rules.set_rules(self.rina, self.gid, "Rp100.000", rules.FEE_NOMINAL,
                        "Rp10.000", "Bulanan", "5", "10")
        kode = groups.invite_by_code(self.rina, self.gid)[2]
        groups.join(self.budi, kode)
        groups.join(self.siti, kode)
        # kelompok tabungan
        self.tid = groups.create_group(self.rina, "Dana Liburan",
                                       "Dana Liburan")[2]["id"]
        groups.join(self.budi, groups.invite_by_code(self.rina, self.tid)[2])

    def tearDown(self):
        """Menjalankan fungsi tearDown."""
        self.tmp.cleanup()

    def aksi(self):
        """Menjalankan fungsi aksi."""
        return [l["action"] for l in db.load()["logs"]]

    def bayar(self, user, nominal="Rp100.000", tanggal="4 Desember 2026"):
        """Menjalankan fungsi bayar."""
        return pay.confirm_payment(user, self.gid, nominal, tanggal,
                                   "Transfer bank", self.bukti)

    def lunas(self, user, nominal="Rp10.000"):
        """Menjalankan fungsi lunas."""
        rec = self.bayar(user, nominal)[2]
        pay.verify_payment(self.rina, self.gid, rec["id"])
        return rec["id"]

    def atas_nama(self, user, target, nominal="Rp100.000",
                  tanggal="4 Desember 2026", metode="Tunai"):
        """Menjalankan fungsi atas nama."""
        return treasury.record_for_member(user, self.gid, target["id"],
                                          nominal, tanggal, metode)

    
    def test_33_catat_tunai(self):
        """Menjalankan pengujian untuk skenario catat tunai."""
        ok, pesan, rec = self.atas_nama(self.rina, self.siti)
        self.assertTrue(ok)
        self.assertEqual(rec["status"], pay.ST_LUNAS)
        self.assertEqual(rec["method"], "Tunai")
        self.assertEqual(rec["user_id"], self.siti["id"])
        self.assertEqual(rec["recorded_by"], self.rina["id"])
        st = pay.payment_statuses(self.budi, self.gid)
        siti = [r for r in st["rows"] if r["email"] == "siti@email.com"][0]
        self.assertEqual(siti["status"], pay.ST_LUNAS)
        self.assertIn("CATAT_ATAS_NAMA", self.aksi())

    def test_33_hanya_bendahara(self):
        """Menjalankan pengujian untuk skenario hanya bendahara."""
        ok, pesan, _ = self.atas_nama(self.budi, self.siti)
        self.assertFalse(ok)
        self.assertIn("bendahara", pesan)
        self.assertEqual(db.load()["payments"], [])
        self.assertIn("AKSES_DITOLAK", self.aksi())

    def test_33_validasi(self):
        """Menjalankan pengujian untuk skenario validasi."""
        ok, pesan, _ = treasury.record_for_member(self.rina, self.gid,
                                                  self.siti["id"], "", "", "")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)
        self.assertFalse(self.atas_nama(self.rina, self.siti, nominal="abc")[0])
        self.assertFalse(self.atas_nama(self.rina, self.siti, metode="Kartu kredit")[0])
        self.assertFalse(self.atas_nama(self.rina, self.siti, tanggal="besok")[0])
        self.assertFalse(self.atas_nama(self.rina, self.dewi)[0])  # bukan anggota
        self.assertEqual(db.load()["payments"], [])

    def test_33_tidak_ganda(self):
        """Menjalankan pengujian untuk skenario tidak ganda."""
        self.assertTrue(self.atas_nama(self.rina, self.siti)[0])
        self.assertFalse(self.atas_nama(self.rina, self.siti)[0])
        self.bayar(self.budi)  # menunggu verifikasi
        self.assertFalse(self.atas_nama(self.rina, self.budi)[0])

    def test_33_bendahara_ditunjuk(self):
        """Menjalankan pengujian untuk skenario bendahara ditunjuk."""
        pay.set_treasurer(self.rina, self.gid, self.budi["id"])
        self.assertTrue(self.atas_nama(self.budi, self.siti)[0])
        self.assertFalse(self.atas_nama(self.rina, self.rina)[0])

    
    def test_34_setoran(self):
        """Menjalankan pengujian untuk skenario setoran."""
        savings.set_target(self.rina, self.tid, "Rp5.000.000")
        ok, pesan, _ = savings.deposit(self.rina, self.tid, self.budi["id"],
                                       "Rp500.000", "4 Desember 2026")
        self.assertTrue(ok)
        self.assertIn("10%", pesan)
        s = savings.summary(self.budi, self.tid)
        self.assertEqual(s["balance"], 500000)
        self.assertEqual(s["target"], 5000000)
        self.assertEqual(s["percent"], 10.0)
        self.assertEqual(len(s["rows"]), 1)

    def test_35_penarikan(self):
        """Menjalankan pengujian untuk skenario penarikan."""
        savings.deposit(self.rina, self.tid, self.budi["id"], "Rp1.000.000", "4 Desember 2026")
        ok, _, _ = savings.withdraw(self.rina, self.tid, self.budi["id"],
                                    "Rp300.000", "5 Desember 2026")
        self.assertTrue(ok)
        self.assertEqual(savings.summary(self.rina, self.tid)["balance"], 700000)
        self.assertIn("PENARIKAN", self.aksi())

    def test_36_melebihi_saldo(self):
        """Menjalankan pengujian untuk skenario melebihi saldo."""
        savings.deposit(self.rina, self.tid, self.budi["id"], "Rp1.000.000", "4 Desember 2026")
        ok, pesan, _ = savings.withdraw(self.rina, self.tid, self.budi["id"],
                                        "Rp2.000.000", "5 Desember 2026")
        self.assertFalse(ok)
        self.assertIn("Saldo tidak mencukupi", pesan)
        s = savings.summary(self.rina, self.tid)
        self.assertEqual(s["balance"], 1000000)
        self.assertEqual(len(s["rows"]), 1)

    def test_tabungan_hanya_untuk_kelompok_tabungan(self):
        """Menjalankan pengujian untuk skenario tabungan hanya untuk kelompok tabungan."""
        ok, pesan, _ = savings.deposit(self.rina, self.gid, self.budi["id"],
                                       "Rp500.000", "4 Desember 2026")
        self.assertFalse(ok)
        self.assertIn("tabungan", pesan)

    def test_tabungan_hanya_bendahara(self):
        """Menjalankan pengujian untuk skenario tabungan hanya bendahara."""
        ok, pesan, _ = savings.deposit(self.budi, self.tid, self.budi["id"],
                                       "Rp500.000", "4 Desember 2026")
        self.assertFalse(ok)
        self.assertIn("bendahara", pesan)
        self.assertIn("AKSES_DITOLAK", self.aksi())
        self.assertEqual(db.load()["savings"], [])

    def test_tabungan_validasi(self):
        """Menjalankan pengujian untuk skenario tabungan validasi."""
        dep = lambda n, t, u=None: savings.deposit(
            self.rina, self.tid, (u or self.budi)["id"], n, t)[0]
        self.assertFalse(dep("", ""))
        self.assertFalse(dep("abc", "4 Desember 2026"))
        self.assertFalse(dep("0", "4 Desember 2026"))
        self.assertFalse(dep("-1000", "4 Desember 2026"))
        self.assertFalse(dep("Rp500.000", "besok"))
        self.assertFalse(dep("Rp500.000", "4 Desember 2026", self.dewi))
        self.assertEqual(db.load()["savings"], [])

    def test_target_hanya_ketua(self):
        """Menjalankan pengujian untuk skenario target hanya ketua."""
        self.assertFalse(savings.set_target(self.budi, self.tid, "Rp5.000.000")[0])
        self.assertFalse(savings.set_target(self.rina, self.tid, "abc")[0])
        self.assertFalse(savings.set_target(self.rina, self.gid, "Rp5.000.000")[0])
        self.assertTrue(savings.set_target(self.rina, self.tid, "Rp5.000.000")[0])

    def test_ringkasan_tabungan_non_anggota(self):
        """Menjalankan pengujian untuk skenario ringkasan tabungan non anggota."""
        self.assertIsNone(savings.summary(self.dewi, self.tid))
        self.assertIsNone(savings.summary(self.siti, self.tid))  # siti hanya di arisan

    
    def test_37_denda_tercatat(self):
        """Menjalankan pengujian untuk skenario denda tercatat."""
        self.assertTrue(treasury.set_late_fee(self.rina, self.gid, True, "Rp5.000")[0])
        ok, pesan, rec = self.bayar(self.budi, tanggal="8 Desember 2026")
        self.assertTrue(ok)
        self.assertEqual(rec["fine"], 5000)
        self.assertIn("Denda", pesan)
        self.assertEqual(db.load()["payments"][0]["fine"], 5000)
        self.assertIn("ATUR_DENDA", self.aksi())

    def test_37_tepat_waktu_tanpa_denda(self):
        """Menjalankan pengujian untuk skenario tepat waktu tanpa denda."""
        treasury.set_late_fee(self.rina, self.gid, True, "Rp5.000")
        rec = self.bayar(self.budi, tanggal="5 Desember 2026")[2]
        self.assertEqual(rec["fine"], 0)

    def test_37_nonaktif_tanpa_denda(self):
        """Menjalankan pengujian untuk skenario nonaktif tanpa denda."""
        rec = self.bayar(self.budi, tanggal="8 Desember 2026")[2]  # default nonaktif
        self.assertEqual(rec["fine"], 0)
        treasury.set_late_fee(self.rina, self.gid, True, "Rp5.000")
        treasury.set_late_fee(self.rina, self.gid, False)
        rec2 = self.bayar(self.siti, tanggal="8 Desember 2026")[2]
        self.assertEqual(rec2["fine"], 0)
        self.assertEqual(treasury.get_late_fee(self.siti, self.gid)["text"], "Nonaktif")

    def test_denda_hanya_ketua_dan_valid(self):
        """Menjalankan pengujian untuk skenario denda hanya ketua dan valid."""
        self.assertFalse(treasury.set_late_fee(self.budi, self.gid, True, "Rp5.000")[0])
        self.assertFalse(treasury.set_late_fee(self.rina, self.gid, True, "abc")[0])
        self.assertFalse(treasury.set_late_fee(self.rina, self.tid, True, "Rp5.000")[0])
        self.assertIsNone(treasury.get_late_fee(self.dewi, self.tid))

    def test_denda_manual_per_anggota(self):
        """Menjalankan pengujian untuk skenario denda manual per anggota."""
        ok, pesan = treasury.set_manual_late_fee(
            self.rina, self.gid, self.budi["id"], "Rp10.000")
        self.assertTrue(ok)
        self.assertIn("Rp10.000", pesan)
        info = treasury.get_late_fee(self.rina, self.gid)
        self.assertIn({"user_id": self.budi["id"],
                       "email": "budi@email.com", "amount": 10000},
                      info["manual_fines"])
        rec = self.bayar(self.budi, tanggal="4 Desember 2026")[2]
        self.assertEqual(rec["fine"], 10000)
        ok, _ = treasury.clear_manual_late_fee(
            self.rina, self.gid, self.budi["id"])
        self.assertTrue(ok)
        self.assertEqual(treasury.get_late_fee(self.rina, self.gid)["manual_fines"], [])

    
    def test_65_ajukan(self):
        """Menjalankan pengujian untuk skenario ajukan."""
        pid = self.lunas(self.budi)
        ok, _, ob = objections.file_objection(
            self.budi, self.gid, pid, "Nominal seharusnya Rp100.000")
        self.assertTrue(ok)
        self.assertEqual(ob["status"], objections.OB_TERBUKA)
        daftar = objections.list_objections(self.rina, self.gid)
        self.assertEqual(len(daftar), 1)
        self.assertEqual(daftar[0]["email"], "budi@email.com")
        self.assertEqual(objections.list_objections(self.siti, self.gid), [])
        self.assertIn("AJUKAN_KEBERATAN", self.aksi())

    def test_65_validasi(self):
        """Menjalankan pengujian untuk skenario validasi."""
        pid = self.lunas(self.budi)
        self.assertFalse(objections.file_objection(self.budi, self.gid, pid, "")[0])
        menunggu = self.bayar(self.siti)[2]["id"]
        self.assertFalse(objections.file_objection(self.siti, self.gid, menunggu, "x")[0])
        self.assertFalse(objections.file_objection(self.budi, self.gid, 999, "x")[0])
        self.assertTrue(objections.file_objection(self.budi, self.gid, pid, "salah")[0])
        self.assertFalse(objections.file_objection(self.budi, self.gid, pid, "salah")[0])

    def test_65_bukan_anggota(self):
        """Menjalankan pengujian untuk skenario bukan anggota."""
        pid = self.lunas(self.budi)
        ok, pesan, _ = objections.file_objection(self.dewi, self.gid, pid, "x")
        self.assertFalse(ok)
        self.assertIn("bukan anggota", pesan)

    def test_66_koreksi_transaksi_baru(self):
        """Menjalankan pengujian untuk skenario koreksi transaksi baru."""
        pid = self.lunas(self.budi)
        ob = objections.file_objection(self.budi, self.gid, pid, "salah nominal")[2]
        ok, _, k = objections.create_correction(self.rina, self.gid, ob["id"],
                                                "Rp100.000", "salah catat")
        self.assertTrue(ok)
        semua = db.load()["payments"]
        self.assertEqual(len(semua), 2)  # catatan lama tidak terhapus
        asli = [p for p in semua if p["id"] == pid][0]
        self.assertEqual(asli["amount"], 10000)
        self.assertEqual(asli["status"], pay.ST_LUNAS)
        self.assertEqual(k["kind"], "koreksi")
        self.assertEqual(k["corrects"], pid)
        self.assertEqual(k["amount"], 100000)
        self.assertEqual(db.load()["objections"][0]["status"], objections.OB_DIKOREKSI)
        self.assertEqual(objections.effective_amount(db.load(), asli), 100000)
        st = pay.payment_statuses(self.rina, self.gid)
        budi = [r for r in st["rows"] if r["email"] == "budi@email.com"][0]
        self.assertEqual(budi["status"], pay.ST_LUNAS)

    def test_66_hanya_bendahara(self):
        """Menjalankan pengujian untuk skenario hanya bendahara."""
        pid = self.lunas(self.budi)
        ob = objections.file_objection(self.budi, self.gid, pid, "salah")[2]
        ok, pesan, _ = objections.create_correction(self.siti, self.gid, ob["id"], "Rp100.000")
        self.assertFalse(ok)
        self.assertIn("bendahara", pesan)
        self.assertIn("AKSES_DITOLAK", self.aksi())
        self.assertEqual(len(db.load()["payments"]), 1)
        self.assertEqual(db.load()["objections"][0]["status"], objections.OB_TERBUKA)

    def test_66_nominal_sama_dan_ganda(self):
        """Menjalankan pengujian untuk skenario nominal sama dan ganda."""
        pid = self.lunas(self.budi)
        ob = objections.file_objection(self.budi, self.gid, pid, "salah")[2]
        ok, pesan, _ = objections.create_correction(self.rina, self.gid, ob["id"], "Rp10.000")
        self.assertFalse(ok)
        self.assertIn("sama", pesan)
        self.assertFalse(objections.create_correction(self.rina, self.gid, ob["id"], "abc")[0])
        self.assertTrue(objections.create_correction(self.rina, self.gid, ob["id"], "Rp100.000")[0])
        self.assertFalse(objections.create_correction(self.rina, self.gid, ob["id"], "Rp90.000")[0])

    def test_67_ditelusuri_anggota_lain(self):
        """Menjalankan pengujian untuk skenario ditelusuri anggota lain."""
        pid = self.lunas(self.budi)
        ob = objections.file_objection(self.budi, self.gid, pid, "salah nominal")[2]
        objections.create_correction(self.rina, self.gid, ob["id"], "Rp100.000", "perbaikan")
        rows = objections.list_transactions(self.siti, self.gid)
        self.assertEqual([r["kind"] for r in rows], ["iuran", "koreksi"])
        self.assertEqual(rows[1]["corrects"], pid)
        self.assertEqual(rows[0]["corrected_by_ids"], [rows[1]["id"]])
        t = objections.trace(self.siti, self.gid, pid)
        self.assertEqual(len(t["chain"]), 2)
        self.assertEqual(t["chain"][0]["amount_text"], "Rp10.000")
        self.assertEqual(t["chain"][1]["amount_text"], "Rp100.000")
        self.assertEqual(t["chain"][1]["by"], "rina@email.com")
        self.assertEqual(objections.trace(self.siti, self.gid, rows[1]["id"])["payment_id"], pid)
        log = [l for l in db.load()["logs"] if l["action"] == "KOREKSI_TRANSAKSI"][0]
        self.assertEqual((log["old"], log["new"]), ("Rp10.000", "Rp100.000"))
        self.assertEqual(log["actor_id"], self.rina["id"])
        self.assertIsNone(objections.list_transactions(self.dewi, self.gid))
        self.assertIsNone(objections.trace(self.dewi, self.gid, pid))

    def test_tolak_keberatan(self):
        """Menjalankan pengujian untuk skenario tolak keberatan."""
        pid = self.lunas(self.budi)
        ob = objections.file_objection(self.budi, self.gid, pid, "salah")[2]
        self.assertFalse(objections.dismiss_objection(self.siti, self.gid, ob["id"], "x")[0])
        self.assertFalse(objections.dismiss_objection(self.rina, self.gid, ob["id"], "")[0])
        self.assertTrue(objections.dismiss_objection(self.rina, self.gid, ob["id"], "bukti benar")[0])
        self.assertEqual(db.load()["objections"][0]["status"], objections.OB_DITOLAK)
        self.assertEqual(len(db.load()["payments"]), 1)
        self.assertIn("TOLAK_KEBERATAN", self.aksi())

    def test_koreksi_berulang_memakai_nominal_terakhir(self):
        """Menjalankan pengujian untuk skenario koreksi berulang memakai nominal terakhir."""
        pid = self.lunas(self.budi)
        ob1 = objections.file_objection(self.budi, self.gid, pid, "salah")[2]
        objections.create_correction(self.rina, self.gid, ob1["id"], "Rp100.000")
        ob2 = objections.file_objection(self.budi, self.gid, pid, "masih salah")[2]
        self.assertFalse(objections.create_correction(self.rina, self.gid, ob2["id"], "Rp100.000")[0])
        self.assertTrue(objections.create_correction(self.rina, self.gid, ob2["id"], "Rp50.000")[0])
        asli = [p for p in db.load()["payments"] if p["id"] == pid][0]
        self.assertEqual(objections.effective_amount(db.load(), asli), 50000)
        self.assertEqual(len(objections.trace(self.rina, self.gid, pid)["chain"]), 3)


if __name__ == "__main__":
    unittest.main()
