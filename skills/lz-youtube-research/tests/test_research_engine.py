import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import research_engine as re_eng  # noqa: E402
import package_linter as pkg_eng  # noqa: E402


class TestSanitizationAndHygiene(unittest.TestCase):
    def test_zero_em_en_dashes_in_skill_files(self) -> None:
        bad = []
        for path in SKILL_DIR.rglob("*"):
            if path.is_file() and path.suffix in {".md", ".py", ".json", ".html", ".css"}:
                txt = path.read_text(encoding="utf-8")
                if "\u2014" in txt or "\u2013" in txt:
                    bad.append(str(path.relative_to(SKILL_DIR)))
        self.assertEqual(bad, [], f"Found em-dash or en-dash in: {bad}")

    def test_zero_private_paths_in_skill_files(self) -> None:
        bad = []
        forbidden = ("/home/" + "lutfi", "/run/media/" + "lutfi")
        for path in SKILL_DIR.rglob("*"):
            if path.is_file() and path.suffix in {".md", ".py", ".json", ".html", ".css"}:
                txt = path.read_text(encoding="utf-8")
                if any(f in txt for f in forbidden):
                    bad.append(str(path.relative_to(SKILL_DIR)))
        self.assertEqual(bad, [], f"Found private workstation path in: {bad}")

    def test_sanitize_dashes(self) -> None:
        self.assertEqual(re_eng.sanitize_dashes("A \u2014 B \u2013 C"), "A - B - C")


class TestEngine1Autocomplete(unittest.TestCase):
    def test_classify_l1_to_l4_and_intent(self) -> None:
        l4 = re_eng.classify_autocomplete_intent("cara membuat invoice otomatis untuk bisnis umkm", pool="indonesia")
        self.assertEqual(l4["intent"], "SEARCH")
        self.assertEqual(l4["audience_layer"], "L4_OWNER_OPS")

        browse = re_eng.classify_autocomplete_intent("stop using spreadsheets for architecture", pool="global")
        self.assertEqual(browse["intent"], "BROWSE")
        self.assertEqual(browse["audience_layer"], "L3_DECISION_LEAD")


class TestEngine2WatchlistFlopAndBreakout(unittest.TestCase):
    def test_median_flop_and_baseline_breakout(self) -> None:
        now_ts = 1_765_000_000.0
        day = 86400.0
        entries = [
            {"id": "v1", "title": "Old 1", "view_count": 2000, "timestamp": now_ts - 120 * day, "duration": 1000},
            {"id": "v2", "title": "Old 2", "view_count": 2200, "timestamp": now_ts - 100 * day, "duration": 1000},
            {"id": "v3", "title": "Old 3", "view_count": 1800, "timestamp": now_ts - 80 * day, "duration": 1000},
            {"id": "v4", "title": "Dead Flop", "view_count": 400, "timestamp": now_ts - 60 * day, "duration": 700},
            {"id": "v5", "title": "Massive Breakout", "view_count": 25000, "timestamp": now_ts - 20 * day, "duration": 1800},
            {"id": "v6", "title": "Post 1", "view_count": 6000, "timestamp": now_ts - 10 * day, "duration": 1800},
            {"id": "v7", "title": "Post 2", "view_count": 8000, "timestamp": now_ts - 5 * day, "duration": 1800},
            {"id": "v_up", "title": "Upcoming", "view_count": 0, "live_status": "is_upcoming", "timestamp": now_ts + day},
        ]
        ch = {"id": "c1", "name": "TestCh", "url": "https://www.youtube.com/@TestCh", "pool": "global", "tier": "ai_native_se"}
        res = re_eng.analyze_channel_videos(ch, entries, max_stale_days=45, now_ts=now_ts)

        self.assertEqual(res["status"], "active")
        self.assertEqual(res["sample_count"], 7)
        self.assertEqual(res["median_views"], 2200)
        self.assertGreaterEqual(res["flop_count"], 1)
        self.assertGreaterEqual(res["breakout_count"], 1)

        by_id = {v["id"]: v for v in res["videos"]}
        self.assertTrue(by_id["v4"]["is_flop"])
        self.assertTrue(by_id["v5"]["is_baseline_breakout"])
        self.assertEqual(by_id["v5"]["prior_median"], 1900)
        self.assertEqual(by_id["v5"]["post_breakout_median"], 7000)
        self.assertAlmostEqual(by_id["v5"]["baseline_shift_ratio"], 3.68, places=2)
        self.assertIn("1,900 -> 25,000", by_id["v5"]["before_vs_breakout"])

    def test_stale_channel_detection(self) -> None:
        now_ts = 1_765_000_000.0
        day = 86400.0
        entries = [
            {"id": f"v{i}", "title": f"Vid {i}", "view_count": 3000, "timestamp": now_ts - (60 + i) * day}
            for i in range(4)
        ]
        ch = {"id": "c2", "name": "StaleCh", "url": "https://www.youtube.com/@StaleCh"}
        res = re_eng.analyze_channel_videos(ch, entries, max_stale_days=45, now_ts=now_ts)
        self.assertEqual(res["status"], "stale")
        self.assertGreater(res["days_since_last_upload"], 45.0)


class TestEngine3CohortAndNicheMatrix(unittest.TestCase):
    def test_cohort_failure_floor_math(self) -> None:
        videos = [
            {"views": 1200, "duration_s": 500, "multiple": 0.4, "velocity_per_day": 20},
            {"views": 3000, "duration_s": 600, "multiple": 0.8, "velocity_per_day": 50},
            {"views": 18000, "duration_s": 1200, "multiple": 3.0, "velocity_per_day": 400},
            {"views": 22000, "duration_s": 1800, "multiple": 4.2, "velocity_per_day": 600},
            {"views": 45000, "duration_s": 2100, "multiple": 5.5, "velocity_per_day": 900},
            {"views": 2000, "duration_s": 3200, "multiple": 0.5, "velocity_per_day": 30},
        ]
        matrix = re_eng.compute_cohort_failure_floor(videos)
        self.assertEqual(matrix["total_videos"], 6)
        self.assertEqual(matrix["recommended_bracket"], "25-45m")
        by_b = {c["bracket"]: c for c in matrix["cohorts"]}
        self.assertEqual(by_b["<15m"]["pct_under_5k"], 100.0)
        self.assertEqual(by_b["25-45m"]["pct_under_5k"], 0.0)
        self.assertEqual(by_b["25-45m"]["median_views"], 33500)

        niche = re_eng.build_niche_bending_matrix("AI Workflow", videos, matrix)
        self.assertEqual(len(niche["lenses"]), 5)
        self.assertEqual(len(niche["niche_bending_plays"]), 3)


class TestEngine4RecursiveParser(unittest.TestCase):
    def test_extract_suggested_lockup_and_compact(self) -> None:
        payload = {
            "contents": {
                "twoColumnWatchNextResults": {
                    "secondaryResults": {
                        "secondaryResults": {
                            "results": [
                                {
                                    "lockupViewModel": {
                                        "contentId": "abc123",
                                        "metadata": {
                                            "lockupMetadataViewModel": {
                                                "title": {"content": "Claude Code MCP Architecture"},
                                                "metadata": {
                                                    "contentMetadataViewModel": {
                                                        "metadataRows": [
                                                            {"metadataParts": [{"text": {"content": "BuilderLab"}}]},
                                                            {"metadataParts": [{"text": {"content": "12K"}}, {"text": {"content": "3 days ago"}}]},
                                                        ]
                                                    }
                                                },
                                            }
                                        },
                                    }
                                },
                                {
                                    "compactVideoRenderer": {
                                        "videoId": "xyz789",
                                        "title": {"simpleText": "n8n Excel Replacement"},
                                        "longBylineText": {"runs": [{"text": "OpsChannel"}]},
                                        "viewCountText": {"simpleText": "8.5K views"},
                                        "publishedTimeText": {"simpleText": "1 week ago"},
                                    }
                                },
                            ]
                        }
                    }
                }
            }
        }
        fake_html = f"<html><script>var ytInitialData = {json.dumps(payload)};</script></html>"
        items = re_eng.extract_suggested_from_html(fake_html, "seed1", 1)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["id"], "abc123")
        self.assertEqual(items[0]["views"], 12000)
        self.assertEqual(items[1]["id"], "xyz789")
        self.assertEqual(items[1]["views"], 8500)


class TestEngine5SixBucketVoc(unittest.TestCase):
    def test_six_bucket_like_weighted_classification(self) -> None:
        comments = [
            {"author": "Owner", "text": "Thanks for watching!", "like_count": 50},
            {"author": "U1", "text": "Bisa bikinin aplikasi custom untuk perusahaan kami? Berapa biaya jasa?", "like_count": 20},
            {"author": "U2", "text": "Takut data kantor masuk AI, bagaimana privasi dan keamanannya?", "like_count": 15},
            {"author": "U3", "text": "Kami masih pakai excel manual copy paste dan mentok 5000 baris.", "like_count": 10},
            {"author": "U4", "text": "Kenapa script ini error dan gagal jalan di step 3?", "like_count": 8},
            {"author": "U5", "text": "Kenapa ga bahas alternatif tanpa n8n?", "like_count": 12},
            {"author": "U6", "text": "Penjelasannya jernih banget, langsung kebayang alurnya.", "like_count": 5},
        ]
        res = re_eng.analyze_comments(comments, channel_name="Owner")
        self.assertEqual(res["total_comments"], 6)
        b = res["buckets"]
        self.assertEqual(b["LEAD_INTENT"]["count"], 1)
        self.assertEqual(b["LEAD_INTENT"]["like_weighted_score"], 21)
        self.assertEqual(b["OBJECTION_BLOCKER"]["count"], 1)
        self.assertEqual(b["WORKAROUND_PAIN"]["count"], 1)
        self.assertEqual(b["CORRECTION_FAILURE"]["count"], 1)
        self.assertEqual(b["UNANSWERED_ASK"]["count"], 1)
        self.assertTrue(b["UNANSWERED_ASK"]["items"][0]["competitor_gap_ask"])
        self.assertEqual(b["VERBATIM_VOC"]["count"], 1)
        self.assertGreater(res["lead_density_pct"], 10.0)


class TestEngine6PacingAndPackaging(unittest.TestCase):
    def test_transcript_pacing(self) -> None:
        segs = [
            {"start": 0.0, "duration": 5.0, "text": "Your spreadsheet breaks at 5000 rows."},
            {"start": 12.0, "duration": 4.0, "text": "Here is on screen the 4-table app result, 10x faster."},
            {"start": 20.0, "duration": 5.0, "text": "Step 1: we migrate the schema, but keep validation."},
            {"start": 40.0, "duration": 5.0, "text": "Therefore we add an approval gate."},
        ]
        chapters = [{"title": "Intro"}, {"title": "Schema"}]
        res = re_eng.analyze_transcript_pacing(segs, chapters=chapters)
        self.assertEqual(res["pacing_verdict"], "TIGHT")
        self.assertEqual(res["time_to_first_proof_s"], 12.0)
        self.assertGreaterEqual(res["but_therefore_pivots"], 2)
        self.assertIsNotNone(res["chapter_cadence_s"])

    def test_bilingual_packaging_and_hook_scorer(self) -> None:
        good_pkg = re_eng.lint_packaging("Excel Mentok 5.000 Baris? Pindah ke App Ini", thumb="NO MORE CRASH")
        self.assertGreaterEqual(good_pkg["score"], 80)
        self.assertFalse(any(i["code"] == "duplicate" for i in good_pkg["issues"]))

        bad_pkg = re_eng.lint_packaging("Excel Tutorial", thumb="EXCEL TUTORIAL")
        self.assertTrue(any(i["code"] == "duplicate" for i in bad_pkg["issues"]))

        hook = re_eng.score_hook("Spreadsheet kamu sering crash di 5.000 baris dan rugi 4 jam? Ini cara pindahnya dalam 15 menit.")
        self.assertGreaterEqual(hook["verdict"], 72)
        self.assertEqual(hook["band"], "STRONG")


class TestCliAndOfflineBoard(unittest.TestCase):
    def test_cli_package_and_from_json_out_html(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "research_engine.py"),
                "--mode",
                "package",
                "--title",
                "4 Tables Beat 14 Spreadsheets",
                "--thumb",
                "ZERO CRASH",
                "--hook",
                "Your team loses 4 hours a week to broken spreadsheets, so here is the 15-minute fix.",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        self.assertIn("packaging", data)
        self.assertIn("hook", data)

        with tempfile.TemporaryDirectory() as tmpdir:
            snap_path = Path(tmpdir) / "snap.json"
            html_path = Path(tmpdir) / "board.html"
            snap_path.write_text(
                json.dumps(
                    {
                        "generated_wib": "2026-12-14T12:00:00+07:00",
                        "outliers": [{"multiple": 4.2, "views": 21000, "median_views": 5000, "age_days": 5, "velocity_per_day": 4200, "channel": "TestCh", "title": "Test Outlier", "url": "https://youtube.com/watch?v=1"}],
                        "cohort_matrix": {"overall_pct_under_5k": 25.0, "recommended_bracket": "25-45m", "cohorts": []},
                    }
                ),
                encoding="utf-8",
            )
            subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "research_engine.py"), "--from-json", str(snap_path), "--out-html", str(html_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            html_out = html_path.read_text(encoding="utf-8")
            self.assertIn("YouTube Research &amp; Mining Workbench", html_out)
            self.assertNotIn("\u2014", html_out)
            self.assertNotIn("\u2013", html_out)


class TestEngine7PackagingResearch(unittest.TestCase):
    def test_title_formula_extractor_and_thumbnail_harvester(self) -> None:
        outliers = [
            {"id": "o1", "title": "Excel Mentok 5000 Baris? Pindah ke App Ini", "channel": "OpsID", "multiple": 4.2, "views": 25000},
            {"id": "o2", "title": "Excel Mentok 3000 Baris? Pakai App Ini", "channel": "OpsID", "multiple": 3.1, "views": 18000},
            {"id": "bait", "title": "Big Channel Normal Upload", "channel": "Mega", "multiple": 1.2, "views": 200000},
        ]
        flops = [
            {"id": "f1", "title": "Weekly AI News Roundup 12", "channel": "OpsID", "multiple": 0.3, "views": 900},
        ]
        virality = [
            {"id": "v1", "title": "Automate n8n in 15 Minutes", "channel": "FlowLab", "velocity_per_day": 1200, "views": 12000},
        ]
        brief = pkg_eng.build_packaging_brief(
            outliers=outliers,
            flops=flops,
            virality_discoveries=virality,
            cohort_matrix={"overall_pct_under_5k": 32.0},
            candidates=[
                {"title": "Excel Mentok 5.000 Baris? Pindah ke App Ini", "thumb": "NO MORE CRASH"},
                {"title": "Excel Tutorial", "thumb": "EXCEL TUTORIAL"},
            ],
        )
        tf = brief["title_formulas"]
        self.assertGreaterEqual(tf["proven_count"], 1)
        self.assertGreaterEqual(tf["flop_pattern_count"], 1)

        tb = brief["thumbnail_breakdown"]
        ua_ids = {x["id"] for x in tb["unique_angle_set"]}
        self.assertIn("o1", ua_ids)
        self.assertNotIn("bait", ua_ids)  # <2.0x big-channel bait filtered out
        self.assertEqual(len(tb["test_and_compare_variants"]), 3)
        self.assertEqual(tb["design_system"]["palette"]["background"], "#0B0F17")

        self.assertEqual(brief["winner"]["thumb"], "NO MORE CRASH")
        self.assertEqual(brief["winner"]["word_overlap_pct"], 0.0)
        self.assertEqual(brief["candidate_pairings"][1]["word_overlap_pct"], 100.0)

    def test_from_json_out_packaging_json_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snap_path = Path(tmpdir) / "snap.json"
            pkg_path = Path(tmpdir) / "packaging-brief.json"
            snap_path.write_text(
                json.dumps(
                    {
                        "outliers": [{"id": "vid1", "title": "3 Checks Before Deploying AI", "channel": "Builder", "multiple": 3.5, "views": 14000}],
                        "flops": [],
                        "virality_discoveries": [],
                        "cohort_matrix": {"overall_pct_under_5k": 28.0},
                    }
                ),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "research_engine.py"),
                    "--mode",
                    "packaging",
                    "--from-json",
                    str(snap_path),
                    "--out-packaging-json",
                    str(pkg_path),
                    "--title",
                    "3 Checks Before Deploying AI",
                    "--thumb",
                    "STOP SILENT BUGS",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            self.assertEqual(data["winner"]["word_overlap_pct"], 0.0)
            self.assertTrue(data["title_formulas"]["formulas"][0]["has_odd_anchor"])


if __name__ == "__main__":
    unittest.main()
