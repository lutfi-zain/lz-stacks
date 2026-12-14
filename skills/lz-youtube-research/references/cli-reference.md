# CLI Reference

Run all modes via `python3 ./scripts/research_engine.py`. Requires Python 3.10+ stdlib and `yt-dlp` on `PATH` for live YouTube fetches (`youtube-transcript-api` is optional).

## Modes

| Mode | Purpose | Required Flags |
|---|---|---|
| `full` | Run all 6 engines + generate MD/JSON/HTML | `--watchlist` |
| `autocomplete` | Mine unpersonalized EN/ID autocomplete seeds | `--seed` (or `--watchlist`) |
| `watchlist` | Audit channels for outliers, flops, breakouts, stale | `--watchlist` |
| `virality` | Search topic virality outside watchlist | `--watchlist` |
| `cohort` | Compute Cohort `<5K` Failure-Floor & 5-Lens Matrix | `--watchlist` |
| `recursive` | Depth-2 suggested graph crawl | `--watchlist` |
| `comments` | 6-Bucket like-weighted VoC comment mining | `--url` |
| `pacing` | Transcript pacing analyzer | `--video-id` |
| `package` | Bilingual title/thumbnail linter & hook scorer | `--title` and/or `--hook` |

## Common Examples

```bash
# Full 6-engine run with Markdown, JSON snapshot, and offline HTML board
python3 ./scripts/research_engine.py \
  --mode full \
  --watchlist ./assets/watchlist.sample.json \
  --out-md ./research-digest.md \
  --out-json ./research-snapshot.json \
  --out-html ./research-board.html

# Render offline HTML Research Board from an existing JSON snapshot
python3 ./scripts/research_engine.py \
  --from-json ./research-snapshot.json \
  --out-html ./research-board.html

# Autocomplete seed mining (Indonesia L1-L4)
python3 ./scripts/research_engine.py --mode autocomplete --seed "otomatisasi excel" --pool indonesia

# Bilingual packaging + hook lint
python3 ./scripts/research_engine.py \
  --mode package \
  --title "Excel Mentok 5.000 Baris? Pindah ke App Ini" \
  --thumb "NO MORE CRASH" \
  --hook "Spreadsheet timmu sering crash di 5.000 baris? Ini cara pindahnya dalam 15 menit."
```

## Key Threshold Flags

- `--max-stale-days 45`: Channel inactivity threshold for archive nomination.
- `--window-days 45`: Recency window for outliers and topic virality.
- `--min-multiple 2.0`: Minimum `views / channel_median` for outlier inclusion.
- `--breakout-multiple 3.0`: Minimum `views / prior_median` for baseline-shifting breakout detection.
- `--recursive-depth 2 --recursive-seeds 6 --recursive-branch 6`: Depth-2 suggested graph crawl bounds.
