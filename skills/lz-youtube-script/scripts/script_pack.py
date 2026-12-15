#!/usr/bin/env python3
"""Stage 2 & Stage 4: 9-Beat Retention Pacing, Chapters, Dead-Air & SUMBER Description Packager."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REQUIRED_BEAT_TAGS = [
    "[HOOK",
    "[TURN",
    "[STAKES",
    "[OPEN LOOP",
    "[BEAT",
    "[BUT-THEREFORE",
    "[RE-HOOK",
    "[PAYOFF",
    "[SINGLE CLOSE",
]

RAW_VIEWS_SPOKEN_PAT = re.compile(r"\b\d[\d.,]*\s*(?:k|m|rb|ribu|juta)?\s*(?:views|penonton|tayangan)\b", re.I)
SOFT_SELL_PAT = re.compile(r"\b(hubungi kami|order sekarang|pesan jasa|link di bio untuk jasa|promo terbatas|diskon spesial)\b", re.I)
FILLER_SPOKEN_PAT = re.compile(r"\b(uh+|um+|eh+|anu|apa namanya|gitu lho|pokoknya)\b", re.I)
LOOP_TAG = re.compile(r"\[LOOP-(OPEN|CLOSE):([a-z0-9_-]+)\]", re.I | re.ASCII)
CUE = re.compile(r"\[[^\]\n]*\]")
SPOKEN_TOKEN = re.compile(CUE.pattern + r"|[^\W_]+(?:[-'’][^\W_]+)*")
LEGACY_WORD = re.compile(r"[a-zA-Z0-9'-]+")
LoopEvent = tuple[str, str, int]


def sanitize_dashes(text: str) -> str:
    return (text or "").replace("\u2014", "-").replace("\u2013", "-")


def _read_narration(text: str) -> tuple[list[tuple[int, str, int]], list[LoopEvent], int]:
    """Collect spoken lines and the number of words preceding each named cue."""
    tagged = LOOP_TAG.search(text) is not None
    spoken_lines = []
    events = []
    total = 0
    for idx, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith(("#", "---", "- **")):
            continue
        if tagged:
            line_words = 0
            for token in SPOKEN_TOKEN.finditer(line):
                value = token.group()
                if not value.startswith("["):
                    line_words += 1
                elif loop := LOOP_TAG.fullmatch(value):
                    action, loop_id = loop.groups()
                    events.append((action.lower(), loop_id.lower(), total + line_words))
            line = CUE.sub(" ", line).strip()
        else:
            # Legacy beat sheets treat any line starting with a cue as production notes.
            if line.startswith("["):
                continue
            line_words = len(LEGACY_WORD.findall(line))
        if line_words:
            spoken_lines.append((idx, line, line_words))
            total += line_words
    return spoken_lines, events, total


def _loop_report(events: list[LoopEvent], total: int) -> dict[str, Any]:
    opened = []
    closed = []
    outstanding: Counter[str] = Counter()
    orphans = []
    macro_offsets = []
    for action, loop_id, offset in events:
        if action == "open":
            opened.append(loop_id)
            outstanding[loop_id] += 1
        else:
            closed.append(loop_id)
            if outstanding[loop_id] == 0:
                orphans.append(loop_id)
            else:
                outstanding[loop_id] -= 1
                if loop_id == "macro":
                    macro_offsets.append(offset)

    unclosed = list(outstanding.elements())
    first_macro_close = min(macro_offsets, default=None)
    early = first_macro_close is not None and (total == 0 or 10 * first_macro_close < 7 * total)
    issues = []
    if unclosed:
        issues.append(f"Unclosed loop(s): {unclosed}")
    if orphans:
        issues.append(f"Orphan loop close(s): {orphans}")
    if early:
        issues.append(f"Macro closed after {first_macro_close} of {total} spoken words (minimum 70%)")
    return {
        "passed": not issues,
        "spoken_words": total,
        "loops_opened": opened,
        "loops_closed": closed,
        "unclosed_loops": unclosed,
        "orphan_closes": orphans,
        "early_macro_close": early,
        "issues": issues,
    }


def validate_closed_loops(script_text: str) -> dict[str, Any]:
    _, events, total = _read_narration(sanitize_dashes(script_text))
    return _loop_report(events, total)


def validate_script_beats(script_text: str, wpm: int = 155, no_soft_sell: bool = False) -> dict[str, Any]:
    text = sanitize_dashes(script_text)
    upper = text.upper()
    spoken_lines, events, total_words = _read_narration(text)
    loops = _loop_report(events, total_words)
    missing_beats = [b for b in REQUIRED_BEAT_TAGS if b not in upper]
    if "[OPEN LOOP" in missing_beats and "macro" in loops["loops_opened"]:
        missing_beats.remove("[OPEN LOOP")
    has_on_screen = "[ON SCREEN:" in upper
    has_proof = "[PROOF:" in upper

    long_lines = []
    raw_view_hits = []
    soft_sell_hits = []

    for idx, s, word_count in spoken_lines:
        if word_count > 15:
            long_lines.append({"line": idx, "words": word_count, "text": s[:80]})
        if RAW_VIEWS_SPOKEN_PAT.search(s):
            raw_view_hits.append({"line": idx, "text": s[:80]})
        if no_soft_sell and SOFT_SELL_PAT.search(s):
            soft_sell_hits.append({"line": idx, "text": s[:80]})

    est_minutes = round(total_words / max(wpm, 100), 2)

    issues = list(loops["issues"])
    if missing_beats:
        issues.append(f"Missing 9-beat tags: {missing_beats}")
    if not has_on_screen:
        issues.append("Missing [ON SCREEN: ...] visual world cue")
    if not has_proof:
        issues.append("Missing [PROOF: ...] citation cue")
    if raw_view_hits:
        issues.append(f"Raw view count read out loud on line(s): {[h['line'] for h in raw_view_hits]}")
    if soft_sell_hits:
        issues.append(f"Spoken soft-sell detected on line(s): {[h['line'] for h in soft_sell_hits]}")

    return {
        **loops,
        "passed": not issues,
        "issues": issues,
        "estimated_runtime_min": est_minutes,
        "wpm": wpm,
        "missing_beats": missing_beats,
        "long_spoken_lines_over_15w": long_lines,
        "raw_view_hits": raw_view_hits,
        "soft_sell_hits": soft_sell_hits,
    }


def _parse_ts_seconds(ts: str) -> int | None:
    parts = ts.strip().split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except ValueError:
        return None
    return None


def validate_chapters(chapters_text: str, total_duration_s: int | None = None) -> dict[str, Any]:
    parsed: list[dict[str, Any]] = []
    for line in chapters_text.splitlines():
        m = re.match(r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$", line.strip())
        if not m:
            continue
        sec = _parse_ts_seconds(m.group(1))
        if sec is not None:
            parsed.append({"timestamp": m.group(1), "seconds": sec, "title": sanitize_dashes(m.group(2).strip())})

    issues = []
    if not parsed:
        return {"passed": False, "chapters": [], "issues": ["No chapters found"]}
    if parsed[0]["seconds"] != 0:
        issues.append("First chapter must start at 00:00")
    if len(parsed) < 3:
        issues.append(f"Need at least 3 chapters (found {len(parsed)})")

    durations = []
    for i in range(len(parsed)):
        if i + 1 < len(parsed):
            dur = parsed[i + 1]["seconds"] - parsed[i]["seconds"]
        elif total_duration_s:
            dur = total_duration_s - parsed[i]["seconds"]
        else:
            dur = None
        if dur is not None:
            durations.append(dur)
            if dur < 10:
                issues.append(f"Chapter '{parsed[i]['title']}' is shorter than 10s ({dur}s)")

    avg_cadence_s = round(sum(durations) / len(durations), 1) if durations else None
    longform_cadence_ok = avg_cadence_s is None or (90.0 <= avg_cadence_s <= 180.0)

    return {
        "passed": len(issues) == 0,
        "count": len(parsed),
        "avg_cadence_s": avg_cadence_s,
        "within_1_5_to_3_0m_cadence": longform_cadence_ok,
        "chapters": parsed,
        "issues": issues,
    }


def _srt_ts_to_sec(ts: str) -> float:
    hms, ms = ts.strip().replace(",", ".").split(".")
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s) + float(f"0.{ms}")


def detect_srt_deadair(srt_text: str, min_gap_s: float = 1.8) -> dict[str, Any]:
    blocks = re.split(r"\n\s*\n", srt_text.strip())
    entries = []
    for b in blocks:
        lines = [l.strip() for l in b.splitlines() if l.strip()]
        if len(lines) < 2:
            continue
        ts_line = next((l for l in lines if "-->" in l), None)
        if not ts_line:
            continue
        start_s, end_s = [_srt_ts_to_sec(p) for p in ts_line.split("-->")]
        txt = " ".join(l for l in lines[lines.index(ts_line) + 1 :])
        entries.append({"start": start_s, "end": end_s, "text": sanitize_dashes(txt)})

    gaps = []
    fillers = []
    retakes = []
    prev_text = ""
    for i, e in enumerate(entries):
        if i > 0:
            gap = round(e["start"] - entries[i - 1]["end"], 2)
            if gap >= min_gap_s:
                gaps.append({"at_s": entries[i - 1]["end"], "gap_s": gap})
        if FILLER_SPOKEN_PAT.search(e["text"]):
            fillers.append({"at_s": e["start"], "text": e["text"][:80]})
        norm = re.sub(r"[^a-z0-9 ]", "", e["text"].lower()).strip()
        if prev_text and norm and (norm == prev_text or norm.startswith(prev_text[:18])):
            retakes.append({"at_s": e["start"], "text": e["text"][:80]})
        prev_text = norm

    return {
        "cue_count": len(entries),
        "deadair_gaps": gaps,
        "filler_hits": fillers,
        "retake_candidates": retakes,
    }


def build_description_with_sumber(
    summary: str,
    chapters_text: str,
    sources: list[str],
) -> dict[str, Any]:
    clean_summary = sanitize_dashes(summary.strip())
    clean_chapters = sanitize_dashes(chapters_text.strip())
    clean_sources = [sanitize_dashes(s.strip()) for s in sources if s.strip()]
    chap_check = validate_chapters(clean_chapters)
    has_sumber = len(clean_sources) > 0

    sumber_block = "SUMBER:\n" + "\n".join(f"- {s}" for s in clean_sources) if clean_sources else "SUMBER:\n- (none provided)"
    full_text = f"{clean_summary}\n\n{clean_chapters}\n\n{sumber_block}\n"
    return {
        "passed": chap_check["passed"] and has_sumber,
        "chapters_valid": chap_check["passed"],
        "has_sumber_block": has_sumber,
        "description": sanitize_dashes(full_text),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2 & 4: Script Beats, Loops, Chapters, Dead-Air & SUMBER Packager")
    parser.add_argument("--mode", choices=["beats", "loops", "chapters", "deadair", "description"], required=True)
    parser.add_argument("file", nargs="?", help="Input script, chapters, or SRT file")
    parser.add_argument("--wpm", type=int, default=155)
    parser.add_argument("--no-soft-sell", action="store_true")
    parser.add_argument("--min-gap", type=float, default=1.8)
    parser.add_argument("--summary", help="Description summary (for --mode description)")
    parser.add_argument("--source", action="append", default=[], help="Source URL/title for SUMBER block")
    args = parser.parse_args()

    content = Path(args.file).read_text(encoding="utf-8") if args.file else ""
    if args.mode == "beats":
        res = validate_script_beats(content, wpm=args.wpm, no_soft_sell=args.no_soft_sell)
    elif args.mode == "loops":
        res = validate_closed_loops(content)
    elif args.mode == "chapters":
        res = validate_chapters(content)
    elif args.mode == "deadair":
        res = detect_srt_deadair(content, min_gap_s=args.min_gap)
    else:
        res = build_description_with_sumber(args.summary or "Ringkasan video.", content, args.source)

    print(json.dumps(res, indent=2, ensure_ascii=False))
    # Existing modes use JSON for legacy validation failures. Named scripts also
    # signal a failed beat or loop gate to shell callers via their exit status.
    if args.mode in {"beats", "loops"} and (res["loops_opened"] or res["loops_closed"]) and not res["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
