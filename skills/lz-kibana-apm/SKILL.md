---
name: lz-kibana-apm
description: >
  Kibana and Elastic APM forensic investigation skill using environment credentials
  (KIBANA_URL, KIBANA_USERNAME, KIBANA_PASSWORD, KIBANA_SSL_VERIFY) via Kibana
  Console Proxy (ES|QL and Elasticsearch Query DSL). Supports end-to-end distributed
  tracing from upstream to downstream ("trace dari hulu ke hilir"), multi-criteria
  trace discovery (environment, date range, http.request.body.original, url/service_url,
  SQL statements, status codes, latency), and deep APM event analysis (transactions,
  spans, errors, logs, latency percentiles, time-bucketed spikes, error masking).
  Load this skill when asked to "/kibana-apm", "trace kibana", "cek apm", "investigasi apm",
  "trace hulu ke hilir", "cari trace apm", "analisa event apm", "elastic apm trace",
  "kibana esql trace", or debug cross-service requests in Elastic APM. Do NOT load
  for Kibana dashboard/Lens authoring (use kibana-dashboards) or AWS ECS/CloudWatch-only
  debugging (use lz-kairos-debugger).
license: MIT
metadata:
  author: lutfi-zain
  version: "1.0"
---

# Kibana Elastic APM Investigator (`lz-kibana-apm`)

Structured forensic investigation workflow and CLI for **Kibana / Elastic APM** (`traces-apm*`, `logs-apm*`) authenticated via environment variables (`KIBANA_URL`, `KIBANA_USERNAME`, `KIBANA_PASSWORD`, `KIBANA_SSL_VERIFY`) through Kibana Console Proxy (`_query` ES|QL and `_search` DSL).

## When to Use

- **End-to-end distributed tracing ("hulu ke hilir"):** Reconstruct the full upstream → downstream call tree, hop latencies, SQL queries (`span.db.statement`), request/response payloads, and error masking across services for one or more `trace.id` values.
- **Multi-criteria trace discovery:** Find matching traces by `service.environment` (`production`, `preproduction`, `staging`, `uat`), UTC/WIB date range, `http.request.body.original` (order ID, invoice no, admission ID, MRN, payload field), `url.path` / `url.full` / `service_url`, `service.name`, `span.name` (outbound calls), `http.response.status_code`, `event.outcome`, or latency threshold.
- **APM event analysis ("analisa events"):** Aggregate and inspect APM events (`transaction`, `span`, `error`, and `logs-apm*` logs) — error clusters, endpoint p50/p95/p99 latency, time-bucketed traffic/error spikes, slow DB/HTTP spans, and status-code distributions.
- **Explicit triggers:** `/kibana-apm`, *"trace kibana"*, *"cek apm"*, *"investigasi apm"*, *"trace hulu ke hilir"*, *"cari trace apm"*, *"analisa event apm"*, *"elastic apm trace"*, *"kibana esql trace"*.

## When NOT to Use

- **Creating/editing Kibana Dashboards or Lens charts:** Use `kibana-dashboards`.
- **AWS ECS / CloudWatch / Secrets Manager / full multi-source RCA:** Use `lz-kairos-debugger` (can be paired with `lz-kibana-apm` when APM traces need CloudWatch or Secrets Manager correlation).
- **Non-APM general Elasticsearch queries via `elastic` CLI:** Use `elasticsearch-esql`.

## Inputs

### Required Environment Variables

Always load the user's shell environment first before running any CLI command:

```bash
source ~/.shell_env
```

| Variable | Required | Description |
| :--- | :---: | :--- |
| `KIBANA_URL` | Yes | Base URL of Kibana (e.g., `https://nyx-kibana.siloamhospitals.com`) |
| `KIBANA_USERNAME` | Yes | Kibana Basic Auth username |
| `KIBANA_PASSWORD` | Yes | Kibana Basic Auth password |
| `KIBANA_SSL_VERIFY` | Optional | Set `false` / `0` for self-signed/internal TLS certs (default: `true`) |

### Investigation Parameters (Ask Only What Is Missing)

- **Workflow 1 (Trace Hulu → Hilir):** `trace.id` (or Kibana APM URL containing `traceId=...`), plus optional approximate timestamp/date range (auto-discovered if omitted).
- **Workflow 2 (Cari Trace):** At least one filter (`--env`, `--body`, `--url`, `--service`, `--span`, `--sql`, `--status`, `--min-ms`) and time window (`--from`/`--to`, `--around` + `--window`, or `--last`).
- **Workflow 3 (Analisa Events):** Target scope (`--env`, `--service`, `--url`, time window) and focus (`summary`, `endpoints`, `errors`, `timeline`, `slow`, `logs`).

## Output Structure

Deliver every investigation concisely with verifiable evidence:

1. **Scope & Query Metadata:** Environment, UTC & WIB time window (`WIB = UTC+7`), index stream(s) queried (`traces-apm*`, `logs-apm*`), and total matched documents/traces.
2. **Primary Findings View (by workflow):**
   - **Workflow 1 (Trace Hulu → Hilir):**
     - ASCII/indented call-tree waterfall (`parent.id → span.id/transaction.id`) with `+offset ms`, duration, service, method/endpoint, HTTP status, outcome, and **Error Masking Alert** (if downstream failed while upstream returned 200).
     - Hop-by-hop table (Hop, Service, Operation/Endpoint, Status, Duration, Key Payload/SQL/Error) + clickable Kibana APM trace URL.
     - Mermaid `sequenceDiagram` or `flowchart TD` for cross-service handoffs.
   - **Workflow 2 (Trace Search):**
     - Ranked table of discovered traces (`Timestamp WIB/UTC`, `Env`, `Service`, `Endpoint`, `HTTP Status`, `Duration ms`, `Trace ID`, matched snippet, Kibana APM link).
   - **Workflow 3 (Event Analysis):**
     - Aggregated tables (per event type, per endpoint p50/p95/p99, per error signature with sample `trace.id`s, or time-bucketed spike table) + top outlier traces for drill-down.
3. **Observability Gaps & Next Steps:** Explicitly note uninstrumented downstream services (e.g., outbound HTTP span exists with no child transaction), empty `logs-apm*` streams, or suggested follow-up queries/code pointers.

## Process

Use the bundled zero-dependency CLI at `./scripts/apm_cli.py` (or `~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py` when installed globally). Always prefix shell invocations with `source ~/.shell_env &&`.

Before crafting custom ES|QL/DSL queries, load `./references/apm-schema-and-gotchas.md` and `./references/esql-and-dsl-cookbook.md` as needed.

### Step 1 — Load Environment & Verify Connectivity

```bash
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py health
```

- Verifies `KIBANA_URL`, `KIBANA_USERNAME`, `KIBANA_PASSWORD`, `KIBANA_SSL_VERIFY` are set without printing secrets.
- Confirms Kibana reachability (`/api/status`) and Elasticsearch proxy health.
- If DNS resolution or connection fails (e.g., corporate VPN disconnected), stop and report the network block clearly — never bypass network controls.

### Step 2 — Choose Investigation Workflow

#### Workflow A — Mencari Trace (Multi-Criteria Search)

Narrow the time window first (start with ±15–30 minutes around the incident; convert WIB `UTC+7` to UTC automatically via `--tz +07:00` or ISO offset `+07:00`).

```bash
# Discover services & environments active in window
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py services \
  --env production --last 1h

# Search by env + date range + http.request.body.original + url path
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py search \
  --env preproduction \
  --from "2026-11-17T15:50:00+07:00" --to "2026-11-17T16:10:00+07:00" \
  --body "FDR462611170003" \
  --url "/midtrans"

# Search by outbound external target (use --span because url.full/url.domain are often NULL on external spans)
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py search \
  --env production \
  --around "2026-11-10T09:40:00+07:00" --window 15m \
  --service "his-payment-service" \
  --span "*midtrans*"

# Search by SQL statement, status code, or slow duration
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py search \
  --env production --last 2h \
  --sql "Admission" --status ">=500" --min-ms 5000
```

- **Body search tip:** `--body` defaults to ES|QL `LIKE "*...*"` (reliable for JSON payloads, hyphenated order IDs, and mixed APM mappings across data streams). For very wide windows with standalone tokens, you can opt into `--body-mode match`.
- **URL search tip:** `--url` matches `url.path` OR `url.full` OR `transaction.name` (supports `*wildcard*`).

#### Workflow B — Trace dari Hulu ke Hilir (End-to-End Trace Reconstruction)

Once you have a `trace.id` (from user input, APM URL, or Workflow A), reconstruct the full distributed execution tree:

```bash
# Full hulu-ke-hilir call tree + error masking detection + correlated logs/errors
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py trace <TRACE_ID> \
  --around "2026-11-17T15:54:34+07:00" --window 10m \
  --with-bodies --with-sql --with-logs --mermaid

# If you don't know the timestamp yet (auto-discovers window via DSL term lookup)
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py trace <TRACE_ID> --with-logs

# Deep inspection of full raw fields (headers, labels.response_body, container.id, service.version) for one service
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py trace <TRACE_ID> \
  --around "2026-11-17T15:54:34+07:00" --window 5m \
  --full-service "kairos-pay-digital-payment"
```

What `trace` performs automatically:
1. Fetches all `transaction` and `span` documents in `traces-apm*` for `trace.id` using verified safe `KEEP` projections (fast, avoids 30s timeout).
2. Separately queries `logs-apm*` for `processor.event == "error"` exceptions and application logs matching `trace.id`.
3. Builds the exact **parent → child DAG** via `parent.id → span.id / transaction.id`, sorted by microsecond `timestamp.us` / `@timestamp`.
4. Computes hop latency, identifies the **bottleneck span**, detects **missing downstream instrumentation** (outbound HTTP span with no child service transaction), and flags **status/error masking** (downstream HTTP 4xx/5xx or `outcome=failure` wrapped by upstream HTTP 200).

#### Workflow C — Analisa Events (Aggregations, Errors, Latency, Spikes, Logs)

```bash
# 1. Event type & outcome overview (transaction / span / error breakdown)
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode summary --env production --service "kairos-pay-*" --last 1h

# 2. Endpoint latency percentiles (p50/p95/p99/max) & HTTP status breakdown
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode endpoints --env preproduction --service "kairos-pay-wrapper-hope" \
  --from "2026-11-16T07:00:00+07:00" --to "2026-11-16T13:00:00+07:00"

# 3. Error & exception clustering (queries logs-apm* errors + failed transactions)
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode errors --env production --service "his-payment-service" --last 2h

# 4. Time-bucketed spike / anomaly timeline
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode timeline --interval 5m --env production --service "kairos-be-admission-service" --last 3h

# 5. Slowest transactions & spans (DB queries / outbound HTTP bottlenecks)
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode slow --min-ms 5000 --env preproduction --service "kairos-pay-wrapper-hope" --last 6h

# 6. APM application logs search
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py events \
  --mode logs --env production --service "msm-be-ps-subscriber" --query "disabled" --last 1h
```

#### Custom Escape Hatches (`esql` and `dsl`)

When a specialized aggregation or raw `_source` inspection is needed:

```bash
# Custom ES|QL via Kibana Console Proxy
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py esql \
  'FROM traces-apm* | WHERE @timestamp >= NOW() - 15 minutes | STATS c = COUNT() BY service.environment | SORT c DESC'

# Custom Query DSL against any index pattern
source ~/.shell_env && python3 ~/.agents/skills/lz-kibana-apm/scripts/apm_cli.py dsl \
  --index "logs-apm*" '{"size": 10, "query": {"term": {"trace.id": "<TRACE_ID>"}}}'
```

### Step 3 — Correlate, Verify & Report

1. **Verify before concluding:** If a trace shows an external HTTP span with no child service, state explicitly that the downstream service may be uninstrumented in APM (check CloudWatch / DB logs if needed).
2. **Expand from single trace to population:** After identifying a failing pattern in one `trace.id`, run `events --mode errors` or `events --mode timeline` over a wider window to verify whether it is isolated or systemic.
3. **Cross-reference code (when in workspace):** Link error locations, endpoints, or timeouts back to repository source files with GitHub line links (never local `file:///` links if repo rules forbid them).
4. **Persist durable RCA:** If the investigation produces a confirmed production/preprod RCA in a repo using `.okf/`, ingest it per the `okf` skill.

## Critical Rules

- **NEVER hardcode, echo, log, or commit credentials:** Always read `KIBANA_URL`, `KIBANA_USERNAME`, `KIBANA_PASSWORD`, `KIBANA_SSL_VERIFY` from environment after `source ~/.shell_env`. Never print `KIBANA_PASSWORD` or raw `Authorization` headers in stdout, stderr, scratch files, or reports.
- **Read-only by default:** Only execute read/query endpoints (`_query`, `_search`, `_cat/indices`, `_resolve/index`, `_mapping`, `/api/status`). Never mutate Kibana saved objects, index templates, or Elasticsearch documents.
- **Avoid the 30-second Kibana proxy timeout:** Always bound queries with a tight `@timestamp` range AND project verified columns via `KEEP` on broad scans. Only omit `KEEP` when tightly filtered to a single `trace.id` AND `service.name` (with `LIMIT <= 30`).
- **Avoid the unmapped `error.*` 0-row trap on `traces-apm*`:** Never include `error.exception.message`, `error.log.message`, `error.id`, or `error.grouping_key` in `KEEP` when querying `traces-apm*` — ES|QL silently drops or returns 0 rows. Query `logs-apm*` (or `logs-apm.error*`) separately for APM error events and stack traces.
- **External HTTP spans often have NULL `url.domain`/`url.full`:** When searching outbound HTTP calls (e.g., Midtrans, Nobu, internal NLB ports), filter by `span.name` or `destination.address` rather than relying solely on `url.domain` / `url.full`.
- **Always state timezone explicitly:** Elasticsearch stores `@timestamp` in UTC (`Z`). Always show UTC and WIB (`UTC+7`) when correlating with user incident reports or local DB timestamps.
- **Never guess absence across uninstrumented hops:** If `logs-apm*` returns 0 rows or a downstream span has no child transaction, report it as an observability coverage gap — not proof that nothing happened.

## References

- `./references/apm-schema-and-gotchas.md` — Verified APM data streams, ECS field catalog, Console Proxy protocol, and production gotchas
- `./references/esql-and-dsl-cookbook.md` — Ready-to-use ES|QL and Elasticsearch Query DSL recipes for all 3 investigation workflows
- `./scripts/apm_cli.py` — Standalone Python 3 CLI for `health`, `services`, `search`, `trace`, `events`, `esql`, `dsl`
