#!/usr/bin/env python3
"""lz-youtube-research: 6-Engine Free YouTube Research & Mining Toolkit.

Zero paid API keys, zero logged-in cookies. Combines:
1. Unpersonalized Autocomplete Seed Miner (EN + ID, L1-L4 Outside-In)
2. Watchlist Median Multiple, Flop Detector (<0.5x >30d), Baseline-Shifting Breakout (>=3.0x), Velocity, Stale Auto-Curation
3. Topic Virality, Cohort Failure-Floor Matrix (<15m, 15-25m, 25-45m, 45-75m), & 5-Lens Niche-Bending Matrix
4. Depth-2 Recursive Suggested Videos Graph Crawler (ytInitialData lockupViewModel + compactVideoRenderer)
5. 6-Bucket Like-Weighted Comment & VoC Demand Miner (UNANSWERED_ASK, OBJECTION_BLOCKER, WORKAROUND_PAIN, LEAD_INTENT, CORRECTION_FAILURE, VERBATIM_VOC)
6. Breakout Transcript Pacing Analyzer & Bilingual EN/ID Packaging + Hook Linter
Plus --out-html standalone zero-server file:// HTML Research Board generator.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import html as html_lib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

WIB = dt.timezone(dt.timedelta(hours=7))
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import package_linter as pkg_eng  # noqa: E402
DEFAULT_HOOKS_PATH = HERE.parent / "assets" / "hooks.json"

# ---------------------------------------------------------------------------
# Sanitization & Parsing Helpers
# ---------------------------------------------------------------------------

def sanitize_dashes(text: str) -> str:
    """Replace em-dash (U+2014) and en-dash (U+2013) with ASCII hyphen."""
    return (text or "").replace("\u2014", "-").replace("\u2013", "-")


def sanitize_obj(obj: Any) -> Any:
    """Recursively sanitize em/en-dashes across dicts, lists, and strings."""
    if isinstance(obj, str):
        return sanitize_dashes(obj)
    if isinstance(obj, list):
        return [sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    return obj


def parse_compact_views(text: str) -> int:
    s = (text or "").strip().lower().replace(",", "").replace(" views", "").replace(" view", "")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([kmb])?$", s)
    if not m:
        return 0
    num = float(m.group(1))
    suf = m.group(2) or ""
    mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}.get(suf, 1)
    return int(num * mult)


def parse_relative_age_days(text: str) -> float:
    s = (text or "").strip().lower()
    m = re.search(r"(\d+)\s*(hour|hr|h|day|d|week|wk|w|month|mo|year|yr|y)\w*", s)
    if not m:
        return 9999.0
    val = float(m.group(1))
    unit = m.group(2)
    if unit in ("hour", "hr", "h"):
        return max(round(val / 24.0, 2), 0.25)
    if unit in ("day", "d"):
        return max(val, 0.5)
    if unit in ("week", "wk", "w"):
        return val * 7.0
    if unit in ("month", "mo"):
        return val * 30.0
    if unit in ("year", "yr", "y"):
        return val * 365.0
    return 9999.0


# ---------------------------------------------------------------------------
# Engine 1: Unpersonalized Autocomplete Seed Miner (L1-L4 + Search/Browse)
# ---------------------------------------------------------------------------

SEARCH_INTENT_PAT = re.compile(
    r"\b(how to|tutorial|guide|step by step|cara|panduan|belajar|membuat|bikin|install|setup|fix|error|vs|compare|review|template|contoh)\b",
    re.I,
)
BROWSE_HOOK_PAT = re.compile(
    r"\b(stop|never|jangan|berhenti|kenapa|why|secret|rahasia|truth|fakta|mistake|kesalahan|killed|dead|replaced|bedah|bongkar)\b",
    re.I,
)
L4_PAT = re.compile(
    r"\b(bisnis|business|umkm|kantor|office|company|perusahaan|tim|team|client|klien|invoice|erp|crm|roi|omzet|operasional|audit|agency|founder|ceo)\b",
    re.I,
)
L3_PAT = re.compile(
    r"\b(architecture|arsitektur|system design|eval|observability|security|keamanan|production|scale|deploy|ci/cd|governance|sop|lead|manager)\b",
    re.I,
)
L2_PAT = re.compile(
    r"\b(api|sql|python|typescript|nextjs|react|n8n|mcp|agent|workflow|automation|otomatisasi|apps script|spreadsheet|excel|docker|claude|cursor)\b",
    re.I,
)


def classify_autocomplete_intent(query: str, pool: str = "global") -> dict[str, Any]:
    q = sanitize_dashes(query.strip())
    is_search = bool(SEARCH_INTENT_PAT.search(q))
    is_browse = bool(BROWSE_HOOK_PAT.search(q))
    if is_browse and not is_search:
        intent = "BROWSE"
    elif is_search:
        intent = "SEARCH"
    else:
        intent = "HYBRID"

    if L4_PAT.search(q):
        layer = "L4_OWNER_OPS"
    elif L3_PAT.search(q):
        layer = "L3_DECISION_LEAD"
    elif L2_PAT.search(q):
        layer = "L2_PRACTITIONER"
    else:
        layer = "L1_CURIOUS_GENERAL"

    return {
        "query": q,
        "pool": pool,
        "intent": intent,
        "audience_layer": layer,
    }


def fetch_autocomplete_suggestions(seed: str, hl: str = "en", gl: str = "US") -> list[str]:
    q = urllib.parse.quote_plus(seed.strip())
    url = f"https://suggestqueries.google.com/complete/search?client=youtube&ds=yt&hl={hl}&gl={gl}&q={q}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
            "Accept-Language": f"{hl};q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8", "ignore")
        # Response is JSONP: window.google.ac.h([...])
        m = re.search(r"\((\[.*\])\)\s*;?\s*$", raw, re.S)
        payload = json.loads(m.group(1) if m else raw)
        items = payload[1] if len(payload) > 1 and isinstance(payload[1], list) else []
        out: list[str] = []
        for item in items:
            if isinstance(item, list) and item and isinstance(item[0], str):
                out.append(sanitize_dashes(item[0].strip()))
            elif isinstance(item, str):
                out.append(sanitize_dashes(item.strip()))
        return out
    except Exception:  # noqa: BLE001
        return []


def mine_autocomplete_seeds(seeds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for s_obj in seeds:
        seed = (s_obj.get("seed") or "").strip()
        pool = s_obj.get("pool", "global")
        if not seed:
            continue
        hl, gl = ("id", "ID") if pool.lower().startswith("id") else ("en", "US")
        suggestions = fetch_autocomplete_suggestions(seed, hl=hl, gl=gl)
        for rank, sug in enumerate(suggestions, start=1):
            key = (pool, sug.lower())
            if key in seen:
                continue
            seen.add(key)
            meta = classify_autocomplete_intent(sug, pool=pool)
            meta["seed"] = sanitize_dashes(seed)
            meta["rank"] = rank
            results.append(meta)
    return results


# ---------------------------------------------------------------------------
# Engine 2: Watchlist Median, Flop Detector, Baseline-Shifting Breakout & Auto-Curation
# ---------------------------------------------------------------------------

def analyze_channel_videos(
    ch: dict[str, Any],
    raw_entries: list[dict[str, Any]],
    max_stale_days: int,
    now_ts: float,
    min_multiple: float = 2.0,
    breakout_multiple: float = 3.0,
    channel_id: str | None = None,
    subs: int | None = None,
) -> dict[str, Any]:
    entries = [
        e
        for e in raw_entries
        if isinstance(e, dict)
        and e.get("id")
        and e.get("live_status") != "is_upcoming"
        and isinstance(e.get("view_count"), (int, float))
        and (e.get("view_count") or 0) > 0
    ]
    if not entries:
        return {**ch, "status": "error", "error": "no published entries with view counts"}

    views = [float(e["view_count"]) for e in entries]
    med = int(statistics.median(views)) if len(views) >= 4 else 0

    timestamps = [
        float(e["timestamp"])
        for e in entries
        if isinstance(e.get("timestamp"), (int, float)) and e["timestamp"] > 0
    ]
    latest_ts = max(timestamps) if timestamps else 0.0
    days_since_last = round((now_ts - latest_ts) / 86400.0, 1) if latest_ts > 0 else 9999.0

    # Chronological order (oldest -> newest) for Baseline-Shifting Breakout Detector
    chrono = sorted(entries, key=lambda e: float(e.get("timestamp") or 0))
    prior_map: dict[str, dict[str, Any]] = {}
    for idx, e in enumerate(chrono):
        vid = e["id"]
        if idx >= 3:
            prior_views = [float(x["view_count"]) for x in chrono[:idx]]
            prior_med = int(statistics.median(prior_views))
            vc = int(e["view_count"])
            prior_mult = round(vc / prior_med, 2) if prior_med > 0 else 0.0
            post_views = [float(x["view_count"]) for x in chrono[idx + 1 :]]
            post_med = int(statistics.median(post_views)) if len(post_views) >= 2 else None
            shift_ratio = round(post_med / prior_med, 2) if (post_med is not None and prior_med > 0) else None
            prior_map[vid] = {
                "prior_median": prior_med,
                "breakout_multiple": prior_mult,
                "is_baseline_breakout": prior_mult >= breakout_multiple,
                "post_breakout_median": post_med,
                "baseline_shift_ratio": shift_ratio,
                "before_vs_breakout": f"{prior_med:,} -> {vc:,} ({prior_mult}x prior median)",
            }

    videos = []
    flops = []
    breakouts = []
    for e in entries:
        vc = int(e["view_count"])
        ts = float(e.get("timestamp") or 0)
        age_d = max(round((now_ts - ts) / 86400.0, 1), 0.25) if ts > 0 else 9999.0
        mult = round(vc / med, 2) if med > 0 else 0.0
        vel = round(vc / age_d, 1) if age_d < 3650 else 0.0
        vid = e["id"]
        is_flop = bool(med > 0 and mult < 0.5 and age_d > 30.0)
        b_info = prior_map.get(vid, {})
        v_obj = {
            "id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "title": sanitize_dashes((e.get("title") or "").strip()),
            "views": vc,
            "age_days": age_d,
            "velocity_per_day": vel,
            "multiple": mult,
            "median_views": med,
            "duration_s": e.get("duration"),
            "channel": sanitize_dashes(ch["name"]),
            "tier": ch.get("tier", "unknown"),
            "pool": ch.get("pool", "global"),
            "is_flop": is_flop,
            "is_outlier": bool(mult >= min_multiple),
            "prior_median": b_info.get("prior_median"),
            "breakout_multiple": b_info.get("breakout_multiple"),
            "is_baseline_breakout": b_info.get("is_baseline_breakout", False),
            "post_breakout_median": b_info.get("post_breakout_median"),
            "baseline_shift_ratio": b_info.get("baseline_shift_ratio"),
            "before_vs_breakout": b_info.get("before_vs_breakout"),
        }
        videos.append(v_obj)
        if is_flop:
            flops.append(v_obj)
        if v_obj["is_baseline_breakout"]:
            breakouts.append(v_obj)

    stale = days_since_last > max_stale_days
    return {
        "id": ch["id"],
        "name": sanitize_dashes(ch["name"]),
        "pool": ch.get("pool", "global"),
        "tier": ch.get("tier", "unknown"),
        "url": ch["url"],
        "channel_id": channel_id or ch.get("channel_id"),
        "subs": subs or ch.get("subs"),
        "status": "stale" if stale else "active",
        "days_since_last_upload": days_since_last,
        "median_views": med,
        "sample_count": len(entries),
        "flop_count": len(flops),
        "breakout_count": len(breakouts),
        "videos": videos,
    }


def fetch_channel_snapshot(
    ch: dict[str, Any],
    max_stale_days: int,
    now_ts: float,
    sample_size: int = 15,
    min_multiple: float = 2.0,
    breakout_multiple: float = 3.0,
) -> dict[str, Any]:
    url = ch["url"].rstrip("/")
    tab_url = url if url.endswith("/videos") else f"{url}/videos"
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--extractor-args",
        "youtubetab:approximate_date",
        "--playlist-end",
        str(sample_size),
        "-J",
        tab_url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0 or not proc.stdout.strip():
            err = (proc.stderr or "empty output").strip().splitlines()[-1][:120]
            return {**ch, "status": "error", "error": sanitize_dashes(err)}
        data = json.loads(proc.stdout)
        raw_entries = [e for e in (data.get("entries") or []) if isinstance(e, dict) and e.get("id")]
        return analyze_channel_videos(
            ch,
            raw_entries,
            max_stale_days=max_stale_days,
            now_ts=now_ts,
            min_multiple=min_multiple,
            breakout_multiple=breakout_multiple,
            channel_id=data.get("channel_id"),
            subs=data.get("channel_follower_count"),
        )
    except Exception as exc:  # noqa: BLE001
        return {**ch, "status": "error", "error": sanitize_dashes(str(exc)[:120])}


# ---------------------------------------------------------------------------
# Engine 3: Topic Virality, Cohort Failure-Floor Matrix & 5-Lens Niche-Bending
# ---------------------------------------------------------------------------

DURATION_BRACKETS = [
    ("<15m", 0, 900),
    ("15-25m", 900, 1500),
    ("25-45m", 1500, 2700),
    ("45-75m", 2700, 4501),
    ("75m+", 4501, 10_000_000),
]


def classify_duration_bracket(duration_s: float | int | None) -> str:
    if not isinstance(duration_s, (int, float)) or duration_s <= 0:
        return "unknown"
    for label, lo, hi in DURATION_BRACKETS:
        if lo <= duration_s < hi:
            return label
    return "unknown"


def compute_cohort_failure_floor(videos: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, list[dict[str, Any]]] = {b[0]: [] for b in DURATION_BRACKETS}
    buckets["unknown"] = []
    for v in videos:
        label = classify_duration_bracket(v.get("duration_s") if "duration_s" in v else v.get("duration"))
        buckets[label].append(v)

    cohorts = []
    for label, _, _ in DURATION_BRACKETS:
        items = buckets[label]
        if not items:
            cohorts.append(
                {
                    "bracket": label,
                    "count": 0,
                    "under_5k_count": 0,
                    "pct_under_5k": None,
                    "median_views": 0,
                    "median_multiple": 0.0,
                    "avg_velocity": 0.0,
                }
            )
            continue
        views = [int(x.get("views") or 0) for x in items]
        mults = [float(x.get("multiple") or 0.0) for x in items if (x.get("multiple") or 0) > 0]
        vels = [float(x.get("velocity_per_day") or 0.0) for x in items]
        under_5k = sum(1 for vc in views if vc < 5000)
        cohorts.append(
            {
                "bracket": label,
                "count": len(items),
                "under_5k_count": under_5k,
                "pct_under_5k": round(100.0 * under_5k / len(items), 1),
                "median_views": int(statistics.median(views)),
                "median_multiple": round(statistics.median(mults), 2) if mults else 0.0,
                "avg_velocity": round(sum(vels) / len(vels), 1) if vels else 0.0,
            }
        )

    populated = [c for c in cohorts if c["count"] > 0 and c["pct_under_5k"] is not None]
    sweet_spot = None
    if populated:
        multi = [c for c in populated if c["count"] >= 2] or populated
        sweet_spot = min(multi, key=lambda c: (c["pct_under_5k"], -c["median_views"]))["bracket"]

    total_v = sum(c["count"] for c in cohorts)
    total_under = sum(c["under_5k_count"] for c in cohorts)
    return {
        "total_videos": total_v,
        "overall_pct_under_5k": round(100.0 * total_under / total_v, 1) if total_v else 0.0,
        "recommended_bracket": sweet_spot,
        "cohorts": cohorts,
    }


def build_niche_bending_matrix(
    topic: str,
    videos: list[dict[str, Any]],
    cohort_matrix: dict[str, Any],
) -> dict[str, Any]:
    """5-Lens Niche Reverse-Engineering & Niche-Bending Matrix."""
    total = len(videos)
    pct_under_5k = cohort_matrix.get("overall_pct_under_5k", 100.0)
    sweet = cohort_matrix.get("recommended_bracket") or "25-45m"
    avg_vel = round(sum(float(v.get("velocity_per_day") or 0) for v in videos) / max(total, 1), 1)
    med_views = int(statistics.median([int(v.get("views") or 0) for v in videos])) if videos else 0

    lenses = [
        {"lens": "1. Demand Floor", "signal": f"{100.0 - pct_under_5k:.1f}% clear 5K views (N={total})", "verdict": "STRONG" if pct_under_5k < 40 else "MODERATE" if pct_under_5k < 65 else "HIGH_RISK"},
        {"lens": "2. Velocity Headroom", "signal": f"Avg {avg_vel:,.1f} views/day | Median {med_views:,}", "verdict": "HIGH" if avg_vel >= 500 else "STEADY" if avg_vel >= 100 else "LOW"},
        {"lens": "3. Competition Gap", "signal": "Target unserved L4 workflow & recovery edge cases", "verdict": "OPEN"},
        {"lens": "4. Duration Sweet Spot", "signal": f"Lowest <5K floor in {sweet}", "verdict": sweet},
        {"lens": "5. Monetization / Lead Fit", "signal": "Pair symptom hook with production artifact", "verdict": "ACTIONABLE"},
    ]
    bending_plays = [
        {"play": "Teardown x Local Ops", "formula": f"Live audit of {topic} workflow in {sweet} chaptered build"},
        {"play": "Ceiling Break", "formula": f"Why standard {topic} setups break at scale and the 4-step replacement"},
        {"play": "Zero-Cost Stack", "formula": f"Full {topic} implementation with zero paid API keys"},
    ]
    return {
        "topic": sanitize_dashes(topic),
        "lenses": lenses,
        "niche_bending_plays": bending_plays,
    }


def search_topic_virality(q_obj: dict[str, Any], window_days: int, now_ts: float) -> list[dict[str, Any]]:
    query = q_obj["query"]
    pool = q_obj.get("pool", "global")
    limit = int(q_obj.get("limit", 12))
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--extractor-args",
        "youtubetab:approximate_date",
        "-J",
        f"ytsearch{limit}:{query}",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
        hits = []
        for e in data.get("entries") or []:
            if not isinstance(e, dict) or not e.get("id"):
                continue
            if e.get("live_status") == "is_upcoming":
                continue
            ts = float(e.get("timestamp") or 0)
            age_d = round((now_ts - ts) / 86400.0, 1) if ts > 0 else 9999.0
            if age_d > window_days:
                continue
            vc = int(e.get("view_count") or 0)
            if vc <= 0:
                continue
            vel = round(vc / max(age_d, 0.5), 1)
            vid = e["id"]
            hits.append(
                {
                    "query": sanitize_dashes(query),
                    "pool": pool,
                    "id": vid,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "title": sanitize_dashes((e.get("title") or "").strip()),
                    "channel": sanitize_dashes((e.get("channel") or e.get("uploader") or "").strip()),
                    "channel_id": e.get("channel_id"),
                    "channel_url": e.get("channel_url") or e.get("uploader_url"),
                    "views": vc,
                    "age_days": age_d,
                    "velocity_per_day": vel,
                    "duration_s": e.get("duration"),
                }
            )
        return hits
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------------------
# Engine 4: Depth-2 Recursive Suggested Videos Graph Crawler
# ---------------------------------------------------------------------------

REC_NOISE_PAT = re.compile(
    r"\b(minecraft|roblox|nether|gta\b|valorant|mobile legends|free fire|kompastv|tvone|tribunnews|murottal|surah|hantu)\b",
    re.I,
)
REC_RELEVANT_PAT = re.compile(
    r"\b(ai|claude|code|coding|dev|software|system|architect|api|sql|mcp|agent|saas|startup|tech|engineer|automat|n8n|excel|spreadsheet|erp|app|web|llm|eval|security|linux|docker|cloud|ui|ux|design|product|business|model|python|rust|typescript|nextjs|youtube|workflow|data|server|program)\b",
    re.I,
)


def is_relevant_suggested(item: dict[str, Any]) -> bool:
    hay = f"{item.get('title', '')} {item.get('channel', '')}"
    if REC_NOISE_PAT.search(hay):
        return False
    return bool(REC_RELEVANT_PAT.search(hay))


def extract_suggested_from_html(html: str, parent_video_id: str, depth: int) -> list[dict[str, Any]]:
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except Exception:  # noqa: BLE001
        return []
    sec = (
        data.get("contents", {})
        .get("twoColumnWatchNextResults", {})
        .get("secondaryResults", {})
        .get("secondaryResults", {})
        .get("results", [])
    )
    results: list[dict[str, Any]] = []
    seen_local: set[str] = set()

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            if "lockupViewModel" in obj:
                lv = obj["lockupViewModel"]
                vid = lv.get("contentId")
                if vid and vid not in seen_local:
                    seen_local.add(vid)
                    lm = lv.get("metadata", {}).get("lockupMetadataViewModel", {})
                    title = sanitize_dashes((lm.get("title", {}).get("content") or "").strip())
                    rows = lm.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", [])
                    parts: list[str] = []
                    for r in rows:
                        parts.extend([p.get("text", {}).get("content", "") for p in r.get("metadataParts", []) if p.get("text", {}).get("content")])
                    ch = sanitize_dashes(parts[0]) if parts else ""
                    views_txt = next((p for p in parts[1:] if re.search(r"^\d+(?:\.\d+)?[kmb]?$", p.strip(), re.I)), "")
                    age_txt = next((p for p in parts[1:] if re.search(r"(ago|hour|day|week|month|year|mo|hr|wk|yr)", p, re.I)), "")
                    vc = parse_compact_views(views_txt)
                    age_d = parse_relative_age_days(age_txt)
                    vel = round(vc / max(age_d, 0.5), 1) if vc > 0 and age_d < 3650 else 0.0
                    browse = (
                        lm.get("image", {})
                        .get("decoratedAvatarViewModel", {})
                        .get("rendererContext", {})
                        .get("commandContext", {})
                        .get("onTap", {})
                        .get("innertubeCommand", {})
                        .get("browseEndpoint", {})
                    )
                    ch_id = browse.get("browseId")
                    canon = browse.get("canonicalBaseUrl") or ""
                    ch_url = f"https://www.youtube.com{canon}" if canon else (f"https://www.youtube.com/channel/{ch_id}" if ch_id else "")
                    if vid and title and vc > 0:
                        results.append(
                            {
                                "id": vid,
                                "url": f"https://www.youtube.com/watch?v={vid}",
                                "title": title,
                                "channel": ch,
                                "channel_id": ch_id,
                                "channel_url": ch_url,
                                "views": vc,
                                "age_days": age_d,
                                "age_label": age_txt,
                                "velocity_per_day": vel,
                                "parent_video_id": parent_video_id,
                                "depth": depth,
                            }
                        )
            elif "compactVideoRenderer" in obj:
                v = obj["compactVideoRenderer"]
                vid = v.get("videoId")
                if vid and vid not in seen_local:
                    seen_local.add(vid)
                    title = sanitize_dashes("".join(r.get("text", "") for r in v.get("title", {}).get("runs", [])) or v.get("title", {}).get("simpleText", ""))
                    runs = v.get("longBylineText", {}).get("runs", [])
                    ch = sanitize_dashes("".join(r.get("text", "") for r in runs))
                    browse = runs[0].get("navigationEndpoint", {}).get("browseEndpoint", {}) if runs else {}
                    ch_id = browse.get("browseId")
                    canon = browse.get("canonicalBaseUrl") or ""
                    ch_url = f"https://www.youtube.com{canon}" if canon else (f"https://www.youtube.com/channel/{ch_id}" if ch_id else "")
                    vc = parse_compact_views(v.get("viewCountText", {}).get("simpleText") or "")
                    age_txt = v.get("publishedTimeText", {}).get("simpleText") or ""
                    age_d = parse_relative_age_days(age_txt)
                    vel = round(vc / max(age_d, 0.5), 1) if vc > 0 and age_d < 3650 else 0.0
                    if vid and title and vc > 0:
                        results.append(
                            {
                                "id": vid,
                                "url": f"https://www.youtube.com/watch?v={vid}",
                                "title": title.strip(),
                                "channel": ch.strip(),
                                "channel_id": ch_id,
                                "channel_url": ch_url,
                                "views": vc,
                                "age_days": age_d,
                                "age_label": age_txt,
                                "velocity_per_day": vel,
                                "parent_video_id": parent_video_id,
                                "depth": depth,
                            }
                        )
            for val in obj.values():
                walk(val)
        elif isinstance(obj, list):
            for val in obj:
                walk(val)

    walk(sec)
    return results


def fetch_suggested_videos(video_url: str, video_id: str, depth: int) -> list[dict[str, Any]]:
    req = urllib.request.Request(
        video_url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", "ignore")
        return extract_suggested_from_html(html, video_id, depth)
    except Exception:  # noqa: BLE001
        return []


def select_diverse_recursive_seeds(outliers: list[dict[str, Any]], max_seeds: int = 6) -> list[dict[str, Any]]:
    if max_seeds <= 0:
        return []
    seeds: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    tier_order = ["ai_native_se", "indonesia_market", "indonesia_l4_ops", "cross_niche_global", "faceless_visual"]
    for tier in tier_order:
        for v in outliers:
            if v.get("tier") == tier and v["id"] not in seen_ids:
                seeds.append(v)
                seen_ids.add(v["id"])
                break
        if len(seeds) >= max_seeds:
            return seeds
    for v in outliers:
        if v["id"] not in seen_ids:
            seeds.append(v)
            seen_ids.add(v["id"])
        if len(seeds) >= max_seeds:
            break
    return seeds


def crawl_suggested_recursive(
    seed_videos: list[dict[str, Any]],
    known_ids: set[str],
    known_names: set[str],
    max_depth: int = 2,
    branch_per_level: int = 6,
    window_days: int = 90,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if max_depth <= 0 or not seed_videos:
        return [], [], {"pages_crawled": 0, "total_suggested_edges": 0, "unique_suggested_videos": 0, "max_depth": max_depth}

    visited_watch_ids: set[str] = {v["id"] for v in seed_videos}
    frontier: list[tuple[dict[str, Any], int]] = [(v, 1) for v in seed_videos]
    all_hits: dict[str, dict[str, Any]] = {}
    pages_crawled = 0
    total_edges = 0

    for depth in range(1, max_depth + 1):
        level_targets = [v for v, d in frontier if d == depth]
        if not level_targets:
            break
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            fetched_lists = list(pool.map(lambda v: fetch_suggested_videos(v["url"], v["id"], depth), level_targets))

        next_candidates: list[dict[str, Any]] = []
        for parent, items in zip(level_targets, fetched_lists):
            pages_crawled += 1
            total_edges += len(items)
            for item in items:
                item["parent_title"] = parent.get("title", "")
                item["seed_tier"] = parent.get("seed_tier") or parent.get("tier", "unknown")
                if not is_relevant_suggested(item):
                    continue
                vid = item["id"]
                if vid not in all_hits or item["velocity_per_day"] > all_hits[vid]["velocity_per_day"]:
                    all_hits[vid] = item
                if vid not in visited_watch_ids and item["age_days"] <= max(window_days, 180) and item["views"] >= 3000:
                    next_candidates.append(item)

        if depth < max_depth and next_candidates:
            next_candidates.sort(key=lambda x: -x["velocity_per_day"])
            chosen = 0
            seen_next_ch: set[str] = set()
            for cand in next_candidates:
                ch_key = (cand.get("channel") or "").lower()
                if cand["id"] in visited_watch_ids:
                    continue
                if ch_key in seen_next_ch and len(next_candidates) > branch_per_level:
                    continue
                visited_watch_ids.add(cand["id"])
                seen_next_ch.add(ch_key)
                frontier.append((cand, depth + 1))
                chosen += 1
                if chosen >= branch_per_level:
                    break

    hits_list = sorted(all_hits.values(), key=lambda x: (-x["velocity_per_day"], -x["views"]))
    ext_hits: list[dict[str, Any]] = []
    nom_map: dict[str, dict[str, Any]] = {}
    for h in hits_list:
        is_known = (h.get("channel_id") in known_ids) or (h.get("channel", "").lower() in known_names)
        h["in_watchlist"] = is_known
        if h["age_days"] <= max(window_days, 90):
            ext_hits.append(h)
        if not is_known and h["age_days"] <= 90 and h["velocity_per_day"] >= 500:
            ch_key = (h.get("channel_id") or h.get("channel") or "").lower()
            if ch_key and (ch_key not in nom_map or h["velocity_per_day"] > nom_map[ch_key]["velocity_per_day"]):
                nom_map[ch_key] = h

    ch_cands = sorted(nom_map.values(), key=lambda x: -x["velocity_per_day"])
    stats = {
        "pages_crawled": pages_crawled,
        "total_suggested_edges": total_edges,
        "unique_suggested_videos": len(all_hits),
        "max_depth": max_depth,
    }
    return ext_hits, ch_cands, stats


# ---------------------------------------------------------------------------
# Engine 5: 6-Bucket Like-Weighted Comment & VoC Demand Miner
# ---------------------------------------------------------------------------

VOC_BUCKETS = (
    "UNANSWERED_ASK",
    "OBJECTION_BLOCKER",
    "WORKAROUND_PAIN",
    "LEAD_INTENT",
    "CORRECTION_FAILURE",
    "VERBATIM_VOC",
)

LEAD_INTENT_PAT = re.compile(
    r"\b(bikinin|buatkan|jasa|konsultasi|hire|implementasi|butuh tim|contact|dm|berapa biaya|budget|pricing|agency|custom app|untuk perusahaan kami)\b",
    re.I,
)
OBJECTION_PAT = re.compile(
    r"\b(mahal|expensive|privacy|privasi|bocor|security|keamanan|data kantor|takut|too complex|ribet|vendor lock|tidak aman|compliance)\b",
    re.I,
)
WORKAROUND_PAT = re.compile(
    r"\b(masih pakai excel|manual|copy paste|apps script|mentok|workaround|spreadsheet|hack|rekap manual|lembur)\b",
    re.I,
)
CORRECTION_PAT = re.compile(
    r"\b(error|gagal|ga jalan|gak jalan|tidak jalan|broken|deprecated|jump cut|skipped|missing step|bug|crash|outdated)\b",
    re.I,
)
ASK_PAT = re.compile(
    r"(\?|how to|can you|please make|buatkan tutorial|bikin video|kenapa|gimana|apa bedanya|mulai dari|ada versi|without|tanpa)",
    re.I,
)
COMPETITOR_GAP_PAT = re.compile(
    r"\b(vs|dibanding|alternatif|alternative|without|tanpa|kenapa ga bahas|kenapa tidak pakai|selain)\b",
    re.I,
)


def classify_comment_bucket(text: str) -> tuple[str, bool]:
    """Classify a viewer comment into one of 6 VoC buckets + competitor_gap flag."""
    if LEAD_INTENT_PAT.search(text):
        return "LEAD_INTENT", False
    if OBJECTION_PAT.search(text):
        return "OBJECTION_BLOCKER", False
    if WORKAROUND_PAT.search(text):
        return "WORKAROUND_PAIN", False
    if CORRECTION_PAT.search(text):
        return "CORRECTION_FAILURE", False
    if ASK_PAT.search(text):
        return "UNANSWERED_ASK", bool(COMPETITOR_GAP_PAT.search(text))
    return "VERBATIM_VOC", False


def analyze_comments(raw_comments: list[dict[str, Any]], channel_name: str = "") -> dict[str, Any]:
    ch_lower = (channel_name or "").lower()
    buckets: dict[str, dict[str, Any]] = {
        b: {"count": 0, "like_weighted_score": 0, "items": []} for b in VOC_BUCKETS
    }
    total_comments = 0
    total_weight = 0
    all_cleaned: list[dict[str, Any]] = []

    for c in raw_comments:
        author = sanitize_dashes((c.get("author") or "").strip())
        if ch_lower and author.lower() == ch_lower:
            continue
        text = sanitize_dashes(" ".join((c.get("text") or "").split()))
        if len(text) < 10:
            continue
        likes = max(0, int(c.get("like_count") if "like_count" in c else (c.get("likes") or 0)))
        weight = 1 + likes
        bucket, is_comp_gap = classify_comment_bucket(text)
        row = {
            "author": author,
            "likes": likes,
            "weight": weight,
            "bucket": bucket,
            "competitor_gap_ask": is_comp_gap,
            "text": text[:240],
        }
        all_cleaned.append(row)
        buckets[bucket]["count"] += 1
        buckets[bucket]["like_weighted_score"] += weight
        buckets[bucket]["items"].append(row)
        total_comments += 1
        total_weight += weight

    for b in VOC_BUCKETS:
        buckets[b]["items"].sort(key=lambda x: -x["likes"])
        buckets[b]["items"] = buckets[b]["items"][:6]
        buckets[b]["share_pct"] = round(100.0 * buckets[b]["like_weighted_score"] / total_weight, 1) if total_weight else 0.0

    lead_count = buckets["LEAD_INTENT"]["count"]
    lead_density_pct = round(100.0 * lead_count / total_comments, 1) if total_comments else 0.0
    all_cleaned.sort(key=lambda x: -x["likes"])
    questions = [r for r in all_cleaned if r["bucket"] == "UNANSWERED_ASK"]

    return {
        "total_comments": total_comments,
        "total_like_weight": total_weight,
        "lead_density_pct": lead_density_pct,
        "buckets": buckets,
        "questions": questions[:8],
        "top_comments": all_cleaned[:8],
    }


def mine_comments(video_url: str, max_comments: int = 30) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        out_tmpl = os.path.join(tmpdir, "vid")
        cmd = [
            "yt-dlp",
            "--skip-download",
            "--write-comments",
            "--extractor-args",
            f"youtube:max_comments={max_comments},{max_comments},0,0",
            "-o",
            out_tmpl,
            video_url,
        ]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            info_path = Path(f"{out_tmpl}.info.json")
            if not info_path.exists():
                return {"url": video_url, "error": "info.json missing", "questions": [], "top_comments": [], "buckets": {}}
            info = json.loads(info_path.read_text(encoding="utf-8"))
            analysis = analyze_comments(info.get("comments") or [], channel_name=info.get("channel") or "")
            return {
                "url": video_url,
                "title": sanitize_dashes(info.get("title") or ""),
                "channel": sanitize_dashes(info.get("channel") or ""),
                "subs": info.get("channel_follower_count"),
                "views": info.get("view_count"),
                "upload_date": info.get("upload_date"),
                **analysis,
            }
        except Exception as exc:  # noqa: BLE001
            return {"url": video_url, "error": sanitize_dashes(str(exc)[:120]), "questions": [], "top_comments": [], "buckets": {}}


# ---------------------------------------------------------------------------
# Engine 6: Transcript Pacing & Bilingual EN/ID Packaging + Hook Linter
# ---------------------------------------------------------------------------

PROOF_CUE_PAT = re.compile(
    r"\b(here is|on screen|look at|demo|result|results|di layar|lihat ini|hasilnya|contohnya|buktinya|\d+%|\d+x)\b",
    re.I,
)
PIVOT_PAT = re.compile(
    r"\b(but|therefore|however|yet|instead|so|tapi|tetapi|padahal|namun|sehingga|akibatnya|makanya)\b",
    re.I,
)
HOOK_EXIT_PAT = re.compile(
    r"\b(step 1|first|let's start|let us start|pertama|langkah pertama|mulai dari|chapter 1)\b",
    re.I,
)


def fetch_transcript_segments(video_id: str) -> list[dict[str, Any]]:
    """Fetch transcript via youtube-transcript-api (optional) or yt-dlp json3 auto-subs."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        raw = YouTubeTranscriptApi.get_transcript(video_id, languages=["id", "en"])
        return [{"start": float(r["start"]), "duration": float(r.get("duration", 0)), "text": sanitize_dashes(r["text"])} for r in raw]
    except Exception:  # noqa: BLE001
        pass

    with tempfile.TemporaryDirectory() as tmpdir:
        out_tmpl = os.path.join(tmpdir, "sub")
        cmd = [
            "yt-dlp",
            "--skip-download",
            "--write-auto-sub",
            "--sub-lang",
            "id,en",
            "--sub-format",
            "json3",
            "-o",
            out_tmpl,
            f"https://www.youtube.com/watch?v={video_id}",
        ]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            for p in Path(tmpdir).glob("*.json3"):
                data = json.loads(p.read_text(encoding="utf-8"))
                segs = []
                for ev in data.get("events", []):
                    t_ms = ev.get("tStartMs")
                    if t_ms is None:
                        continue
                    txt = "".join(s.get("utf8", "") for s in ev.get("segs", [])).strip()
                    if txt:
                        segs.append({"start": t_ms / 1000.0, "duration": (ev.get("dDurationMs") or 0) / 1000.0, "text": sanitize_dashes(txt)})
                if segs:
                    return segs
        except Exception:  # noqa: BLE001
            pass
    return []


def analyze_transcript_pacing(
    segments: list[dict[str, Any]],
    chapters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not segments:
        return {
            "segment_count": 0,
            "hook_exit_s": None,
            "time_to_first_proof_s": None,
            "chapter_cadence_s": None,
            "but_therefore_pivots": 0,
            "pacing_verdict": "NO_TRANSCRIPT",
        }

    first_proof_s = None
    hook_exit_s = None
    pivots = 0
    total_dur_s = 0.0

    for seg in segments:
        start = float(seg.get("start") or 0.0)
        dur = float(seg.get("duration") or 0.0)
        txt = sanitize_dashes(seg.get("text") or "")
        total_dur_s = max(total_dur_s, start + dur)

        if first_proof_s is None and start >= 3.0 and PROOF_CUE_PAT.search(txt):
            first_proof_s = round(start, 1)
        if hook_exit_s is None and 10.0 <= start <= 90.0 and HOOK_EXIT_PAT.search(txt):
            hook_exit_s = round(start, 1)
        pivots += len(PIVOT_PAT.findall(txt))

    if hook_exit_s is None:
        hook_exit_s = min(15.0, round(total_dur_s, 1)) if total_dur_s > 0 else 15.0

    chapter_cadence_s = None
    if chapters and len(chapters) > 0 and total_dur_s > 0:
        chapter_cadence_s = round(total_dur_s / len(chapters), 1)

    if (first_proof_s is not None and first_proof_s <= 25.0) and hook_exit_s <= 66.0 and pivots >= 2:
        verdict = "TIGHT"
    elif (first_proof_s is None or first_proof_s <= 45.0) and pivots >= 1:
        verdict = "WORKABLE"
    else:
        verdict = "DRIFTING"

    return {
        "segment_count": len(segments),
        "total_duration_s": round(total_dur_s, 1),
        "hook_exit_s": hook_exit_s,
        "time_to_first_proof_s": first_proof_s,
        "chapter_cadence_s": chapter_cadence_s,
        "but_therefore_pivots": pivots,
        "pacing_verdict": verdict,
    }


DESKTOP_CUT, MOBILE_CUT, HARD_CUT = 60, 40, 100
VAGUE_WORDS = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best",
    "powerful", "secret", "revolutionary", "mindblowing", "epic", "perfect", "complete",
    "everything", "hebat", "keren", "gila", "dahsyat", "terbaik", "rahasia", "sempurna",
}
STOP_WORDS = {
    "the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with",
    "your", "you", "my", "i", "this", "that", "it", "how", "what", "why",
    "dan", "di", "ke", "dari", "yang", "untuk", "ini", "itu", "dengan", "cara", "apa",
    "kenapa", "mengapa", "pakai", "tanpa", "buat", "atau", "adalah", "jadi", "lebih",
}


def _tok_words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", t.lower())


def lint_packaging(title: str, thumb: str | None = None) -> dict[str, Any]:
    t = sanitize_dashes(title.strip())
    n = len(t)
    issues: list[tuple[str, str]] = []
    good: list[str] = []

    if n > HARD_CUT:
        issues.append(("length", f"{n} chars exceeds YouTube hard limit {HARD_CUT}"))
    elif n > DESKTOP_CUT:
        issues.append(("length", f"{n} chars; desktop search truncates near {DESKTOP_CUT}"))
    else:
        good.append(f"{n} chars, inside {DESKTOP_CUT}-char desktop cut")

    if n > MOBILE_CUT:
        head = t[:MOBILE_CUT].rsplit(" ", 1)[0]
        issues.append(("mobile", f'mobile feed shows "{head}..." - check subject survives'))

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append(("shouting", f"{len(caps)} all-caps words (max 2)"))
    elif caps:
        good.append(f"{len(caps)} all-caps word for emphasis")

    vague = [w for w in _tok_words(t) if w in VAGUE_WORDS]
    if vague:
        issues.append(("vague", f"{', '.join(sorted(set(vague)))} - swap for a number, name, or date"))

    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"concrete figure ({', '.join(nums[:3])})")
    else:
        issues.append(("no-number", "no number, date, or concrete figure"))

    if t.endswith("?"):
        good.append("open question in title")

    front = [w for w in _tok_words(t)[:3] if w not in STOP_WORDS]
    if not front:
        issues.append(("front-load", "first three words are filler - move subject forward"))

    if thumb:
        th = sanitize_dashes(thumb.strip())
        tw, hw = set(_tok_words(t)) - STOP_WORDS, set(_tok_words(th)) - STOP_WORDS
        shared = tw & hw
        if shared:
            issues.append(("duplicate", f"thumbnail repeats title on: {', '.join(sorted(shared))}"))
        else:
            good.append("zero word overlap between title and thumbnail")
        if len(_tok_words(th)) > 3:
            issues.append(("thumb-length", f"{len(_tok_words(th))} thumbnail words (max 3)"))

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {
        "title": t,
        "thumb": sanitize_dashes(thumb.strip()) if thumb else None,
        "chars": n,
        "score": score,
        "issues": [{"code": k, "detail": m} for k, m in issues],
        "good": good,
    }


HOOK_FILLER = {
    "basically", "actually", "literally", "just", "really", "very", "so", "kind", "sort",
    "like", "guys", "hey", "welcome", "today", "video", "subscribe", "channel",
    "halo", "teman", "selamat", "datang", "kali", "ini", "yuk", "nah",
}
HOOK_CONCRETE = re.compile(
    r"\b(\d[\d,.]*\s?(%|k|m|x|s|h)?|\$\d|rp\s?\d+|\d+\s?(second|minute|hour|day|week|month|year|detik|menit|jam|hari|minggu|bulan|tahun)s?)\b",
    re.I,
)
HOOK_YOU = re.compile(r"\b(you|your|you're|youre|yourself|kamu|kalian|anda|timmu|bisnismu)\b", re.I)
HOOK_STAKE = re.compile(
    r"\b(lose|lost|wasting|waste|quit|fail|broke|crash|cost|risk|before|stop|never|die|dying|dead|rugi|gagal|bocor|mentok|berhenti|jangan|habis|hilang|rusak|macet|lambat)\b",
    re.I,
)
HOOK_CURIOSITY = re.compile(
    r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually|kenapa|gimana|bagaimana|padahal|ternyata|tapi|sebelum|cara|alasan)\b",
    re.I,
)


def score_hook(hook_text: str, hooks_path: Path | None = None) -> dict[str, Any]:
    t = sanitize_dashes(hook_text.strip())
    w = re.findall(r"[a-z0-9'%$.]+", t.lower())
    if not w:
        return {"hook": t, "properties": {}, "verdict": 0, "band": "WEAK", "formula": "Unclassified", "matched": 0}

    nums = len(HOOK_CONCRETE.findall(t))
    vague = sum(1 for x in w if x in VAGUE_WORDS)
    filler = sum(1 for x in w if x in HOOK_FILLER)
    spec = max(0, min(100, 34 + nums * 22 - vague * 16 - filler * 5 + min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))))

    n_you = len(HOOK_YOU.findall(t))
    first_you = 30 if HOOK_YOU.search(" ".join(t.split()[:6])) else 0
    addr = max(0, min(100, 26 + n_you * 20 + first_you))

    n_stake = len(HOOK_STAKE.findall(t))
    stk = max(0, min(100, 22 + n_stake * 26 + (14 if HOOK_CONCRETE.search(t) else 0)))

    n_cur = len(HOOK_CURIOSITY.findall(t))
    q_mark = 18 if "?" in t else 0
    closed = -18 if re.search(r"\b(because|so that|which means|karena|sehingga)\b", t, re.I) else 0
    cur = max(0, min(100, 24 + n_cur * 17 + q_mark + closed))

    nw = len(w)
    if 9 <= nw <= 24:
        brev = 100
    elif nw < 9:
        brev = max(30, 100 - (9 - nw) * 11)
    else:
        brev = max(10, 100 - (nw - 24) * 7)

    parts = {"SPECIFICITY": spec, "ADDRESS": addr, "STAKES": stk, "CURIOSITY": cur, "BREVITY": brev}
    vals = list(parts.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    band = "STRONG" if verdict >= 72 else "WORKABLE" if verdict >= 55 else "WEAK"

    hpath = hooks_path or DEFAULT_HOOKS_PATH
    formula_name, matched = "Unclassified", 0
    if hpath.exists():
        formulas = json.loads(hpath.read_text(encoding="utf-8")).get("hooks", [])
        for f in formulas:
            hits = sum(1 for p in f.get("match", []) if re.search(p, t, re.I))
            if hits > matched:
                formula_name, matched = f["name"], hits

    return {
        "hook": t,
        "properties": parts,
        "verdict": verdict,
        "band": band,
        "formula": formula_name,
        "matched": matched,
    }


# ---------------------------------------------------------------------------
# Standalone Zero-Server HTML Research Board (--out-html)
# ---------------------------------------------------------------------------

def render_research_board_html(snapshot: dict[str, Any]) -> str:
    clean = sanitize_obj(snapshot)
    generated = html_lib.escape(str(clean.get("generated_wib") or dt.datetime.now(WIB).isoformat()))
    outliers = clean.get("outliers", [])
    breakouts = clean.get("baseline_breakouts", [])
    flops = clean.get("flops", [])
    cohort = clean.get("cohort_matrix", {})
    niche_matrix = clean.get("niche_bending_matrix", {})
    virality = clean.get("virality_discoveries", [])
    rec_hits = clean.get("recursive_discoveries", [])
    comments = clean.get("comment_reports", [])
    ac_seeds = clean.get("autocomplete_results", [])

    def esc(val: Any) -> str:
        return html_lib.escape(sanitize_dashes(str(val or "")))

    outlier_rows = "".join(
        f"<tr><td><strong>{esc(v.get('multiple'))}x</strong></td><td>{int(v.get('views') or 0):,}</td>"
        f"<td>{int(v.get('median_views') or 0):,}</td><td>{esc(v.get('age_days'))}d</td>"
        f"<td>{float(v.get('velocity_per_day') or 0):,.0f}/d</td><td>{esc(v.get('channel'))}</td>"
        f"<td><a href=\"{esc(v.get('url'))}\" target=\"_blank\" rel=\"noopener\">{esc(v.get('title'))}</a></td></tr>"
        for v in outliers[:20]
    ) or "<tr><td colspan='7'>No outliers in snapshot.</td></tr>"

    cohort_rows = "".join(
        f"<tr><td><strong>{esc(c.get('bracket'))}</strong></td><td>{c.get('count', 0)}</td>"
        f"<td>{'N/A' if c.get('pct_under_5k') is None else str(c.get('pct_under_5k')) + '%'}</td>"
        f"<td>{int(c.get('median_views') or 0):,}</td><td>{c.get('median_multiple', 0)}x</td></tr>"
        for c in cohort.get("cohorts", [])
    ) or "<tr><td colspan='5'>No cohort data.</td></tr>"

    rec_rows = "".join(
        f"<tr><td>D{esc(r.get('depth'))}</td><td>{float(r.get('velocity_per_day') or 0):,.0f}/d</td>"
        f"<td>{int(r.get('views') or 0):,}</td><td>{esc(r.get('channel'))}</td>"
        f"<td>{esc(r.get('title'))}</td></tr>"
        for r in rec_hits[:20]
    ) or "<tr><td colspan='5'>No recursive graph hits.</td></tr>"

    voc_cards = ""
    for rep in comments[:6]:
        b_map = rep.get("buckets") or {}
        pills = "".join(
            f"<span class='pill'>{esc(b)}: {b_map[b].get('count', 0)} ({b_map[b].get('share_pct', 0)}%)</span>"
            for b in VOC_BUCKETS
            if b in b_map
        )
        qs = "".join(f"<li>({q.get('likes', 0)} likes) {esc(q.get('text'))}</li>" for q in (rep.get("questions") or rep.get("top_comments") or [])[:4])
        voc_cards += f"<div class='card'><h3>{esc(rep.get('title') or rep.get('url'))}</h3><p class='meta'>Lead Density: {rep.get('lead_density_pct', 0)}%</p><div class='pills'>{pills}</div><ul>{qs}</ul></div>"
    if not voc_cards:
        voc_cards = "<p>No comment mining reports in snapshot.</p>"

    ac_rows = "".join(
        f"<tr><td>{esc(a.get('pool'))}</td><td><span class='pill'>{esc(a.get('intent'))}</span></td>"
        f"<td>{esc(a.get('audience_layer'))}</td><td>{esc(a.get('query'))}</td></tr>"
        for a in ac_seeds[:25]
    ) or "<tr><td colspan='4'>No autocomplete seeds in snapshot.</td></tr>"

    payload_json = json.dumps(clean, ensure_ascii=False).replace("<", "\\u003c")

    return sanitize_dashes(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>YouTube Research & Mining Workbench</title>
<style>
  :root {{ --bg: #0f172a; --surface: #1e293b; --border: #334155; --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --good: #22c55e; --warn: #f59e0b; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
  header {{ padding: 18px 24px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
  h1 {{ margin: 0; font-size: 20px; }}
  .meta {{ color: var(--muted); font-size: 13px; margin: 0; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; padding: 18px 24px; }}
  .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }}
  .kpi strong {{ display: block; font-size: 22px; color: var(--accent); }}
  nav {{ display: flex; gap: 8px; padding: 0 24px 14px; flex-wrap: wrap; }}
  nav button {{ background: var(--surface); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 8px 14px; cursor: pointer; font-weight: 600; }}
  nav button.active {{ background: var(--accent); color: #0f172a; border-color: var(--accent); }}
  main {{ padding: 0 24px 36px; }}
  section {{ display: none; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 16px; overflow-x: auto; }}
  section.active {{ display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; }}
  a {{ color: var(--accent); text-decoration: none; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }}
  .pill {{ background: #0f172a; border: 1px solid var(--border); border-radius: 999px; padding: 2px 9px; font-size: 12px; }}
  .card {{ border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 12px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>YouTube Research &amp; Mining Workbench</h1>
    <p class="meta">Zero-server offline board | Generated: {generated}</p>
  </div>
  <span class="pill">Sweet Spot: {esc(cohort.get('recommended_bracket') or '25-45m')}</span>
</header>
<div class="kpis">
  <div class="kpi"><span class="meta">Outliers (&gt;=2.0x)</span><strong>{len(outliers)}</strong></div>
  <div class="kpi"><span class="meta">Baseline Breakouts (&gt;=3.0x)</span><strong>{len(breakouts)}</strong></div>
  <div class="kpi"><span class="meta">Flops (&lt;0.5x &gt;30d)</span><strong>{len(flops)}</strong></div>
  <div class="kpi"><span class="meta">Virality Discoveries</span><strong>{len(virality)}</strong></div>
  <div class="kpi"><span class="meta">Recursive Edges</span><strong>{len(rec_hits)}</strong></div>
</div>
<nav>
  <button class="active" data-tab="outliers">1. Outliers &amp; Breakouts</button>
  <button data-tab="cohort">2. Cohort &lt;5K Floor</button>
  <button data-tab="graph">3. Suggested Graph</button>
  <button data-tab="voc">4. 6-Bucket VoC</button>
  <button data-tab="seeds">5. Autocomplete L1-L4</button>
</nav>
<main>
  <section id="outliers" class="active">
    <h2>Watchlist Outliers &amp; Baseline Shifts</h2>
    <table><thead><tr><th>Multiple</th><th>Views</th><th>Median</th><th>Age</th><th>Vel/d</th><th>Channel</th><th>Title</th></tr></thead><tbody>{outlier_rows}</tbody></table>
  </section>
  <section id="cohort">
    <h2>Cohort Failure-Floor Matrix (&lt;5K Views) &amp; 5-Lens Niche Matrix</h2>
    <p class="meta">Overall &lt;5K Floor: {cohort.get('overall_pct_under_5k', 0)}% | Recommended Bracket: {esc(cohort.get('recommended_bracket') or 'N/A')}</p>
    <table><thead><tr><th>Bracket</th><th>Count</th><th>% &lt; 5K</th><th>Median Views</th><th>Median Multiple</th></tr></thead><tbody>{cohort_rows}</tbody></table>
    <h3>5-Lens Niche Matrix ({esc(niche_matrix.get('topic', 'N/A'))})</h3>
    <ul>{"".join(f"<li><strong>{esc(l.get('lens'))}:</strong> {esc(l.get('signal'))} [{esc(l.get('verdict'))}]</li>" for l in niche_matrix.get('lenses', []))}</ul>
  </section>
  <section id="graph">
    <h2>Depth-2 Recursive Suggested Videos Graph</h2>
    <table><thead><tr><th>Depth</th><th>Vel/d</th><th>Views</th><th>Channel</th><th>Title</th></tr></thead><tbody>{rec_rows}</tbody></table>
  </section>
  <section id="voc">
    <h2>6-Bucket Like-Weighted VoC &amp; LEAD_INTENT Miner</h2>
    {voc_cards}
  </section>
  <section id="seeds">
    <h2>Unpersonalized Autocomplete Seed Miner (L1-L4)</h2>
    <table><thead><tr><th>Pool</th><th>Intent</th><th>Layer</th><th>Query</th></tr></thead><tbody>{ac_rows}</tbody></table>
  </section>
</main>
<script>
const SNAPSHOT = {payload_json};
document.querySelectorAll('nav button').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('main section').forEach(s => s.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
  }});
}});
</script>
</body>
</html>
""")


# ---------------------------------------------------------------------------
# Markdown Digest Renderer
# ---------------------------------------------------------------------------

def render_markdown(
    date_wib: str,
    channel_results: list[dict[str, Any]],
    outliers: list[dict[str, Any]],
    breakouts: list[dict[str, Any]],
    flops: list[dict[str, Any]],
    virality_discoveries: list[dict[str, Any]],
    cohort_matrix: dict[str, Any],
    niche_matrix: dict[str, Any],
    comment_reports: list[dict[str, Any]],
    stale_channels: list[dict[str, Any]],
    recursive_hits: list[dict[str, Any]],
    autocomplete_results: list[dict[str, Any]],
    packaging_brief: dict[str, Any] | None = None,
) -> str:
    active_count = sum(1 for c in channel_results if c.get("status") == "active")
    lines = [
        f"# YouTube 6-Engine Research Digest ({date_wib})",
        "",
        f"- **Active Watchlist:** {active_count} active | {len(stale_channels)} stale",
        f"- **Outliers (>=2.0x):** {len(outliers)} | **Baseline Breakouts (>=3.0x):** {len(breakouts)} | **Flops (<0.5x >30d):** {len(flops)}",
        f"- **Cohort Sweet Spot:** {cohort_matrix.get('recommended_bracket') or 'N/A'} (Overall <5K: {cohort_matrix.get('overall_pct_under_5k', 0)}%)",
        f"- **Virality Discoveries:** {len(virality_discoveries)} | **Recursive Suggested:** {len(recursive_hits)} | **Autocomplete Seeds:** {len(autocomplete_results)}",
        "",
        "## 1. Watchlist Outliers & Baseline-Shifting Breakouts",
        "",
        "| Multiple | Views | Median | Age | Vel/d | Channel | Title |",
        "|---:|---:|---:|---:|---:|---|---|",
    ]
    for v in outliers[:15]:
        lines.append(
            f"| **{v['multiple']}x** | {v['views']:,} | {v['median_views']:,} | {v['age_days']}d | {v['velocity_per_day']:,.0f} | {v['channel']} | {v['title'].replace('|', '/')[:68]} |"
        )

    lines += ["", "## 2. Cohort Failure-Floor Matrix (<5K Views)", "", "| Bracket | Count | % < 5K | Median Views | Median Multiple |", "|---|---:|---:|---:|---:|"]
    for c in cohort_matrix.get("cohorts", []):
        pct = "N/A" if c["pct_under_5k"] is None else f"{c['pct_under_5k']}%"
        lines.append(f"| {c['bracket']} | {c['count']} | {pct} | {c['median_views']:,} | {c['median_multiple']}x |")

    if niche_matrix.get("lenses"):
        lines += ["", f"## 3. 5-Lens Niche Matrix ({niche_matrix.get('topic', '')})", ""]
        for l in niche_matrix["lenses"]:
            lines.append(f"- **{l['lens']}:** {l['signal']} (`{l['verdict']}`)")

    if comment_reports:
        lines += ["", "## 4. 6-Bucket VoC & LEAD_INTENT Comment Mining", ""]
        for rep in comment_reports[:5]:
            lines.append(f"### {rep.get('title') or rep.get('url')} (Lead Density: {rep.get('lead_density_pct', 0)}%)")
            for q in (rep.get("questions") or rep.get("top_comments") or [])[:5]:
                lines.append(f"- [{q.get('bucket', 'VOC')}] ({q.get('likes', 0)} likes) \"{q.get('text', '')}\"")

    if packaging_brief:
        lines += ["", pkg_eng.render_packaging_markdown(packaging_brief)]

    return sanitize_dashes("\n".join(lines)) + "\n"


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="lz-youtube-research 7-Engine Research & Packaging CLI")
    parser.add_argument("--mode", choices=["full", "autocomplete", "watchlist", "virality", "cohort", "recursive", "comments", "pacing", "package", "packaging"], default="full")
    parser.add_argument("--watchlist", help="Path to watchlist JSON")
    parser.add_argument("--from-json", help="Render --out-html, --out-md, or --out-packaging-json from an existing JSON snapshot")
    parser.add_argument("--out-md", help="Output markdown report path")
    parser.add_argument("--out-json", help="Output JSON snapshot path")
    parser.add_argument("--out-packaging-json", help="Output deterministic packaging-brief.json for lz-youtube-script")
    parser.add_argument("--out-html", help="Output standalone file:// HTML Research Board path")
    parser.add_argument("--max-stale-days", type=int, default=45)
    parser.add_argument("--window-days", type=int, default=45)
    parser.add_argument("--min-multiple", type=float, default=2.0)
    parser.add_argument("--breakout-multiple", type=float, default=3.0)
    parser.add_argument("--comment-top", type=int, default=3)
    parser.add_argument("--recursive-depth", type=int, default=2)
    parser.add_argument("--recursive-seeds", type=int, default=6)
    parser.add_argument("--recursive-branch", type=int, default=6)
    parser.add_argument("--seed", help="Autocomplete seed text (for --mode autocomplete)")
    parser.add_argument("--pool", default="global", help="Pool: global or indonesia")
    parser.add_argument("--url", help="Video URL (for --mode comments)")
    parser.add_argument("--video-id", help="YouTube video ID (for --mode pacing)")
    parser.add_argument("--title", help="Video title (for --mode package)")
    parser.add_argument("--thumb", help="Thumbnail text (for --mode package)")
    parser.add_argument("--hook", help="Spoken hook line (for --mode package)")
    args = parser.parse_args()

    if args.from_json:
        snap = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        if args.mode == "packaging" or args.out_packaging_json:
            cands = [{"title": args.title, "thumb": args.thumb or ""}] if args.title else []
            brief = pkg_eng.build_packaging_brief(
                outliers=snap.get("outliers", []),
                flops=snap.get("flops", []),
                virality_discoveries=snap.get("virality_discoveries", []),
                cohort_matrix=snap.get("cohort_matrix", {}),
                candidates=cands,
            )
            if args.out_packaging_json:
                Path(args.out_packaging_json).parent.mkdir(parents=True, exist_ok=True)
                Path(args.out_packaging_json).write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
            if args.mode == "packaging":
                print(json.dumps(brief, indent=2, ensure_ascii=False))
        if args.out_html:
            Path(args.out_html).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_html).write_text(render_research_board_html(snap), encoding="utf-8")
            print(f"OK: rendered HTML board -> {args.out_html}")
        return

    if args.mode in ("package", "packaging"):
        res: dict[str, Any] = {}
        if args.title:
            res["packaging"] = pkg_eng.lint_pairing(args.title, args.thumb)
        if args.hook:
            res["hook"] = score_hook(args.hook)
        print(json.dumps(sanitize_obj(res), indent=2, ensure_ascii=False))
        return

    if args.mode == "autocomplete":
        seeds = [{"seed": args.seed, "pool": args.pool}] if args.seed else json.loads(Path(args.watchlist).read_text(encoding="utf-8")).get("autocomplete_seeds", [])
        res_ac = mine_autocomplete_seeds(seeds)
        print(json.dumps(sanitize_obj(res_ac), indent=2, ensure_ascii=False))
        return

    if args.mode == "comments":
        if not args.url:
            parser.error("--url is required for --mode comments")
        print(json.dumps(sanitize_obj(mine_comments(args.url)), indent=2, ensure_ascii=False))
        return

    if args.mode == "pacing":
        if not args.video_id:
            parser.error("--video-id is required for --mode pacing")
        segs = fetch_transcript_segments(args.video_id)
        print(json.dumps(sanitize_obj(analyze_transcript_pacing(segs)), indent=2, ensure_ascii=False))
        return

    if not args.watchlist:
        parser.error("--watchlist is required for full/watchlist/virality/cohort/recursive modes")

    now_wib = dt.datetime.now(WIB)
    now_ts = now_wib.timestamp()
    date_wib = now_wib.strftime("%Y-%m-%d")

    cfg = json.loads(Path(args.watchlist).read_text(encoding="utf-8"))
    channels = [c for c in cfg.get("channels", []) if c.get("enabled", True)]
    queries = cfg.get("virality_queries", [])
    ac_seeds = cfg.get("autocomplete_seeds", [])

    known_ids = {c.get("channel_id") for c in channels if c.get("channel_id")}
    known_names = {c.get("name", "").lower() for c in channels}

    ch_results: list[dict[str, Any]] = []
    if args.mode in ("full", "watchlist", "cohort", "recursive"):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            ch_results = list(pool.map(lambda c: fetch_channel_snapshot(c, args.max_stale_days, now_ts, min_multiple=args.min_multiple, breakout_multiple=args.breakout_multiple), channels))
        for r in ch_results:
            if r.get("channel_id"):
                known_ids.add(r["channel_id"])

    virality_discoveries: list[dict[str, Any]] = []
    if args.mode in ("full", "virality", "cohort"):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            q_lists = list(pool.map(lambda q: search_topic_virality(q, args.window_days, now_ts), queries))
        seen_vid: set[str] = set()
        for q_hits in q_lists:
            for h in q_hits:
                if h["id"] not in seen_vid:
                    seen_vid.add(h["id"])
                    virality_discoveries.append(h)
        virality_discoveries.sort(key=lambda x: -x["velocity_per_day"])

    outliers, breakouts, flops, stale_channels = [], [], [], []
    all_videos: list[dict[str, Any]] = []
    for r in ch_results:
        if r.get("status") == "stale":
            stale_channels.append(r)
        for v in r.get("videos", []):
            all_videos.append(v)
            if v.get("age_days", 9999) <= args.window_days and v.get("is_outlier"):
                outliers.append(v)
            if v.get("is_baseline_breakout"):
                breakouts.append(v)
            if v.get("is_flop"):
                flops.append(v)

    outliers.sort(key=lambda x: (-x["multiple"], -x["velocity_per_day"]))
    cohort_matrix = compute_cohort_failure_floor(all_videos + virality_discoveries)
    topic_label = queries[0]["query"] if queries else "Watchlist Niche"
    niche_matrix = build_niche_bending_matrix(topic_label, all_videos + virality_discoveries, cohort_matrix)

    comment_reports: list[dict[str, Any]] = []
    if args.mode == "full":
        targets = (outliers[:2] + virality_discoveries[:2])[: args.comment_top]
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            comment_reports = list(pool.map(lambda c: mine_comments(c["url"], 30), targets))

    recursive_hits: list[dict[str, Any]] = []
    recursive_cands: list[dict[str, Any]] = []
    recursive_stats: dict[str, Any] = {}
    if args.mode in ("full", "recursive") and args.recursive_depth > 0:
        seeds = select_diverse_recursive_seeds(outliers, max_seeds=args.recursive_seeds)
        recursive_hits, recursive_cands, recursive_stats = crawl_suggested_recursive(
            seeds, known_ids, known_names, max_depth=args.recursive_depth, branch_per_level=args.recursive_branch, window_days=args.window_days
        )

    ac_results = mine_autocomplete_seeds(ac_seeds) if args.mode == "full" and ac_seeds else []
    packaging_brief = pkg_eng.build_packaging_brief(
        outliers=outliers[:60],
        flops=flops[:40],
        virality_discoveries=virality_discoveries[:40],
        cohort_matrix=cohort_matrix,
    )

    snapshot = sanitize_obj(
        {
            "generated_wib": now_wib.isoformat(),
            "channels": ch_results,
            "outliers": outliers[:60],
            "baseline_breakouts": breakouts[:40],
            "flops": flops[:40],
            "virality_discoveries": virality_discoveries[:40],
            "cohort_matrix": cohort_matrix,
            "niche_bending_matrix": niche_matrix,
            "comment_reports": comment_reports,
            "recursive_stats": recursive_stats,
            "recursive_discoveries": recursive_hits[:40],
            "recursive_channel_candidates": recursive_cands[:20],
            "autocomplete_results": ac_results[:60],
            "packaging_brief": packaging_brief,
        }
    )

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.out_packaging_json:
        Path(args.out_packaging_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_packaging_json).write_text(json.dumps(packaging_brief, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.out_md:
        Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
        md_text = render_markdown(
            date_wib, ch_results, outliers, breakouts, flops, virality_discoveries,
            cohort_matrix, niche_matrix, comment_reports, stale_channels, recursive_hits, ac_results,
            packaging_brief=packaging_brief,
        )
        Path(args.out_md).write_text(md_text, encoding="utf-8")
    if args.out_html:
        Path(args.out_html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_html).write_text(render_research_board_html(snapshot), encoding="utf-8")

    print(f"OK: outliers={len(outliers)} breakouts={len(breakouts)} flops={len(flops)} virality={len(virality_discoveries)} rec_hits={len(recursive_hits)}")


if __name__ == "__main__":
    main()
