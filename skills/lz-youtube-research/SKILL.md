---
name: lz-youtube-research
description: >
  Unified 7-engine YouTube research, outlier mining, VoC comment demand analysis,
  and packaging research (thumbnail & title formula extractor, 2-set visual breakdown,
  bilingual pairing linter) using zero paid API keys and zero logged-in cookies.
  Use when asked to "run youtube research", "find viral videos", "check outlier channels",
  "mine youtube comments", "cohort failure floor", "niche bending", "youtube autocomplete",
  "lint youtube title", "thumbnail brief", or "extract title formulas".
license: MIT
metadata:
  references: "Jakeschincariol/youtube-agent-skill, ScrapeCreators/social-media-research-skills, TubeLabHQ/youtube-research-skills, Mohcen56/ytb-research-skills"
---

# YouTube 7-Engine Research & Packaging Toolkit

Zero-cost, unpersonalized YouTube intelligence pipeline combining 7 research & packaging engines and a standalone `file://` HTML Research Board generator.

## When to Use

- Running daily or ad-hoc YouTube outlier and virality research without paid APIs or logged-in cookies.
- Discovering unpersonalized search vs browse demand across EN and ID (`L1-L4` Outside-In audiences).
- Detecting dead-version flops (`<0.5x` median older than 30d), baseline-shifting breakouts (`>=3.0x` prior median), and stale channels (`>45d`).
- Evaluating topic risk via Cohort `<5K` Failure-Floor duration brackets and the 5-Lens Niche-Bending Matrix.
- Crawling Depth-2 suggested video graphs (`ytInitialData`) and mining 6-Bucket like-weighted VoC comments (`LEAD_INTENT`, `OBJECTION_BLOCKER`, `WORKAROUND_PAIN`, `UNANSWERED_ASK`, `CORRECTION_FAILURE`, `VERBATIM_VOC`).
- Auditing breakout transcript pacing and linting bilingual EN/ID title-thumbnail pairings and spoken hooks.
- Extracting slot-marked title formulas (`[PROVEN IN NICHE]` vs `[UNTESTED BEND]`), harvesting Unique Angle vs Familiar Problem outlier thumbnails, and outputting `packaging-brief.json` for `lz-youtube-script`.

## Inputs

- Watchlist JSON (`./assets/watchlist.sample.json` schema): `channels`, `virality_queries`, and `autocomplete_seeds`.
- Optional CLI overrides: `--mode`, `--max-stale-days` (default `45`), `--window-days` (default `45`), `--min-multiple` (default `2.0`), `--breakout-multiple` (default `3.0`), `--recursive-depth` (default `2`), `--out-html`.

## Output Structure

1. **Markdown Digest (`--out-md`):** Watchlist outliers, baseline-shifting breakouts, cohort `<5K` failure-floor table, 5-lens niche matrix, and 6-bucket VoC signals.
2. **JSON Snapshot (`--out-json`):** Structured payload containing all 6 engine outputs.
3. **Offline HTML Research Board (`--out-html`):** Zero-server `file://` interactive workbench rendered from live runs or `--from-json`.

## Process

1. **Engine 1 (Autocomplete Seed Miner):** Run `--mode autocomplete` to query unpersonalized YouTube suggestions (`hl=id&gl=ID` / `hl=en&gl=US`) and classify `SEARCH` vs `BROWSE` and `L1-L4` layers.
2. **Engine 2 (Watchlist, Flops & Baseline Breakouts):** Run `--mode watchlist` (via `yt-dlp --flat-playlist`) to compute rolling own-channel medians (`>=4` videos), flag `<0.5x` flops (`>30d`), detect `>=3.0x` prior-median baseline shifts, and mark stale channels (`>45d`).
3. **Engine 3 (Topic Virality, Cohort `<5K` Floor & 5-Lens Matrix):** Run `--mode cohort` or `--mode virality` to group results into `<15m`, `15-25m`, `25-45m`, `45-75m`, `75m+` brackets, compute `% < 5K views`, and generate Niche-Bending plays.
4. **Engine 4 (Depth-2 Recursive Suggested Graph):** Run `--mode recursive` (`--recursive-depth 2 --recursive-seeds 6 --recursive-branch 6`) to parse `lockupViewModel` and `compactVideoRenderer` from `ytInitialData`.
5. **Engine 5 (6-Bucket Like-Weighted VoC Miner):** Run `--mode comments --url <video>` to weight comments by `1 + likes` across all 6 VoC buckets and compute `lead_density_pct`.
6. **Engine 6 (Transcript Pacing & Hook Scorer):** Run `--mode pacing --video-id <id>` and `--mode package --hook "..."` using `./assets/hooks.json`.
7. **Engine 7 (YouTube Packaging Research: Thumbnail & Title):** Run `--mode packaging --from-json ./snapshot.json --out-packaging-json ./packaging-brief.json` (or `python3 ./scripts/package_linter.py`) to extract slot-marked title formulas, harvest 2-set outlier thumbnails with a 3-variant Architectural Dark Editorial (`#0B0F17`) Test & Compare brief, and score up to 10 bilingual title-thumbnail pairings (`0%` word overlap, `<=40ch` mobile, `<=60ch` desktop, `<=4` thumb words).
8. **Full Run + Offline Board + Packaging Brief:**
   ```bash
   python3 ./scripts/research_engine.py --mode full --watchlist ./assets/watchlist.sample.json --out-md ./digest.md --out-json ./snapshot.json --out-packaging-json ./packaging-brief.json --out-html ./board.html
   ```

## Critical Rules

- **Never rank by raw views alone:** Always contextualize against own-channel rolling median (`>=4` videos) or velocity (`views/day`) with video age.
- **Zero paid APIs and zero cookies:** Use public `yt-dlp` listings, unpersonalized autocomplete HTTP, and public `ytInitialData` / caption feeds only.
- **Zero em-dash or en-dash:** Sanitize all generated reports, JSON, and HTML so neither U+2014 nor U+2013 appears.
- **Zero word overlap in packaging:** Thumbnail text (`<=3` words) must never repeat non-stop words from the title.

## References & Assets

- `./references/methodology.md` - Full 6-engine methodology and scoring formulas
- `./references/cli-reference.md` - CLI modes, flags, and usage examples
- `./assets/hooks.json` - 21 bilingual EN/ID hook formulas
- `./assets/watchlist.sample.json` - Clean sample watchlist configuration
- `./scripts/research_engine.py` - Unified 7-engine Python CLI and HTML board renderer
- `./scripts/package_linter.py` - Engine 7 standalone packaging research, thumbnail harvester & pairing linter
