# Prototype decision: YouTube 6-Engine Research & Mining Workbench

Owner / date / scope / product locale / target devices: Content Strategist & Creator / 2026-12-14 / 6-screen offline-capable research workbench / EN + ID / Desktop (1440x900) and Mobile (390x844)

**Decision due:** Strategist and Lead Producer choose whether the 6-screen workbench layout supports daily 06:45 WIB outlier triage, cohort risk gating, and packaging sign-off without opening raw JSON files.
**User and event:** When starting daily or topic-driven YouTube research, a strategist currently reads flat Markdown tables and raw JSON dumps, causing missed baseline shifts, overlooked LEAD_INTENT comments, and unlinted title-thumbnail overlap.
**Success:** 100% of daily triage tasks (outlier -> cohort check -> VoC lead extraction -> packaging lint) complete inside the 6-screen flow in under 4 minutes, with zero raw-view-only ranking errors and zero title-thumb word overlap.
**In scope / excluded with authority:** In scope: Design System Specimen, Watchlist & Breakout Pulse, Cohort <5K Failure Floor & Niche-Bending Matrix, Depth-2 Suggested Graph Explorer, 6-Bucket VoC & LEAD_INTENT Miner, Packaging/Hook Linter & Handoff. Excluded: live YouTube publishing, paid API key billing, logged-in cookie scraping.

## Evidence ledger

| ID | Kind | Source and context | Evidence against | Decision affected | Next test |
|---|---|---|---|---|---|
| E1 | observed | Rolling own-channel median (>=4 videos) prevents channel-size bias | Channels with <4 videos cannot compute median | pulse.default vs pulse.empty | Verify <4 video fallback notice |
| E2 | observed | Cohort <5K floor separates 25-45m sweet spot from <15m high-failure shorts/clips | Topics with <2 samples per bracket need warning | cohort.default | Check sparse bracket badge |
| E3 | observed | 6-Bucket like-weighted VoC surfaces LEAD_INTENT and OBJECTION_BLOCKER | Unmoderated spam comments can inflate raw counts | voc.default | Verify 1+likes weighting display |

## Paths under consideration

| Approach | User effort | Cost or risk | Expected benefit | Reject if |
|---|---|---|---|---|
| Flat Markdown digest only | Low setup, high scan fatigue | Misses cross-engine links and VoC density | Zero UI maintenance | Triage exceeds 10 min |
| 6-Screen Interactive Workbench (Recommended) | Guided flow across 6 engines | Requires offline HTML build step | Fast visual triage + zero-overlap lint | Mobile viewport breaks tables |

Recommendation, unresolved choice and owner: Adopt the 6-Screen Interactive Workbench; open choice is compact vs spacious density for dense outlier tables (tested in Mix & tune).

## Task card

- Start state: `pulse.default` on desktop (`1440x900`) and mobile (`390x844`).
- Neutral scenario: Identify a `>=3.0x` baseline-shifting breakout, check its duration bracket `<5K` floor in `cohort.default`, inspect `LEAD_INTENT` comments in `voc.default`, and lint a title-thumbnail pair in `packaging.default`.
- Observable completion: Reach `packaging.recovery` or `packaging.default` with `0` word overlap and a `STRONG` hook verdict.
