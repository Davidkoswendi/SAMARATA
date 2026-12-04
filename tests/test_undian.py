import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _cari_core():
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

from samarata import auth, db, groups, rules  # noqa: E402
from samarata_undian import auction, draws, exchange, payout  # noqa: E402
from samarata_undian import common as c  # noqa: E402


class TestUndian(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Data dasar dibuat sekali (hashing sandi lambat), lalu disalin per tes."""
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
        cls.eko = login("eko@email.com")  # bukan anggota kelompok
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
        cls.base_dir.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "t.json")
        shutil.copyfile(self.base, path)
        os.environ["SAMARATA_DB"] = path

    def tearDown(self):
        self.tmp.cleanup()

    # ---------- helper ----------
    def aksi(self):
        return [l["action"] for l in db.load()["logs"]]

    def grup(self):
        return next(x for x in db.load()["groups"] if x["id"] == self.gid)

    def urutan(self):
        return self.grup()["turn_order"]

    def tetap(self, urut):
        return draws.set_mode(self.rina, self.gid, c.MODE_TETAP,
                              [u["id"] for u in urut])

    def isi_dana(self, rnd, nominal=100000):
        data = db.load()
        for u in self.semua:
            data["payments"].append({
                "id": db.next_id(data, "payments"), "group_id": self.gid,
                "user_id": u["id"], "round_no": rnd, "amount": nominal,
                "expected": 100000, "paid_date": "2026-12-04",
                "method": "Transfer bank", "proof": None, "status": "lunas",
                "kind": "iuran", "fine": 0, "recorded_by": None,
                "created_at": db.now()})
        db.save(data)

    def id_semua(self):
        return [u["id"] for u in self.semua]

    # ================= TC38 =================
    def test_tc38_undian_acak(self):
        ok, pesan, d = draws.run_draw(self.rina, self.gid)
        self.assertTrue(ok, pesan)
        self.assertIn(d["winner_id"], self.id_semua())
        self.assertEqual(len(d["participants"]), 4)
        self.assertEqual(len(db.load()["draws"]), 1)
        self.assertIn("UNDIAN", self.aksi())

    def test_tc38_tidak_ganda_per_putaran(self):
        draws.run_draw(self.rina, self.gid)
        ok, pesan, _ = draws.run_draw(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("sudah dijalankan", pesan)

    def test_tc38_tabungan_ditolak(self):
        ok, pesan, _ = draws.run_draw(self.rina, self.tid)
        self.assertFalse(ok)
        self.assertIn("arisan", pesan)

    # ================= TC39 =================
    def test_tc39_hanya_yang_belum_menang(self):
        menang = []
        for r in range(1, 5):
            ok, _, d = draws.run_draw(self.rina, self.gid)
            self.assertTrue(ok)
            self.assertEqual(len(d["participants"]), 5 - r)
            self.assertTrue(set(menang).isdisjoint(d["participants"]))
            self.assertIn(d["winner_id"], d["participants"])
            self.assertNotIn(d["winner_id"], menang)
            menang.append(d["winner_id"])
            self.isi_dana(r)
            self.assertTrue(payout.record_handover(self.rina, self.gid)[0])
        self.assertEqual(sorted(menang), sorted(self.id_semua()))
        ok, pesan, _ = draws.run_draw(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("sudah pernah menang", pesan)

    # ================= TC40 =================
    def test_tc40_permanen(self):
        d = draws.run_draw(self.rina, self.gid)[2]
        lihat = draws.list_draws(self.budi, self.gid)
        self.assertTrue(lihat[0]["valid"])
        self.assertTrue(lihat[0]["time"])
        self.assertEqual(len(lihat[0]["participant_emails"]), 4)
        for fn in (draws.change_draw, draws.delete_draw):
            ok, pesan = fn(self.rina, self.gid, d["id"])
            self.assertFalse(ok)
            self.assertIn("tidak dapat diubah", pesan)
        self.assertEqual(db.load()["draws"][0]["winner_id"], d["winner_id"])
        self.assertIn("UBAH_UNDIAN_DITOLAK", self.aksi())

    def test_tc40_deteksi_perubahan_data(self):
        d = draws.run_draw(self.rina, self.gid)[2]
        data = db.load()
        lain = next(u for u in self.id_semua() if u != d["winner_id"])
        data["draws"][0]["winner_id"] = lain
        db.save(data)
        self.assertFalse(draws.list_draws(self.budi, self.gid)[0]["valid"])

    # ================= TC41 =================
    def test_tc41_hitung_potongan(self):
        fee = {"type": "nominal", "value": 10000}
        self.assertEqual(payout.compute_payout(fee, 1000000), (10000, 990000))
        persen = {"type": "persentase", "value": 2.0}
        self.assertEqual(payout.compute_payout(persen, 1000000), (20000, 980000))

    def test_tc41_catat_nominal(self):
        draws.run_draw(self.rina, self.gid)
        self.isi_dana(1)
        ok, _, p = payout.preview(self.rina, self.gid)
        self.assertTrue(ok)
        self.assertEqual((p["collected"], p["fee_amount"], p["net"]),
                         (400000, 10000, 390000))
        self.assertEqual((p["paid_count"], p["member_count"]), (4, 4))
        ok, pesan, rec = payout.record_handover(self.rina, self.gid)
        self.assertTrue(ok, pesan)
        self.assertEqual(rec["net"], 390000)
        self.assertEqual(self.grup()["completed_rounds"], 1)
        riwayat = payout.list_handovers(self.siti, self.gid)
        self.assertEqual(len(riwayat), 1)
        self.assertEqual(riwayat[0]["fee_amount"], 10000)
        self.assertTrue({"PENYERAHAN_DANA", "PUTARAN_SELESAI"} <= set(self.aksi()))

    def test_tc41_persentase(self):
        rules.set_admin_fee(self.rina, self.gid, rules.FEE_PERSEN, "2%")
        draws.run_draw(self.rina, self.gid)
        self.isi_dana(1)
        rec = payout.record_handover(self.rina, self.gid)[2]
        self.assertEqual((rec["fee_amount"], rec["net"]), (8000, 392000))

    def test_tc41_validasi(self):
        ok, pesan, _ = payout.record_handover(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("penerima", pesan)
        draws.run_draw(self.rina, self.gid)
        ok, pesan, _ = payout.record_handover(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("dana", pesan)
        self.isi_dana(1)
        ok, pesan, _ = payout.record_handover(self.budi, self.gid)
        self.assertFalse(ok)
        self.assertIn("ketua", pesan)
        self.assertIn("AKSES_DITOLAK", self.aksi())
        self.assertEqual(self.grup().get("completed_rounds", 0), 0)

    def test_tc41_biaya_baru_putaran_berikutnya(self):
        draws.run_draw(self.rina, self.gid)
        self.isi_dana(1)
        r1 = payout.record_handover(self.rina, self.gid)[2]
        rules.set_admin_fee(self.rina, self.gid, rules.FEE_NOMINAL, "Rp15.000")
        draws.run_draw(self.rina, self.gid)
        self.isi_dana(2)
        r2 = payout.record_handover(self.rina, self.gid)[2]
        self.assertEqual(r1["fee_amount"], 10000)
        self.assertEqual(r2["fee_amount"], 15000)
        self.assertEqual(r2["net"], 385000)

    def test_tc41_koreksi_dihitung(self):
        draws.run_draw(self.rina, self.gid)
        self.isi_dana(1)
        data = db.load()
        asli = data["payments"][0]
        data["payments"].append({
            "id": db.next_id(data, "payments"), "group_id": self.gid,
            "user_id": asli["user_id"], "round_no": 1, "amount": 50000,
            "status": "lunas", "kind": "koreksi", "corrects": asli["id"]})
        db.save(data)
        p = payout.preview(self.rina, self.gid)[2]
        self.assertEqual(p["collected"], 350000)

    # ================= TC43 =================
    def test_tc43_urutan_tetap(self):
        ok, _ = self.tetap([self.budi, self.siti, self.rina, self.dewi])
        self.assertTrue(ok)
        o = draws.overview(self.siti, self.gid)
        self.assertEqual([r["no"] for r in o["rows"]], [1, 2, 3, 4])
        self.assertEqual(o["rows"][0]["status"], "giliran sekarang")
        ok, pesan, _ = draws.run_draw(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("urutan tetap", pesan)
        self.isi_dana(1)
        r1 = payout.record_handover(self.rina, self.gid)[2]
        self.assertEqual(r1["recipient_id"], self.budi["id"])
        self.isi_dana(2)
        r2 = payout.record_handover(self.rina, self.gid)[2]
        self.assertEqual(r2["recipient_id"], self.siti["id"])
        self.assertEqual(db.load()["draws"], [])  # tanpa undian

    def test_tc43_validasi_urutan(self):
        self.assertFalse(self.tetap([self.budi, self.siti, self.rina])[0])
        ids = self.id_semua()
        self.assertFalse(draws.set_mode(self.rina, self.gid, c.MODE_TETAP,
                                        [ids[0], ids[0], ids[1], ids[2]])[0])
        self.assertFalse(draws.set_mode(self.rina, self.gid, "acak")[0])
        self.assertFalse(draws.set_mode(self.rina, self.tid, c.MODE_TETAP, [1])[0])

    def test_tc43_terkunci_setelah_berjalan(self):
        self.tetap(self.semua)
        self.isi_dana(1)
        payout.record_handover(self.rina, self.gid)
        ok, pesan = draws.set_mode(self.rina, self.gid, c.MODE_UNDIAN)
        self.assertFalse(ok)
        self.assertIn("tidak dapat diubah", pesan)

    # ================= TC44 =================
    def test_tc44_animasi(self):
        names = ["a", "b", "c"]
        frames = draws.animation_frames(names, "c", steps=10)
        self.assertEqual(len(frames), 11)
        self.assertEqual(frames[-1], "c")
        self.assertTrue(set(frames[:-1]) <= set(names))
        ok, _, d = draws.run_draw(self.rina, self.gid, animated=True)
        self.assertTrue(ok)
        self.assertEqual(d["display"], "animasi")
        hasil = draws.list_draws(self.budi, self.gid)[0]
        self.assertEqual(draws.animation_frames(
            hasil["participant_emails"], hasil["winner_email"])[-1],
            hasil["winner_email"])

    # ================= TC45 =================
    def test_tc45_tukar_disetujui(self):
        self.tetap(self.semua)  # rina1 budi2 siti3 dewi4
        ok, _, s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])
        self.assertTrue(ok)
        self.assertEqual(s["status"], c.SW_B)
        self.assertTrue(exchange.respond_swap(self.dewi, self.gid, s["id"], True)[0])
        ok, _, s2 = exchange.decide_swap(self.rina, self.gid, s["id"], True)
        self.assertTrue(ok)
        self.assertEqual(s2["status"], c.SW_OK)
        self.assertEqual(self.urutan(), [self.rina["id"], self.dewi["id"],
                                         self.siti["id"], self.budi["id"]])
        log = [l for l in db.load()["logs"] if l["action"] == "TUKAR_GILIRAN"][0]
        self.assertEqual(log["actor_id"], self.rina["id"])
        self.assertIn("budi@email.com:4", log["new"])
        riwayat = exchange.list_swaps(self.siti, self.gid)
        self.assertEqual(riwayat[0]["status"], c.SW_OK)

    def test_tc45_urutan_persetujuan(self):
        self.tetap(self.semua)
        s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])[2]
        ok, _, _ = exchange.decide_swap(self.rina, self.gid, s["id"], True)
        self.assertFalse(ok)  # B belum setuju
        ok, pesan, _ = exchange.respond_swap(self.siti, self.gid, s["id"], True)
        self.assertFalse(ok)  # bukan anggota tujuan
        self.assertIn("AKSES_DITOLAK", self.aksi())
        exchange.respond_swap(self.dewi, self.gid, s["id"], True)
        ok, pesan, _ = exchange.decide_swap(self.budi, self.gid, s["id"], True)
        self.assertFalse(ok)  # bukan ketua
        self.assertIn("ketua", pesan)
        self.assertEqual(self.urutan(), self.id_semua())  # belum berubah

    def test_tc45_batasan(self):
        ok, pesan, _ = exchange.request_swap(self.budi, self.gid, self.dewi["id"])
        self.assertFalse(ok)  # mode undian
        self.assertIn("urutan tetap", pesan)
        self.tetap(self.semua)
        self.assertFalse(exchange.request_swap(self.budi, self.gid, self.budi["id"])[0])
        self.assertFalse(exchange.request_swap(self.budi, self.gid, self.eko["id"])[0])
        self.assertTrue(exchange.request_swap(self.budi, self.gid, self.dewi["id"])[0])
        ok, pesan, _ = exchange.request_swap(self.siti, self.gid, self.dewi["id"])
        self.assertFalse(ok)
        self.assertIn("menunggu", pesan)

    def test_tc45_giliran_berjalan_tidak_bisa_ditukar(self):
        self.tetap(self.semua)
        self.isi_dana(1)
        payout.record_handover(self.rina, self.gid)  # putaran 1 selesai
        ok, pesan, _ = exchange.request_swap(self.rina, self.gid, self.budi["id"])
        self.assertFalse(ok)
        self.assertIn("sudah berjalan", pesan)

    # ================= TC46 =================
    def test_tc46_ditolak_ketua(self):
        self.tetap(self.semua)
        s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])[2]
        exchange.respond_swap(self.dewi, self.gid, s["id"], True)
        ok, _, s2 = exchange.decide_swap(self.rina, self.gid, s["id"], False,
                                         "belum disepakati")
        self.assertTrue(ok)
        self.assertEqual(s2["status"], c.SW_NO)
        self.assertEqual(self.urutan(), self.id_semua())
        self.assertIn("TOLAK_TUKAR_GILIRAN", self.aksi())
        self.assertEqual(exchange.list_swaps(self.siti, self.gid)[0]["note"],
                         "belum disepakati")

    def test_tc46_ditolak_anggota_tujuan(self):
        self.tetap(self.semua)
        s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])[2]
        ok, _, s2 = exchange.respond_swap(self.dewi, self.gid, s["id"], False)
        self.assertTrue(ok)
        self.assertEqual(s2["status"], c.SW_NO)
        self.assertEqual(self.urutan(), self.id_semua())
        self.assertFalse(exchange.decide_swap(self.rina, self.gid, s["id"], True)[0])

    # ================= TC47 =================
    def test_tc47_lelang(self):
        self.tetap(self.semua)
        ok, _, a = auction.open_auction(self.rina, self.gid, "2")
        self.assertTrue(ok)
        self.assertEqual(a["holder_id"], self.budi["id"])
        self.assertTrue(auction.place_bid(self.siti, self.gid, a["id"], "Rp50.000")[0])
        self.assertTrue(auction.place_bid(self.dewi, self.gid, a["id"], "Rp60.000")[0])
        lihat = auction.list_auctions(self.budi, self.gid)[0]
        self.assertEqual([b["amount_text"] for b in lihat["bids"]],
                         ["Rp50.000", "Rp60.000"])
        self.assertEqual(lihat["status"], c.AU_BUKA)
        ok, pesan, _ = auction.open_auction(self.rina, self.gid, "3")
        self.assertFalse(ok)  # hanya satu lelang terbuka
        self.assertIn("TAWAR_LELANG", self.aksi())

    def test_tc47_validasi_penawaran(self):
        self.tetap(self.semua)
        a = auction.open_auction(self.rina, self.gid, "2")[2]
        auction.place_bid(self.siti, self.gid, a["id"], "Rp50.000")
        ok, pesan, _ = auction.place_bid(self.dewi, self.gid, a["id"], "Rp40.000")
        self.assertFalse(ok)
        self.assertIn("lebih tinggi", pesan)
        self.assertFalse(auction.place_bid(self.dewi, self.gid, a["id"], "Rp50.000")[0])
        self.assertFalse(auction.place_bid(self.dewi, self.gid, a["id"], "abc")[0])
        self.assertFalse(auction.place_bid(self.budi, self.gid, a["id"], "Rp90.000")[0])
        self.assertFalse(auction.place_bid(self.eko, self.gid, a["id"], "Rp90.000")[0])
        self.assertFalse(auction.open_auction(self.rina, self.gid, "9")[0])

    # ================= TC48 =================
    def test_tc48_hasil_permanen(self):
        self.tetap(self.semua)
        a = auction.open_auction(self.rina, self.gid, "2")[2]
        auction.place_bid(self.siti, self.gid, a["id"], "Rp50.000")
        auction.place_bid(self.dewi, self.gid, a["id"], "Rp60.000")
        ok, _, a2 = auction.close_auction(self.rina, self.gid, a["id"])
        self.assertTrue(ok)
        self.assertEqual(a2["status"], c.AU_TETAP)
        self.assertEqual(self.urutan(), [self.rina["id"], self.dewi["id"],
                                         self.siti["id"], self.budi["id"]])
        hasil = auction.list_auctions(self.siti, self.gid)[0]
        self.assertEqual(hasil["winner_email"], "dewi@email.com")
        self.assertEqual(hasil["winning_text"], "Rp60.000")
        self.assertTrue(hasil["valid"])
        ok, pesan = auction.change_auction_result(self.rina, self.gid, a["id"])
        self.assertFalse(ok)
        self.assertIn("tidak dapat diubah", pesan)
        self.assertFalse(auction.place_bid(self.siti, self.gid, a["id"], "Rp90.000")[0])
        self.assertFalse(auction.close_auction(self.rina, self.gid, a["id"])[0])
        self.assertIn("LELANG_DITETAPKAN", self.aksi())
        self.assertIn("UBAH_LELANG_DITOLAK", self.aksi())
        data = db.load()  # tampering berkas terdeteksi
        data["auctions"][0]["result"]["winner_id"] = self.siti["id"]
        db.save(data)
        self.assertFalse(auction.list_auctions(self.siti, self.gid)[0]["valid"])

    def test_tc48_tanpa_penawaran(self):
        self.tetap(self.semua)
        a = auction.open_auction(self.rina, self.gid, "3")[2]
        ok, _, a2 = auction.close_auction(self.rina, self.gid, a["id"])
        self.assertTrue(ok)
        self.assertEqual(a2["status"], c.AU_KOSONG)
        self.assertEqual(self.urutan(), self.id_semua())

    # ================= TC49 =================
    def test_tc49_anggota_biasa(self):
        ok, pesan, _ = draws.run_draw(self.budi, self.gid)
        self.assertFalse(ok)
        self.assertIn("ketua", pesan)
        self.assertFalse(draws.set_mode(self.budi, self.gid, c.MODE_UNDIAN)[0])
        self.assertEqual(db.load()["draws"], [])
        self.tetap(self.semua)
        self.assertFalse(auction.open_auction(self.budi, self.gid, "2")[0])
        a = auction.open_auction(self.rina, self.gid, "2")[2]
        self.assertFalse(auction.close_auction(self.budi, self.gid, a["id"])[0])
        self.assertFalse(auction.cancel_auction(self.budi, self.gid, a["id"])[0])
        self.assertIn("AKSES_DITOLAK", self.aksi())
        self.assertEqual(db.load()["auctions"][0]["status"], c.AU_BUKA)

    # ================= tambahan =================
    def test_penyerahan_diblokir_saat_lelang(self):
        self.tetap(self.semua)
        a = auction.open_auction(self.rina, self.gid, "2")[2]
        self.isi_dana(1)
        ok, pesan, _ = payout.record_handover(self.rina, self.gid)
        self.assertFalse(ok)
        self.assertIn("lelang", pesan)
        self.assertTrue(auction.cancel_auction(self.rina, self.gid, a["id"])[0])
        ok, _, rec = payout.record_handover(self.rina, self.gid)
        self.assertTrue(ok)
        self.assertEqual(rec["recipient_id"], self.rina["id"])

    def test_batalkan_pertukaran_dan_lelang(self):
        self.tetap(self.semua)
        s = exchange.request_swap(self.budi, self.gid, self.dewi["id"])[2]
        self.assertFalse(exchange.cancel_swap(self.siti, self.gid, s["id"])[0])
        self.assertTrue(exchange.cancel_swap(self.budi, self.gid, s["id"])[0])
        self.assertEqual(exchange.list_swaps(self.rina, self.gid)[0]["status"],
                         c.SW_BATAL)
        a = auction.open_auction(self.rina, self.gid, "2")[2]
        self.assertTrue(auction.cancel_auction(self.rina, self.gid, a["id"])[0])
        self.assertEqual(auction.list_auctions(self.rina, self.gid)[0]["status"],
                         c.AU_BATAL)
        self.assertTrue(auction.open_auction(self.rina, self.gid, "2")[0])


if __name__ == "__main__":
    unittest.main()