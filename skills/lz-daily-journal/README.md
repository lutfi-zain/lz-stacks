# lz-daily-journal

OKF v0.2 compliant daily journal skill and zero-dependency Python session search hub for AI coding agents.

[![Spec: OKF v0.2](https://img.shields.io/badge/OKF-v0.2-2563eb?style=flat-square)](https://agentskills.io)
[![Python: Stdlib Only](https://img.shields.io/badge/Python-3.10%2B_Stdlib-16a34a?style=flat-square)](https://docs.python.org/3/library/)

## How it Works

```mermaid
flowchart LR
    A[Orca SQLite + Native Agent Logs] -->|ingest + redact| B[(SQLite FTS5 + TF-IDF)]
    B -->|list / export| C[ask_question Choices]
    C -->|local / user / custom| D[OKF v0.2 Bundle]
    D --> E[overview.md + slug.md entries]
    B -->|HTTP API| F[Browser Webapp]
```

## Features

- **Interactive `ask_question` flow:** Choose journal destination (`./.okf/`, `~/.okf/`, or custom), session source (`current` or `pick` from indexed histories), and period (`today` or custom like `1 hour ago`).
- **OKF v0.2 multi-file output:** Generates `journals/YYYY-MM-DD/overview.md` (`type: Daily Journal`) plus per-session `journals/YYYY-MM-DD/<slug>.md` (`type: Journal Entry`) with `sources`, `usage_window`, and footnote citations.
- **Multi-agent session indexer (`scripts/session_hub.py`):** Reads Orca (`~/.config/orca/agent-session-domain.db`) alongside `~/.codex/sessions`, `~/.claude/projects`, `~/.gemini/antigravity-cli/brain`, `~/.omp/agent/sessions`, `~/.pi/agent/sessions`, and `~/.local/share/opencode`.
- **Hybrid search + browser webapp:** Combines SQLite FTS5 BM25 with pure-Python TF-IDF cosine similarity and serves a zero-dependency web UI (`python3 scripts/session_hub.py serve --open`).
