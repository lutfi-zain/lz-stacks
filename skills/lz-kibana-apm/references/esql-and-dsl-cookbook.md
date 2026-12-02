# ES|QL & Elasticsearch Query DSL Cookbook for Elastic APM

Verified query patterns for `lz-kibana-apm` across all three core investigation workflows. Every query is designed to execute fast (`<3s`) through Kibana Console Proxy without triggering the 30s proxy timeout or unmapped-field traps.

---

## Workflow 1: Trace dari Hulu ke Hilir (End-to-End Trace)

### 1A. Full Distributed Trace Skeleton (Transactions + Spans)
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-17T08:50:00.000Z" AND @timestamp <= "2026-11-17T09:00:00.000Z"
| WHERE trace.id == "<TRACE_ID>"
| EVAL dur_ms = ROUND(COALESCE(span.duration.us, transaction.duration.us) / 1000.0, 2)
| KEEP @timestamp, timestamp.us, processor.event, service.name, service.environment,
       service.version, transaction.id, transaction.name, span.id, parent.id,
       span.name, span.type, span.subtype, http.request.method, url.path, url.full,
       destination.address, destination.port, http.response.status_code,
       event.outcome, transaction.result, dur_ms, user.name,
       http.request.body.original, span.db.statement
| SORT @timestamp ASC, timestamp.us ASC
| LIMIT 500
```

### 1B. Correlated Errors & Logs for the Same Trace (`logs-apm*`)
```esql
FROM logs-apm*
| WHERE @timestamp >= "2026-11-17T08:50:00.000Z" AND @timestamp <= "2026-11-17T09:00:00.000Z"
| WHERE trace.id == "<TRACE_ID>"
| KEEP @timestamp, processor.event, service.name, service.environment,
       transaction.id, span.id, log.level, message,
       error.exception.type, error.exception.message, error.culprit, error.log.message
| SORT @timestamp ASC
| LIMIT 100
```

### 1C. Full Raw Document Inspection for One Service in a Trace (Headers, Labels, Container)
Omit `KEEP` **only** when filtering tightly by both `trace.id` and `service.name`:
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-17T08:54:30.000Z" AND @timestamp <= "2026-11-17T08:54:40.000Z"
| WHERE trace.id == "<TRACE_ID>" AND service.name == "kairos-pay-digital-payment"
| SORT @timestamp ASC
| LIMIT 25
```

### 1D. Locate Trace Timestamp When Date Range Is Unknown (DSL `_search`)
POST `path=traces-apm*/_search&method=POST`:
```json
{
  "size": 50,
  "query": { "term": { "trace.id": "<TRACE_ID>" } },
  "sort": [{ "@timestamp": { "order": "asc" } }],
  "_source": [
    "@timestamp", "timestamp.us", "processor.event", "service",
    "transaction", "span", "parent", "url", "http", "destination",
    "event", "user", "labels"
  ]
}
```

### 1E. Follow Child Hops by `parent.id` (DSL `_search`)
Useful when a trace spans slightly across windows or verifying if an outbound span spawned a downstream transaction:
```json
{
  "size": 20,
  "query": { "term": { "parent.id": "<OUTBOUND_SPAN_ID>" } },
  "_source": ["@timestamp", "trace.id", "service.name", "processor.event", "transaction.name", "url.path", "http.response.status_code"]
}
```

---

## Workflow 2: Mencari Trace (Env, Date Range, Body, URL, SQL, Latency)

### 2A. Search by Environment + Date Range + Request Body (`http.request.body.original`)
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-17T08:50:00.000Z" AND @timestamp <= "2026-11-17T09:10:00.000Z"
| WHERE service.environment == "preproduction"
| WHERE MATCH(http.request.body.original, "FDR462611170003")
| EVAL dur_ms = ROUND(COALESCE(span.duration.us, transaction.duration.us) / 1000.0, 2)
| KEEP @timestamp, processor.event, service.name, service.environment,
       transaction.name, url.path, http.request.method, http.response.status_code,
       event.outcome, dur_ms, http.request.body.original, trace.id
| SORT @timestamp ASC
| LIMIT 50
```

### 2B. Search by Substring in Body + Endpoint URL (`LIKE` Fallback)
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-11T03:40:00.000Z" AND @timestamp <= "2026-11-11T04:40:00.000Z"
| WHERE service.environment == "production" AND service.name == "kairos-pay-wrapper-emr"
| WHERE (url.path LIKE "*medical-record*" OR url.full LIKE "*medical-record*")
| WHERE http.request.body.original LIKE "*ec8be460-b175-42e4*"
| KEEP @timestamp, service.name, transaction.name, url.path, http.response.status_code,
       event.outcome, http.request.body.original, trace.id
| SORT @timestamp ASC
| LIMIT 50
```

### 2C. Search Across Both Request Body AND SQL Statements (`span.db.statement`)
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-02T04:10:00.000Z" AND @timestamp <= "2026-11-02T04:15:00.000Z"
| WHERE MATCH(http.request.body.original, "<IDENTIFIER>")
     OR MATCH(span.db.statement, "<IDENTIFIER>")
| KEEP @timestamp, processor.event, service.name, service.environment,
       transaction.name, span.name, url.path, http.response.status_code,
       http.request.body.original, span.db.statement, trace.id
| SORT @timestamp ASC
| LIMIT 50
```

### 2D. Search Outbound External Calls (Midtrans, Nobu, Internal Port)
Remember `url.domain`/`url.full` may be NULL on external spans — always include `span.name` and `destination.address`:
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-10T02:37:00.000Z" AND @timestamp <= "2026-11-10T02:55:00.000Z"
| WHERE service.environment == "production" AND service.name == "his-payment-service"
| WHERE span.name LIKE "*midtrans*" OR destination.address LIKE "*midtrans*"
| EVAL dur_ms = ROUND(span.duration.us / 1000.0, 2)
| KEEP @timestamp, service.name, span.name, span.type, span.subtype,
       destination.address, http.response.status_code, dur_ms, trace.id
| SORT @timestamp ASC
| LIMIT 50
```

### 2E. Discover Active Services & Environments in Window
```esql
FROM traces-apm*
| WHERE @timestamp >= NOW() - 1 hour
| WHERE processor.event == "transaction"
| STATS tx_count = COUNT(), err_count = COUNT(CASE(http.response.status_code >= 400 OR event.outcome == "failure", 1, null))
    BY service.environment, service.name
| SORT tx_count DESC
| LIMIT 100
```

---

## Workflow 3: Analisa Events (Stats, Errors, Latency, Spikes, Logs)

### 3A. Event Volume & Outcome Summary
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-16T00:00:00.000Z" AND @timestamp <= "2026-11-16T06:00:00.000Z"
| WHERE service.environment == "preproduction"
| STATS events = COUNT()
    BY service.name, processor.event, event.outcome, http.response.status_code
| SORT events DESC
| LIMIT 100
```

### 3B. Endpoint Latency Percentiles (p50 / p95 / p99 / Max) & Error Counts
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-16T00:00:00.000Z" AND @timestamp <= "2026-11-16T06:00:00.000Z"
| WHERE service.environment == "preproduction"
    AND service.name == "kairos-pay-wrapper-hope"
    AND processor.event == "transaction"
| EVAL dur_ms = transaction.duration.us / 1000.0
| STATS calls = COUNT(),
        p50_ms = ROUND(PERCENTILE(dur_ms, 50), 1),
        p95_ms = ROUND(PERCENTILE(dur_ms, 95), 1),
        p99_ms = ROUND(PERCENTILE(dur_ms, 99), 1),
        max_ms = ROUND(MAX(dur_ms), 1),
        avg_ms = ROUND(AVG(dur_ms), 1)
    BY transaction.name, url.path, http.response.status_code
| SORT calls DESC
| LIMIT 50
```

### 3C. Time-Bucketed Traffic, Errors & Timeout Spike Detection
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-16T00:00:00.000Z" AND @timestamp <= "2026-11-16T06:00:00.000Z"
| WHERE service.environment == "preproduction"
    AND service.name == "kairos-pay-wrapper-hope"
    AND processor.event == "transaction"
| EVAL dur_ms = transaction.duration.us / 1000.0,
       is_err = CASE(http.response.status_code >= 400 OR event.outcome == "failure", 1, 0),
       is_slow = CASE(dur_ms >= 5000, 1, 0)
| STATS calls = COUNT(),
        errors = SUM(is_err),
        slow_5s = SUM(is_slow),
        p95_ms = ROUND(PERCENTILE(dur_ms, 95), 1),
        max_ms = ROUND(MAX(dur_ms), 1)
    BY bucket = BUCKET(@timestamp, 5 minutes)
| SORT bucket ASC
| LIMIT 200
```

### 3D. Error Event Clustering (`logs-apm*` Exceptions)
```esql
FROM logs-apm*
| WHERE @timestamp >= "2026-11-16T00:00:00.000Z" AND @timestamp <= "2026-11-16T06:00:00.000Z"
| WHERE (data_stream.dataset == "apm.error" OR processor.event == "error") AND service.environment == "production"
| STATS count = COUNT(),
        first_seen = MIN(@timestamp),
        last_seen = MAX(@timestamp),
        sample_trace = VALUES(trace.id)
    BY service.name, error.exception.type, error.exception.message, error.culprit
| SORT count DESC
| LIMIT 50
```
> Note: If `VALUES(trace.id)` returns too many items on high-volume clusters, omit `sample_trace` in the `STATS` query and fetch the latest 5 matching `trace.id` rows in a second `LIMIT 5` query.

### 3E. Top Slowest Spans (DB Queries & Outbound HTTP Bottlenecks)
```esql
FROM traces-apm*
| WHERE @timestamp >= "2026-11-16T00:00:00.000Z" AND @timestamp <= "2026-11-16T06:00:00.000Z"
| WHERE service.environment == "preproduction"
    AND processor.event == "span"
    AND span.duration.us >= 5000000
| EVAL dur_ms = ROUND(span.duration.us / 1000.0, 1)
| KEEP @timestamp, service.name, span.name, span.type, span.subtype,
       destination.address, http.response.status_code, dur_ms,
       span.db.statement, trace.id
| SORT dur_ms DESC
| LIMIT 30
```

### 3F. Application Logs Search (`logs-apm*`)
```esql
FROM logs-apm*
| WHERE @timestamp >= "2026-11-13T02:00:00.000Z" AND @timestamp <= "2026-11-13T03:00:00.000Z"
| WHERE service.name == "msm-be-ps-subscriber"
| WHERE MATCH(message, "disabled")
| KEEP @timestamp, service.name, service.environment, log.level, message, trace.id, transaction.id
| SORT @timestamp ASC
| LIMIT 50
```
