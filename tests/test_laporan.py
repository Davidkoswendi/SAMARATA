import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from samarata import auth, db, groups, rules  # noqa: E402
from samarata_iuran import payments as pay  # noqa: E402
from samarata_iuran import savings  # noqa: E402
from samarata_laporan import (activity, dashboard, history, notify,  # noqa: E402
                              report)
from samarata_undian import auction, draws, exchange, payout  # noqa: E402

try:
    import openpyxl
    import reportlab  # noqa: F401
    ADA_LIB = True
except ImportError:
    ADA_LIB = False


class TestLaporan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Menjalankan fungsi setUpClass."""
        cls.base_dir = tempfile.TemporaryDirectory()
        cls.base = os.path.join(cls.base_dir.name, "base.json")
        os.environ["SAMARATA_DB"] = cls.base
        for hp, em in (("081234567890", "rina@email.com"),
                       ("081298765432", "budi@email.com"),
                       ("081211112222", "siti@email.com"),
                       ("081233334444", "dewi@email.com"),
                       ("081255556666", "eko@email.com")):
            auth.register(hp, em, "Samarata#123")
        login = lambda em: auth.login(em, "Samarata#123")[2]
        cls.rina, cls.budi = login("rina@email.com"), login("budi@email.com")
        cls.siti, cls.dewi = login("siti@email.com"), login("dewi@email.com")
        cls.eko = login("eko@email.com")  # bukan anggota
        cls.semua = [cls.rina, cls.budi, cls.siti, cls.dewi]
        cls.gid = groups.create_group(cls.rina, "Arisan Keluarga",
                                      "Arisan Keluarga")[2]["id"]
        rules.set_rules(cls.rina, cls.gid, "Rp100.000", rules.FEE_NOMINAL,
                        "Rp10.000", "Bulanan", "5", "10")
        kode = groups.invite_by_code(cls.rina, cls.gid)[2]
        for u in (cls.budi, cls.siti, cls.dewi):
            groups.join(u, kode)
        cls.tid = groups.create_group(cls.rina, "Dana Liburan",
                                      "Dana Liburan")[2]["id"]

    @classmethod
    def tearDownClass(cls):
        """Menjalankan fungsi tearDownClass."""
        cls.base_dir.cleanup()

    def setUp(self):
        """Menjalankan fungsi setUp."""
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "t.json")
        shutil.copyfile(self.base, path)
        os.environ["SAMARATA_DB"] = path
        os.environ.pop("SAMARATA_TODAY", None)

    def tearDown(self):
        """Menjalankan fungsi tearDown."""
        self.tmp.cleanup()

    # ---------- helper ----------
    def ids(self):
        """Menjalankan fungsi ids."""
        return [u["id"] for u in self.semua]

    def konfirmasi(self, user):
        """Menjalankan fungsi konfirmasi."""
        return pay.confirm_payment(user, self.gid, "Rp100.000",
                                   "4 Desember 2026", "Transfer bank")[2]

    def lunas(self, user):
        """Menjalankan fungsi lunas."""
        rec = self.konfirmasi(user)
        pay.verify_payment(self.rina, self.gid, rec["id"])
        return rec

    def notif(self, user, kind):
        """Menjalankan fungsi notif."""
        return [n for n in notify.inbox(user) if n["kind"] == kind]

    def isi_dana(self, rnd):
        """Menjalankan fungsi isi dana."""
        data = db.load()
        for u in self.semua:
            data["payments"].append({
                "id": db.next_id(data, "payments"), "group_id": self.gid,
                "user_id": u["id"], "round_no": rnd, "amount": 100000,
                "expected": 100000, "paid_date": "2026-12-04",
                "method": "Transfer bank", "proof": None, "status": "lunas",
                "kind": "iuran", "fine": 0, "recorded_by": None,
                "created_at": db.now()})
        db.save(data)

    # =================  -  =================
    def test_53_pembayaran_masuk_ke_bendahara(self):
        """Menjalankan pengujian untuk skenario pembayaran masuk ke bendahara."""
        self.konfirmasi(self.budi)
        self.assertEqual(len(notify.sync_events()), 1)
        n = self.notif(self.rina, notify.K_MASUK)
        self.assertEqual(len(n), 1)
        self.assertIn("budi@email.com", n[0]["message"])
        self.assertEqual(self.notif(self.budi, notify.K_MASUK), [])
        self.assertEqual(len(notify.sync_events()), 0)  # tidak dobel

    def test_53_ke_bendahara_yang_ditunjuk(self):
        """Menjalankan pengujian untuk skenario ke bendahara yang ditunjuk."""
        pay.set_treasurer(self.rina, self.gid, self.siti["id"])
        self.konfirmasi(self.budi)
        notify.sync_events()
        self.assertEqual(len(self.notif(self.siti, notify.K_MASUK)), 1)
        self.assertEqual(self.notif(self.rina, notify.K_MASUK), [])

    def test_54_pembayaran_diverifikasi(self):
        """Menjalankan pengujian untuk skenario pembayaran diverifikasi."""
        self.lunas(self.budi)
        notify.sync_events()
        n = self.notif(self.budi, notify.K_VERIF)
        self.assertEqual(len(n), 1)
        self.assertIn("diverifikasi", n[0]["message"])
        self.assertEqual(self.notif(self.siti, notify.K_VERIF), [])

    def test_54_pembayaran_ditolak(self):
        """Menjalankan pengujian untuk skenario pembayaran ditolak."""
        rec = self.konfirmasi(self.budi)
        pay.reject_payment(self.rina, self.gid, rec["id"], "bukti buram")
        notify.sync_events()
        n = self.notif(self.budi, notify.K_TOLAK)
        self.assertIn("bukti buram", n[0]["message"])

    def test_55_undian_selesai(self):
        """Menjalankan pengujian untuk skenario undian selesai."""
        rec = draws.run_draw(self.rina, self.gid)[2]
        winner = next(u for u in self.semua if u["id"] == rec["winner_id"])
        notify.sync_events()
        for u in self.semua:
            n = self.notif(u, notify.K_UNDIAN)
            self.assertEqual(len(n), 1)
            self.assertIn(winner["email"], n[0]["message"])
            self.assertIn("Giliran berikutnya", n[0]["message"])
        self.assertEqual(self.notif(self.eko, notify.K_UNDIAN), [])

    def test_55_penyerahan_dana_urutan_tetap(self):
        """Menjalankan pengujian untuk skenario penyerahan dana urutan tetap."""
        draws.set_mode(self.rina, self.gid, "urutan_tetap", self.ids())
        self.isi_dana(1)
        self.assertTrue(payout.record_handover(self.rina, self.gid)[0])
        notify.sync_events()
        n = self.notif(self.budi, notify.K_SERAH)[0]["message"]
        self.assertIn("budi@email.com (putaran 2)", n)

    # ================= kegagalan WhatsApp =================
    def test_whatsapp_gagal_dicoba_ulang_lalu_dalam_aplikasi(self):
        """Menjalankan pengujian untuk skenario whatsapp gagal dicoba ulang lalu dalam aplikasi."""
        data = db.load()
        with mock.patch.object(notify, "whatsapp_send", return_value=False) as m:
            n = notify.deliver(data, self.budi["id"], self.gid, notify.K_MASUK, "tes", "k1")
        db.save(data)
        self.assertEqual(m.call_count, 3)
        self.assertEqual(n["status"], "gagal")
        self.assertTrue(n["in_app"])
        self.assertTrue(notify.inbox(self.budi)[0]["in_app"])

    def test_whatsapp_berhasil_percobaan_kedua(self):
        """Menjalankan pengujian untuk skenario whatsapp berhasil percobaan kedua."""
        data = db.load()
        with mock.patch.object(notify, "whatsapp_send", side_effect=[False, True]):
            n = notify.deliver(data, self.budi["id"], self.gid, notify.K_MASUK, "tes", "k2")
        self.assertEqual((n["status"], n["attempts"], n["in_app"]), ("terkirim", 2, False))

    def test_kunci_sama_tidak_dikirim_dua_kali(self):
        """Menjalankan pengujian untuk skenario kunci sama tidak dikirim dua kali."""
        data = db.load()
        self.assertIsNotNone(notify.deliver(data, self.budi["id"], self.gid, "x", "a", "k"))
        self.assertIsNone(notify.deliver(data, self.budi["id"], self.gid, "x", "a", "k"))

    def test_kotak_masuk(self):
        """Menjalankan pengujian untuk skenario kotak masuk."""
        groups.invite_by_phone(self.rina, self.gid, "081255556666")  # undangan Push 2
        self.assertEqual(len(notify.inbox(self.eko)), 1)
        self.konfirmasi(self.budi)
        notify.sync_events()
        self.assertEqual(notify.unread_count(self.rina), 1)
        notify.mark_all_read(self.rina)
        self.assertEqual(notify.unread_count(self.rina), 0)
        self.assertEqual(notify.inbox(self.siti), [])

    # =================  -  =================
    def test_56_beranda_tanpa_info_keuangan(self):
        """Menjalankan pengujian untuk skenario beranda tanpa info keuangan."""
        for item in groups.my_groups(self.budi):
            self.assertEqual(set(item), {"group", "role"})

    def test_57_dasbor_isi(self):
        """Menjalankan pengujian untuk skenario dasbor isi."""
        d = dashboard.build(self.budi, self.gid)
        for k in ("collected", "lunas", "belum_bayar", "next_turn", "chart"):
            self.assertIn(k, d)
        self.assertEqual((d["collected"], d["lunas"], d["belum_bayar"]), (0, 0, 4))
        self.assertEqual(d["next_turn"], "Belum diundi")
        self.assertIsNone(dashboard.build(self.eko, self.gid))

    def test_57_giliran_berikutnya_urutan_tetap(self):
        """Menjalankan pengujian untuk skenario giliran berikutnya urutan tetap."""
        draws.set_mode(self.rina, self.gid, "urutan_tetap", self.ids())
        self.assertIn("rina@email.com", dashboard.build(self.budi, self.gid)["next_turn"])

    def test_58_dasbor_berubah_setelah_verifikasi(self):
        """Menjalankan pengujian untuk skenario dasbor berubah setelah verifikasi."""
        sebelum = dashboard.fingerprint(dashboard.build(self.budi, self.gid))
        self.lunas(self.siti)
        d = dashboard.build(self.budi, self.gid)
        self.assertNotEqual(sebelum, dashboard.fingerprint(d))
        self.assertEqual((d["collected"], d["lunas"], d["belum_bayar"]), (100000, 1, 3))
        self.assertEqual(dashboard.fingerprint(d),
                         dashboard.fingerprint(dashboard.build(self.budi, self.gid)))

    def test_59_grafik(self):
        """Menjalankan pengujian untuk skenario grafik."""
        self.lunas(self.budi)
        self.konfirmasi(self.siti)
        d = dashboard.build(self.rina, self.gid)
        self.assertEqual(d["chart"], [("Lunas", 1), ("Menunggu verifikasi", 1),
                                      ("Belum bayar", 2)])
        self.assertEqual(sum(v for _, v in d["chart"]), d["members"])

    def test_dasbor_tabungan(self):
        """Menjalankan pengujian untuk skenario dasbor tabungan."""
        savings.set_target(self.rina, self.tid, "Rp5.000.000")
        savings.deposit(self.rina, self.tid, self.rina["id"], "Rp500.000", "4 Desember 2026")
        d = dashboard.build(self.rina, self.tid)
        self.assertEqual((d["balance"], d["percent"]), (500000, 10.0))
        self.assertEqual(d["chart"], [("Terkumpul", 500000), ("Sisa target", 4500000)])

    
    def siapkan_riwayat(self):
        """Menjalankan fungsi siapkan riwayat."""
        draws.set_mode(self.rina, self.gid, "urutan_tetap", self.ids())
        self.isi_dana(1)
        self.assertTrue(payout.record_handover(self.rina, self.gid)[0])
        s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])[2]
        exchange.respond_swap(self.dewi, self.gid, s["id"], True)
        self.assertTrue(exchange.decide_swap(self.rina, self.gid, s["id"], True)[0])
        a = auction.open_auction(self.rina, self.gid, "3")[2]
        self.assertTrue(auction.place_bid(self.dewi, self.gid, a["id"], "Rp50.000")[0])

    def test_60_riwayat_lengkap(self):
        """Menjalankan pengujian untuk skenario riwayat lengkap."""
        self.siapkan_riwayat()
        ok, _, rows = history.list_history(self.siti, self.gid)
        self.assertTrue(ok)
        jenis = {r["type"] for r in rows}
        self.assertTrue({"iuran", "penyerahan dana",
                         "tukar giliran", "lelang"} <= jenis)
        self.assertNotIn("biaya administrasi", jenis)

    def test_60_filter(self):
        """Menjalankan pengujian untuk skenario filter."""
        self.siapkan_riwayat()
        h = lambda **k: history.list_history(self.budi, self.gid, **k)
        rows = h(jenis="iuran")[2]
        self.assertEqual(len(rows), 4)
        rows = h(member="siti")[2]
        self.assertTrue(rows and all("siti" in r["member"] for r in rows))
        self.assertEqual(len(h(jenis="iuran", start="4 Desember 2026",
                               end="4 Desember 2026")[2]), 4)
        self.assertEqual(h(jenis="iuran", start="5 Desember 2026")[2], [])
        self.assertEqual(h(jenis="iuran", end="3 Desember 2026")[2], [])
        self.assertFalse(h(start="xx")[0])
        self.assertFalse(history.list_history(self.eko, self.gid)[0])

    
    def test_61_log_siapa_apa_kapan(self):
        """Menjalankan pengujian untuk skenario log siapa apa kapan."""
        rules.set_rules(self.rina, self.gid, "Rp120.000", rules.FEE_NOMINAL,
                        "Rp10.000", "Bulanan", "5", "10")
        rows = activity.list_logs(self.budi, self.gid)
        r = [x for x in rows if x["action"] == "ATUR_KELOMPOK" and x["old"] == "Rp100.000"][0]
        self.assertEqual((r["actor"], r["new"]), ("rina@email.com", "Rp120.000"))
        self.assertTrue(r["time"])
        self.assertEqual(r["label"], "Mengubah aturan kelompok")
        self.assertIsNone(activity.list_logs(self.eko, self.gid))

    def test_61_log_hanya_kelompok_sendiri(self):
        """Menjalankan pengujian untuk skenario log hanya kelompok sendiri."""
        g2 = groups.create_group(self.siti, "Arisan B", "Arisan Keluarga")[2]["id"]
        rules.set_rules(self.siti, g2, "Rp50.000", rules.FEE_NOMINAL, "Rp1.000",
                        "Bulanan", "5", "5")
        rows = activity.list_logs(self.budi, self.gid)
        teks = " ".join(r["detail"] for r in rows)
        self.assertNotIn("Arisan B", teks)
        self.assertNotIn("Dana Liburan", teks)
        self.assertNotIn("LOGIN", {r["action"] for r in rows})
        self.assertIn("Arisan B", " ".join(r["detail"] for r in activity.list_logs(self.siti, g2)))

    def test_61_log_pembayaran_dan_akses_ditolak(self):
        """Menjalankan pengujian untuk skenario log pembayaran dan akses ditolak."""
        rec = self.konfirmasi(self.budi)
        pay.verify_payment(self.rina, self.gid, rec["id"])
        pay.verify_payment(self.siti, self.gid, rec["id"])  # ditolak
        aksi = {r["action"] for r in activity.list_logs(self.dewi, self.gid)}
        self.assertTrue({"VERIFIKASI_PEMBAYARAN", "KONFIRMASI_PEMBAYARAN",
                         "AKSES_DITOLAK"} <= aksi)

    # =================  -  =================
    def test_62_laporan_sama_untuk_semua(self):
        """Menjalankan pengujian untuk skenario laporan sama untuk semua."""
        self.lunas(self.budi)
        a = report.build_report(self.rina, self.gid)
        self.assertEqual(a, report.build_report(self.budi, self.gid))
        self.assertEqual(a, report.build_report(self.dewi, self.gid))
        self.assertIn("Riwayat Transaksi", [t["title"] for t in a["tables"]])
        self.assertIsNone(report.build_report(self.eko, self.gid))



if __name__ == "__main__":
    unittest.main()
