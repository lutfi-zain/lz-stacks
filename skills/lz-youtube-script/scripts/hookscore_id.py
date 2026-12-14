#!/usr/bin/env python3
"""Stage 1: Bilingual (Bahasa Indonesia + English) Hook Machine & Scorer.

Scores 0-15s hooks (<=40 words) across 5 weakest-link dimensions:
  0.6 * mean(SPECIFICITY, ADDRESS, STAKES, CURIOSITY, BREVITY) + 0.4 * min(...)
Target: >= 72 STRONG, 55-71 WORKABLE, < 55 WEAK.
Supports winner-vs-flop (<0.5x) opening contrast and packaging-brief.json alignment.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_HOOKS_PATH = HERE.parent / "assets" / "hooks.json"

FILLER = {
    "basically", "actually", "literally", "just", "really", "very", "so", "kind", "sort",
    "like", "guys", "hey", "welcome", "today", "video", "subscribe", "channel",
    "halo", "teman", "selamat", "datang", "kali", "ini", "yuk", "nah", "oke", "baik",
}
VAGUE = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "game", "changer",
    "secret", "powerful", "ultimate", "best", "revolutionary", "unbelievable",
    "hebat", "keren", "gila", "dahsyat", "terbaik", "rahasia", "sempurna", "luar", "biasa",
}
CONCRETE = re.compile(
    r"\b(\d[\d,.]*\s?(%|k|m|x|s|h)?|\$\d|rp\s?\d+|\d+\s?(second|minute|hour|day|week|month|year|detik|menit|jam|hari|minggu|bulan|tahun|baris|rows|tes|tests)s?)\b",
    re.I,
)
ADDRESS_PAT = re.compile(r"\b(you|your|you're|youre|yourself|kamu|kalian|timmu|bisnismu|kerjamu)\b", re.I)
STAKE_PAT = re.compile(
    r"\b(lose|lost|wasting|waste|quit|fail|broke|crash|cost|risk|before|stop|never|die|dying|dead|rugi|gagal|bocor|mentok|berhenti|jangan|habis|hilang|rusak|macet|lambat|sia-sia)\b",
    re.I,
)
CURIOSITY_PAT = re.compile(
    r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually|kenapa|gimana|bagaimana|padahal|ternyata|tapi|sebelum|cara|alasan|anehnya)\b",
    re.I,
)


def sanitize_dashes(text: str) -> str:
    return (text or "").replace("\u2014", "-").replace("\u2013", "-")


def words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9'%$.]+", t.lower())


def score_hook(hook_text: str, hooks_path: Path | None = None, title_context: str | None = None) -> dict[str, Any]:
    t = sanitize_dashes(hook_text.strip())
    w = words(t)
    if not w:
        return {"hook": t, "word_count": 0, "properties": {}, "verdict": 0, "band": "WEAK", "formula": "Unclassified", "within_15s_cap": True}

    nums = len(CONCRETE.findall(t))
    vague_n = sum(1 for x in w if x in VAGUE)
    filler_n = sum(1 for x in w if x in FILLER)
    spec = max(0, min(100, 34 + nums * 22 - vague_n * 16 - filler_n * 5 + min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))))

    n_addr = len(ADDRESS_PAT.findall(t))
    first_addr = 30 if ADDRESS_PAT.search(" ".join(t.split()[:6])) else 0
    addr = max(0, min(100, 26 + n_addr * 20 + first_addr))

    n_stake = len(STAKE_PAT.findall(t))
    stk = max(0, min(100, 22 + n_stake * 26 + (14 if CONCRETE.search(t) else 0)))

    n_cur = len(CURIOSITY_PAT.findall(t))
    q_mark = 18 if "?" in t else 0
    closed = -18 if re.search(r"\b(because|so that|which means|karena|sehingga)\b", t, re.I) else 0
    cur = max(0, min(100, 24 + n_cur * 17 + q_mark + closed))

    nw = len(w)
    if 9 <= nw <= 24:
        brev = 100
    elif nw < 9:
        brev = max(30, 100 - (9 - nw) * 11)
    elif nw <= 40:
        brev = max(55, 100 - (nw - 24) * 3)
    else:
        brev = max(10, 100 - (nw - 24) * 5)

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

    out: dict[str, Any] = {
        "hook": t,
        "word_count": nw,
        "within_15s_cap": nw <= 40,
        "properties": parts,
        "verdict": verdict,
        "band": band,
        "formula": formula_name,
        "matched": matched,
    }
    if title_context:
        tw = set(words(title_context)) - {"dan", "di", "ke", "yang", "untuk", "ini", "itu", "the", "a", "in", "to", "for"}
        overlap = sorted(tw & set(w))
        out["title_confirmation_tokens"] = overlap
        out["confirms_title"] = len(overlap) > 0
    return out


def compare_winner_vs_flop(winner_hook: str, flop_hook: str) -> dict[str, Any]:
    w_res = score_hook(winner_hook)
    f_res = score_hook(flop_hook)
    return {
        "winner": w_res,
        "flop": f_res,
        "verdict_delta": w_res["verdict"] - f_res["verdict"],
        "winner_beats_flop": w_res["verdict"] > f_res["verdict"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 1: Bilingual Hook Machine & Scorer (ID + EN)")
    parser.add_argument("--hook", help="Single spoken hook line (0-15s)")
    parser.add_argument("--file", help="Text file with one hook option per line")
    parser.add_argument("--flop-hook", help="Optional <0.5x flop opening to contrast against --hook")
    parser.add_argument("--packaging-brief", help="Optional packaging-brief.json to verify title confirmation")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    title_ctx = None
    if args.packaging_brief:
        brief = json.loads(Path(args.packaging_brief).read_text(encoding="utf-8"))
        if brief.get("winner"):
            title_ctx = brief["winner"].get("title")

    if args.hook and args.flop_hook:
        res = compare_winner_vs_flop(args.hook, args.flop_hook)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return

    lines: list[str] = []
    if args.hook:
        lines = [args.hook]
    elif args.file:
        lines = [l for l in Path(args.file).read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        parser.print_help()
        sys.exit(1)

    ranked = [score_hook(l, title_context=title_ctx) for l in lines]
    ranked.sort(key=lambda r: -r["verdict"])
    if args.json:
        print(json.dumps(ranked, indent=2, ensure_ascii=False))
        return

    for r in ranked:
        print(f"[{r['verdict']} {r['band']}] ({r['word_count']}w, {r['formula']}) {r['hook']}")


if __name__ == "__main__":
    main()
