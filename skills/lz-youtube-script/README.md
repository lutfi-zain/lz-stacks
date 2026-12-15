# lz-youtube-script

Research-backed, Bahasa Indonesia-first engaging and anti-slop YouTube script pipeline.

[![Python: Stdlib Only](https://img.shields.io/badge/Python-3.10%2B_Stdlib-16a34a?style=flat-square)](https://docs.python.org/3/library/)
[![Language: ID + EN](https://img.shields.io/badge/Language-ID_First_%2B_EN-2563eb?style=flat-square)](./references/id-anti-slop-rules.md)
[![Gate: Anti-Slop](https://img.shields.io/badge/Gate-metrik__id.py-f59e0b?style=flat-square)](./scripts/metrik_id.py)

## How it Works

```mermaid
flowchart LR
    A[packaging-brief.json + VoC] --> O[Stage 0: rank novel points]
    O --> B[Stage 1: hookscore_id.py]
    B -->|>= 72 STRONG| C[Stage 2: 9 beats with nested loops]
    C --> D[Stage 3: audit prose and restore voice]
    D -->|0 violations| E[Stage 4: script_pack.py]
    E --> F[Chapters + Dead-Air + SUMBER]
    F --> G[Stage 5: 5-7 Standalone Shorts]
```

## Features

- **Stage 0 (Outline-first novelty gate).** Check each point against the viewer's baseline, outline What / Why / How, then put the second-best point first and the best point second.
- **Stage 1 (Bilingual Hook Machine):** Scores 5-8 hook options (`0-15s`, `<= 40` words) against 21+ bilingual formulas and 5 weakest-link dimensions (`SPECIFICITY`, `ADDRESS`, `STAKES`, `CURIOSITY`, `BREVITY`) with winner-vs-flop contrast.
- **Stage 2 (9-Beat Retention Architecture):** Enforces `[HOOK]` -> `[TURN]` -> `[STAKES]` -> `[OPEN LOOP]` -> `[BEAT + ON SCREEN + PROOF]` -> `[BUT-THEREFORE]` -> `[RE-HOOK]` -> `[PAYOFF]` -> `[SINGLE CLOSE]` with `150-160` wpm breath pacing. Nest 5-10 micro-loops inside the main question. The beat validator reports unmatched tags and any macro payoff before 70% of spoken words.
- **Stage 3 (Bahasa Indonesia Anti-Slop Gate):** Deterministic `metrik_id.py` CLI checking zero em/en-dashes, zero *penyangkalan antisipatif*, nominalization density (`<=1/100w`), translationese (*kalke*), stacked connectors (`<=3/100w`), cliche vocabulary, triplet/parallel lists, burstiness (`mean <= 24w`, `std >= 6.0w`), staged openers, essay lists, and repeated sentence openings. Use `spoken-aku-kamu` or `spoken-saya-kalian` for narration and `written-saya-kita` for the description. Follow the audit with a read-aloud pass to restore voice.
- **Stage 4 (Pre-Publish Packager):** Validates `00:00` chapters (`1.5-3.0m` cadence), flags SRT dead-air/retakes/fillers, and builds `SUMBER` citation blocks.
- **Stage 5 (Long-to-Short Repurposing):** Extracts 5-7 clips passing the 45-second **Standalone Test** (`./references/long-to-short-repurpose.md`), pairing climax-led openers, 3 punchy beats, source timestamps, and a staggered weekly posting sequence.

## Quick Start

Fill in the outline in the [script template](./assets/script-template.md). Save the completed Script Beats section as `script.md` and select its narration register.

```bash
python3 ./scripts/hookscore_id.py --hook "Spreadsheet kamu sering crash di 5.000 baris dan rugi 4 jam? Ini cara pindahnya dalam 15 menit." --json
python3 ./scripts/script_pack.py --mode beats ./script.md
python3 ./scripts/metrik_id.py ./script.md --register spoken-saya-kalian
```

## The Research

| Source | Contribution |
|---|---|
| `Jakeschincariol/youtube-agent-skill` | Weakest-link 5-property hook scoring and 21 hook formulas |
| `Mohcen56/ytb-research-skills` & `Melvynx/video-agent-skills` | Multi-hook generation and winner-vs-flop contrast |
| `nateherkai/herk-edit-kit` & `TubeLabHQ/youtube-research-skills` | One Persistent Visual World and spatial open-loop sockets |
| `adhiprib/humanizer-indonesia`, `adenaufal/anti-slop-writing`, `miqdadbadjuber/anti-slop` | 9 Indonesian anti-slop diagnostics, EYD V, and 3-tier register enforcement |
