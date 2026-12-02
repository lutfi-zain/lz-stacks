# Elastic APM Schema, Kibana Proxy Protocol & Production Gotchas

Reference guide for `lz-kibana-apm` covering Kibana Console Proxy mechanics, Elastic APM data streams, verified ECS field mappings, and real-world pitfalls encountered during microservice investigations.

---

## 1. Kibana Console Proxy Protocol

When direct Elasticsearch port access is unavailable or gated behind Kibana, all read-only Elasticsearch operations run through Kibana's Console Proxy endpoint:

| Operation | HTTP Method & Path | Payload |
| :--- | :--- | :--- |
| **Kibana Health** | `GET {KIBANA_URL}/api/status` | None |
| **ES\|QL Query** | `POST {KIBANA_URL}/api/console/proxy?path=_query&method=POST` | `{"query": "FROM traces-apm* \| ..."}` |
| **Query DSL Search** | `POST {KIBANA_URL}/api/console/proxy?path={index}/_search&method=POST` | `{"size": 50, "query": {...}}` |
| **Index Discovery** | `POST {KIBANA_URL}/api/console/proxy?path=_resolve/index/traces-apm*,logs-apm*&method=GET` | Empty body (`""`) |
| **Field Mapping** | `POST {KIBANA_URL}/api/console/proxy?path={index}/_mapping&method=GET` | Empty body (`""`) |

### Required Headers
- `Authorization: Basic base64("{KIBANA_USERNAME}:{KIBANA_PASSWORD}")`
- `kbn-xsrf: true` (mandatory on Kibana API/proxy calls; omitting causes HTTP 400)
- `Content-Type: application/json`

### TLS / SSL Verification
- Driven by `KIBANA_SSL_VERIFY`:
  - `false` / `0` / `no` (case-insensitive) → disable cert verification (`ssl.CERT_NONE`, `check_hostname = False`) for internal/self-signed corporate CAs.
  - Otherwise (default `true`) → verify server certificate via system CA store.

### Proxy Timeout Ceiling
- Kibana Console Proxy enforces an upstream gateway/proxy timeout of **~30 seconds**.
- Keep HTTP client timeout around `28–35s` and design queries so ES finishes in `<5s` (narrow `@timestamp`, push filters before `KEEP`/`STATS`, avoid full-doc scans on wide ranges).

---

## 2. Elastic APM Data Streams

| Data Stream Pattern | Primary Event Types (`processor.event`) | Key Contents |
| :--- | :--- | :--- |
| `traces-apm*` | `transaction`, `span` | Distributed trace tree, HTTP requests/responses, DB SQL spans, outbound HTTP/gRPC spans, latency (`*.duration.us`), `labels.*` |
| `logs-apm*` | `error`, application logs | Captured APM exceptions (`logs-apm.error*`: `error.exception.*`, `error.culprit`, `error.stack_trace`), correlated service logs (`logs-apm.app*`: `log.level`, `message`) |
| `metrics-apm*` | `metric` | Service/JVM/CLR/container runtime metrics and transaction metric summaries |

> **Important:** Not all services ship application logs to `logs-apm*`. Some services (e.g., certain .NET HIS services) only emit traces (`traces-apm*`) while writing application logs exclusively to AWS CloudWatch or a DB `LogApi` table. Zero rows in `logs-apm*` does **not** mean zero logs exist outside Kibana.

---

## 3. Verified Field Catalog

### Identity & Parent-Child Trace Linking (Hulu → Hilir)
| Field | Type | Role |
| :--- | :--- | :--- |
| `trace.id` | keyword | Shared 32-hex distributed trace identifier across all hops |
| `transaction.id` | keyword | Unique 16-hex ID of an inbound service transaction |
| `span.id` | keyword | Unique 16-hex ID of a span (on newer agents, transactions also carry `span.id == transaction.id`) |
| `parent.id` | keyword | ID of parent `span.id` or `transaction.id` — links upstream outbound span → downstream inbound transaction |
| `processor.event` | keyword | `"transaction"`, `"span"`, or `"error"` |
| `@timestamp` | date | ISO-8601 UTC event timestamp |
| `timestamp.us` | long | Epoch microseconds (precise ordering when multiple spans share the same millisecond) |

**Tree Linking Rule:**
1. Each `transaction` node key = `transaction.id` (also indexed by `span.id` if present).
2. Each `span` node key = `span.id`, linked under `parent.id` (fallback: `transaction.id`).
3. Cross-service handoff: Service A's outbound `span.id` equals Service B's inbound transaction `parent.id`.
4. `error` events and `logs-apm*` records attach to their matching `span.id` or `transaction.id` (fallback: trace root).

### Service & Infrastructure Context
- `service.name` (e.g., `kairos-pay-gateway`, `kairos-pay-digital-payment`, `kairos-be-admission-service`, `his-payment-service`, `mysiloam-api`)
- `service.environment` (common values: `production`, `preproduction`, `staging`, `uat`, `development`)
- `service.version`, `service.language.name`, `service.framework.name`, `service.node.name`
- `service.target.name`, `service.target.type`
- `container.id`, `host.hostname`, `host.ip`, `cloud.region`, `cloud.availability_zone`

### HTTP, URL & Payload Fields
- `http.request.method`, `http.response.status_code`, `http.version`
- `http.request.body.original` (captured request body; indexed for `MATCH` and `LIKE`)
- `labels.response_body`, `labels.response_header`, `labels.*` (custom agent labels when enabled)
- `url.path`, `url.full`, `url.original`, `url.domain`, `url.port`, `url.scheme`
- `destination.address`, `destination.port`
- `user.id`, `user.name`, `client.ip`, `source.ip`, `user_agent.original`

### Span & Database Fields
- `span.name` (e.g., `POST api.midtrans.com`, `SELECT FROM ms_parameter_level2`, `POST preprd-his-kairos-api`)
- `span.type` (`db`, `ext`, `app`, `cache`, `messaging`), `span.subtype` (`http`, `mssql`, `postgresql`, `redis`, `grpc`), `span.action` (`query`, `exec`, `request`)
- `span.db.statement`, `span.db.instance`, `span.db.type`, `span.db.user.name`
- `span.destination.service.resource`
- `span.duration.us`, `transaction.duration.us` (**microseconds**: divide by `1000.0` for `ms`, `1000000.0` for `s`)
- `span.composite.count`, `span.composite.sum.us` (compressed repeated spans, e.g., N+1 queries!)

### Outcome, Result & Error Fields
- On `traces-apm*`: `event.outcome` (`success`, `failure`, `unknown`), `transaction.result` (e.g., `HTTP 2xx`, `HTTP 5xx`), `http.response.status_code`.
- On `logs-apm*` (`logs-apm.error*`):
  - **Elastic APM 8.x error detection:** Many `logs-apm.error*` docs have `processor.event == null` and identify themselves via `data_stream.dataset == "apm.error"` (plus `error.id` / `error.exception`). Always match `data_stream.dataset == "apm.error" OR processor.event == "error"` rather than `processor.event == "error"` alone.
  - `error.id`, `error.grouping_key`, `error.culprit`
  - `error.exception.type`, `error.exception.message`, `error.exception.stacktrace` (nested array in raw `_source` via DSL with `filename`, `function`, `line.number`)
  - `error.log.message`, `error.log.level`
  - `log.level`, `message`

---

## 4. Battle-Tested Production Gotchas

### Gotcha 1: Broad Queries Without `KEEP` Hit the 30s Timeout
- **Symptom:** HTTP 504 / `Read timed out` after ~30 seconds.
- **Cause:** `traces-apm*` documents have 100+ columns (geo, cloud, user_agent, headers, large payloads). Omitting `KEEP` forces ES|QL to materialize every column across shards.
- **Fix:** Always include an explicit `KEEP` with only verified needed fields AND a tight `@timestamp` window. Omit `KEEP` **only** when narrowed to a single `trace.id` AND `service.name` with `LIMIT <= 30`.

### Gotcha 2: Unmapped `error.*` Fields in `KEEP` Return 0 Rows on `traces-apm*`
- **Symptom:** ES|QL returns 0 rows (or drops rows) for a `trace.id` you know exists.
- **Cause:** Putting `error.exception.message`, `error.log.message`, `error.id`, or `error.grouping_key` in `KEEP` against `traces-apm*` when those fields only live in `logs-apm.error*`.
- **Fix:** Keep `traces-apm*` projections strictly to trace/span fields (`@timestamp`, `processor.event`, `service.name`, `service.environment`, `transaction.*`, `span.*`, `parent.id`, `url.*`, `http.*`, `destination.*`, `event.outcome`, `user.*`, `trace.id`), and run a separate query against `logs-apm*` for error exceptions and logs.

### Gotcha 3: External Outbound HTTP Spans Often Have NULL `url.domain` / `url.full`
- **Symptom:** `WHERE url.domain LIKE "*midtrans*"` or `WHERE url.full LIKE "*nobu*"` returns 0 rows even though outbound calls happened.
- **Cause:** Several APM agents populate `span.name` (e.g., `POST api.midtrans.com`, `GET preprd-his-kairos-api`) and `destination.address` while leaving `url.domain` and `url.full` NULL on external spans.
- **Fix:** Filter outbound spans using `span.name LIKE "*target*" OR destination.address LIKE "*target*" OR url.full LIKE "*target*"`.

### Gotcha 4: `LIKE` vs `MATCH` on `http.request.body.original`
- Across multi-service `traces-apm*` data streams in Kibana 8.17+, `MATCH(http.request.body.original, "FDR462611170003")` can silently return **0 rows** on JSON payloads or hyphenated identifiers (e.g., `"46-FDR462611170003-20261117085200"` or mixed `keyword`/`text` mappings).
- **Fix:** Use `http.request.body.original LIKE "*TOKEN*"` inside a bounded `@timestamp` window as the reliable default (`--body-mode like`), and use `MATCH(...)` (`--body-mode match`) only when scanning wide windows for standalone full-text words.

### Gotcha 4b: Excluding Stacktraces in Bulk `logs-apm.error*` DSL Scans
- Individual APM error docs can carry multi-kilobyte `error.exception.stacktrace` + `error.log.stacktrace` arrays (with pre/post source context lines). Fetching 200+ unfiltered error docs via Console Proxy exceeds ~5 MB and triggers `IncompleteRead`.
- **Fix:** Always exclude `error.exception.stacktrace` and `error.log.stacktrace` in `_source.excludes` for bulk error clustering, and fetch full stacktraces only when inspecting a specific `trace.id`.

### Gotcha 5: Upstream Error Masking
- In layered microservices (e.g., `FE → gateway → wrapper → downstream service`), a downstream service frequently returns **HTTP 400 or 500** while the wrapper/gateway catches it and responds **HTTP 200** with an application-level error code (`ResponseCode: "EX"` or `"99"`).
- Searching only `http.response.status_code >= 400` on the gateway will miss masked failures! Always inspect downstream hops or search by request identifier / business error logs.

### Gotcha 6: Missing Instrumentation vs Missing Traffic
- If Service A has an outbound span `POST downstream-host:7781` lasting 30s, but no child `transaction` exists in APM for Service B, Service B likely does **not** have an active Elastic APM agent (or sampling dropped it). Never claim Service B didn't receive the call — check the span's `destination.address`, `http.response.status_code`, and duration, then verify via CloudWatch / DB logs if needed.

### Gotcha 7: WIB vs UTC Timezone Drift
- Incident tickets, WhatsApp reports, and Indonesian hospital DB timestamps (`HelperClass.WIBTime()`) are almost always **WIB (`UTC+7`)**, whereas Elastic APM `@timestamp` is always **UTC (`Z`)**.
- Example: `2026-11-17 15:52:00 WIB` = `2026-11-17T08:52:00.000Z`. Always subtract 7 hours when converting WIB → UTC (or pass `+07:00` to `apm_cli.py`, which converts automatically).

### Gotcha 8: Kibana APM Deep-Link Format
Provide clickable Kibana links in reports using:
```text
{KIBANA_URL}/app/apm/services/{service.name}/transactions/view?traceId={trace.id}
```
(Optionally append `&environment={service.environment}&rangeFrom={iso_start}&rangeTo={iso_end}` when narrowing UI view.)
