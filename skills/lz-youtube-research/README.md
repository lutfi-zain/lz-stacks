# lz-youtube-research

Unified 7-engine YouTube research, outlier mining, VoC comment demand analysis, and packaging research (thumbnail & title formula extractor, 2-set visual breakdown, bilingual pairing linter) using zero paid API keys and zero logged-in cookies.

[![Python: Stdlib Only](https://img.shields.io/badge/Python-3.10%2B_Stdlib-16a34a?style=flat-square)](https://docs.python.org/3/library/)
[![Auth: Zero API Keys](https://img.shields.io/badge/Auth-Zero_Paid_APIs-2563eb?style=flat-square)](https://github.com/yt-dlp/yt-dlp)
[![Output: Offline HTML](https://img.shields.io/badge/Board-file%3A%2F%2F_HTML-f59e0b?style=flat-square)](./scripts/research_engine.py)

## How it Works

```mermaid
flowchart LR
    A[Watchlist & Seeds] --> B[E1: Autocomplete L1-L4]
    A --> C[E2: Watchlist Median, Flops & Breakouts]
    A --> D[E3: Cohort <5K Floor & 5-Lens Matrix]
    C -->|top seeds| E[E4: Depth-2 Suggested Graph]
    C -->|breakouts| F[E5: 6-Bucket VoC Comments]
    C -->|transcripts| G[E6: Pacing & Hook Scorer]
    C -->|outliers & flops| P[E7: Title Formulas, 2-Set Thumbs & Pairing Linter]
    B & C & D & E & F & G & P --> H[MD Digest + JSON + packaging-brief.json + HTML]
```

## Features

- **Engine 1 (Autocomplete Seed Miner):** Unpersonalized EN & ID autocomplete (`suggestqueries.google.com`) with `SEARCH` vs `BROWSE` and `L1-L4` audience classification.
- **Engine 2 (Watchlist Pulse & Baseline Shifts):** Own-channel median multiples (`>=2.0x`), Dead-Version Flop Detector (`<0.5x` older than 30d), Baseline-Shifting Breakout Detector (`>=3.0x` prior median), and Stale Auto-Curation (`>45d`).
- **Engine 3 (Cohort Failure-Floor & 5-Lens Matrix):** Duration bracket analysis (`<15m`, `15-25m`, `25-45m`, `45-75m`, `75m+`) with `% < 5K views` floor and Niche-Bending plays.
- **Engine 4 (Depth-2 Suggested Graph):** Recursive `ytInitialData` (`lockupViewModel` + `compactVideoRenderer`) crawler with noise filtering.
- **Engine 5 (6-Bucket VoC Miner):** Like-weighted classification into `UNANSWERED_ASK`, `OBJECTION_BLOCKER`, `WORKAROUND_PAIN`, `LEAD_INTENT`, `CORRECTION_FAILURE`, and `VERBATIM_VOC`.
- **Engine 6 (Transcript Pacing & Hook Scorer):** Hook exit, time-to-first-proof, `But-Therefore` pivots, and 21-formula bilingual hook scoring.
- **Engine 7 (Packaging Research: Thumbnail & Title):** Slot-marked title formula extractor (`[PROVEN IN NICHE]` vs `[UNTESTED BEND]`), 2-set outlier thumbnail harvester (*Unique Angle* vs *Familiar Problem*) with 3-variant Dark Editorial (`#0B0F17`) Test & Compare brief, bilingual pairing linter (`<=40ch` mobile, `0%` overlap), and deterministic `packaging-brief.json` handoff to `lz-youtube-script`.
- **Zero-Server HTML Board (`--out-html`):** Renders a standalone `file://` Research Board from any live run or `--from-json` snapshot.

## Quick Start

```bash
python3 ./scripts/research_engine.py \
  --mode package \
  --title "Excel Mentok 5.000 Baris? Pindah ke App Ini" \
  --thumb "NO MORE CRASH" \
  --hook "Spreadsheet timmu sering crash di 5.000 baris? Ini cara pindahnya dalam 15 menit."
```

## The Research

| Source | Contribution |
|---|---|
| `Jakeschincariol/youtube-agent-skill` | Title-thumbnail pairing, zero word overlap, and 5-property weakest-link hook scoring |
| `ScrapeCreators/social-media-research-skills` | Unpersonalized seed discovery and audience VoC comment extraction |
| `TubeLabHQ/youtube-research-skills` | Cohort `<5K` failure-floor analysis and 5-Lens Niche-Bending Matrix |
| `Mohcen56/ytb-research-skills` | Baseline-shifting breakout detection (`>=3.0x` prior median) and before-vs-breakout comparison |
