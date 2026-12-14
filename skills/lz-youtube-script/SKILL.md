---
name: lz-youtube-script
description: >
  Research-backed, Bahasa Indonesia-first engaging and anti-slop YouTube script
  pipeline. Consumes packaging-brief.json from lz-youtube-research and runs 5
  deterministic stages: Bilingual Hook Machine (hookscore_id.py), 9-Beat Retention
  Architecture & One Persistent Visual World, Indonesian Anti-Slop Humanizer Gate
  (metrik_id.py), Pre-Publish Chapters, Dead-Air & SUMBER Packager (script_pack.py),
  and Long-to-Short Repurposing (5-7 standalone clips).
  Use when asked to "write youtube script", "buat naskah youtube", "score youtube hook",
  "humanize indonesian script", "anti slop script", "check chapters", "script from research",
  or "repurpose long to short".
license: MIT
metadata:
  references: "Jakeschincariol/youtube-agent-skill, Mohcen56/ytb-research-skills, Melvynx/video-agent-skills, nateherkai/herk-edit-kit, TubeLabHQ/youtube-research-skills, adhiprib/humanizer-indonesia, adenaufal/anti-slop-writing, miqdadbadjuber/anti-slop"
---

# Research-Backed & Anti-Slop YouTube Script Pipeline

5-stage production script pipeline (Bahasa Indonesia first, bilingual ID + EN) turning locked research and `packaging-brief.json` into camera-ready, retention-paced, anti-slop scripts and 5-7 standalone short-form clips.

## When to Use

- Writing a YouTube script or 0-15s spoken hook from a `lz-youtube-research` brief (`packaging-brief.json`).
- Scoring 5-8 hook candidates (`>= 72 STRONG`) and contrasting winner vs `<0.5x` flop openings.
- Structuring a 9-beat retention script with One Persistent Visual World and `But-Therefore` causal pivots.
- Auditing Indonesian spoken (`aku-kamu`) or written (`Saya-kita`) copy against 9 deterministic anti-slop rules.
- Validating YouTube chapters, flagging SRT dead-air/retakes, and generating a `SUMBER` citation description.
- Repurposing a long-form script or transcript into 5-7 standalone Shorts/Reels/TikToks that pass the 45-second Standalone Test.

## Inputs

- `packaging-brief.json` (from `lz-youtube-research`), VoC quotes, and verified data sources.
- Optional `voice.md` speaker profile.

## Output Structure

1. **Hook Shortlist (`scripts/hookscore_id.py`):** 5-8 scored hooks (`0-15s`, `<= 40` words, target `>= 72 STRONG`).
2. **9-Beat Retention Script (`assets/script-template.md`):** Beat-tagged script with `[ON SCREEN]` and `[PROOF]` cues, spoken breath lines (`4-15` words), and `150-160` wpm runtime.
3. **Anti-Slop Audit (`scripts/metrik_id.py`):** Pass/fail report across all 9 Indonesian linguistic rules.
4. **Pre-Publish Package (`scripts/script_pack.py`):** Validated `00:00` chapters, SRT dead-air report, and `SUMBER` description.
5. **Long-to-Short Clips (`./references/long-to-short-repurpose.md`):** 5-7 standalone short-form scripts with source timestamps, climax-led openers, and a staggered weekly posting sequence.

## Process

1. **Stage 1 - Bilingual Hook Machine:** Generate 5-8 hooks across `./references/hooks-21-formulas.md` and `./assets/hooks.json`, then run:
   ```bash
   python3 ./scripts/hookscore_id.py --file ./hooks.txt --packaging-brief ./packaging-brief.json --json
   ```
2. **Stage 2 - 9-Beat Retention & Persistent Visual World:** Draft using `./assets/script-template.md` and `./references/retention-architecture.md`, then validate beats and spoken pacing:
   ```bash
   python3 ./scripts/script_pack.py --mode beats ./script.md --wpm 155 --no-soft-sell
   ```
3. **Stage 3 - Indonesian Anti-Slop Gate:** Run `metrik_id.py` (`--register spoken-aku-kamu` for narration, `--register written-saya-kita` for description) and fix every violation until exit code is `0`:
   ```bash
   python3 ./scripts/metrik_id.py ./script.md --register spoken-aku-kamu
   ```
4. **Stage 4 - Chapters, Dead-Air & `SUMBER` Description:** Validate timestamps (`00:00`, `>= 3` chapters, `>= 10s`, `1.5-3.0m` cadence), check SRT dead-air, and build the `SUMBER` description:
   ```bash
   python3 ./scripts/script_pack.py --mode description ./chapters.txt --summary "..." --source "https://..."
   ```
5. **Stage 5 - Long-to-Short Repurposing:** Apply `./references/long-to-short-repurpose.md` to extract 5-7 segments passing the 45s Standalone Test, draft each with a climax-led opener + 3 punchy beats + single CTA + source timestamp, and sequence them weekly without back-to-back identical formats.

## Critical Rules

- **Zero channel intro or subscribe pitch in `0:00-0:45`:** Show the first proof inside `17-20s`.
- **Zero em-dash (U+2014) or en-dash (U+2013)** in any script, description, or report.
- **Zero raw view counts read out loud:** Express traction as multiples, ratios, or concrete outcomes.
- **Strict register separation:** Spoken narration uses `aku-kamu` (no `Anda`/`penulis`/leaked `Saya`); descriptions use `Saya/kita` + `SUMBER`.

## References & Assets

- `./references/hooks-21-formulas.md` - 21+ bilingual hook formulas and 5-dimension rubric
- `./references/retention-architecture.md` - 9-beat retention map and persistent visual world rules
- `./references/id-anti-slop-rules.md` - 9 Bahasa Indonesia anti-slop and burstiness rules
- `./references/long-to-short-repurpose.md` - Standalone Test and 5-7 short-form clip extraction workflow
- `./assets/hooks.json` - Machine-matched bilingual hook patterns
- `./assets/script-template.md` - 9-beat script and `SUMBER` description template
- `./scripts/hookscore_id.py` - Stage 1 hook scorer and winner-vs-flop comparator
- `./scripts/metrik_id.py` - Stage 3 Indonesian anti-slop gate
- `./scripts/script_pack.py` - Stage 2 & 4 beat, chapter, dead-air, and `SUMBER` packager
