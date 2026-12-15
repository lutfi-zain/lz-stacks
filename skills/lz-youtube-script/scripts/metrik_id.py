#!/usr/bin/env python3
"""Stage 3: Bahasa Indonesia Anti-Slop & Linguistic Humanizer Gate (metrik_id.py).

Pure Python 3 stdlib CLI auditing Indonesian prose:
1. Zero Em-Dash (U+2014) & En-Dash (U+2013)
2. Penyangkalan Antisipatif (target = 0)
3. Nominalisasi + Verba Ringan (<= 1 per 100 words)
4. Kalke / Pinjam Terjemah (yang mana/dimana, merupakan, paired conjunctions, double causation, subject-drop)
5. Konektor Bertumpuk (<= 3 per 100 words & <= 50% paragraph openers)
6. Kosakata Bergengsi Tanpa Fungsi, Frasa Klise & Chatbot Residue
7. Triplet Clusters, Parallel Nominalized Lists (4+ uniform items), & 'seperti' Enumerations (<= 1 per 1000 words)
8. Sentence Rhythm / Burstiness (mean <= 24w, std_dev >= 6.0w) + Kepadatan Kata Pemadat
9. Register consistency for spoken narration and written descriptions
10-12. Staged openers, numbered essay lists, and anaphora stacks
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from itertools import groupby
from pathlib import Path
from typing import Any

# Rule 2: Penyangkalan Antisipatif
ANTISIPATIF_PATTERNS = [
    re.compile(r"\bbukan\s+(?:sekadar|hanya|cuma)?\s*[^.!?\n]{2,60},\s*(?:melainkan|tapi|tetapi)\b", re.I),
    re.compile(r"\bbukan berarti\b", re.I),
    re.compile(r"\bini bukan soal\s+[^.!?\n]{2,50},\s*(?:ini|tapi)\s+soal\b", re.I),
]

# Rule 3: Nominalisasi + Verba Ringan
NOMINALISASI_PAT = re.compile(
    r"\b(?:melakukan|memberikan|mengalami|melaksanakan)\s+(?:pe[a-z]+an|ke[a-z]+an|pengukuran|analisis|pengujian|perbandingan|penelitian|pemantauan|evaluasi|pengaruh|kontribusi|dampak|manfaat|peningkatan|penurunan|perubahan)\b",
    re.I,
)

# Rule 4: Kalke / Translationese
KALKE_PATTERNS = [
    ("relative_kalke", re.compile(r"\b(?:yang mana|dimana|di mana)\b", re.I)),
    ("copula_merupakan", re.compile(r"\bmerupakan\b", re.I)),
    ("paired_conjunction", re.compile(r"\b(?:meskipun|walaupun|walau)\b[^.!?\n]{2,120}\b(?:tetapi|namun|tapi)\b", re.I)),
    ("paired_karena_maka", re.compile(r"\bkarena\b[^.!?\n]{2,120}\bmaka\b", re.I)),
    ("double_causation", re.compile(r"\bkarena\b[^.!?\n]{2,120}\bsehingga\b", re.I)),
    ("subject_drop_prep", re.compile(r"(?:^|[.!?]\s+)(?:Dalam|Pada|Bagi)\s+[^.!?\n]{3,60}\b(?:menunjukkan|membuktikan|menjelaskan)\b", re.M)),
]

# Rule 5: Konektor Bertumpuk at sentence start
CONNECTOR_START_PAT = re.compile(
    r"(?:^|[.!?]\s+|\n+)(Selain itu|Namun demikian|Di sisi lain|Oleh karena itu|Dengan demikian|Lebih lanjut|Sementara itu|Oleh sebab itu|Konsekuensinya|Sedangkan)\b",
    re.I,
)

# Rule 6: Kosakata Bergengsi, Klise & Chatbot Residue
CLICHE_PAT = re.compile(
    r"\b(mengoptimalkan|mengimplementasikan|merealisasikan|mengakomodasi|holistik|komprehensif|krusial|esensial|fundamental|masif|"
    r"di era digital saat ini|seiring perkembangan teknologi|tidak dapat dipungkiri|memegang peranan penting|dengan demikian dapat disimpulkan|"
    r"tentu,\s*berikut|semoga membantu)\b",
    re.I,
)

# Rule 7: Triplets, Parallel Nominalized Lists, 'seperti' Enumerations
TRIPLET_PAT = re.compile(r"\b[a-zA-Z0-9_-]+,\s+[a-zA-Z0-9_-]+,\s+dan\s+[a-zA-Z0-9_-]+\b", re.I)
SEPERTI_ENUM_PAT = re.compile(r"\bseperti\s+[^.!?\n]{3,80},\s+[^.!?\n]{3,80},\s+(?:dan|atau)\b", re.I)

# Structural Anti-Slop Rules: Staged Openers & Numbered Essay Lists
STAGED_OPENERS_PAT = re.compile(
    r"\b(?:"
    r"sebelum kita membuka|"
    r"sekarang kita masuk ke|"
    r"tapi tunggu dulu|"
    r"(?:saya|aku) mau jujur|"
    r"nah,?\s+ini bagian yang membedakan|"
    r"mari kita bahas lebih dalam"
    r")\b",
    re.I,
)
ORDINALS = ("pertama", "kedua", "ketiga", "keempat", "kelima", "keenam", "ketujuh", "kedelapan", "kesembilan", "kesepuluh")
CARDINALS = ("satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh")
LIST_MARKER = re.compile(
    rf"\b(?:(?P<label>[^\W\d_]+)\s+)?(?P<number>{'|'.join(ORDINALS + CARDINALS)})\b(?P<delimiter>\s*[,:])?",
    re.I,
)

# Pemadat (filler/function words for Kepadatan Kata Pemadat diagnostic)
PEMADAT_WORDS = {
    "yang", "dan", "di", "ke", "dari", "untuk", "pada", "dalam", "dengan", "atau",
    "ini", "itu", "adalah", "bahwa", "secara", "sebagai", "oleh", "tersebut", "akan", "dapat",
}


def strip_markdown_tags(text: str) -> str:
    """Remove bracketed stage cues like [HOOK 0:00-0:15] or [ON SCREEN: ...] before prose audit."""
    cleaned = re.sub(
        r"\[(?:HOOK|TURN|STAKES|OPEN LOOP|BEAT|BUT-THEREFORE|RE-HOOK|PAYOFF|SINGLE CLOSE|ON SCREEN|PROOF|LOOP-OPEN|LOOP-CLOSE|OUTRO|BRIDGE)[^\]]*\]",
        " ",
        text,
        flags=re.I,
    )
    return cleaned


def split_sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [s.strip() for s in raw if len(re.findall(r"[a-zA-Z0-9]+", s)) >= 2]


def numbered_essay_lists(speech: str) -> list[str]:
    """Match consecutive ranks in one marker style, including a repeated noun."""
    hits = []
    previous_rank = -1
    styles = set()
    markers = []
    for match in LIST_MARKER.finditer(speech):
        number = match["number"].lower()
        ordinal = number in ORDINALS
        ranks = ORDINALS if ordinal else CARDINALS
        current_styles = set()
        if match["delimiter"]:
            current_styles.add("bare ordinal" if ordinal else "bare cardinal")
        if ordinal and match["label"]:
            current_styles.add(match["label"].lower())
        if not current_styles:
            continue
        rank = ranks.index(number)
        common_styles = styles & current_styles
        if rank == previous_rank + 1 and common_styles:
            styles = common_styles
        else:
            styles = current_styles
            markers = []
        previous_rank = rank
        marker = match.group().strip() if ordinal and match["label"] and not match["delimiter"] else number
        markers.append(marker)
        if len(markers) == 3:
            hits.append(" ... ".join(markers))
    return hits


def anaphora_stacks(speech: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", speech)
    prefixes = (re.findall(r"\w+(?:['-]\w+)*", sentence.lower())[:2] for sentence in sentences)
    hits = []
    for prefix, group in groupby(prefixes):
        count = sum(1 for _ in group)
        if len(prefix) == 2 and count >= 3:
            hits.append(f"{' '.join(prefix)} ({count}x)")
    return hits


def _strip_quotes(text: str) -> str:
    return re.sub(r'"[^"]*"|“[^”]*”', " ", text)


def audit_indonesian_prose(
    text: str,
    register: str = "spoken-aku-kamu",
    strip_stage_cues: bool = True,
) -> dict[str, Any]:
    prose = strip_markdown_tags(text) if strip_stage_cues else text
    words = re.findall(r"[a-zA-Z0-9'-]+", prose)
    word_count = len(words)
    scale_100 = max(word_count / 100.0, 0.5)
    scale_1000 = max(word_count / 1000.0, 0.5)

    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Zero Em-Dash / En-Dash
    em_hits = text.count("\u2014")
    en_hits = text.count("\u2013")
    if em_hits or en_hits:
        violations.append({"rule": "zero_dashes", "detail": f"Found {em_hits} em-dash(es) and {en_hits} en-dash(es)"})

    # 2. Penyangkalan Antisipatif (Target = 0)
    anti_hits: list[str] = []
    for pat in ANTISIPATIF_PATTERNS:
        anti_hits.extend(m.group(0) for m in pat.finditer(prose))
    if anti_hits:
        violations.append({"rule": "penyangkalan_antisipatif", "count": len(anti_hits), "samples": anti_hits[:4]})

    # 3. Nominalisasi + Verba Ringan (<= 1 per 100 words)
    nom_hits = [m.group(0) for m in NOMINALISASI_PAT.finditer(prose)]
    nom_per_100 = round(len(nom_hits) / scale_100, 2)
    if nom_per_100 > 1.0:
        violations.append({"rule": "nominalisasi_verba_ringan", "per_100_words": nom_per_100, "samples": nom_hits[:4]})

    # 4. Kalke / Translationese
    kalke_hits: list[str] = []
    for label, pat in KALKE_PATTERNS:
        for m in pat.finditer(prose):
            kalke_hits.append(f"{label}: {m.group(0)}")
    if kalke_hits:
        violations.append({"rule": "kalke_translationese", "count": len(kalke_hits), "samples": kalke_hits[:5]})

    # 5. Konektor Bertumpuk (<= 3 per 100 words & <= 50% paragraph openers)
    conn_hits = [m.group(1) for m in CONNECTOR_START_PAT.finditer(prose)]
    conn_per_100 = round(len(conn_hits) / scale_100, 2)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", prose.strip()) if p.strip()]
    para_open_conn = sum(1 for p in paragraphs if CONNECTOR_START_PAT.match(p))
    para_open_pct = round(100.0 * para_open_conn / len(paragraphs), 1) if paragraphs else 0.0
    if conn_per_100 > 3.0 or (len(paragraphs) >= 2 and para_open_pct > 50.0):
        violations.append({
            "rule": "konektor_bertumpuk",
            "per_100_words": conn_per_100,
            "paragraph_opener_pct": para_open_pct,
            "samples": conn_hits[:4],
        })

    # 6. Kosakata Bergengsi & Klise
    cliche_hits = [m.group(0) for m in CLICHE_PAT.finditer(prose)]
    if cliche_hits:
        violations.append({"rule": "kosakata_klise", "count": len(cliche_hits), "samples": cliche_hits[:5]})

    # 7. Triplet Clusters, Parallel Nominalized Lists (4+ uniform), 'seperti' Enumerations
    triplets = [m.group(0) for m in TRIPLET_PAT.finditer(prose)]
    if len(triplets) > 1:
        warnings.append({"rule": "triplet_clusters", "count": len(triplets), "samples": triplets[:4]})

    list_lines = [l.strip() for l in text.splitlines() if re.match(r"^(?:[-*]|\d+\.)\s+", l.strip())]
    uniform_nom = sum(1 for l in list_lines if re.match(r"^(?:[-*]|\d+\.)\s+(?:pe[a-z]+an|ke[a-z]+an|me[a-z]+|[a-z]+nya)\b", l, re.I))
    if len(list_lines) >= 4 and uniform_nom >= 4:
        violations.append({"rule": "parallel_nominalized_list", "count": uniform_nom})

    seperti_hits = [m.group(0) for m in SEPERTI_ENUM_PAT.finditer(prose)]
    if len(seperti_hits) / scale_1000 > 1.0:
        violations.append({"rule": "seperti_enumeration", "count": len(seperti_hits), "samples": seperti_hits[:3]})

    # 8. Sentence Rhythm / Burstiness + Kepadatan Kata Pemadat
    sents = split_sentences(prose)
    sent_lens = [len(re.findall(r"[a-zA-Z0-9'-]+", s)) for s in sents]
    mean_len = round(statistics.mean(sent_lens), 2) if sent_lens else 0.0
    std_len = round(statistics.pstdev(sent_lens), 2) if len(sent_lens) >= 2 else 0.0
    if mean_len > 24.0:
        violations.append({"rule": "sentence_length_mean", "mean_words": mean_len, "limit": 24.0})
    if len(sent_lens) >= 4 and std_len < 6.0:
        violations.append({"rule": "sentence_burstiness_low", "std_dev": std_len, "min_required": 6.0})

    pemadat_count = sum(1 for w in words if w.lower() in PEMADAT_WORDS)
    pemadat_density = round(1000.0 * pemadat_count / max(word_count, 1), 1)

    # Structural Anti-Slop Checks: staged_openers, numbered_essay_list, anaphora_stacks
    speech = " ".join(prose.split())
    staged_hits = [m.group(0) for m in STAGED_OPENERS_PAT.finditer(speech)]
    if staged_hits:
        violations.append({"rule": "staged_openers", "count": len(staged_hits), "samples": staged_hits[:4]})

    num_list_hits = numbered_essay_lists(speech)
    if num_list_hits:
        violations.append({"rule": "numbered_essay_list", "count": len(num_list_hits), "samples": num_list_hits[:4]})

    anaphora_hits = anaphora_stacks(speech)
    if anaphora_hits:
        violations.append({"rule": "anaphora_stacks", "count": len(anaphora_hits), "samples": anaphora_hits[:4]})

    # 9. Register Consistency
    unquoted = _strip_quotes(prose)
    if register == "spoken-aku-kamu":
        bad_reg = re.findall(r"\b(Anda|penulis|Saya|saya)\b", unquoted)
        if bad_reg:
            violations.append({"rule": "register_mismatch", "expected": "spoken-aku-kamu", "found": sorted(set(bad_reg))})
    elif register == "spoken-saya-kalian":
        bad_reg = re.findall(r"\b(aku|kamu|anda|penulis)\b", unquoted, re.I)
        if bad_reg:
            violations.append({"rule": "register_mismatch", "expected": "spoken-saya-kalian", "found": sorted(set(bad_reg))})
    elif register == "written-saya-kita":
        bad_reg = re.findall(r"\b(aku|kamu|lo|gue)\b", unquoted, re.I)
        if bad_reg:
            violations.append({"rule": "register_mismatch", "expected": "written-saya-kita", "found": sorted(set(bad_reg))})

    passed = len(violations) == 0
    return {
        "passed": passed,
        "register": register,
        "word_count": word_count,
        "sentence_count": len(sent_lens),
        "mean_sentence_words": mean_len,
        "sentence_std_dev": std_len,
        "pemadat_per_1000w": pemadat_density,
        "violations": violations,
        "warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 3: Bahasa Indonesia Anti-Slop & Humanizer Gate")
    parser.add_argument("file", nargs="?", help="Path to script or markdown file")
    parser.add_argument("--text", help="Inline text to audit")
    parser.add_argument(
        "--register",
        choices=["spoken-aku-kamu", "spoken-saya-kalian", "written-saya-kita"],
        default="spoken-aku-kamu",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON diagnostics")
    args = parser.parse_args()

    if args.text:
        content = args.text
    elif args.file:
        content = Path(args.file).read_text(encoding="utf-8")
    else:
        parser.print_help()
        sys.exit(1)

    report = audit_indonesian_prose(content, register=args.register)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        status = "PASS" if report["passed"] else "FAIL"
        print(f"[{status}] words={report['word_count']} mean_sent={report['mean_sentence_words']} std={report['sentence_std_dev']} pemadat={report['pemadat_per_1000w']}/1k")
        for v in report["violations"]:
            print(f"  x {v['rule']}: {v}")
        for w in report["warnings"]:
            print(f"  ! {w['rule']}: {w}")

    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
