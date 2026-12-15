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

    def test_spoken_saya_kalian_pass_and_violations(self) -> None:
        clean = (
            "Spreadsheet kalian sering macet? "
            "Saya sering lihat tim finance lembur tiap akhir bulan cuma gara-gara satu sheet berat. "
            "Solusinya simpel! "
            "Kita pecah data transaksi yang menumpuk itu menjadi empat tabel terpisah di database ringan supaya setiap query laporan tetap jalan mulus di bawah satu detik tanpa bikin laptop kalian hang. "
            "Coba cek layar sebelah kiri. "
            "Waktu saya tes dua belas ribu baris, ekspor selesai dalam empat detik."
        )
        rep_ok = metrik_id.audit_indonesian_prose(clean, register="spoken-saya-kalian")
        self.assertTrue(rep_ok["passed"], f"Unexpected violations: {rep_ok['violations']}")

        leaked = (
            "Saya mau kasih tahu ke kamu kalau aku sering lihat Anda menyebut diri penulis. "
            "Ini bikin pekerjaan kita lambat sekali."
        )
        rep_bad = metrik_id.audit_indonesian_prose(leaked, register="spoken-saya-kalian")
        self.assertFalse(rep_bad["passed"])
        reg_v = [v for v in rep_bad["violations"] if v["rule"] == "register_mismatch"]
        self.assertEqual(len(reg_v), 1)
        found_lower = {w.lower() for w in reg_v[0]["found"]}
        self.assertEqual(found_lower, {"aku", "kamu", "anda", "penulis"})

    def test_spoken_saya_kalian_cli_quotes_and_cues(self) -> None:
        script = '[ON SCREEN: Kamu pilih tab ini] "Aku dulu salah." “Kamu juga?” Saya tunjukkan ke kalian.'
        result = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "metrik_id.py"), "--text", script,
             "--register", "spoken-saya-kalian", "--json"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_staged_openers(self) -> None:
        phrases = [
            "Sebelum kita membuka", "Sekarang kita masuk ke", "Tapi tunggu dulu",
            "Saya mau jujur", "Aku mau jujur", "Nah, ini bagian yang membedakan",
            "Mari kita bahas lebih dalam",
        ]
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                report = metrik_id.audit_indonesian_prose(phrase)
                violation = next(v for v in report["violations"] if v["rule"] == "staged_openers")
                self.assertEqual(violation["samples"], [phrase])
                self.assertFalse(report["passed"])

    def test_numbered_essay_lists(self) -> None:
        for script in (
            "Pertama, lihat selnya. Kedua, ganti rumus. Ketiga, cek hasil.",
            "Keluhan pertama soal harga. Keluhan kedua soal waktu. Keluhan ketiga soal layar.",
            "Satu, buka file, dua, cek isinya, tiga, simpan.",
        ):
            with self.subTest(script=script):
                report = metrik_id.audit_indonesian_prose(script)
                violation = next(v for v in report["violations"] if v["rule"] == "numbered_essay_list")
                self.assertEqual(violation["count"], 1)
                self.assertTrue(violation["samples"][0])

    def test_anaphora_treats_breath_lines_as_one_sentence(self) -> None:
        script = "Kita punya data. Kita\npunya waktu. [PROOF: anggaran asli] KITA punya uang."
        report = metrik_id.audit_indonesian_prose(script)
        violation = next(v for v in report["violations"] if v["rule"] == "anaphora_stacks")
        self.assertEqual(violation["samples"], ["kita punya (3x)"])

    def test_structural_rules_allow_nonsequences(self) -> None:
        for script in (
            "Pertama, pilih satu. Ketiga, pilih dua. Kedua, pilih tiga.",
            "Hari pertama saya beli buku. Bab kedua sulit. Soal ketiga bikin pusing.",
            "Satu, coba lagi. Dua, lihat hasil.",
            "Kita punya data. Kita punya waktu. Cukup! Kita punya uang.",
            "Kita punya data. Kita punya waktu. Kita perlu uang.",
            "[ON SCREEN: tapi tunggu dulu] Lihat sel ini.",
        ):
            with self.subTest(script=script):
                report = metrik_id.audit_indonesian_prose(script)
                rules = {v["rule"] for v in report["violations"]}
                self.assertFalse(rules & {"staged_openers", "numbered_essay_list", "anaphora_stacks"})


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
        self.assertEqual(res["loops_opened"], [])
        self.assertEqual(res["loops_closed"], [])
        self.assertFalse(res["early_macro_close"])

    def test_closed_loops_valid_pass(self) -> None:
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
                "[LOOP-OPEN:MACRO]",
                "Ada dua jebakan waktu migrasi.",
                "[BEAT 1]",
                "[LOOP-OPEN:M1]",
                "Kita pisah tabel induk dan detail.",
                "Ini bikin query laporan jauh lebih ringan.",
                "[LOOP-CLOSE:m1]",
                "[BUT-THEREFORE PIVOT]",
                "Tapi kalau validasi kosong, data tetap kotor.",
                "[RE-HOOK]",
                "[LOOP-OPEN:m2]",
                "Jebakan kedua sering bikin laporan selisih.",
                "Kita pasang constraint unik di kolom kunci.",
                "[LOOP-CLOSE:M2]",
                "[PAYOFF]",
                "[LOOP-CLOSE:macro]",
                "Sekarang ekspor jalan otomatis tanpa macet.",
                "[SINGLE CLOSE]",
                "Cek template skema di deskripsi.",
            ]
        )
        res = script_pack.validate_script_beats(script, wpm=155, no_soft_sell=True)
        self.assertTrue(res["passed"], f"Issues: {res['issues']}")
        self.assertEqual(res["loops_opened"], ["macro", "m1", "m2"])
        self.assertEqual(res["loops_closed"], ["m1", "m2", "macro"])
        self.assertEqual(res["unclosed_loops"], [])
        self.assertEqual(res["orphan_closes"], [])
        self.assertFalse(res["early_macro_close"])

    def test_inline_loop_positions_and_70_percent_boundary(self) -> None:
        lead = "[LOOP-OPEN:MaCrO][ON SCREEN: satu dua tiga] satu dua - tiga empat lima enam "
        close = "[loop-close:MACRO]"
        for middle, tail, early in (("tujuh ", " delapan sembilan sepuluh", False),
                                    ("", " tujuh delapan sembilan sepuluh", True)):
            with self.subTest(early=early):
                script = lead + middle + close + tail
                report = script_pack.validate_closed_loops(script)
                self.assertEqual(report["spoken_words"], 10)
                self.assertEqual(report["early_macro_close"], early)
                self.assertEqual(report["passed"], not early)
                self.assertEqual(script_pack.validate_script_beats(script)["spoken_words"], 10)

    def test_loops_cli_and_empty_macro(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "script.md"
            path.write_text("[LOOP-OPEN:macro][PROOF: dua data][LOOP-CLOSE:macro]", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "script_pack.py"), "--mode", "loops", str(path)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["spoken_words"], 0)
        self.assertTrue(report["early_macro_close"])

    def test_events_on_one_line_preserve_order_and_multiplicity(self) -> None:
        text = "[LOOP-CLOSE:m1][LOOP-OPEN:M1] Mulai. [LOOP-OPEN:m1][LOOP-CLOSE:m1]"
        report = script_pack.validate_closed_loops(text)
        self.assertFalse(report["passed"])
        self.assertEqual(report["unclosed_loops"], ["m1"])
        self.assertEqual(report["orphan_closes"], ["m1"])

    def test_later_macro_payoff_does_not_hide_an_early_close(self) -> None:
        text = "[LOOP-OPEN:macro] Coba. [LOOP-CLOSE:macro][LOOP-OPEN:macro] Lihat angka itu. [LOOP-CLOSE:macro]"
        self.assertTrue(script_pack.validate_closed_loops(text)["early_macro_close"])

    def test_beats_cli_loop_gates(self) -> None:
        beats = (
            "[HOOK]\n[TURN]\n[STAKES]\n[OPEN LOOP]\n[BEAT]\n[BUT-THEREFORE]\n"
            "[RE-HOOK]\n[PAYOFF]\n[SINGLE CLOSE]\n[ON SCREEN: layar]\n[PROOF: demo]\n"
        )
        cases = [
            ("Lihat sel ini.", None, None),
            ("[LOOP-OPEN:M1] Lihat sel ini. [LOOP-CLOSE:m1]", None, None),
            ("[LOOP-OPEN:M1] Lihat sel ini.", "unclosed_loops", ["m1"]),
            ("Lihat sel ini. [LOOP-CLOSE:M1]", "orphan_closes", ["m1"]),
            ("[LOOP-OPEN:macro] Lihat [LOOP-CLOSE:macro] sel ini.", "early_macro_close", True),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "script.md"
            for narration, issue, expected in cases:
                with self.subTest(narration=narration):
                    path.write_text(beats + narration, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(SCRIPTS_DIR / "script_pack.py"), "--mode", "beats", str(path)],
                        capture_output=True, text=True,
                    )
                    report = json.loads(result.stdout)
                    self.assertEqual(result.returncode, 1 if issue else 0, result.stderr)
                    self.assertEqual(report["passed"], issue is None)
                    self.assertEqual(report["spoken_words"], 3)
                    if issue:
                        self.assertEqual(report[issue], expected)
                        self.assertEqual(len(report["issues"]), 1)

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
