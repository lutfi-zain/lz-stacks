#!/usr/bin/env python3
"""
lz-kibana-apm — Kibana / Elastic APM Forensic Investigation CLI

Zero-dependency Python 3 CLI for investigating Elastic APM via Kibana Console Proxy
(ES|QL `_query` and Elasticsearch Query DSL `_search`).

Security:
  Reads credentials exclusively from environment variables (or optional .env / --env-file):
    KIBANA_URL, KIBANA_USERNAME, KIBANA_PASSWORD, KIBANA_SSL_VERIFY
  Never prints passwords or Auth headers.

Workflows:
  1. trace    — End-to-end distributed trace reconstruction (hulu -> hilir)
  2. search   — Multi-criteria trace discovery (env, date range, body, url, sql, span, status, latency)
  3. events   — Event analysis (summary, endpoints, errors, timeline, slow, logs)
  4. services — Active services & environments discovery
  5. health   — Credential & Kibana/ES connectivity verification
  6. esql     — Direct ES|QL execution via Kibana Console Proxy
  7. dsl      — Direct Elasticsearch Query DSL execution via Kibana Console Proxy
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WIB_TZ = timezone(timedelta(hours=7))
DEFAULT_TIMEOUT = 28
DEFAULT_ENV_FILES = (".env", os.path.expanduser("~/.shell_env"))

# Safe, verified core fields for traces-apm* ES|QL KEEP (avoids 30s timeout and unmapped error.* 0-row trap)
SAFE_TRACE_KEEP = [
    "@timestamp",
    "timestamp.us",
    "processor.event",
    "service.name",
    "service.environment",
    "service.version",
    "transaction.id",
    "transaction.name",
    "transaction.duration.us",
    "transaction.result",
    "span.id",
    "parent.id",
    "span.name",
    "span.type",
    "span.subtype",
    "span.duration.us",
    "http.request.method",
    "url.path",
    "url.full",
    "destination.address",
    "destination.port",
    "http.response.status_code",
    "event.outcome",
    "user.name",
    "http.request.body.original",
    "span.db.statement",
    "trace.id",
]

UNMAPPED_TRACES_ERROR_FIELDS = (
    "error.exception.message",
    "error.exception.type",
    "error.log.message",
    "error.id",
    "error.grouping_key",
    "error.culprit",
)


# ---------------------------------------------------------------------------
# Environment & Config Loading
# ---------------------------------------------------------------------------

def parse_shell_env_file(path: str) -> Dict[str, str]:
    """Safely parse simple KEY=VALUE / export KEY=VALUE lines without executing shell code."""
    values: Dict[str, str] = {}
    p = Path(path).expanduser()
    if not p.is_file():
        return values
    line_re = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")
    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = line_re.match(raw)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        else:
            # Strip trailing inline comments for unquoted values
            if " #" in val:
                val = val.split(" #", 1)[0].strip()
        values[key] = val
    return values


def load_kibana_config(env_file: Optional[str] = None) -> Dict[str, Any]:
    """Load KIBANA_* config from os.environ, optionally falling back to --env-file, .env, or ~/.shell_env."""
    keys = ("KIBANA_URL", "KIBANA_USERNAME", "KIBANA_PASSWORD", "KIBANA_SSL_VERIFY")
    cfg = {k: os.environ.get(k, "") for k in keys}
    missing = [k for k in ("KIBANA_URL", "KIBANA_USERNAME", "KIBANA_PASSWORD") if not cfg[k]]
    loaded_from_file = False
    candidates = (env_file,) if env_file else DEFAULT_ENV_FILES
    if missing:
        for candidate in candidates:
            file_vals = parse_shell_env_file(candidate)
            if not file_vals:
                continue
            for k in keys:
                if not cfg[k] and file_vals.get(k):
                    cfg[k] = file_vals[k]
                    loaded_from_file = True
            if all(cfg[k] for k in ("KIBANA_URL", "KIBANA_USERNAME", "KIBANA_PASSWORD")):
                break

    ssl_raw = (cfg.get("KIBANA_SSL_VERIFY") or "true").strip().lower()
    ssl_verify = ssl_raw not in ("false", "0", "no", "off")
    return {
        "url": cfg["KIBANA_URL"].rstrip("/"),
        "username": cfg["KIBANA_USERNAME"],
        "password": cfg["KIBANA_PASSWORD"],
        "ssl_verify": ssl_verify,
        "ssl_verify_raw": cfg.get("KIBANA_SSL_VERIFY") or "(default: true)",
        "loaded_from_file": loaded_from_file,
    }


# ---------------------------------------------------------------------------
# Time & Parsing Utilities
# ---------------------------------------------------------------------------

def parse_tz_offset(tz_str: str) -> timezone:
    s = tz_str.strip().upper()
    if s in ("Z", "UTC", "+00:00", "0"):
        return timezone.utc
    if s == "WIB":
        return WIB_TZ
    m = re.match(r"^([+-])(\d{2}):?(\d{2})$", s)
    if not m:
        raise ValueError(f"Invalid timezone offset '{tz_str}'. Use e.g. '+07:00', 'UTC', or 'WIB'.")
    sign = 1 if m.group(1) == "+" else -1
    hours, minutes = int(m.group(2)), int(m.group(3))
    return timezone(timedelta(minutes=sign * (hours * 60 + minutes)))


def parse_duration(spec: str) -> timedelta:
    """Parse compact durations like 15m, 2h, 1d, 30s, 1w."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([smhdw])\s*$", spec.lower())
    if not m:
        raise ValueError(f"Invalid duration '{spec}'. Examples: 30s, 15m, 2h, 7d, 1w.")
    val = float(m.group(1))
    unit = m.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]
    return timedelta(seconds=val * mult)


def duration_to_esql_interval(spec: str) -> str:
    m = re.match(r"^\s*(\d+)\s*([smhdw])\s*$", spec.lower())
    if not m:
        raise ValueError(f"Invalid ES|QL bucket interval '{spec}'. Examples: 1m, 5m, 15m, 1h, 1d.")
    n = int(m.group(1))
    unit_map = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
    return f"{n} {unit_map[m.group(2)]}"


def parse_timestamp(ts_str: str, default_tz: timezone = WIB_TZ) -> datetime:
    """Parse ISO-8601 (UTC or offset) or 'YYYY-MM-DD HH:MM:SS' into UTC-aware datetime."""
    s = ts_str.strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    elif s.upper().endswith(" WIB"):
        s = s[:-4].strip() + "+07:00"
    s = s.replace(" ", "T", 1) if len(s) >= 11 and s[10] == " " else s
    if len(s) == 10 and re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        s = s + "T00:00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(timezone.utc)


def fmt_iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def fmt_wib_utc(ts_iso: Optional[str]) -> str:
    if not ts_iso:
        return "-"
    try:
        dt = parse_timestamp(ts_iso, timezone.utc)
        wib = dt.astimezone(WIB_TZ).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        utc = dt.astimezone(timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        return f"{wib} WIB ({utc}Z)"
    except Exception:
        return str(ts_iso)


def fmt_short_wib(ts_iso: Optional[str]) -> str:
    if not ts_iso:
        return "-"
    try:
        dt = parse_timestamp(ts_iso, timezone.utc)
        return dt.astimezone(WIB_TZ).strftime("%H:%M:%S.%f")[:-3]
    except Exception:
        return str(ts_iso)


def resolve_time_window(
    from_str: Optional[str],
    to_str: Optional[str],
    last_str: Optional[str],
    around_str: Optional[str],
    window_str: Optional[str],
    default_tz: timezone,
    default_last: Optional[str] = "1h",
) -> Tuple[Optional[str], Optional[str]]:
    """Resolve CLI time flags into (start_iso_utc, end_iso_utc)."""
    now_utc = datetime.now(timezone.utc)
    if around_str:
        center = parse_timestamp(around_str, default_tz)
        delta = parse_duration(window_str or "15m")
        return fmt_iso_utc(center - delta), fmt_iso_utc(center + delta)
    if from_str or to_str:
        start_dt = parse_timestamp(from_str, default_tz) if from_str else (now_utc - parse_duration(last_str or "1h"))
        end_dt = parse_timestamp(to_str, default_tz) if to_str else now_utc
        if end_dt < start_dt:
            raise ValueError(f"--to ({fmt_iso_utc(end_dt)}) is earlier than --from ({fmt_iso_utc(start_dt)}).")
        return fmt_iso_utc(start_dt), fmt_iso_utc(end_dt)
    if last_str:
        delta = parse_duration(last_str)
        return fmt_iso_utc(now_utc - delta), fmt_iso_utc(now_utc)
    if default_last:
        delta = parse_duration(default_last)
        return fmt_iso_utc(now_utc - delta), fmt_iso_utc(now_utc)
    return None, None


def extract_trace_id(raw: str) -> str:
    """Accept raw trace.id or full Kibana APM URL containing traceId=..."""
    s = raw.strip()
    if "traceId=" in s:
        parsed = urllib.parse.urlparse(s)
        qs = urllib.parse.parse_qs(parsed.query)
        if qs.get("traceId"):
            return qs["traceId"][0].strip()
        m = re.search(r"traceId=([0-9a-fA-F]+)", s)
        if m:
            return m.group(1)
    return s


def escape_esql_str(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"')


def esql_string_filter(field: str, spec: str, default_contains: bool = False) -> str:
    """Build ES|QL filter for exact, wildcard (*), or comma-separated multi-values."""
    parts = [p.strip() for p in spec.split(",") if p.strip()]
    clauses = []
    for p in parts:
        if "*" in p or "?" in p:
            clauses.append(f'{field} LIKE "{escape_esql_str(p)}"')
        elif default_contains:
            clauses.append(f'{field} LIKE "*{escape_esql_str(p)}*"')
        else:
            clauses.append(f'{field} == "{escape_esql_str(p)}"')
    if not clauses:
        return ""
    return "(" + " OR ".join(clauses) + ")" if len(clauses) > 1 else clauses[0]


def esql_status_filter(spec: str) -> str:
    """Support 500, 400,500, >=400, <500, 4xx, 5xx, 2xx."""
    s = spec.strip().lower()
    if re.match(r"^[1-5]xx$", s):
        lo = int(s[0]) * 100
        return f"(http.response.status_code >= {lo} AND http.response.status_code < {lo + 100})"
    m = re.match(r"^(>=|<=|>|<|==|!=)\s*(\d{3})$", s)
    if m:
        return f"http.response.status_code {m.group(1)} {int(m.group(2))}"
    codes = [c.strip() for c in s.split(",") if c.strip()]
    if all(c.isdigit() for c in codes):
        if len(codes) == 1:
            return f"http.response.status_code == {int(codes[0])}"
        return f"http.response.status_code IN ({', '.join(str(int(c)) for c in codes)})"
    raise ValueError(f"Unsupported --status expression '{spec}'. Use e.g. 500, 400,500, >=400, 4xx, 5xx.")


def flatten_dict(d: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    """Flatten nested Elasticsearch _source dict to ECS dotted keys."""
    out: Dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten_dict(v, key))
        else:
            out[key] = v
    return out


def is_error_doc(doc: Dict[str, Any]) -> bool:
    """Detect APM error docs across both Elastic APM 8.x (data_stream.dataset=apm.error) and legacy (processor.event=error)."""
    if doc.get("processor.event") == "error":
        return True
    if doc.get("data_stream.dataset") == "apm.error":
        return True
    if doc.get("error.id") or doc.get("error.exception") or doc.get("error.exception.type"):
        return True
    return False


def normalize_error_doc(flat: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize nested error.exception array (common in raw _source DSL) into readable fields."""
    ex = flat.get("error.exception")
    if isinstance(ex, list) and ex:
        first = ex[0] if isinstance(ex[0], dict) else {}
        flat.setdefault("error.exception.type", first.get("type"))
        flat.setdefault("error.exception.message", first.get("message"))
        if first.get("stacktrace") and "error.exception.stacktrace_summary" not in flat:
            frames = []
            for fr in first["stacktrace"][:6]:
                if isinstance(fr, dict):
                    fn = fr.get("function") or "?"
                    filename = fr.get("filename") or fr.get("abs_path") or ""
                    line_obj = fr.get("line")
                    lineno = line_obj.get("number") if isinstance(line_obj, dict) else (fr.get("lineno") or "")
                    if filename and lineno:
                        frames.append(f"{fn} ({filename}:{lineno})")
                    elif filename:
                        frames.append(f"{fn} ({filename})")
                    else:
                        frames.append(fn)
            flat["error.exception.stacktrace_summary"] = " <- ".join(frames)
    return flat


def truncate(text: Any, max_len: int = 160) -> str:
    if text is None:
        return ""
    s = str(text).replace("\r", " ").replace("\n", " ").strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 1] + "…"


def print_table(headers: List[str], rows: List[List[Any]], max_col_width: int = 80) -> None:
    if not rows:
        print("(no rows)")
        return
    str_rows = [[truncate(c, max_col_width) for c in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in str_rows:
        for i, cell in enumerate(r):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))
    fmt = " | ".join(f"{{:<{w}}}" for w in widths)
    sep = "-+-".join("-" * w for w in widths)
    print(fmt.format(*headers))
    print(sep)
    for r in str_rows:
        padded = r + [""] * (len(headers) - len(r))
        print(fmt.format(*padded[: len(headers)]))


def build_kibana_trace_url(base_url: str, service_name: Optional[str], trace_id: str) -> str:
    if not base_url or not trace_id:
        return ""
    svc = urllib.parse.quote(service_name or "unknown", safe="")
    return f"{base_url.rstrip('/')}/app/apm/services/{svc}/transactions/view?traceId={trace_id}"


# ---------------------------------------------------------------------------
# Kibana HTTP / Console Proxy Client
# ---------------------------------------------------------------------------

class KibanaClient:
    def __init__(self, cfg: Dict[str, Any], timeout: int = DEFAULT_TIMEOUT, show_query: bool = False):
        self.base_url = cfg["url"]
        self.username = cfg["username"]
        self.password = cfg["password"]
        self.ssl_verify = cfg["ssl_verify"]
        self.timeout = timeout
        self.show_query = show_query

        missing = [
            name
            for name, val in (
                ("KIBANA_URL", self.base_url),
                ("KIBANA_USERNAME", self.username),
                ("KIBANA_PASSWORD", self.password),
            )
            if not val
        ]
        if missing:
            raise RuntimeError(
                f"Missing required environment variable(s): {', '.join(missing)}. "
                "Export them in your shell, add them to .env, or pass --env-file <path>."
            )

        token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("ascii")
        self._auth_header = f"Basic {token}"
        self._ssl_ctx = ssl.create_default_context()
        if not self.ssl_verify:
            self._ssl_ctx.check_hostname = False
            self._ssl_ctx.verify_mode = ssl.CERT_NONE

    def _request(
        self,
        url: str,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
    ) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else (b"" if method == "POST" else None)
        headers = {
            "Authorization": self._auth_header,
            "kbn-xsrf": "true",
            "Accept": "application/json",
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, context=self._ssl_ctx, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            hint = ""
            if e.code == 401:
                hint = " (Authentication failed — check KIBANA_USERNAME/KIBANA_PASSWORD)"
            elif e.code == 403:
                hint = " (Forbidden — user lacks read permission for this index/API)"
            elif e.code == 504:
                hint = " (Gateway timeout ~30s — narrow @timestamp window or add explicit KEEP/filters)"
            raise RuntimeError(f"Kibana HTTP {e.code}{hint}: {body[:600]}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Network error contacting {self.base_url}: {e.reason}. "
                "(Verify VPN/network connectivity and KIBANA_URL)"
            ) from None
        except TimeoutError:
            raise RuntimeError(
                f"Request timed out after {self.timeout}s. Narrow @timestamp range or reduce LIMIT."
            ) from None

    def get_status(self) -> Dict[str, Any]:
        return self._request(f"{self.base_url}/api/status", method="GET")

    def proxy(self, es_path: str, method: str = "POST", payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        qs = urllib.parse.urlencode({"path": es_path, "method": method})
        url = f"{self.base_url}/api/console/proxy?{qs}"
        return self._request(url, method="POST", payload=payload)

    def esql(self, query: str, drop_nulls: bool = False) -> Tuple[List[str], List[Dict[str, Any]], Dict[str, Any]]:
        if self.show_query:
            print("[ES|QL]", query.strip(), file=sys.stderr)
        res = self.proxy("_query", method="POST", payload={"query": query})
        cols = [c["name"] for c in res.get("columns", [])]
        rows: List[Dict[str, Any]] = []
        for vals in res.get("values", []):
            if drop_nulls:
                rows.append({k: v for k, v in zip(cols, vals) if v is not None})
            else:
                rows.append(dict(zip(cols, vals)))
        return cols, rows, res

    def dsl(self, index: str, body: Dict[str, Any]) -> Dict[str, Any]:
        if self.show_query:
            print(f"[DSL {index}]", json.dumps(body), file=sys.stderr)
        return self.proxy(f"{index}/_search", method="POST", payload=body)


# ---------------------------------------------------------------------------
# Hulu -> Hilir Trace Reconstruction Engine (Pure Logic, Unit-Testable)
# ---------------------------------------------------------------------------

def _doc_sort_key(doc: Dict[str, Any]) -> Tuple[int, str, int]:
    ts_us = doc.get("timestamp.us")
    if ts_us is not None:
        try:
            ts_int = int(ts_us)
        except Exception:
            ts_int = 0
    else:
        ts_str = doc.get("@timestamp") or ""
        try:
            ts_int = int(parse_timestamp(ts_str, timezone.utc).timestamp() * 1_000_000)
        except Exception:
            ts_int = 0
    # Transactions come before spans if identical microsecond timestamp
    ev_rank = 0 if doc.get("processor.event") == "transaction" else 1
    return (ts_int, str(doc.get("@timestamp") or ""), ev_rank)


def _doc_dur_ms(doc: Dict[str, Any]) -> Optional[float]:
    raw = doc.get("span.duration.us")
    if raw is None:
        raw = doc.get("transaction.duration.us")
    if raw is None:
        return None
    try:
        return round(float(raw) / 1000.0, 2)
    except Exception:
        return None


def _doc_node_id(doc: Dict[str, Any], idx: int) -> str:
    ev = doc.get("processor.event")
    if ev == "transaction":
        return str(doc.get("transaction.id") or doc.get("span.id") or f"tx-{idx}")
    if ev == "span":
        return str(doc.get("span.id") or f"sp-{idx}")
    return str(doc.get("error.id") or doc.get("span.id") or f"ev-{idx}")


def build_trace_tree(
    trace_docs: List[Dict[str, Any]],
    log_docs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Reconstruct parent-child distributed trace tree (hulu -> hilir), detect
    cross-service hops, bottlenecks, uninstrumented downstream spans, and error masking.
    """
    log_docs = log_docs or []
    sorted_docs = sorted(trace_docs, key=_doc_sort_key)

    nodes: Dict[str, Dict[str, Any]] = {}
    span_alias: Dict[str, str] = {}
    tx_nodes: List[Dict[str, Any]] = []

    for i, doc in enumerate(sorted_docs):
        nid = _doc_node_id(doc, i)
        # Avoid key collision when transaction.id == span.id on a transaction vs child span
        if nid in nodes:
            nid = f"{nid}#{i}"
        ts_us, _, _ = _doc_sort_key(doc)
        node = {
            "id": nid,
            "raw_span_id": doc.get("span.id"),
            "raw_tx_id": doc.get("transaction.id"),
            "parent_id": doc.get("parent.id"),
            "event": doc.get("processor.event") or "unknown",
            "service": doc.get("service.name") or "unknown",
            "env": doc.get("service.environment") or "",
            "version": doc.get("service.version") or "",
            "name": doc.get("transaction.name") if doc.get("processor.event") == "transaction" else (doc.get("span.name") or doc.get("transaction.name") or "-"),
            "span_type": doc.get("span.type") or "",
            "span_subtype": doc.get("span.subtype") or "",
            "method": doc.get("http.request.method") or "",
            "url_path": doc.get("url.path") or "",
            "url_full": doc.get("url.full") or "",
            "dest": _fmt_dest(doc.get("destination.address"), doc.get("destination.port")),
            "status": doc.get("http.response.status_code"),
            "outcome": doc.get("event.outcome") or "",
            "result": doc.get("transaction.result") or "",
            "dur_ms": _doc_dur_ms(doc),
            "ts": doc.get("@timestamp") or "",
            "ts_us": ts_us,
            "body": doc.get("http.request.body.original"),
            "response_body": doc.get("labels.response_body"),
            "sql": doc.get("span.db.statement"),
            "user": doc.get("user.name") or doc.get("user.id") or "",
            "composite_count": doc.get("span.composite.count"),
            "children": [],
            "attached_logs": [],
            "flags": [],
        }
        nodes[nid] = node
        if node["event"] == "transaction":
            tx_nodes.append(node)
            if node["raw_tx_id"]:
                span_alias[str(node["raw_tx_id"])] = nid
            if node["raw_span_id"]:
                span_alias[str(node["raw_span_id"])] = nid
        elif node["raw_span_id"]:
            span_alias[str(node["raw_span_id"])] = nid

    roots: List[Dict[str, Any]] = []
    for nid, node in nodes.items():
        pid = node["parent_id"]
        parent_nid = span_alias.get(str(pid)) if pid else None
        if not parent_nid and node["event"] == "span" and node["raw_tx_id"]:
            parent_nid = span_alias.get(str(node["raw_tx_id"]))
        if parent_nid and parent_nid != nid and parent_nid in nodes:
            nodes[parent_nid]["children"].append(node)
            node["_parent_nid"] = parent_nid
        else:
            roots.append(node)

    # Sort children chronologically
    for n in nodes.values():
        n["children"].sort(key=lambda x: (x["ts_us"], 0 if x["event"] == "transaction" else 1))
    roots.sort(key=lambda x: (x["ts_us"], 0 if x["event"] == "transaction" else 1))

    # Attach logs & error events to matching span/transaction
    orphan_logs: List[Dict[str, Any]] = []
    for raw_log in log_docs:
        l = normalize_error_doc(dict(raw_log))
        target_nid = None
        for key in ("span.id", "transaction.id"):
            val = l.get(key)
            if val and str(val) in span_alias:
                target_nid = span_alias[str(val)]
                break
        if target_nid and target_nid in nodes:
            nodes[target_nid]["attached_logs"].append(l)
        else:
            orphan_logs.append(l)

    min_ts_us = min((n["ts_us"] for n in nodes.values() if n["ts_us"] > 0), default=0)
    for n in nodes.values():
        n["offset_ms"] = round((n["ts_us"] - min_ts_us) / 1000.0, 1) if (min_ts_us and n["ts_us"]) else 0.0

    # Detect alerts: error masking, uninstrumented external HTTP hops, bottlenecks
    alerts: List[str] = []
    root_max_dur = max((r["dur_ms"] or 0.0 for r in roots), default=0.0)

    def node_failed(n: Dict[str, Any]) -> bool:
        st = n.get("status")
        if isinstance(st, (int, float)) and st >= 400:
            return True
        if str(n.get("outcome") or "").lower() == "failure":
            return True
        if any(is_error_doc(l) for l in n.get("attached_logs", [])):
            return True
        return False

    def has_failed_descendant(n: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        for ch in n["children"]:
            if node_failed(ch):
                return ch
            deep = has_failed_descendant(ch)
            if deep:
                return deep
        return None

    for n in nodes.values():
        # Uninstrumented outbound HTTP span?
        if (
            n["event"] == "span"
            and n["span_type"] in ("ext", "external")
            and n["span_subtype"] == "http"
            and not any(ch["event"] == "transaction" for ch in n["children"])
        ):
            n["flags"].append("UNINSTRUMENTED_OR_EXTERNAL")

        # Bottleneck span (>50% of root duration and >= 500ms)
        if (
            n["event"] == "span"
            and n["dur_ms"] is not None
            and n["dur_ms"] >= 500.0
            and root_max_dur > 0
            and (n["dur_ms"] / root_max_dur) >= 0.5
            and not n["children"]
        ):
            n["flags"].append("BOTTLENECK")
            pct = round((n["dur_ms"] / root_max_dur) * 100.0, 1)
            alerts.append(
                f"BOTTLENECK: `{n['service']}` span `{n['name']}` took {n['dur_ms']:.1f}ms ({pct}% of root {root_max_dur:.1f}ms)."
            )

        # Error masking: upstream transaction HTTP 200 wrapping a failed downstream node
        if n["event"] == "transaction" and n.get("status") == 200:
            failed_child = has_failed_descendant(n)
            if failed_child:
                n["flags"].append("ERROR_MASKED")
                alerts.append(
                    f"ERROR MASKING: `{n['service']}` ({n['name']}) returned HTTP 200 while downstream "
                    f"`{failed_child['service']}` ({failed_child['name']}) failed "
                    f"(status={failed_child.get('status')}, outcome={failed_child.get('outcome') or '-'})."
                )

    # Deduplicate alerts preserving order
    alerts = list(dict.fromkeys(alerts))

    # Extract cross-service hops (in tree DFS order)
    hops: List[Dict[str, Any]] = []

    def walk_hops(node: Dict[str, Any], parent_svc: Optional[str]) -> None:
        if node["event"] == "transaction":
            hops.append({
                "from_service": parent_svc or "(client/ingress)",
                "to_service": node["service"],
                "operation": node["name"],
                "endpoint": node["url_path"] or node["url_full"] or "-",
                "tx_id": node["raw_tx_id"] or node["id"],
                "status": node["status"],
                "outcome": node["outcome"],
                "dur_ms": node["dur_ms"],
                "offset_ms": node["offset_ms"],
                "flags": list(node["flags"]),
            })
            next_parent = node["service"]
        elif "UNINSTRUMENTED_OR_EXTERNAL" in node["flags"]:
            hops.append({
                "from_service": node["service"],
                "to_service": node["dest"] or node["name"],
                "operation": node["name"],
                "endpoint": node["url_full"] or node["url_path"] or node["dest"] or "-",
                "tx_id": node["raw_span_id"] or node["id"],
                "status": node["status"],
                "outcome": node["outcome"] or "external/uninstrumented",
                "dur_ms": node["dur_ms"],
                "offset_ms": node["offset_ms"],
                "flags": list(node["flags"]),
            })
            next_parent = node["service"]
        else:
            next_parent = parent_svc or node["service"]
        for ch in node["children"]:
            walk_hops(ch, next_parent)

    for r in roots:
        walk_hops(r, None)

    return {
        "roots": roots,
        "nodes": nodes,
        "hops": hops,
        "alerts": alerts,
        "orphan_logs": orphan_logs,
        "stats": {
            "transactions": len(tx_nodes),
            "spans": sum(1 for n in nodes.values() if n["event"] == "span"),
            "errors": sum(1 for l in log_docs if is_error_doc(l)),
            "logs": sum(1 for l in log_docs if not is_error_doc(l)),
            "services": sorted({n["service"] for n in nodes.values()}),
            "envs": sorted({n["env"] for n in nodes.values() if n["env"]}),
            "root_dur_ms": root_max_dur,
            "start_ts": sorted_docs[0].get("@timestamp") if sorted_docs else None,
            "end_ts": sorted_docs[-1].get("@timestamp") if sorted_docs else None,
        },
    }


def _fmt_dest(addr: Any, port: Any) -> str:
    if not addr:
        return ""
    return f"{addr}:{port}" if port else str(addr)


def render_trace_tree(
    tree: Dict[str, Any],
    with_bodies: bool = False,
    with_sql: bool = False,
    with_logs: bool = True,
) -> str:
    lines: List[str] = []

    def emit_node(node: Dict[str, Any], prefix: str, is_last: bool, is_root: bool) -> None:
        branch = "" if is_root else ("└─ " if is_last else "├─ ")
        tag = "TX" if node["event"] == "transaction" else (node["span_type"].upper() or "SPAN")
        dur = f"{node['dur_ms']:.1f}ms" if node["dur_ms"] is not None else "-ms"
        status_part = f"HTTP {node['status']}" if node["status"] is not None else ""
        outcome_part = node["outcome"] if node["outcome"] and node["outcome"] != "success" else ""
        meta = " ".join(x for x in (status_part, outcome_part) if x)
        if meta:
            meta = f" [{meta}]"
        flags = " " + " ".join(f"<{f}>" for f in node["flags"]) if node["flags"] else ""
        comp = f" (×{node['composite_count']})" if node.get("composite_count") else ""
        endpoint = f" ({node['url_path']})" if node["event"] == "transaction" and node["url_path"] and node["url_path"] not in node["name"] else ""
        lines.append(
            f"{prefix}{branch}[+{node['offset_ms']:>7.1f}ms | {dur:>8}] "
            f"({tag}) {node['service']} :: {node['name']}{endpoint}{comp}{meta}{flags}"
        )
        child_prefix = prefix + ("" if is_root else ("   " if is_last else "│  "))
        if with_bodies and node.get("body"):
            lines.append(f"{child_prefix}  ↳ req.body: {truncate(node['body'], 300)}")
        if with_bodies and node.get("response_body"):
            lines.append(f"{child_prefix}  ↳ res.body: {truncate(node['response_body'], 300)}")
        if with_sql and node.get("sql"):
            lines.append(f"{child_prefix}  ↳ sql: {truncate(node['sql'], 300)}")
        if with_logs and node.get("attached_logs"):
            for lg in node["attached_logs"]:
                if is_error_doc(lg):
                    etype = lg.get("error.exception.type") or "Error"
                    emsg = lg.get("error.exception.message") or lg.get("error.log.message") or lg.get("message") or ""
                    lines.append(f"{child_prefix}  ✖ ERROR {etype}: {truncate(emsg, 260)}")
                    if lg.get("error.exception.stacktrace_summary"):
                        lines.append(f"{child_prefix}      at {truncate(lg['error.exception.stacktrace_summary'], 260)}")
                else:
                    lvl = (lg.get("log.level") or "LOG").upper()
                    lines.append(f"{child_prefix}  • {lvl}: {truncate(lg.get('message'), 260)}")

        children = node["children"]
        for idx, ch in enumerate(children):
            emit_node(ch, child_prefix, idx == len(children) - 1, False)

    for idx, r in enumerate(tree["roots"]):
        emit_node(r, "", idx == len(tree["roots"]) - 1, True)
    return "\n".join(lines)


def render_mermaid_sequence(tree: Dict[str, Any]) -> str:
    """Render a valid Mermaid sequenceDiagram from reconstructed service hops."""
    hops = tree["hops"]
    if not hops:
        return ""
    participants: List[str] = []
    alias_map: Dict[str, str] = {}

    def get_alias(svc: str) -> str:
        if svc not in alias_map:
            idx = len(participants) + 1
            alias = f"S{idx}"
            alias_map[svc] = alias
            participants.append(svc)
        return alias_map[svc]

    for h in hops:
        get_alias(h["from_service"])
        get_alias(h["to_service"])

    out = ["```mermaid", "sequenceDiagram", "    autonumber"]
    for svc in participants:
        safe = svc.replace('"', "'")
        out.append(f'    participant {alias_map[svc]} as "{safe}"')
    for h in hops:
        src = alias_map[h["from_service"]]
        dst = alias_map[h["to_service"]]
        dur = f"{h['dur_ms']:.0f}ms" if h["dur_ms"] is not None else "-"
        st = f"HTTP {h['status']}" if h["status"] is not None else (h["outcome"] or "")
        label = truncate(h["operation"], 55).replace(":", " ").replace(";", ",")
        out.append(f"    {src}->>{dst}: {label} ({dur}, {st})")
    out.append("```")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Subcommand Handlers
# ---------------------------------------------------------------------------

def cmd_health(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    print("=== Kibana APM Configuration ===")
    print(f"  KIBANA_URL        : {cfg['url'] or '(MISSING)'}")
    print(f"  KIBANA_USERNAME   : {'SET (' + cfg['username'][:3] + '***)' if cfg['username'] else '(MISSING)'}")
    print(f"  KIBANA_PASSWORD   : {'SET' if cfg['password'] else '(MISSING)'}")
    print(f"  KIBANA_SSL_VERIFY : {cfg['ssl_verify']} (raw={cfg['ssl_verify_raw']})")
    if cfg["loaded_from_file"]:
        print(f"  (Loaded missing vars from fallback env file: {args.env_file})")

    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    status = client.get_status()
    ver = status.get("version", {}).get("number", "unknown")
    overall = status.get("status", {}).get("overall", {}).get("level", "unknown")
    print(f"\n=== Kibana Status ===\n  Version : {ver}\n  Overall : {overall}")

    # Check ES proxy & APM data streams
    resolved = client.proxy("_resolve/index/traces-apm*,logs-apm*,metrics-apm*", method="GET")
    streams = [ds.get("name") for ds in resolved.get("data_streams", [])]
    indices = [ix.get("name") for ix in resolved.get("indices", [])]
    print("\n=== Elasticsearch APM Data Streams (via Console Proxy) ===")
    print(f"  Data streams ({len(streams)}): {', '.join(streams[:15]) or '(none)'}")
    if not streams and indices:
        print(f"  Indices ({len(indices)}): {', '.join(indices[:15])}")
    return 0


def cmd_services(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    tz = parse_tz_offset(args.tz)
    start_iso, end_iso = resolve_time_window(args.from_ts, args.to_ts, args.last, args.around, args.window, tz, "1h")

    where = [f'@timestamp >= "{start_iso}" AND @timestamp <= "{end_iso}"', 'processor.event == "transaction"']
    if args.env:
        where.append(esql_string_filter("service.environment", args.env))
    if args.service:
        where.append(esql_string_filter("service.name", args.service))

    q = (
        "FROM traces-apm*\n"
        + "\n".join(f"| WHERE {w}" for w in where)
        + "\n| EVAL dur_ms = transaction.duration.us / 1000.0,"
          " is_err = CASE(http.response.status_code >= 400 OR event.outcome == \"failure\", 1, 0)\n"
          "| STATS tx_count = COUNT(), errors = SUM(is_err),"
          " p95_ms = ROUND(PERCENTILE(dur_ms, 95), 1), max_ms = ROUND(MAX(dur_ms), 1)\n"
          "    BY service.environment, service.name\n"
          "| SORT tx_count DESC\n"
          f"| LIMIT {args.limit}"
    )
    _, rows, _ = client.esql(q)
    if args.json:
        print(json.dumps({"window": {"from": start_iso, "to": end_iso}, "services": rows}, indent=2))
        return 0
    print(f"Window: {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)} | Matched services: {len(rows)}\n")
    trows = []
    for r in rows:
        cnt = r.get("tx_count") or 0
        err = r.get("errors") or 0
        rate = f"{(err / cnt * 100):.2f}%" if cnt else "0%"
        trows.append([
            r.get("service.environment") or "-",
            r.get("service.name") or "-",
            cnt,
            err,
            rate,
            r.get("p95_ms"),
            r.get("max_ms"),
        ])
    print_table(["Env", "Service", "Transactions", "Errors", "Err%", "p95(ms)", "Max(ms)"], trows)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    tz = parse_tz_offset(args.tz)
    start_iso, end_iso = resolve_time_window(args.from_ts, args.to_ts, args.last, args.around, args.window, tz, "1h")

    where = [f'@timestamp >= "{start_iso}" AND @timestamp <= "{end_iso}"']
    if args.env:
        where.append(esql_string_filter("service.environment", args.env))
    if args.service:
        where.append(esql_string_filter("service.name", args.service))
    if args.event and args.event != "all":
        where.append(f'processor.event == "{escape_esql_str(args.event)}"')
    if args.url:
        u_expr_path = esql_string_filter("url.path", args.url, default_contains=not args.exact_url)
        u_expr_full = esql_string_filter("url.full", args.url, default_contains=not args.exact_url)
        u_expr_tx = esql_string_filter("transaction.name", args.url, default_contains=not args.exact_url)
        where.append(f"({u_expr_path} OR {u_expr_full} OR {u_expr_tx})")
    if args.body:
        esc = escape_esql_str(args.body)
        if args.body_mode == "like":
            pat = esc if ("*" in esc or "?" in esc) else f"*{esc}*"
            where.append(f'http.request.body.original LIKE "{pat}"')
        else:
            where.append(f'MATCH(http.request.body.original, "{esc}")')
    if args.sql:
        esc = escape_esql_str(args.sql)
        if args.body_mode == "like":
            pat = esc if ("*" in esc or "?" in esc) else f"*{esc}*"
            where.append(f'span.db.statement LIKE "{pat}"')
        else:
            where.append(f'MATCH(span.db.statement, "{esc}")')
    if args.span:
        sp_name = esql_string_filter("span.name", args.span, default_contains=True)
        sp_dest = esql_string_filter("destination.address", args.span, default_contains=True)
        where.append(f"({sp_name} OR {sp_dest})")
    if args.status:
        where.append(esql_status_filter(args.status))
    if args.outcome:
        where.append(f'event.outcome == "{escape_esql_str(args.outcome)}"')
    if args.user:
        u1 = esql_string_filter("user.name", args.user, default_contains=True)
        u2 = esql_string_filter("user.id", args.user, default_contains=True)
        where.append(f"({u1} OR {u2})")

    eval_lines = ["| EVAL dur_ms = ROUND(COALESCE(span.duration.us, transaction.duration.us) / 1000.0, 2)"]
    post_where = []
    if args.min_ms is not None:
        post_where.append(f"| WHERE dur_ms >= {args.min_ms}")
    if args.max_ms is not None:
        post_where.append(f"| WHERE dur_ms <= {args.max_ms}")

    keep_cols = [
        "@timestamp",
        "processor.event",
        "service.environment",
        "service.name",
        "transaction.name",
        "span.name",
        "url.path",
        "destination.address",
        "http.response.status_code",
        "event.outcome",
        "dur_ms",
        "trace.id",
    ]
    if args.body or args.show_body:
        keep_cols.append("http.request.body.original")
    if args.sql or args.show_sql:
        keep_cols.append("span.db.statement")

    sort_dir = "DESC" if args.sort == "desc" else "ASC"
    q = (
        "FROM traces-apm*\n"
        + "\n".join(f"| WHERE {w}" for w in where)
        + "\n"
        + "\n".join(eval_lines + post_where)
        + f"\n| KEEP {', '.join(keep_cols)}\n"
        + f"| SORT @timestamp {sort_dir}\n"
        + f"| LIMIT {args.limit}"
    )

    _, rows, _ = client.esql(q, drop_nulls=False)

    if args.group_traces:
        grouped: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            tid = r.get("trace.id") or "(none)"
            if tid not in grouped:
                grouped[tid] = dict(r)
                grouped[tid]["_hits"] = 1
            else:
                grouped[tid]["_hits"] += 1
        rows = list(grouped.values())

    if args.json:
        for r in rows:
            if r.get("trace.id"):
                r["kibana_url"] = build_kibana_trace_url(cfg["url"], r.get("service.name"), r["trace.id"])
        print(json.dumps({"window": {"from": start_iso, "to": end_iso}, "count": len(rows), "hits": rows}, indent=2))
        return 0

    print(f"Window: {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)} | Hits: {len(rows)}\n")
    headers = ["Time (WIB)", "Env", "Event", "Service", "Operation / URL", "Status", "Dur(ms)", "Trace ID"]
    if args.group_traces:
        headers.append("Hits")
    trows = []
    for r in rows:
        op = r.get("url.path") or r.get("transaction.name") or r.get("span.name") or "-"
        if r.get("processor.event") == "span" and r.get("span.name"):
            op = r["span.name"]
        st = str(r.get("http.response.status_code")) if r.get("http.response.status_code") is not None else (r.get("event.outcome") or "-")
        row_out = [
            fmt_short_wib(r.get("@timestamp")),
            r.get("service.environment") or "-",
            r.get("processor.event") or "-",
            r.get("service.name") or "-",
            op,
            st,
            r.get("dur_ms") if r.get("dur_ms") is not None else "-",
            r.get("trace.id") or "-",
        ]
        if args.group_traces:
            row_out.append(r.get("_hits", 1))
        trows.append(row_out)
    print_table(headers, trows, max_col_width=55)

    # Print snippets + Kibana deep links for unique traces
    seen_traces: List[Tuple[str, str]] = []
    for r in rows:
        tid = r.get("trace.id")
        if tid and tid not in [t for t, _ in seen_traces]:
            seen_traces.append((tid, r.get("service.name") or "unknown"))

    if args.body or args.show_body or args.sql or args.show_sql:
        print("\n=== Matched Snippets ===")
        for i, r in enumerate(rows[:15], 1):
            body = r.get("http.request.body.original")
            sql = r.get("span.db.statement")
            if body or sql:
                print(f"[{i}] {r.get('trace.id')} | {r.get('service.name')} | {fmt_short_wib(r.get('@timestamp'))} WIB")
                if body:
                    print(f"    body: {truncate(body, 320)}")
                if sql:
                    print(f"    sql : {truncate(sql, 320)}")

    if seen_traces:
        print("\n=== Kibana APM Links (top 10 unique traces) ===")
        for tid, svc in seen_traces[:10]:
            print(f"  - {tid} ({svc}): {build_kibana_trace_url(cfg['url'], svc, tid)}")
    return 0


def _fetch_trace_via_dsl(
    client: KibanaClient,
    trace_id: str,
    start_iso: Optional[str],
    end_iso: Optional[str],
    size: int = 500,
    service_filter: Optional[str] = None,
    index: str = "traces-apm*",
) -> List[Dict[str, Any]]:
    must: List[Dict[str, Any]] = [{"term": {"trace.id": trace_id}}]
    if start_iso and end_iso:
        must.append({"range": {"@timestamp": {"gte": start_iso, "lte": end_iso}}})
    if service_filter:
        must.append({"term": {"service.name": service_filter}})
    body: Dict[str, Any] = {
        "size": size,
        "query": {"bool": {"must": must}},
        "sort": [{"@timestamp": {"order": "asc"}}],
    }
    res = client.dsl(index, body)
    hits = res.get("hits", {}).get("hits", [])
    return [flatten_dict(h.get("_source", {})) for h in hits]


def cmd_trace(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    trace_id = extract_trace_id(args.trace_id)
    tz = parse_tz_offset(args.tz)
    start_iso, end_iso = resolve_time_window(args.from_ts, args.to_ts, args.last, args.around, args.window, tz, default_last=None)

    # Mode: full raw doc dump for a specific service
    if args.full_service:
        raw_docs = _fetch_trace_via_dsl(
            client, trace_id, start_iso, end_iso, size=args.limit, service_filter=args.full_service, index="traces-apm*"
        )
        if args.json:
            print(json.dumps({"trace_id": trace_id, "service": args.full_service, "count": len(raw_docs), "docs": raw_docs}, indent=2))
            return 0
        print(f"=== Full Raw Docs: trace={trace_id} | service={args.full_service} ({len(raw_docs)} docs) ===")
        interesting_substrs = ("header", "body", "label", "db.", "error", "http.", "url.", "destination", "container", "host", "service.", "span.", "transaction.")
        for i, d in enumerate(raw_docs, 1):
            print(f"\n--- [{i}] {fmt_wib_utc(d.get('@timestamp'))} | {d.get('processor.event')} | {d.get('span.name') or d.get('transaction.name')} ---")
            for k in sorted(d.keys()):
                if any(tok in k for tok in interesting_substrs):
                    print(f"  {k}: {truncate(d[k], 500)}")
        return 0

    trace_docs: List[Dict[str, Any]] = []
    if start_iso and end_iso:
        q = (
            "FROM traces-apm*\n"
            f'| WHERE @timestamp >= "{start_iso}" AND @timestamp <= "{end_iso}"\n'
            f'| WHERE trace.id == "{escape_esql_str(trace_id)}"\n'
            f"| KEEP {', '.join(SAFE_TRACE_KEEP)}\n"
            "| SORT @timestamp ASC\n"
            f"| LIMIT {args.limit}"
        )
        try:
            _, trace_docs, _ = client.esql(q, drop_nulls=True)
        except RuntimeError as e:
            # Fallback cleanly to DSL _search if any column is unmapped in this cluster
            print(f"[info] ES|QL projection fallback to DSL _search ({e})", file=sys.stderr)
            trace_docs = _fetch_trace_via_dsl(client, trace_id, start_iso, end_iso, size=args.limit)
    else:
        # Auto-discover trace without date range via DSL term lookup
        trace_docs = _fetch_trace_via_dsl(client, trace_id, None, None, size=args.limit)
        if trace_docs:
            ts_list = sorted(d["@timestamp"] for d in trace_docs if d.get("@timestamp"))
            if ts_list:
                t0 = parse_timestamp(ts_list[0], timezone.utc) - timedelta(minutes=2)
                t1 = parse_timestamp(ts_list[-1], timezone.utc) + timedelta(minutes=2)
                start_iso, end_iso = fmt_iso_utc(t0), fmt_iso_utc(t1)

    log_docs: List[Dict[str, Any]] = []
    if not args.no_logs:
        try:
            log_docs = _fetch_trace_via_dsl(client, trace_id, start_iso, end_iso, size=100, index="logs-apm*")
        except RuntimeError as e:
            print(f"[warn] Could not query logs-apm*: {e}", file=sys.stderr)

    if not trace_docs and not log_docs:
        print(f"No APM documents found for trace.id={trace_id}" + (f" in window {start_iso}..{end_iso}" if start_iso else ""))
        return 1

    tree = build_trace_tree(trace_docs, log_docs)
    st = tree["stats"]
    root_svc = tree["roots"][0]["service"] if tree["roots"] else (st["services"][0] if st["services"] else "unknown")
    kib_url = build_kibana_trace_url(cfg["url"], root_svc, trace_id)

    if args.json:
        # Remove internal keys before JSON dump
        payload = {
            "trace_id": trace_id,
            "kibana_url": kib_url,
            "stats": st,
            "alerts": tree["alerts"],
            "hops": tree["hops"],
            "trace_docs": trace_docs,
            "log_docs": log_docs,
        }
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print("=== Trace Overview (Hulu -> Hilir) ===")
    print(f"  Trace ID     : {trace_id}")
    print(f"  Environment  : {', '.join(st['envs']) or '-'}")
    print(f"  Services ({len(st['services'])}) : {', '.join(st['services'])}")
    print(f"  Start -> End : {fmt_wib_utc(st['start_ts'])} -> {fmt_short_wib(st['end_ts'])} WIB")
    print(f"  Root Latency : {st['root_dur_ms']:.1f} ms")
    print(f"  Events       : {st['transactions']} transactions, {st['spans']} spans, {st['errors']} errors, {st['logs']} logs")
    print(f"  Kibana APM   : {kib_url}")

    if tree["alerts"]:
        print("\n=== Automated Forensics Alerts ===")
        for a in tree["alerts"]:
            print(f"  ! {a}")

    print("\n=== Distributed Call Tree (Hulu -> Hilir) ===")
    print(render_trace_tree(tree, with_bodies=args.with_bodies, with_sql=args.with_sql, with_logs=not args.no_logs))

    if tree["hops"]:
        print("\n=== Hop-by-Hop Service Summary ===")
        hrows = [
            [
                i,
                h["from_service"],
                h["to_service"],
                h["operation"],
                h["status"] if h["status"] is not None else "-",
                f"{h['dur_ms']:.1f}" if h["dur_ms"] is not None else "-",
                ", ".join(h["flags"]) or h["outcome"] or "-",
            ]
            for i, h in enumerate(tree["hops"], 1)
        ]
        print_table(["Hop", "From", "To", "Operation", "HTTP", "Dur(ms)", "Notes/Outcome"], hrows, max_col_width=45)

    if tree["orphan_logs"]:
        print(f"\n=== Additional Trace Errors/Logs ({len(tree['orphan_logs'])}) ===")
        for lg in tree["orphan_logs"][:20]:
            ev = lg.get("processor.event") or "log"
            msg = lg.get("error.exception.message") or lg.get("error.log.message") or lg.get("message") or ""
            print(f"  - [{fmt_short_wib(lg.get('@timestamp'))} WIB] ({ev}) {lg.get('service.name')}: {truncate(msg, 240)}")

    if args.mermaid:
        print("\n=== Mermaid Sequence Diagram ===")
        print(render_mermaid_sequence(tree))
    return 0


def cmd_events(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    tz = parse_tz_offset(args.tz)
    start_iso, end_iso = resolve_time_window(args.from_ts, args.to_ts, args.last, args.around, args.window, tz, "1h")

    base_where = [f'@timestamp >= "{start_iso}" AND @timestamp <= "{end_iso}"']
    if args.env:
        base_where.append(esql_string_filter("service.environment", args.env))
    if args.service:
        base_where.append(esql_string_filter("service.name", args.service))
    if args.url:
        u1 = esql_string_filter("url.path", args.url, default_contains=True)
        u2 = esql_string_filter("transaction.name", args.url, default_contains=True)
        base_where.append(f"({u1} OR {u2})")
    if args.status:
        base_where.append(esql_status_filter(args.status))
    if args.outcome:
        base_where.append(f'event.outcome == "{escape_esql_str(args.outcome)}"')

    mode = args.mode
    if mode == "summary":
        q = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {w}" for w in base_where)
            + "\n| STATS count = COUNT() BY service.environment, service.name, processor.event, event.outcome, http.response.status_code\n"
            "| SORT count DESC\n"
            f"| LIMIT {args.limit}"
        )
        _, rows, _ = client.esql(q)
        if args.json:
            print(json.dumps({"mode": mode, "window": {"from": start_iso, "to": end_iso}, "rows": rows}, indent=2))
            return 0
        print(f"Event Summary | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)}\n")
        trows = [
            [
                r.get("service.environment") or "-",
                r.get("service.name") or "-",
                r.get("processor.event") or "-",
                r.get("event.outcome") or "-",
                r.get("http.response.status_code") if r.get("http.response.status_code") is not None else "-",
                r.get("count"),
            ]
            for r in rows
        ]
        print_table(["Env", "Service", "Event", "Outcome", "HTTP", "Count"], trows)
        return 0

    if mode == "endpoints":
        w = base_where + ['processor.event == "transaction"']
        q = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {x}" for x in w)
            + "\n| EVAL dur_ms = transaction.duration.us / 1000.0,"
              " is_err = CASE(http.response.status_code >= 400 OR event.outcome == \"failure\", 1, 0)\n"
              "| STATS calls = COUNT(), errors = SUM(is_err),"
              " p50_ms = ROUND(PERCENTILE(dur_ms, 50), 1),"
              " p95_ms = ROUND(PERCENTILE(dur_ms, 95), 1),"
              " p99_ms = ROUND(PERCENTILE(dur_ms, 99), 1),"
              " max_ms = ROUND(MAX(dur_ms), 1)\n"
              "    BY service.name, transaction.name, url.path, http.response.status_code\n"
              "| SORT calls DESC\n"
              f"| LIMIT {args.limit}"
        )
        _, rows, _ = client.esql(q)
        if args.json:
            print(json.dumps({"mode": mode, "window": {"from": start_iso, "to": end_iso}, "rows": rows}, indent=2))
            return 0
        print(f"Endpoint Latency & Status | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)}\n")
        trows = [
            [
                r.get("service.name") or "-",
                r.get("url.path") or r.get("transaction.name") or "-",
                r.get("http.response.status_code") if r.get("http.response.status_code") is not None else "-",
                r.get("calls"),
                r.get("errors"),
                r.get("p50_ms"),
                r.get("p95_ms"),
                r.get("p99_ms"),
                r.get("max_ms"),
            ]
            for r in rows
        ]
        print_table(["Service", "Endpoint", "HTTP", "Calls", "Err", "p50", "p95", "p99", "Max(ms)"], trows, max_col_width=50)
        return 0

    if mode == "timeline":
        interval = duration_to_esql_interval(args.interval or "5m")
        w = base_where + ['processor.event == "transaction"']
        slow_ms = args.min_ms if args.min_ms is not None else 5000
        q = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {x}" for x in w)
            + f"\n| EVAL dur_ms = transaction.duration.us / 1000.0,"
              f" is_err = CASE(http.response.status_code >= 400 OR event.outcome == \"failure\", 1, 0),"
              f" is_slow = CASE(dur_ms >= {slow_ms}, 1, 0)\n"
              "| STATS calls = COUNT(), errors = SUM(is_err), slow = SUM(is_slow),"
              " p95_ms = ROUND(PERCENTILE(dur_ms, 95), 1), max_ms = ROUND(MAX(dur_ms), 1)\n"
              f"    BY bucket = BUCKET(@timestamp, {interval})\n"
              "| SORT bucket ASC\n"
              f"| LIMIT {args.limit}"
        )
        _, rows, _ = client.esql(q)
        if args.json:
            print(json.dumps({"mode": mode, "interval": interval, "window": {"from": start_iso, "to": end_iso}, "rows": rows}, indent=2))
            return 0
        print(f"Timeline ({interval} buckets, slow>={slow_ms}ms) | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)}\n")
        trows = [
            [
                fmt_wib_utc(r.get("bucket")),
                r.get("calls"),
                r.get("errors"),
                r.get("slow"),
                r.get("p95_ms"),
                r.get("max_ms"),
            ]
            for r in rows
        ]
        print_table(["Bucket (WIB / UTC)", "Calls", "Errors", f"Slow>={slow_ms}ms", "p95(ms)", "Max(ms)"], trows)
        return 0

    if mode == "slow":
        min_ms = args.min_ms if args.min_ms is not None else 3000
        min_us = int(min_ms * 1000)
        q_tx = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {w}" for w in base_where)
            + f'\n| WHERE processor.event == "transaction" AND transaction.duration.us >= {min_us}\n'
            "| EVAL dur_ms = ROUND(transaction.duration.us / 1000.0, 1)\n"
            "| KEEP @timestamp, service.environment, service.name, transaction.name, url.path, http.response.status_code, dur_ms, trace.id\n"
            "| SORT dur_ms DESC\n"
            f"| LIMIT {args.limit}"
        )
        q_sp = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {w}" for w in base_where)
            + f'\n| WHERE processor.event == "span" AND span.duration.us >= {min_us}\n'
            "| EVAL dur_ms = ROUND(span.duration.us / 1000.0, 1)\n"
            "| KEEP @timestamp, service.name, span.name, span.type, span.subtype, destination.address, http.response.status_code, dur_ms, span.db.statement, trace.id\n"
            "| SORT dur_ms DESC\n"
            f"| LIMIT {args.limit}"
        )
        _, tx_rows, _ = client.esql(q_tx)
        _, sp_rows, _ = client.esql(q_sp)
        if args.json:
            print(json.dumps({"mode": mode, "min_ms": min_ms, "slow_transactions": tx_rows, "slow_spans": sp_rows}, indent=2))
            return 0
        print(f"Slow Events (>={min_ms}ms) | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)}\n")
        print(f"=== Slow Transactions ({len(tx_rows)}) ===")
        print_table(
            ["Time(WIB)", "Service", "Endpoint", "HTTP", "Dur(ms)", "Trace ID"],
            [
                [
                    fmt_short_wib(r.get("@timestamp")),
                    r.get("service.name") or "-",
                    r.get("url.path") or r.get("transaction.name") or "-",
                    r.get("http.response.status_code") if r.get("http.response.status_code") is not None else "-",
                    r.get("dur_ms"),
                    r.get("trace.id") or "-",
                ]
                for r in tx_rows
            ],
            max_col_width=50,
        )
        print(f"\n=== Slow Spans — DB / Outbound HTTP ({len(sp_rows)}) ===")
        print_table(
            ["Time(WIB)", "Service", "Type", "Span / Target", "Dur(ms)", "SQL / Dest", "Trace ID"],
            [
                [
                    fmt_short_wib(r.get("@timestamp")),
                    r.get("service.name") or "-",
                    f"{r.get('span.type') or ''}/{r.get('span.subtype') or ''}",
                    r.get("span.name") or "-",
                    r.get("dur_ms"),
                    r.get("span.db.statement") or r.get("destination.address") or "-",
                    r.get("trace.id") or "-",
                ]
                for r in sp_rows
            ],
            max_col_width=45,
        )
        return 0

    if mode == "errors":
        # 1) Failed transactions in traces-apm*
        w_tx = base_where + ['processor.event == "transaction"', '(http.response.status_code >= 400 OR event.outcome == "failure")']
        q_tx = (
            "FROM traces-apm*\n"
            + "\n".join(f"| WHERE {w}" for w in w_tx)
            + "\n| STATS count = COUNT(), first_seen = MIN(@timestamp), last_seen = MAX(@timestamp)\n"
              "    BY service.environment, service.name, transaction.name, url.path, http.response.status_code, event.outcome\n"
              "| SORT count DESC\n"
              f"| LIMIT {args.limit}"
        )
        _, failed_tx, _ = client.esql(q_tx)

        # 2) Captured APM error events in logs-apm.error* (supports both data_stream.dataset=apm.error and processor.event=error)
        must: List[Dict[str, Any]] = [
            {"range": {"@timestamp": {"gte": start_iso, "lte": end_iso}}},
            {
                "bool": {
                    "should": [
                        {"term": {"data_stream.dataset": "apm.error"}},
                        {"term": {"processor.event": "error"}},
                        {"exists": {"field": "error.id"}},
                    ],
                    "minimum_should_match": 1,
                }
            },
        ]
        if args.env:
            envs = [e.strip() for e in args.env.split(",") if e.strip()]
            must.append({"terms": {"service.environment": envs}})
        if args.service:
            if "*" in args.service:
                must.append({"wildcard": {"service.name": args.service}})
            else:
                svcs = [s.strip() for s in args.service.split(",") if s.strip()]
                must.append({"terms": {"service.name": svcs}})
        sample_size = min(max(args.limit * 10, 200), 500)
        err_dsl = {
            "size": sample_size,
            "query": {"bool": {"must": must}},
            "sort": [{"@timestamp": {"order": "desc"}}],
            "_source": {
                "includes": [
                    "@timestamp",
                    "data_stream.dataset",
                    "processor.event",
                    "service.name",
                    "service.environment",
                    "error.id",
                    "error.culprit",
                    "error.exception.type",
                    "error.exception.message",
                    "error.log.message",
                    "message",
                    "trace.id",
                    "transaction.id",
                ],
                "excludes": [
                    "error.exception.stacktrace",
                    "error.log.stacktrace",
                ],
            },
        }
        err_clusters: List[Dict[str, Any]] = []
        total_err_hits = 0
        try:
            res_err = client.dsl("logs-apm*", err_dsl)
            raw_hits = res_err.get("hits", {}).get("hits", [])
            total_err_hits = len(raw_hits)
            hits = [normalize_error_doc(flatten_dict(h.get("_source", {}))) for h in raw_hits]
            grouped: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
            for h in hits:
                key = (
                    str(h.get("service.name") or "-"),
                    str(h.get("error.exception.type") or "-"),
                    truncate(h.get("error.exception.message") or h.get("error.log.message") or h.get("message") or "-", 120),
                    str(h.get("error.culprit") or "-"),
                )
                if key not in grouped:
                    grouped[key] = {
                        "service": key[0],
                        "type": key[1],
                        "message": key[2],
                        "culprit": key[3],
                        "count": 0,
                        "sample_trace": h.get("trace.id") or "-",
                        "last_seen": h.get("@timestamp"),
                    }
                grouped[key]["count"] += 1
            err_clusters = sorted(grouped.values(), key=lambda x: x["count"], reverse=True)[: args.limit]
        except RuntimeError as e:
            print(f"[warn] Could not query logs-apm* error events: {e}", file=sys.stderr)

        if args.json:
            print(json.dumps({"mode": mode, "window": {"from": start_iso, "to": end_iso}, "failed_transactions": failed_tx, "sampled_error_events": total_err_hits, "error_events": err_clusters}, indent=2))
            return 0

        print(f"Error & Failure Analysis | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)}\n")
        print(f"=== Failed Transactions in traces-apm* ({len(failed_tx)} groups) ===")
        print_table(
            ["Env", "Service", "Endpoint", "HTTP", "Outcome", "Count", "Last Seen(WIB)"],
            [
                [
                    r.get("service.environment") or "-",
                    r.get("service.name") or "-",
                    r.get("url.path") or r.get("transaction.name") or "-",
                    r.get("http.response.status_code") if r.get("http.response.status_code") is not None else "-",
                    r.get("event.outcome") or "-",
                    r.get("count"),
                    fmt_short_wib(r.get("last_seen")),
                ]
                for r in failed_tx
            ],
            max_col_width=45,
        )
        print(f"\n=== Captured Exceptions in logs-apm* ({len(err_clusters)} clusters from latest {total_err_hits} error events) ===")
        print_table(
            ["Service", "Exception Type", "Message", "Count", "Sample Trace ID"],
            [[c["service"], c["type"], c["message"], c["count"], c["sample_trace"]] for c in err_clusters],
            max_col_width=55,
        )
        return 0

    if mode == "logs":
        log_where = [f'@timestamp >= "{start_iso}" AND @timestamp <= "{end_iso}"']
        if args.env:
            log_where.append(esql_string_filter("service.environment", args.env))
        if args.service:
            log_where.append(esql_string_filter("service.name", args.service))
        if args.level:
            log_where.append(esql_string_filter("log.level", args.level))
        if args.query:
            log_where.append(f'MATCH(message, "{escape_esql_str(args.query)}")')
        q = (
            "FROM logs-apm*\n"
            + "\n".join(f"| WHERE {w}" for w in log_where)
            + "\n| KEEP @timestamp, service.environment, service.name, log.level, message, trace.id, transaction.id\n"
            "| SORT @timestamp ASC\n"
            f"| LIMIT {args.limit}"
        )
        _, rows, _ = client.esql(q)
        if args.json:
            print(json.dumps({"mode": mode, "window": {"from": start_iso, "to": end_iso}, "count": len(rows), "logs": rows}, indent=2))
            return 0
        print(f"APM Logs (logs-apm*) | {fmt_wib_utc(start_iso)} -> {fmt_wib_utc(end_iso)} | Rows: {len(rows)}\n")
        print_table(
            ["Time(WIB)", "Env", "Service", "Level", "Trace ID", "Message"],
            [
                [
                    fmt_short_wib(r.get("@timestamp")),
                    r.get("service.environment") or "-",
                    r.get("service.name") or "-",
                    r.get("log.level") or "-",
                    r.get("trace.id") or "-",
                    r.get("message") or "-",
                ]
                for r in rows
            ],
            max_col_width=70,
        )
        return 0

    raise ValueError(f"Unknown events mode: {mode}")


def cmd_esql(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    if args.query == "-":
        query = sys.stdin.read()
    elif args.query.startswith("@"):
        query = Path(args.query[1:]).read_text(encoding="utf-8")
    else:
        query = args.query

    # Guardrail warning for unmapped error.* fields in KEEP on traces-apm*
    if re.search(r"FROM\s+traces-apm", query, re.IGNORECASE) and re.search(r"\|\s*KEEP\b", query, re.IGNORECASE):
        keep_part = query.split("KEEP", 1)[1].split("|", 1)[0]
        bad = [f for f in UNMAPPED_TRACES_ERROR_FIELDS if f in keep_part]
        if bad:
            print(
                f"[warn] Query puts {bad} inside KEEP on traces-apm*. "
                "These fields are often unmapped in traces-apm* and can cause 0 rows; query logs-apm* instead.",
                file=sys.stderr,
            )

    cols, rows, _ = client.esql(query)
    if args.format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False, default=str))
    elif args.format == "tsv":
        print("\t".join(cols))
        for r in rows:
            print("\t".join("" if r.get(c) is None else str(r.get(c)).replace("\t", " ").replace("\n", " ") for c in cols))
    else:
        print_table(cols, [[r.get(c) for c in cols] for r in rows], max_col_width=args.width)
    return 0


def cmd_dsl(args: argparse.Namespace) -> int:
    cfg = load_kibana_config(args.env_file)
    client = KibanaClient(cfg, timeout=args.timeout, show_query=args.show_query)
    if args.body == "-":
        raw = sys.stdin.read()
    elif args.body.startswith("@"):
        raw = Path(args.body[1:]).read_text(encoding="utf-8")
    else:
        raw = args.body
    body = json.loads(raw)
    res = client.dsl(args.index, body)
    if args.format == "summary":
        hits = res.get("hits", {}).get("hits", [])
        total = res.get("hits", {}).get("total", {})
        print(f"Total: {total} | Returned: {len(hits)}")
        trows = []
        for h in hits:
            f = flatten_dict(h.get("_source", {}))
            trows.append([
                fmt_short_wib(f.get("@timestamp")),
                f.get("processor.event") or "-",
                f.get("service.environment") or "-",
                f.get("service.name") or "-",
                f.get("transaction.name") or f.get("span.name") or f.get("message") or "-",
                f.get("http.response.status_code") if f.get("http.response.status_code") is not None else "-",
                f.get("trace.id") or "-",
            ])
        print_table(["Time(WIB)", "Event", "Env", "Service", "Name / Message", "HTTP", "Trace ID"], trows, max_col_width=50)
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------

def add_time_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--from", dest="from_ts", help="Start timestamp (ISO-8601 UTC/offset or 'YYYY-MM-DD HH:MM:SS' in --tz)")
    p.add_argument("--to", dest="to_ts", help="End timestamp (ISO-8601 UTC/offset or 'YYYY-MM-DD HH:MM:SS' in --tz)")
    p.add_argument("--last", help="Relative window ending now, e.g. 15m, 1h, 6h, 2d")
    p.add_argument("--around", help="Center timestamp for +/- --window search")
    p.add_argument("--window", default="15m", help="Half-window duration for --around (default: 15m)")
    p.add_argument("--tz", default="+07:00", help="Timezone for naive timestamps (default: +07:00 WIB)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apm_cli.py",
        description="Kibana Elastic APM Forensic Investigation CLI (uses KIBANA_URL/USERNAME/PASSWORD/SSL_VERIFY).",
    )
    parser.add_argument("--env-file", default=None, help="Fallback env file if KIBANA_* vars are unset (auto-checks .env and ~/.shell_env by default)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"HTTP timeout in seconds (default: {DEFAULT_TIMEOUT})")
    parser.add_argument("--show-query", action="store_true", help="Print generated ES|QL / DSL queries to stderr")

    sub = parser.add_subparsers(dest="command", required=True)

    # health
    p_health = sub.add_parser("health", help="Verify env vars, Kibana /api/status, and ES APM data streams")
    p_health.set_defaults(func=cmd_health)

    # services
    p_svc = sub.add_parser("services", help="List active services and environments in time window")
    add_time_args(p_svc)
    p_svc.add_argument("--env", help="Filter service.environment (exact, wildcard, or comma-separated)")
    p_svc.add_argument("--service", help="Filter service.name (exact, wildcard, or comma-separated)")
    p_svc.add_argument("--limit", type=int, default=100)
    p_svc.add_argument("--json", action="store_true")
    p_svc.set_defaults(func=cmd_services)

    # search
    p_srch = sub.add_parser("search", help="Find traces by env, date range, body.original, url, span, sql, status, latency")
    add_time_args(p_srch)
    p_srch.add_argument("--env", help="service.environment filter (e.g. production, preproduction,staging)")
    p_srch.add_argument("--service", help="service.name filter (e.g. kairos-pay-*)")
    p_srch.add_argument("--body", help="Search http.request.body.original")
    p_srch.add_argument("--body-mode", choices=("like", "match"), default="like", help="LIKE (default, reliable for JSON/hyphenated IDs) or MATCH (fast full-text token)")
    p_srch.add_argument("--url", help="Filter url.path / url.full / transaction.name (service_url)")
    p_srch.add_argument("--exact-url", action="store_true", help="Require exact match on --url instead of contains")
    p_srch.add_argument("--span", help="Filter outbound/internal span.name or destination.address (e.g. *midtrans*)")
    p_srch.add_argument("--sql", help="Search span.db.statement")
    p_srch.add_argument("--status", help="HTTP status filter (e.g. 500, 400,500, >=400, 4xx, 5xx)")
    p_srch.add_argument("--outcome", choices=("success", "failure", "unknown"), help="Filter event.outcome")
    p_srch.add_argument("--event", choices=("all", "transaction", "span"), default="all", help="Filter processor.event")
    p_srch.add_argument("--user", help="Filter user.name or user.id")
    p_srch.add_argument("--min-ms", type=float, help="Minimum duration in ms")
    p_srch.add_argument("--max-ms", type=float, help="Maximum duration in ms")
    p_srch.add_argument("--sort", choices=("asc", "desc"), default="asc")
    p_srch.add_argument("--limit", type=int, default=50)
    p_srch.add_argument("--group-traces", action="store_true", help="Deduplicate results per trace.id")
    p_srch.add_argument("--show-body", action="store_true", help="Include http.request.body.original snippets")
    p_srch.add_argument("--show-sql", action="store_true", help="Include span.db.statement snippets")
    p_srch.add_argument("--json", action="store_true")
    p_srch.set_defaults(func=cmd_search)

    # trace
    p_tr = sub.add_parser("trace", help="Reconstruct end-to-end distributed trace (hulu -> hilir)")
    p_tr.add_argument("trace_id", help="Elastic APM trace.id or full Kibana APM trace URL")
    add_time_args(p_tr)
    p_tr.add_argument("--limit", type=int, default=500, help="Max trace docs to fetch (default: 500)")
    p_tr.add_argument("--with-bodies", action="store_true", help="Show request/response bodies inline")
    p_tr.add_argument("--with-sql", action="store_true", help="Show span.db.statement inline")
    p_tr.add_argument("--no-logs", action="store_true", help="Skip logs-apm* error/log correlation")
    p_tr.add_argument("--mermaid", action="store_true", help="Emit Mermaid sequenceDiagram")
    p_tr.add_argument("--full-service", help="Inspect full unprojected raw fields for one service in this trace")
    p_tr.add_argument("--json", action="store_true")
    p_tr.set_defaults(func=cmd_trace)

    # events
    p_ev = sub.add_parser("events", help="Analyze APM events (summary, endpoints, errors, timeline, slow, logs)")
    p_ev.add_argument("--mode", choices=("summary", "endpoints", "errors", "timeline", "slow", "logs"), default="summary")
    add_time_args(p_ev)
    p_ev.add_argument("--env", help="Filter service.environment")
    p_ev.add_argument("--service", help="Filter service.name")
    p_ev.add_argument("--url", help="Filter url.path / transaction.name")
    p_ev.add_argument("--status", help="Filter http.response.status_code")
    p_ev.add_argument("--outcome", choices=("success", "failure", "unknown"))
    p_ev.add_argument("--interval", default="5m", help="Bucket interval for --mode timeline (e.g. 1m, 5m, 15m, 1h)")
    p_ev.add_argument("--min-ms", type=float, help="Slow threshold in ms (default: 3000 for slow, 5000 for timeline)")
    p_ev.add_argument("--query", help="MATCH query on message for --mode logs")
    p_ev.add_argument("--level", help="log.level filter for --mode logs (e.g. error,ERROR)")
    p_ev.add_argument("--limit", type=int, default=50)
    p_ev.add_argument("--json", action="store_true")
    p_ev.set_defaults(func=cmd_events)

    # esql
    p_esql = sub.add_parser("esql", help="Execute custom ES|QL query via Kibana Console Proxy")
    p_esql.add_argument("query", help="ES|QL string, @filepath, or '-' for stdin")
    p_esql.add_argument("--format", choices=("table", "tsv", "json"), default="table")
    p_esql.add_argument("--width", type=int, default=80, help="Max column width in table mode")
    p_esql.set_defaults(func=cmd_esql)

    # dsl
    p_dsl = sub.add_parser("dsl", help="Execute custom Elasticsearch Query DSL via Kibana Console Proxy")
    p_dsl.add_argument("--index", default="traces-apm*", help="Target index/data stream pattern (default: traces-apm*)")
    p_dsl.add_argument("body", help="Query DSL JSON string, @filepath, or '-' for stdin")
    p_dsl.add_argument("--format", choices=("summary", "json"), default="summary")
    p_dsl.set_defaults(func=cmd_dsl)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
