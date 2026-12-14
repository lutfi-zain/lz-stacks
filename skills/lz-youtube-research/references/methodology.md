# 6-Engine YouTube Research & Mining Methodology

This skill unifies six zero-cost, unpersonalized research engines so creators and content strategists never rely on raw view counts, stale channel lists, or guesswork.

## 1. Engine 1: Unpersonalized Autocomplete Seed Miner

- **Mechanism:** Queries `suggestqueries.google.com/complete/search?client=youtube&ds=yt` with `hl=id&gl=ID` (Indonesia) or `hl=en&gl=US` (Global) without cookies.
- **Outside-In L1-L4 Audience Classification:**
  - `L1_CURIOUS_GENERAL`: Broad curiosity or beginner interest.
  - `L2_PRACTITIONER`: Tool-specific builders (`n8n`, `mcp`, `python`, `excel`, `apps script`).
  - `L3_DECISION_LEAD`: Architecture, evals, security, CI/CD, governance.
  - `L4_OWNER_OPS`: Business owners, UMKM, ROI, operational bottlenecks, invoicing, audits.
- **Search vs Browse Split:**
  - `SEARCH`: Evergreen how-to, tutorial, comparison, and troubleshooting queries.
  - `BROWSE`: Contrarian, warning, teardown, and curiosity-driven hooks.

## 2. Engine 2: Watchlist Median, Flop Detector, Baseline-Shifting Breakout & Auto-Curation

- **Own-Channel Median Multiple:** Requires at least 4 published, non-upcoming videos with `views > 0`. Raw views measure channel size; `views / channel_median` measures idea strength (`>= 2.0x` outlier).
- **Dead-Version Flop Detector:** Flags videos with `< 0.5x` channel median older than `30` days so losing formats are not repeated.
- **Baseline-Shifting Breakout Detector:** Evaluates each video against the rolling **prior** median of older uploads (`>= 3.0x` prior median) and compares `prior_median` vs `post_breakout_median` to detect permanent channel baseline shifts.
- **Stale Auto-Curation:** Channels with `days_since_last_upload > max_stale_days` (default `45`) are marked `stale` for archiving.

## 3. Engine 3: Topic Virality, Cohort Failure-Floor & 5-Lens Niche-Bending Matrix

- **Cohort Failure-Floor Matrix:** Groups videos into duration brackets (`<15m`, `15-25m`, `25-45m`, `45-75m`, `75m+`) and computes `% < 5,000 views` (failure floor), cohort median views, and median multiple.
- **5-Lens Niche Reverse-Engineering:**
  1. Demand Floor (`%` clearing 5K views)
  2. Velocity Headroom (`views/day` and median views)
  3. Competition Gap (unserved L4 workflow and recovery edge cases)
  4. Duration Sweet Spot (lowest `<5K` failure floor bracket)
  5. Monetization / Lead Fit (symptom hook paired with production artifact)
- **Niche-Bending:** Combines Adjacent Format x Proven Topic x Local/Audience Layer into repeatable plays.

## 4. Engine 4: Depth-2 Recursive Suggested Videos Graph Crawler

- **Mechanism:** Fetches public watch-page HTML and parses `ytInitialData` (`lockupViewModel` and `compactVideoRenderer`) across `secondaryResults`.
- **Defaults:** `--recursive-depth 2 --recursive-seeds 6 --recursive-branch 6`.
- **Signal Filtering:** Drops gaming/news/entertainment noise and surfaces high-velocity adjacent channels outside the current watchlist.

## 5. Engine 5: 6-Bucket Like-Weighted Comment & VoC Demand Miner

Every viewer comment (excluding the channel owner) is weighted by `1 + likes` and classified into 6 buckets:

1. `UNANSWERED_ASK`: Direct questions and tutorial requests, including `competitor_gap_ask` ("how to do X without Y").
2. `OBJECTION_BLOCKER`: Privacy, security, cost, or complexity blockers (e.g. "data kantor masuk AI").
3. `WORKAROUND_PAIN`: Manual copy-paste, spreadsheet ceilings, or hacky workarounds.
4. `LEAD_INTENT`: Commercial, consulting, or custom-build inquiries ("bikinin", "jasa", "implementasi").
5. `CORRECTION_FAILURE`: Broken steps, jump-cut complaints, or outdated code errors.
6. `VERBATIM_VOC`: High-resonance audience phrasing and emotional praise.

## 6. Engine 6: Breakout Transcript Pacing & Bilingual Packaging Linter

- **Transcript Pacing:** Measures `0-15s` hook exit, `time_to_first_proof_s`, `chapter_cadence_s`, and `but_therefore_pivots` (`TIGHT`, `WORKABLE`, `DRIFTING`).
- **Bilingual Packaging Linter:** Enforces `<= 60` chars desktop / `<= 40` chars mobile subject safety, `<= 3` thumbnail words, `<= 2` all-caps words, concrete numbers/names, and **zero word overlap** between title and thumbnail.
- **Hook Scorer:** Evaluates 5 properties (`SPECIFICITY`, `ADDRESS`, `STAKES`, `CURIOSITY`, `BREVITY`) with weakest-link weighting (`0.6 * mean + 0.4 * min`) against 21 bilingual formulas in `./assets/hooks.json`.
