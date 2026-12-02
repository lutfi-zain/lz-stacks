# lz-kibana-apm

Agent skill and standalone Python 3 CLI for **Kibana / Elastic APM** forensic investigations using environment credentials (`KIBANA_URL`, `KIBANA_USERNAME`, `KIBANA_PASSWORD`, `KIBANA_SSL_VERIFY`).

## Capabilities

1. **Trace dari Hulu ke Hilir (`trace`):** Reconstructs the full distributed trace tree (`parent.id → span.id / transaction.id`) across microservices with microsecond ordering, hop latencies, SQL queries, request/response bodies, correlated `logs-apm*` errors/logs, automatic **error-masking detection** (downstream 4xx/5xx masked as upstream 200), clickable Kibana APM links, and Mermaid sequence/flow diagrams.
2. **Multi-Criteria Trace Search (`search`):** Discovers `trace.id`s by `service.environment`, UTC/WIB date range (or `--last` / `--around` + `--window`), `http.request.body.original`, `url.path`/`url.full`/`transaction.name`, `span.name`/`destination.address` (outbound calls), `span.db.statement`, HTTP status code, outcome, user, or latency threshold.
3. **Analisa Events (`events`):** Summarizes and analyzes APM events across 6 modes — `summary`, `endpoints` (p50/p95/p99/max), `errors` (clustered exceptions + failed transactions), `timeline` (time-bucketed spikes), `slow` (slowest transactions & DB/HTTP spans), and `logs` (`logs-apm*`).
4. **Custom Escape Hatches (`esql`, `dsl`, `services`, `health`):** Direct ES|QL and Query DSL execution via Kibana Console Proxy with built-in safeguards against the 30s timeout and unmapped `error.*` traps.

## Environment Setup

Load your shell credentials before running:

```bash
source ~/.shell_env
```

Required variables:
- `KIBANA_URL` (e.g., `https://nyx-kibana.siloamhospitals.com`)
- `KIBANA_USERNAME`
- `KIBANA_PASSWORD`
- `KIBANA_SSL_VERIFY` (`false` for internal/self-signed certs; default `true`)

## Quick Start Examples

```bash
# 1. Verify credentials & Kibana connectivity
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py health

# 2. Discover active services & environments
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py services --last 1h

# 3. Find traces by env, WIB date range, request body, and URL
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py search \
  --env preproduction \
  --from "2026-11-17T15:50:00+07:00" --to "2026-11-17T16:10:00+07:00" \
  --body "FDR462611170003" --url "/midtrans"

# 4. Trace end-to-end (hulu -> hilir) with payloads, SQL, logs, and Mermaid diagram
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py trace <TRACE_ID> \
  --around "2026-11-17T15:54:34+07:00" --window 10m \
  --with-bodies --with-sql --with-logs --mermaid

# 5. Analyze endpoint latency & error rates
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode endpoints --env production --service "kairos-pay-*" --last 2h

# 6. Cluster errors & exceptions
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode errors --env production --last 1h
```

## Directory Structure

```text
lz-kibana-apm/
├── SKILL.md                               # Core skill workflow & rules
├── README.md                              # Human-readable guide & quick start
├── scripts/
│   └── apm_cli.py                         # Zero-dependency Python 3 investigation CLI
└── references/
    ├── apm-schema-and-gotchas.md          # Data streams, ECS fields, proxy rules & gotchas
    └── esql-and-dsl-cookbook.md           # Copy-paste ES|QL & Query DSL recipes
```
