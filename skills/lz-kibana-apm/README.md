<div align="center">

# 🔍 lz-kibana-apm

**Kibana and Elastic APM forensic investigation skill and zero-dependency CLI**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Spec: Agent Skills v1](https://img.shields.io/badge/Spec-Agent_Skills_v1-blue)](https://agentskills.io/specification)
[![Python: 3.8+](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Research-Backed](https://img.shields.io/badge/Research-Distributed_Tracing_%26_ECS-green)](#the-research)

</div>

---

## What It Does

`lz-kibana-apm` investigates **Kibana / Elastic APM** (`traces-apm*`, `logs-apm*`) through Kibana Console Proxy (`_query` ES|QL and `_search` DSL) using standard environment credentials (`KIBANA_URL`, `KIBANA_USERNAME`, `KIBANA_PASSWORD`, `KIBANA_SSL_VERIFY`).

1. **Trace dari Hulu ke Hilir (`trace`):** Reconstructs the full distributed trace DAG (`parent.id → span.id / transaction.id`) across microservices with microsecond ordering, hop latencies, SQL queries, payloads, correlated `logs-apm*` errors/logs, automatic **error-masking detection**, clickable Kibana APM links, and Mermaid diagrams.
2. **Multi-Criteria Trace Search (`search`):** Discovers `trace.id`s by `service.environment`, UTC/WIB date range, `http.request.body.original`, `url.path`/`url.full`/`transaction.name`, `span.name`/`destination.address`, `span.db.statement`, HTTP status code, outcome, or latency threshold.
3. **Analisa Events (`events`):** Summarizes APM events across 6 modes — `summary`, `endpoints` (p50/p95/p99/max), `errors`, `timeline`, `slow`, and `logs`.
4. **Custom Escape Hatches (`esql`, `dsl`, `services`, `health`):** Direct ES|QL and Query DSL execution with built-in safeguards against 30s proxy timeouts and unmapped `error.*` traps.

## How It Works

```mermaid
flowchart TD
    A["User Request (/kibana-apm / trace hulu ke hilir / cek apm)"] --> B["Load KIBANA_* Env Vars (Shell Export, .env, or --env-file)"]
    B --> C["Verify Connectivity (apm_cli.py health)"]
    C --> D{"Select Investigation Workflow"}
    D -->|"Workflow A: Cari Trace"| E["Query traces-apm* via ES|QL KEEP Projection"]
    D -->|"Workflow B: Trace Hulu-Hilir"| F["Fetch Transactions/Spans + logs-apm* Errors & Build Parent-Child DAG"]
    D -->|"Workflow C: Analisa Events"| G["Aggregate p50/p95/p99, Error Clusters, or Spike Timeline"]
    E --> H["Correlate Timezones (UTC & WIB) + Flag Error Masking & Uninstrumented Hops"]
    F --> H
    G --> H
    H --> I["Output: Call-Tree Waterfall, Tables, Mermaid Diagram & Kibana Links"]
```

## The Research

| Source / Standard | Core Principle Applied | Impact on Skill Design |
|---|---|---|
| **Sigelman et al. — *Dapper, a Large-Scale Distributed Systems Tracing Infrastructure* (Google, 2010)** | Parent-child span DAG reconstruction reveals critical-path bottlenecks across RPC hops | Powers `trace` waterfall ordering (`parent.id → span.id`) and bottleneck span detection |
| **Elastic Common Schema (ECS) & APM Data Streams** | Separating `traces-apm*` from `logs-apm*` avoids unmapped `error.*` ES|QL silent empty-row traps | Queries `logs-apm*` separately for stack traces and error events |
| **SRE Observability Best Practices (Google SRE)** | Downstream failures masked as HTTP 200 upstream cause silent data corruption | Automates **Error Masking Alerts** when child spans/transactions fail under HTTP 200 parents |

## Environment Setup

Provide credentials via your shell environment (`~/.bashrc`, `~/.zshrc`, `direnv`, CI secrets), a `.env` file, or `--env-file <path>`:

```bash
export KIBANA_URL="https://kibana.example.com"
export KIBANA_USERNAME="<username>"
export KIBANA_PASSWORD="<password>"
export KIBANA_SSL_VERIFY="true"   # set "false" for internal/self-signed certs
```

*(If unset in your shell, `apm_cli.py` automatically checks `.env` in the current directory and `~/.shell_env`, or you can pass `--env-file /path/to/env`.)*

## Quick Start

```bash
# 1. Verify credentials & Kibana connectivity
python3 ./scripts/apm_cli.py health

# 2. Discover active services & environments
python3 ./scripts/apm_cli.py services --last 1h

# 3. Find traces by env, WIB date range, request body, and URL
python3 ./scripts/apm_cli.py search \
  --env preproduction \
  --from "2026-11-17T15:50:00+07:00" --to "2026-11-17T16:10:00+07:00" \
  --body "FDR462611170003" --url "/midtrans"

# 4. Trace end-to-end (hulu -> hilir) with payloads, SQL, logs, and Mermaid diagram
python3 ./scripts/apm_cli.py trace <TRACE_ID> \
  --around "2026-11-17T15:54:34+07:00" --window 10m \
  --with-bodies --with-sql --with-logs --mermaid

# 5. Analyze endpoint latency & error rates
python3 ./scripts/apm_cli.py events \
  --mode endpoints --env production --service "kairos-pay-*" --last 2h

# 6. Cluster errors & exceptions
python3 ./scripts/apm_cli.py events \
  --mode errors --env production --last 1h
```

## Installation

```bash
npx skills add lutfi-zain/lz-stacks --skill lz-kibana-apm
```

## File Structure

```text
lz-kibana-apm/
├── SKILL.md                               # Core skill workflow & rules
├── README.md                              # This file
├── scripts/
│   └── apm_cli.py                         # Zero-dependency Python 3 investigation CLI
└── references/
    ├── apm-schema-and-gotchas.md          # Data streams, ECS fields, proxy rules & gotchas
    └── esql-and-dsl-cookbook.md           # Copy-paste ES|QL & Query DSL recipes
```

---

<div align="center">
Built with 🔍 by <a href="https://github.com/lutfi-zain">Lutfi Zain</a>
</div>
