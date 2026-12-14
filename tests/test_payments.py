import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


def _cari_core():
    """Cari repo 1 (yang berisi samarata/auth.py) di samping repo ini."""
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
from samarata_iuran import payments as pay
from samarata_iuran import ui

JPG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


class TestPayments(unittest.TestCase):
    def setUp(self):
        """Menjalankan fungsi setUp."""
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SAMARATA_DB"] = os.path.join(self.tmp.name, "t.json")
        os.environ["SAMARATA_TODAY"] = "4 Desember 2026"
        self.bukti = self.file("bukti_default.jpg", JPG)
        for hp, em in (("081234567890", "rina@email.com"),
                       ("081298765432", "budi@email.com"),
                       ("081211112222", "siti@email.com"),
                       ("081233334444", "dewi@email.com")):
            auth.register(hp, em, "Samarata#123")
        login = lambda em: auth.login(em, "Samarata#123")[2]
        self.rina, self.budi = login("rina@email.com"), login("budi@email.com")
        self.siti, self.dewi = login("siti@email.com"), login("dewi@email.com")
        self.gid = groups.create_group(self.rina, "Arisan Keluarga",
                                       "Arisan Keluarga")[2]["id"]
        rules.set_rules(self.rina, self.gid, "Rp100.000", rules.FEE_NOMINAL,
                        "Rp10.000", "Bulanan", "5", "10")
        kode = groups.invite_by_code(self.rina, self.gid)[2]
        groups.join(self.budi, kode)
        groups.join(self.siti, kode)

    def tearDown(self):
        """Menjalankan fungsi tearDown."""
        os.environ.pop("SAMARATA_TODAY", None)
        self.tmp.cleanup()

    def file(self, nama, isi):
        """Menjalankan fungsi file."""
        p = os.path.join(self.tmp.name, nama)
        with open(p, "wb") as f:
            f.write(isi)
        return p

    def bayar(self, user, nominal="Rp100.000", tanggal="4 Desember 2026",
              metode="Transfer bank", bukti=None, gid=None):
        """Menjalankan fungsi bayar."""
        if bukti is None:
            bukti = self.bukti
        return pay.confirm_payment(user, gid or self.gid, nominal, tanggal,
                                   metode, bukti)

    
    def test_23_valid(self):
        """Menjalankan pengujian untuk skenario valid."""
        ok, _, rec = self.bayar(self.budi)
        self.assertTrue(ok)
        self.assertEqual(rec["status"], pay.ST_MENUNGGU)
        self.assertEqual(rec["paid_date"], "2026-12-04")
        self.assertEqual(rec["amount"], 100000)
        self.assertEqual(rec["round_no"], 1)
        aksi = [l["action"] for l in db.load()["logs"]]
        self.assertIn("KONFIRMASI_PEMBAYARAN", aksi)

    def test_23_bukti_wajib_diisi_dari_menu(self):
        """Menu meminta ulang bukti kosong atau salah sampai valid."""
        user = {"id": self.budi["id"]}
        group = {"id": self.gid, "name": "Arisan Keluarga"}
        with patch("samarata_iuran.ui.rules.get_rules", return_value=None), \
                patch("samarata_iuran.ui.tampil") as tampil, \
                patch("builtins.input", side_effect=[
                    "Rp100.000", "4 Desember 2026", "1", "",
                    "tidak-ada.png", self.bukti
                ]):
            ui.menu_konfirmasi(user, group)

        self.assertEqual(tampil.call_args_list[0][0],
                         (False, "Foto bukti wajib diisi."))
        self.assertEqual(tampil.call_args_list[1][0],
                         (False, "Berkas tidak ditemukan: tidak-ada.png"))
        self.assertEqual(tampil.call_args_list[2][0][0], True)
        self.assertEqual(len(db.load()["payments"]), 1)

    def test_23_bukti_wajib_diisi_di_fungsi_inti(self):
        """Fungsi inti menolak pembayaran tanpa foto bukti."""
        ok, pesan, _ = self.bayar(self.budi, bukti="")

        self.assertFalse(ok)
        self.assertEqual(pesan, "Kolom wajib diisi: foto bukti.")
        self.assertEqual(db.load()["payments"], [])

    def test_23_nominal_berbeda_diberi_catatan(self):
        """Menjalankan pengujian untuk skenario nominal berbeda diberi catatan."""
        ok, pesan, _ = self.bayar(self.budi, nominal="Rp50.000")
        self.assertTrue(ok)
        self.assertIn("berbeda", pesan)

    def test_23_tanggal_dan_metode_tidak_valid(self):
        """Menjalankan pengujian untuk skenario tanggal dan metode tidak valid."""
        self.assertFalse(self.bayar(self.budi, tanggal="besok")[0])
        self.assertFalse(self.bayar(self.budi, metode="Kartu kredit")[0])

    def test_23_tidak_boleh_ganda(self):
        """Menjalankan pengujian untuk skenario tidak boleh ganda."""
        self.bayar(self.budi)
        ok, pesan, _ = self.bayar(self.budi)
        self.assertFalse(ok)
        self.assertIn("sudah", pesan)

    def test_23_bukan_anggota(self):
        """Menjalankan pengujian untuk skenario bukan anggota."""
        ok, pesan, _ = self.bayar(self.dewi)
        self.assertFalse(ok)
        self.assertIn("bukan anggota", pesan)

    def test_23_tabungan_ditolak(self):
        """Menjalankan pengujian untuk skenario tabungan ditolak."""
        g2 = groups.create_group(self.rina, "Liburan", "Dana Liburan")[2]["id"]
        rules.set_rules(self.rina, g2, "Rp100.000", rules.FEE_NOMINAL,
                        "Rp10.000", "Bulanan", "5", "10")
        ok, pesan, _ = self.bayar(self.rina, gid=g2)
        self.assertFalse(ok)
        self.assertIn("tabungan", pesan.lower())

    def test_23_tanpa_aturan_ditolak(self):
        """Menjalankan pengujian untuk skenario tanpa aturan ditolak."""
        g3 = groups.create_group(self.rina, "Arisan B", "Arisan Keluarga")[2]["id"]
        ok, pesan, _ = self.bayar(self.rina, gid=g3)
        self.assertFalse(ok)
        self.assertIn("aturan", pesan)

    # ----  /  ----
    def test_24_kolom_kosong(self):
        """Menjalankan pengujian untuk skenario kolom kosong."""
        ok, pesan, _ = pay.confirm_payment(self.budi, self.gid, "", "", "")
        self.assertFalse(ok)
        self.assertIn("wajib", pesan)
        self.assertEqual(db.load()["payments"], [])

    def test_25_nominal_tidak_valid(self):
        """Menjalankan pengujian untuk skenario nominal tidak valid."""
        for buruk in ("abc", "-100000", "0"):
            ok, pesan, _ = self.bayar(self.budi, nominal=buruk)
            self.assertFalse(ok, buruk)
            self.assertIn("tidak valid", pesan)

    # ----  /  ----
    def test_26_bukti_jpg_dan_png(self):
        """Menjalankan pengujian untuk skenario bukti jpg dan png."""
        ok1, _, r1 = self.bayar(self.budi, bukti=self.file("bukti_transfer.jpg", JPG))
        ok2, _, r2 = self.bayar(self.siti, bukti=self.file("screenshot.png", PNG))
        self.assertTrue(ok1 and ok2)
        for r in (r1, r2):
            self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, r["proof"])))

    def test_26_bukti_terlihat_bendahara(self):
        """Menjalankan pengujian untuk skenario bukti terlihat bendahara."""
        self.bayar(self.budi, bukti=self.file("bukti_transfer.jpg", JPG))
        rows = pay.pending_payments(self.rina, self.gid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["email"], "budi@email.com")
        self.assertTrue(os.path.isfile(rows[0]["proof_abs"]))

    def test_27_format_tidak_didukung(self):
        """Menjalankan pengujian untuk skenario format tidak didukung."""
        for nama in ("dokumen.exe", "catatan.docx"):
            ok, pesan, _ = self.bayar(self.budi, bukti=self.file(nama, b"x"))
            self.assertFalse(ok, nama)
            self.assertIn("foto", pesan)
        self.assertEqual(db.load()["payments"], [])

    def test_27_isi_bukan_gambar(self):
        """Menjalankan pengujian untuk skenario isi bukan gambar."""
        ok, _, _ = self.bayar(self.budi, bukti=self.file("palsu.jpg", b"ini teks"))
        self.assertFalse(ok)

    def test_27_terlalu_besar(self):
        """Menjalankan pengujian untuk skenario terlalu besar."""
        besar = self.file("besar.jpg", JPG + b"0" * (5 * 1024 * 1024))
        ok, pesan, _ = self.bayar(self.budi, bukti=besar)
        self.assertFalse(ok)
        self.assertIn("5 MB", pesan)

    def test_27_berkas_tidak_ditemukan(self):
        """Menjalankan pengujian untuk skenario berkas tidak ditemukan."""
        ok, _, _ = self.bayar(self.budi, bukti=os.path.join(self.tmp.name, "nope.jpg"))
        self.assertFalse(ok)

    # ----  /  /  ----
    def test_28_verifikasi(self):
        """Menjalankan pengujian untuk skenario verifikasi."""
        rec = self.bayar(self.budi)[2]
        ok, _, r = pay.verify_payment(self.rina, self.gid, rec["id"])
        self.assertTrue(ok)
        self.assertEqual(r["status"], pay.ST_LUNAS)
        st = pay.payment_statuses(self.siti, self.gid)  # terlihat anggota lain
        budi = [x for x in st["rows"] if x["email"] == "budi@email.com"][0]
        self.assertEqual(budi["status"], pay.ST_LUNAS)
        self.assertIn("VERIFIKASI_PEMBAYARAN",
                      [l["action"] for l in db.load()["logs"]])

    def test_28_hanya_status_menunggu(self):
        """Menjalankan pengujian untuk skenario hanya status menunggu."""
        rec = self.bayar(self.budi)[2]
        pay.verify_payment(self.rina, self.gid, rec["id"])
        self.assertFalse(pay.verify_payment(self.rina, self.gid, rec["id"])[0])

    def test_29_tolak(self):
        """Menjalankan pengujian untuk skenario tolak."""
        rec = self.bayar(self.budi)[2]
        ok, _, r = pay.reject_payment(self.rina, self.gid, rec["id"],
                                      "bukti tidak sesuai nominal")
        self.assertTrue(ok)
        self.assertEqual(r["status"], pay.ST_DITOLAK)
        st = pay.payment_statuses(self.rina, self.gid)
        budi = [x for x in st["rows"] if x["email"] == "budi@email.com"][0]
        self.assertNotEqual(budi["status"], pay.ST_LUNAS)
        log = [l for l in db.load()["logs"] if l["action"] == "TOLAK_PEMBAYARAN"]
        self.assertEqual(len(log), 1)
        self.assertIn("bukti tidak sesuai nominal", log[0]["detail"])

    def test_29_alasan_wajib(self):
        """Menjalankan pengujian untuk skenario alasan wajib."""
        rec = self.bayar(self.budi)[2]
        self.assertFalse(pay.reject_payment(self.rina, self.gid, rec["id"], "")[0])
        self.assertEqual(db.load()["payments"][0]["status"], pay.ST_MENUNGGU)

    def test_29_boleh_kirim_ulang(self):
        """Menjalankan pengujian untuk skenario boleh kirim ulang."""
        rec = self.bayar(self.budi)[2]
        pay.reject_payment(self.rina, self.gid, rec["id"], "salah nominal")
        self.assertTrue(self.bayar(self.budi)[0])

    def test_30_anggota_biasa(self):
        """Menjalankan pengujian untuk skenario anggota biasa."""
        rec = self.bayar(self.budi)[2]
        self.assertFalse(pay.can_verify(self.siti, self.gid))
        ok, pesan, _ = pay.verify_payment(self.siti, self.gid, rec["id"])
        self.assertFalse(ok)
        self.assertIn("bendahara", pesan)
        self.assertFalse(pay.reject_payment(self.siti, self.gid, rec["id"], "x")[0])
        self.assertIsNone(pay.pending_payments(self.siti, self.gid))
        self.assertIn("AKSES_DITOLAK", [l["action"] for l in db.load()["logs"]])
        self.assertEqual(db.load()["payments"][0]["status"], pay.ST_MENUNGGU)

    # ----  /  ----
    def test_31_status_sama_untuk_semua(self):
        """Menjalankan pengujian untuk skenario status sama untuk semua."""
        self.bayar(self.budi)                                   # menunggu
        rec = self.bayar(self.siti)[2]
        pay.verify_payment(self.rina, self.gid, rec["id"])      # lunas
        lihat = lambda u: [(r["email"], r["status"])
                           for r in pay.payment_statuses(u, self.gid)["rows"]]
        self.assertEqual(lihat(self.rina), lihat(self.budi))
        self.assertEqual(lihat(self.budi), lihat(self.siti))
        status = dict(lihat(self.rina))
        self.assertEqual(status["rina@email.com"], pay.ST_BELUM)
        self.assertEqual(status["budi@email.com"], pay.ST_MENUNGGU)
        self.assertEqual(status["siti@email.com"], pay.ST_LUNAS)

    def test_31_bukan_anggota(self):
        """Menjalankan pengujian untuk skenario bukan anggota."""
        self.assertIsNone(pay.payment_statuses(self.dewi, self.gid))

    def test_32_terlambat(self):
        """Menjalankan pengujian untuk skenario terlambat."""
        def status_budi(tgl):
            """Menjalankan fungsi status budi."""
            st = pay.payment_statuses(self.budi, self.gid, today_=tgl)
            return [r for r in st["rows"] if r["email"] == "budi@email.com"][0]["status"]
        self.assertEqual(status_budi(date(2026, 12, 5)), pay.ST_BELUM)
        self.assertEqual(status_budi(date(2026, 12, 6)), pay.ST_TERLAMBAT)

    def test_32_lunas_dan_menunggu_tidak_terlambat(self):
        """Menjalankan pengujian untuk skenario lunas dan menunggu tidak terlambat."""
        self.bayar(self.budi)
        rec = self.bayar(self.siti)[2]
        pay.verify_payment(self.rina, self.gid, rec["id"])
        st = pay.payment_statuses(self.rina, self.gid, today_=date(2026, 12, 20))
        s = {r["email"]: r["status"] for r in st["rows"]}
        self.assertEqual(s["budi@email.com"], pay.ST_MENUNGGU)
        self.assertEqual(s["siti@email.com"], pay.ST_LUNAS)
        self.assertEqual(s["rina@email.com"], pay.ST_TERLAMBAT)

    def test_putaran_berikutnya(self):
        """Menjalankan pengujian untuk skenario putaran berikutnya."""
        rec = self.bayar(self.budi)[2]
        pay.verify_payment(self.rina, self.gid, rec["id"])
        rules.complete_round(self.rina, self.gid)
        ok, _, rec2 = self.bayar(self.budi)
        self.assertTrue(ok)
        self.assertEqual(rec2["round_no"], 2)

    # ---- bendahara ----
    def test_ketua_otomatis_bendahara(self):
        """Menjalankan pengujian untuk skenario ketua otomatis bendahara."""
        self.assertTrue(pay.can_verify(self.rina, self.gid))
        self.assertFalse(pay.can_verify(self.budi, self.gid))

    def test_atur_bendahara(self):
        """Menjalankan pengujian untuk skenario atur bendahara."""
        ok, _ = pay.set_treasurer(self.rina, self.gid, self.budi["id"])
        self.assertTrue(ok)
        self.assertTrue(pay.can_verify(self.budi, self.gid))
        self.assertFalse(pay.can_verify(self.rina, self.gid))
        self.assertEqual(groups.get_role(self.budi["id"], self.gid), "bendahara")

    def test_atur_bendahara_hanya_ketua(self):
        """Menjalankan pengujian untuk skenario atur bendahara hanya ketua."""
        ok, _ = pay.set_treasurer(self.budi, self.gid, self.siti["id"])
        self.assertFalse(ok)
        self.assertIn("AKSES_DITOLAK", [l["action"] for l in db.load()["logs"]])

    def test_cabut_bendahara(self):
        """Menjalankan pengujian untuk skenario cabut bendahara."""
        pay.set_treasurer(self.rina, self.gid, self.budi["id"])
        ok, _ = pay.set_treasurer(self.rina, self.gid, self.budi["id"], jadikan=False)
        self.assertTrue(ok)
        self.assertTrue(pay.can_verify(self.rina, self.gid))
        self.assertEqual(groups.get_role(self.budi["id"], self.gid), "anggota")
        self.assertFalse(pay.set_treasurer(self.rina, self.gid, self.rina["id"])[0])

    # ---- pendukung ----
    def test_parse_date(self):
        """Menjalankan pengujian untuk skenario parse date."""
        esok = date(2026, 12, 4)
        for teks in ("4 Desember 2026", "04-12-2026", "4/12/2026", "2026-12-04"):
            self.assertEqual(pay.parse_date(teks), esok, teks)
        for buruk in ("31 Februari 2026", "abc", ""):
            self.assertIsNone(pay.parse_date(buruk), buruk)
        self.assertEqual(pay.format_date("2026-12-04"), "4 Desember 2026")

    def test_riwayat_saya(self):
        """Menjalankan pengujian untuk skenario riwayat saya."""
        rec = self.bayar(self.budi)[2]
        pay.reject_payment(self.rina, self.gid, rec["id"], "salah nominal")
        riwayat = pay.my_payments(self.budi, self.gid)
        self.assertEqual(len(riwayat), 1)
        self.assertEqual(riwayat[0]["reject_reason"], "salah nominal")
        self.assertIsNone(pay.my_payments(self.dewi, self.gid))


if __name__ == "__main__":
    unittest.main()
