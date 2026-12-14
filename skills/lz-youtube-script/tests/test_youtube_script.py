import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import hookscore_id  # noqa: E402
import metrik_id  # noqa: E402
import script_pack  # noqa: E402


class TestHygiene(unittest.TestCase):
    def test_zero_em_en_dashes(self) -> None:
        bad = []
        for p in SKILL_DIR.rglob("*"):
            if p.is_file() and p.suffix in {".md", ".py", ".json"}:
                t = p.read_text(encoding="utf-8")
                if "\u2014" in t or "\u2013" in t:
                    bad.append(str(p.relative_to(SKILL_DIR)))
        self.assertEqual(bad, [], f"Found em/en-dash in: {bad}")

    def test_zero_private_paths(self) -> None:
        bad = []
        forbidden = ("/home/" + "lutfi", "/run/media/" + "lutfi")
        for p in SKILL_DIR.rglob("*"):
            if p.is_file() and p.suffix in {".md", ".py", ".json"}:
                t = p.read_text(encoding="utf-8")
                if any(f in t for f in forbidden):
                    bad.append(str(p.relative_to(SKILL_DIR)))
        self.assertEqual(bad, [], f"Found private path in: {bad}")


class TestStage1Hookscore(unittest.TestCase):
    def test_strong_indonesian_hook_and_flop_contrast(self) -> None:
        winner = "Spreadsheet kamu sering crash di 5.000 baris dan rugi 4 jam? Ini cara pindahnya dalam 15 menit."
        flop = "Halo teman teman, selamat datang di video kali ini, yuk kita bahas hal keren."
        cmp = hookscore_id.compare_winner_vs_flop(winner, flop)
        self.assertGreaterEqual(cmp["winner"]["verdict"], 72)
        self.assertEqual(cmp["winner"]["band"], "STRONG")
        self.assertTrue(cmp["winner"]["within_15s_cap"])
        self.assertTrue(cmp["winner_beats_flop"])
        self.assertLess(cmp["flop"]["verdict"], 55)

    def test_title_confirmation(self) -> None:
        res = hookscore_id.score_hook(
            "Excel kamu mentok 5.000 baris? Lihat cara pindahnya.",
            title_context="Excel Mentok 5.000 Baris? Pindah ke App Ini",
        )
        self.assertTrue(res["confirms_title"])
        self.assertIn("excel", res["title_confirmation_tokens"])


class TestStage3MetrikId(unittest.TestCase):
    def test_rejects_indonesian_ai_slop(self) -> None:
        slop = (
            "Tentu, berikut ini adalah analisis komprehensif di era digital saat ini. "
            "Ini bukan soal kecepatan, melainkan soal transformasi holistik yang mana sangat krusial. "
            "Selain itu, tim melakukan pengukuran performa secara masif. "
            "Namun demikian, Anda harus tahu bahwa ini merupakan langkah fundamental. "
            "Meskipun alat lama lambat, tetapi tim tetap memakainya karena biaya mahal sehingga proses terhambat."
        )
        rep = metrik_id.audit_indonesian_prose(slop, register="spoken-aku-kamu")
        self.assertFalse(rep["passed"])
        rules = {v["rule"] for v in rep["violations"]}
        self.assertIn("penyangkalan_antisipatif", rules)
        self.assertIn("kalke_translationese", rules)
        self.assertIn("kosakata_klise", rules)
        self.assertIn("register_mismatch", rules)

    def test_rejects_em_dash_and_parallel_nominal_list(self) -> None:
        slop = (
            "Sistem ini cepat \u2014 sangat cepat.\n"
            "- Pengukuran data harian\n"
            "- Pengujian skema baru\n"
            "- Pemantauan log server\n"
            "- Peningkatan hasil mingguan\n"
        )
        rep = metrik_id.audit_indonesian_prose(slop, register="spoken-aku-kamu")
        rules = {v["rule"] for v in rep["violations"]}
        self.assertIn("zero_dashes", rules)
        self.assertIn("parallel_nominalized_list", rules)

    def test_passes_clean_spoken_aku_kamu_script(self) -> None:
        clean = (
            "File Excel kamu mentok? "
            "Aku sering lihat tim finance lembur tiap akhir bulan cuma gara-gara satu sheet macet. "
            "Solusinya simpel! "
            "Kita pecah data transaksi yang menumpuk itu menjadi empat tabel terpisah di database ringan supaya setiap query laporan tetap jalan mulus di bawah satu detik tanpa bikin laptop kamu hang. "
            "Coba cek layar sebelah kiri. "
            "Waktu aku tes dua belas ribu baris, ekspor selesai dalam empat detik."
        )
        rep = metrik_id.audit_indonesian_prose(clean, register="spoken-aku-kamu")
        self.assertTrue(rep["passed"], f"Unexpected violations: {rep['violations']}")
        self.assertGreaterEqual(rep["sentence_std_dev"], 6.0)

    def test_cli_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = Path(tmpdir) / "bad.txt"
            bad_file.write_text("Ini bukan soal kode, melainkan soal visi holistik untuk Anda.", encoding="utf-8")
            proc_bad = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "metrik_id.py"), str(bad_file), "--register", "spoken-aku-kamu"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_bad.returncode, 1)


class TestStage2And4ScriptPack(unittest.TestCase):
    def test_beats_validation_and_soft_sell_guard(self) -> None:
        script = "\n".join(
            [
                "[HOOK 0:00-0:15]",
                "[ON SCREEN: Broken sheet]",
                "Sheet kamu macet di lima ribu baris?",
                "[TURN 0:15-0:45]",
                "[PROOF: Benchmark 4s]",
                "Lihat hasil tes empat detik ini.",
                "[STAKES]",
                "Tim rugi tiga jam tiap minggu.",
                "[OPEN LOOP]",
                "Ada tiga jebakan waktu migrasi.",
                "[BEAT 1]",
                "Kita pisah tabel induk dan detail.",
                "[BUT-THEREFORE PIVOT]",
                "Tapi kalau validasi kosong, data tetap kotor.",
                "[RE-HOOK]",
                "Jebakan kedua sering bikin laporan selisih.",
                "[PAYOFF]",
                "Sekarang ekspor jalan otomatis tanpa macet.",
                "[SINGLE CLOSE]",
                "Cek template skema di deskripsi.",
            ]
        )
        res = script_pack.validate_script_beats(script, wpm=155, no_soft_sell=True)
        self.assertTrue(res["passed"], f"Issues: {res['issues']}")
        self.assertGreater(res["spoken_words"], 40)

    def test_chapters_srt_deadair_and_sumber_description(self) -> None:
        chapters = "00:00 Hook & Masalah\n02:00 Batas Sheet Lama\n04:10 Implementasi 4 Tabel\n"
        c_res = script_pack.validate_chapters(chapters, total_duration_s=390)
        self.assertTrue(c_res["passed"])
        self.assertTrue(c_res["within_1_5_to_3_0m_cadence"])

        srt = (
            "1\n00:00:00,000 --> 00:00:02,000\nSheet kamu sering macet?\n\n"
            "2\n00:00:04,500 --> 00:00:06,000\nEh uh anu coba lihat ini.\n"
        )
        d_res = script_pack.detect_srt_deadair(srt, min_gap_s=1.8)
        self.assertEqual(len(d_res["deadair_gaps"]), 1)
        self.assertEqual(len(d_res["filler_hits"]), 1)

        desc = script_pack.build_description_with_sumber(
            "Saya merangkum cara pindah dari spreadsheet ke 4 tabel ringan.",
            chapters,
            ["https://example.com/benchmark-2026"],
        )
        self.assertTrue(desc["passed"])
        self.assertIn("SUMBER:", desc["description"])


if __name__ == "__main__":
    unittest.main()
