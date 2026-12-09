---
name: lz-daily-journal
description: >
  Create an OKF v0.2 compliant multi-file daily journal from one or more AI
  agent session histories (Orca, Antigravity, Codex, Claude, OpenCode, OMP,
  Qoder) with interactive choices for storage location, session sources, and
  time period. Includes a zero-dependency Python CLI and browser webapp for
  FTS5 + TF-IDF semantic session search and ingest. Use when the user says
  "/daily-journal", "daily journal", "daily reflect", "journal my sessions",
  "search session history", or wants to summarize work sessions into OKF.
license: MIT
---

# Daily Journal (OKF v0.2)

Capture daily engineering work into an Open Knowledge Format (OKF v0.2) bundle with a daily `overview.md` and per-session/topic detail files (`<slug>.md`), backed by a zero-dependency Python session indexer and browser search UI.

## When to Use
- At the end of a work session or day when the user invokes `/daily-journal` or asks to write a daily journal / reflection.
- When synthesizing multiple agent sessions (current session or picked from Orca / local agent histories) over a specific time window.
- When searching or browsing past agent session transcripts across Orca, Codex, Claude, Antigravity, OpenCode, OMP, or Qoder.

## Inputs
- **Destination choice** (`local` | `user` | `custom`) via `ask_question`
- **Source choice** (`current` | `pick`) via `ask_question`
- **Period choice** (`today` | `custom`) via `ask_question`
- **Session data** from the current conversation and/or `./scripts/session_hub.py`

## Output Structure

All journal files conform to OKF v0.2 (`type` in YAML frontmatter on every non-reserved `.md` file; `index.md` and `log.md` reserved):

```text
<okf-root>/
├── index.md                         # Bundle root index (okf_version: "0.2")
├── log.md                           # Append-only lifecycle events (Creation, Verification)
└── journals/
    ├── index.md                     # Links to daily folders
    └── YYYY-MM-DD/
        ├── index.md                 # Links to overview.md and detail entries
        ├── overview.md              # type: Daily Journal (multi-source summary)
        └── <slug>.md                # type: Journal Entry (1..N detail files)
```

Templates live in `./assets/daily-overview.md` and `./assets/journal-entry.md`.

## Process

### 1. Gather Choices with `ask_question`

Ask the user using `ask_question` (combine or sequence cleanly):

1. **Where to put the journal:**
   - `local` (`./.okf/`) — current repository / workspace root
   - `user` (`~/.okf/`) — user-level personal OKF vault
   - `custom` — user enters a custom directory path
2. **Journal source:**
   - `current` — current agent session histories only
   - `pick` — pick from available agent session histories (Orca DB + local agent directories)
3. **Journal period:**
   - `today (00:00 - now)` — from local midnight to current time
   - `custom` — custom window (e.g. `1 hour ago`, `yesterday`, `2026-12-09 09:00..17:00`)

### 2. Initialize OKF Root (if missing)

Ensure `<okf-root>/index.md` (with `okf_version: "0.2"`), `<okf-root>/log.md`, `<okf-root>/journals/index.md`, and `<okf-root>/journals/YYYY-MM-DD/index.md` exist. Append a `Creation` entry to `<okf-root>/log.md` only when creating a brand-new `<okf-root>` bundle.

### 3. Collect & Index Session Histories

Run the zero-dependency Python helper `./scripts/session_hub.py`:

```bash
# Refresh local FTS5 + TF-IDF index from Orca DB and native agent dirs
python3 ./scripts/session_hub.py ingest

# List sessions within the selected period (e.g. "today" or "1 hour ago")
python3 ./scripts/session_hub.py list --period "1 hour ago" --json
```

If the user chose `pick`, present the matching sessions (with title, agent/provider, timestamp, and workspace) via `ask_question` (`is_multi_select: true`) so they can select one or more sessions. Then export each chosen session:

```bash
python3 ./scripts/session_hub.py export <session_uid> --period "<period>"
```

Also collect local git context (`git status --short`, `git log --oneline -10 --since="<period>"`) when inside a git repository.

### 4. Write Multi-File OKF Journal

1. Create **1..N detail files** `<okf-root>/journals/YYYY-MM-DD/<slug>.md` using `./assets/journal-entry.md`:
   - Set `type: Journal Entry`, `generated: { by, at }`, `usage_window: { from, to }`.
   - Populate `sources:` with every session history path/URI, title, author/provider, and turn count (`usage_count`), and cite them with `[^<source-id>]` footnotes.
   - Ask the user briefly for subjective effort/blockers if not obvious from the transcript.
2. Create or update `<okf-root>/journals/YYYY-MM-DD/overview.md` using `./assets/daily-overview.md`:
   - Set `type: Daily Journal`.
   - Link all `<slug>.md` detail entries and list all aggregated `sources:`.
3. Update `<okf-root>/journals/YYYY-MM-DD/index.md` and `<okf-root>/journals/index.md`.

### 5. Validate OKF Conformance

If `/okf:validate` or `okf_validate.py` is available, run it with `--strict`. Otherwise verify every non-reserved `.md` file has valid YAML frontmatter with a non-empty `type`, and `index.md` / `log.md` have no frontmatter (except root `index.md`).

### 6. Optional: Search & Browser Webapp

When the user wants to search past sessions or open the browser UI:

```bash
# Hybrid BM25 + TF-IDF semantic search from CLI
python3 ./scripts/session_hub.py search "<query>" --json

# Launch zero-dependency browser webapp (opens http://127.0.0.1:8765)
python3 ./scripts/session_hub.py serve --port 8765 --open
```

## Critical Rules
- **OKF v0.2 conformance:** Every non-reserved `.md` file must have YAML frontmatter with a non-empty `type`; never add frontmatter to `log.md` or non-root `index.md`.
- **No fabricated facts:** Only record work, findings, file paths, and metrics observed in the selected session histories, git output, or user answers.
- **Secret redaction:** Never write raw API keys, tokens, or passwords into journal files (`session_hub.py` redacts secrets automatically).
- **Zero-dependency Python:** Keep `./scripts/session_hub.py` strictly Python 3 stdlib only.
