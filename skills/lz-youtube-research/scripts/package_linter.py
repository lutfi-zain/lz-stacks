#!/usr/bin/env python3
"""Engine 7: YouTube Packaging Research (Title Formulas, Thumbnail Harvester & Pairing Linter).

100% free, zero paid API keys, zero cookies:
a) Title Formula & Slot Extractor: extracts slot-marked patterns from outliers (>=2.0x) vs flops (<0.5x),
   labels [PROVEN IN NICHE] vs [UNTESTED BEND] vs [FLOP PATTERN], checks number/odd-minute anchors,
   and reports <5K failure floor % + own-channel MedMult.
b) Outlier Thumbnail Harvester & 2-Set Visual Breakdown: builds Unique Angle vs Familiar Problem sets
   (filtering out <2.0x big-channel bait), public maxresdefault/hqdefault URLs, and a 3-concept
   Architectural Dark Editorial (#0B0F17) Test & Compare brief.
c) Promise-Payoff Title + Thumbnail Pairing Linter (bilingual ID + EN): scores candidate pairings (0-100)
   with <=40ch mobile safety, <=60ch desktop cut, <=4 thumb words (<=3 preferred), 0% word overlap,
   concrete anchor check, and <=2 all-caps words.
d) Emits deterministic packaging-brief.json for downstream lz-youtube-script.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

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

TOOL_OR_TOPIC_PAT = re.compile(
    r"\b(excel|spreadsheet|apps script|n8n|mcp|claude|chatgpt|ai|python|sql|docker|erp|notion|whatsapp|saas|youtube)\b",
    re.I,
)
TIME_ANCHOR_PAT = re.compile(r"\b(\d+)\s*(menit|min|mins|minute|minutes|jam|hour|hours|hari|day|days|detik|sec|s)\b", re.I)
ODD_NUM_PAT = re.compile(r"\b(\d+)\b")


def sanitize_dashes(text: str) -> str:
    return (text or "").replace("\u2014", "-").replace("\u2013", "-")


def sanitize_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return sanitize_dashes(obj)
    if isinstance(obj, list):
        return [sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    return obj


def _tok_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def slotize_title(title: str) -> str:
    """Convert a concrete title into a slot-marked formula pattern."""
    s = sanitize_dashes(title.strip())
    s = TIME_ANCHOR_PAT.sub("[Time]", s)
    s = TOOL_OR_TOPIC_PAT.sub("[Tool]", s)
    s = re.sub(r"\b\d[\d.,]*[kKmM%]?\b", "[N]", s)
    # Collapse repeated adjacent identical slots
    s = re.sub(r"(\[(?:N|Tool|Time)\])(?:\s+\1)+", r"\1", s)
    return s


def has_odd_number_anchor(title: str) -> bool:
    for m in ODD_NUM_PAT.findall(title):
        try:
            if int(m) % 2 == 1:
                return True
        except ValueError:
            continue
    return False


def extract_title_formulas(
    outliers: list[dict[str, Any]],
    flops: list[dict[str, Any]] | None = None,
    cohort_matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract slot-marked title formulas from outliers (>=2.0x) vs flops (<0.5x)."""
    flops = flops or []
    cohort_matrix = cohort_matrix or {}
    fallback_floor = cohort_matrix.get("overall_pct_under_5k")

    pattern_map: dict[str, dict[str, Any]] = {}

    def ingest(items: list[dict[str, Any]], kind: str) -> None:
        for v in items:
            title = sanitize_dashes((v.get("title") or "").strip())
            if not title:
                continue
            slot = slotize_title(title)
            entry = pattern_map.setdefault(
                slot,
                {
                    "formula": slot,
                    "outlier_count": 0,
                    "flop_count": 0,
                    "multiples": [],
                    "views": [],
                    "examples": [],
                    "odd_anchor_hits": 0,
                },
            )
            if kind == "outlier":
                entry["outlier_count"] += 1
            else:
                entry["flop_count"] += 1
            if v.get("multiple"):
                entry["multiples"].append(float(v["multiple"]))
            if v.get("views") is not None:
                entry["views"].append(int(v["views"]))
            if len(entry["examples"]) < 2:
                entry["examples"].append(title)
            if has_odd_number_anchor(title):
                entry["odd_anchor_hits"] += 1

    ingest(outliers, "outlier")
    ingest(flops, "flop")

    formulas = []
    for entry in pattern_map.values():
        out_c = entry["outlier_count"]
        flop_c = entry["flop_count"]
        med_mult = round(statistics.median(entry["multiples"]), 2) if entry["multiples"] else 0.0
        views = entry["views"]
        pct_under_5k = (
            round(100.0 * sum(1 for vc in views if vc < 5000) / len(views), 1)
            if views
            else (fallback_floor if fallback_floor is not None else 0.0)
        )
        if flop_c > out_c:
            status = "[FLOP PATTERN]"
        elif out_c >= 1 and med_mult >= 2.0:
            status = "[PROVEN IN NICHE]"
        else:
            status = "[UNTESTED BEND]"

        formulas.append(
            {
                "formula": entry["formula"],
                "status": status,
                "outlier_count": out_c,
                "flop_count": flop_c,
                "med_multiple": med_mult,
                "pct_under_5k": pct_under_5k,
                "has_odd_anchor": entry["odd_anchor_hits"] > 0,
                "examples": entry["examples"],
            }
        )

    formulas.sort(key=lambda x: (-x["outlier_count"], -x["med_multiple"], x["flop_count"]))
    return {
        "proven_count": sum(1 for f in formulas if f["status"] == "[PROVEN IN NICHE]"),
        "flop_pattern_count": sum(1 for f in formulas if f["status"] == "[FLOP PATTERN]"),
        "untested_bend_count": sum(1 for f in formulas if f["status"] == "[UNTESTED BEND]"),
        "formulas": formulas[:20],
    }


def _thumb_urls(video_id: str) -> dict[str, str]:
    return {
        "maxres": f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",
        "hq": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
    }


def harvest_outlier_thumbnails(
    outliers: list[dict[str, Any]],
    virality_discoveries: list[dict[str, Any]] | None = None,
    max_per_set: int = 4,
) -> dict[str, Any]:
    """Build Unique Angle vs Familiar Problem outlier thumbnail sets + 3-concept dark editorial brief."""
    virality_discoveries = virality_discoveries or []

    # Filter out low-multiple big-channel bait (< 2.0x)
    clean_outliers = [
        v for v in outliers
        if v.get("id") and (v.get("multiple") is None or float(v.get("multiple") or 0) >= 2.0)
    ]
    clean_outliers.sort(key=lambda x: (-float(x.get("multiple") or 0), -float(x.get("velocity_per_day") or 0)))

    unique_angle = []
    seen_ids: set[str] = set()
    for v in clean_outliers:
        vid = v["id"]
        if vid in seen_ids:
            continue
        seen_ids.add(vid)
        unique_angle.append(
            {
                "id": vid,
                "title": sanitize_dashes(v.get("title", "")),
                "channel": sanitize_dashes(v.get("channel", "")),
                "multiple": v.get("multiple"),
                "views": v.get("views", 0),
                "thumbnails": _thumb_urls(vid),
            }
        )
        if len(unique_angle) >= max_per_set:
            break

    familiar_problem = []
    for v in virality_discoveries + clean_outliers:
        vid = v.get("id")
        if not vid or vid in seen_ids:
            continue
        if v.get("multiple") is not None and float(v.get("multiple") or 0) < 2.0:
            continue
        seen_ids.add(vid)
        familiar_problem.append(
            {
                "id": vid,
                "title": sanitize_dashes(v.get("title", "")),
                "channel": sanitize_dashes(v.get("channel", "")),
                "velocity_per_day": v.get("velocity_per_day", 0),
                "views": v.get("views", 0),
                "thumbnails": _thumb_urls(vid),
            }
        )
        if len(familiar_problem) >= max_per_set:
            break

    design_system = {
        "style": "Architectural Dark Editorial",
        "palette": {
            "background": "#0B0F17",
            "text": "#FFFFFF",
            "accents": {"coral": "#FF5A5F", "amber": "#F59E0B", "teal": "#14B8A6"},
        },
        "composition": {
            "scale_contrast": "50:50 split or 45-50% tangible visual hero proof",
            "word_budget": "0-4 giant words legible at 168px mobile feed (<=3 ideal, 3-4 with topic anchor)",
            "safe_zones": "Keep bottom-right corner clean and clear of YouTube timestamp badge",
        },
    }

    test_and_compare = [
        {
            "variant": "A",
            "concept": "Scale Contrast (50:50)",
            "accent": "#FF5A5F",
            "layout": "Broken legacy state on left vs clean app/result on right; 2-3 giant words top-left.",
        },
        {
            "variant": "B",
            "concept": "Tangible Hero Proof (45-50%)",
            "accent": "#14B8A6",
            "layout": "Large crisp UI/metric artifact occupying 45-50% frame; 3-word outcome hook, clean bottom-right.",
        },
        {
            "variant": "C",
            "concept": "Minimal Topic Anchor",
            "accent": "#F59E0B",
            "layout": "Dark #0B0F17 canvas, single high-contrast metaphor + 3-4 word anchor legible at 168px.",
        },
    ]

    return {
        "unique_angle_set": unique_angle,
        "familiar_problem_set": familiar_problem,
        "design_system": design_system,
        "test_and_compare_variants": test_and_compare,
    }


def lint_pairing(title: str, thumb: str | None = None) -> dict[str, Any]:
    """Promise-Payoff Title + Thumbnail Pairing Linter (bilingual ID + EN)."""
    t = sanitize_dashes(title.strip())
    n = len(t)
    issues: list[dict[str, str]] = []
    good: list[str] = []

    if n > HARD_CUT:
        issues.append({"code": "length", "detail": f"{n} chars exceeds YouTube hard limit {HARD_CUT}"})
    elif n > DESKTOP_CUT:
        issues.append({"code": "length", "detail": f"{n} chars; desktop search truncates near {DESKTOP_CUT}"})
    else:
        good.append(f"{n} chars, inside {DESKTOP_CUT}-char desktop cut")

    if n > MOBILE_CUT:
        head = t[:MOBILE_CUT].rsplit(" ", 1)[0]
        issues.append({"code": "mobile", "detail": f'mobile feed shows "{head}..." - verify subject survives'})
    else:
        good.append(f"{n} chars, safe inside {MOBILE_CUT}-char mobile feed")

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append({"code": "shouting", "detail": f"{len(caps)} all-caps words (max 2)"})
    elif caps:
        good.append(f"{len(caps)} all-caps word for emphasis")

    vague = [w for w in _tok_words(t) if w in VAGUE_WORDS]
    if vague:
        issues.append({"code": "vague", "detail": f"{', '.join(sorted(set(vague)))} - swap for a number or concrete anchor"})

    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"concrete anchor ({', '.join(nums[:3])})")
    else:
        issues.append({"code": "no-number", "detail": "no number, date, or concrete anchor"})

    if t.endswith("?"):
        good.append("open question in title")

    front = [w for w in _tok_words(t)[:3] if w not in STOP_WORDS]
    if not front:
        issues.append({"code": "front-load", "detail": "first three words are filler - move subject forward"})

    overlap_pct = 0.0
    thumb_word_count = 0
    if thumb is not None and thumb.strip():
        th = sanitize_dashes(thumb.strip())
        tw_list = _tok_words(t)
        hw_list = _tok_words(th)
        thumb_word_count = len(hw_list)
        tw, hw = set(tw_list) - STOP_WORDS, set(hw_list) - STOP_WORDS
        shared = tw & hw
        if hw:
            overlap_pct = round(100.0 * len(shared) / len(hw), 1)
        if shared:
            issues.append({"code": "duplicate", "detail": f"thumbnail repeats title ({overlap_pct}% overlap): {', '.join(sorted(shared))}"})
        else:
            good.append("0% word overlap between title and thumbnail")
        if thumb_word_count > 4:
            issues.append({"code": "thumb-length", "detail": f"{thumb_word_count} thumbnail words (max 4, <=3 preferred)"})
        elif thumb_word_count == 4:
            good.append("4 thumbnail words (within 4-word ceiling; <=3 preferred)")
        else:
            good.append(f"{thumb_word_count} thumbnail words (ideal 168px mobile legibility)")

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {
        "title": t,
        "thumb": sanitize_dashes(thumb.strip()) if thumb else None,
        "chars": n,
        "thumb_words": thumb_word_count,
        "word_overlap_pct": overlap_pct,
        "score": score,
        "issues": issues,
        "good": good,
    }


def score_packaging_candidates(candidates: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Score up to 10+ candidate {title, thumb} pairings and return ranked list."""
    ranked = [lint_pairing(c.get("title", ""), c.get("thumb")) for c in candidates if (c.get("title") or "").strip()]
    ranked.sort(key=lambda r: (-r["score"], r["word_overlap_pct"], r["chars"]))
    return ranked


def build_packaging_brief(
    outliers: list[dict[str, Any]],
    flops: list[dict[str, Any]] | None = None,
    virality_discoveries: list[dict[str, Any]] | None = None,
    cohort_matrix: dict[str, Any] | None = None,
    candidates: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Produce deterministic packaging-brief.json payload for lz-youtube-script."""
    formulas = extract_title_formulas(outliers, flops=flops, cohort_matrix=cohort_matrix)
    thumbs = harvest_outlier_thumbnails(outliers, virality_discoveries=virality_discoveries)
    scored = score_packaging_candidates(candidates or [])
    return sanitize_obj(
        {
            "version": "1.0",
            "title_formulas": formulas,
            "thumbnail_breakdown": thumbs,
            "candidate_pairings": scored[:10],
            "winner": scored[0] if scored else None,
        }
    )


def render_packaging_markdown(brief: dict[str, Any]) -> str:
    lines = ["## Engine 7: YouTube Packaging Brief (Title Formulas & Thumbnail Concepts)", ""]
    tf = brief.get("title_formulas", {})
    lines.append(
        f"- **Formulas:** {tf.get('proven_count', 0)} `[PROVEN IN NICHE]` | "
        f"{tf.get('untested_bend_count', 0)} `[UNTESTED BEND]` | "
        f"{tf.get('flop_pattern_count', 0)} `[FLOP PATTERN]`"
    )
    lines.append("")
    lines.append("| Status | Formula | Outliers | Flops | MedMult | % < 5K | Odd Anchor |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for f in tf.get("formulas", [])[:10]:
        lines.append(
            f"| {f['status']} | `{f['formula']}` | {f['outlier_count']} | {f['flop_count']} | "
            f"{f['med_multiple']}x | {f['pct_under_5k']}% | {'YES' if f['has_odd_anchor'] else 'NO'} |"
        )

    tb = brief.get("thumbnail_breakdown", {})
    lines += ["", "### 3-Variant Test & Compare Brief (Architectural Dark Editorial `#0B0F17`)", ""]
    for v in tb.get("test_and_compare_variants", []):
        lines.append(f"- **Variant {v['variant']} ({v['concept']}, `{v['accent']}`):** {v['layout']}")

    if brief.get("candidate_pairings"):
        lines += ["", "### Ranked Title + Thumbnail Pairings", "", "| Score | Overlap | Chars | Title | Thumb |", "|---:|---:|---:|---|---|"]
        for c in brief["candidate_pairings"]:
            lines.append(f"| **{c['score']}/100** | {c['word_overlap_pct']}% | {c['chars']} | {c['title']} | {c.get('thumb') or '-'} |")

    return sanitize_dashes("\n".join(lines)) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Engine 7: YouTube Packaging Research & Pairing Linter")
    parser.add_argument("--title", help="Candidate video title")
    parser.add_argument("--thumb", help="Candidate thumbnail text (0-4 words, <=3 ideal)")
    parser.add_argument("--candidates", help="JSON file of [{title, thumb}, ...] candidates")
    parser.add_argument("--from-snapshot", help="Research snapshot JSON to extract title formulas and thumbnail sets")
    parser.add_argument("--out-packaging-json", help="Write deterministic packaging-brief.json")
    parser.add_argument("--out-md", help="Write markdown packaging brief")
    args = parser.parse_args()

    if args.from_snapshot:
        snap = json.loads(Path(args.from_snapshot).read_text(encoding="utf-8"))
        cands = json.loads(Path(args.candidates).read_text(encoding="utf-8")) if args.candidates else []
        if args.title:
            cands.append({"title": args.title, "thumb": args.thumb or ""})
        brief = build_packaging_brief(
            outliers=snap.get("outliers", []),
            flops=snap.get("flops", []),
            virality_discoveries=snap.get("virality_discoveries", []),
            cohort_matrix=snap.get("cohort_matrix", {}),
            candidates=cands,
        )
        if args.out_packaging_json:
            Path(args.out_packaging_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_packaging_json).write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
        if args.out_md:
            Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_md).write_text(render_packaging_markdown(brief), encoding="utf-8")
        print(json.dumps(brief, indent=2, ensure_ascii=False))
        return

    if args.candidates:
        cands = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
        ranked = score_packaging_candidates(cands)
        print(json.dumps(ranked, indent=2, ensure_ascii=False))
        return

    if args.title:
        print(json.dumps(lint_pairing(args.title, args.thumb), indent=2, ensure_ascii=False))
        return

    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
