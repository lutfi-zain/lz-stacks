---
name: lz-youtube-script
description: >
  Research-backed, Bahasa Indonesia-first engaging and anti-slop YouTube script
  pipeline. Turns packaging-brief.json from lz-youtube-research into a novelty-checked
  outline, scored hooks (hookscore_id.py), a closed-loop 9-beat script in one
  persistent visual world, a two-half Indonesian voice audit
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

Start with an outline of what the viewer will learn. Stages 1-5 turn that outline and `packaging-brief.json` into a camera-ready script in Indonesian or English, a publish package, and 5-7 standalone clips.

## When to Use

- Writing a YouTube script or 0-15s spoken hook from a `lz-youtube-research` brief (`packaging-brief.json`).
- Running Stage 0 Outline-First Novelty Gate & Ascending Value Sequence before drafting hooks or beats.
- Scoring 5-8 hook candidates (`>= 72 STRONG`) and contrasting winner vs `<0.5x` flop openings.
- Structuring a 9-beat retention script with 5-Part Intro Curiosity Loop, nested closed loops (`[LOOP-OPEN:macro]` / `[LOOP-OPEN:m1]..[LOOP-CLOSE:m1]` / `[LOOP-CLOSE:macro]`), Mirror Tension, One Persistent Visual World, and `But-Therefore` causal pivots.
- Auditing Indonesian spoken (`spoken-aku-kamu` or `spoken-saya-kalian`) or written (`written-saya-kita`) copy against lexical and structural anti-slop rules using the Two-Half Anti-Slop Pass.
- Validating YouTube chapters, flagging SRT dead-air/retakes, and generating a `SUMBER` citation description.
- Repurposing a long-form script or transcript into 5-7 standalone Shorts/Reels/TikToks that pass the 45-second Standalone Test.

## Inputs

- `packaging-brief.json` (from `lz-youtube-research`), VoC quotes, and verified data sources.
- Optional `voice.md` speaker profile.

## Output Structure

0. **Ranked Outline:** Viewer baseline, new insight, What / Why / How, and payoff for each point.
1. **Hook Shortlist (`scripts/hookscore_id.py`):** 5-8 scored hooks (`0-15s`, `<= 40` words, target `>= 72 STRONG`).
2. **9-Beat Retention Script (`assets/script-template.md`):** Beat-tagged script with `[ON SCREEN]` and `[PROOF]` cues, spoken breath lines (`4-15` words), and `150-160` wpm runtime.
3. **Anti-Slop Audit (`scripts/metrik_id.py`):** Pass/fail report with rule IDs and samples for lexical, register, and structural violations.
4. **Pre-Publish Package (`scripts/script_pack.py`):** Validated `00:00` chapters, SRT dead-air report, and `SUMBER` description.
5. **Long-to-Short Clips (`./references/long-to-short-repurpose.md`):** 5-7 standalone short-form scripts with source timestamps, climax-led openers, and a staggered weekly posting sequence.

## Process

0. **Stage 0 - Outline-First Novelty Gate & Ascending Value Sequence:** Before drafting any hook or beat, audit the outline against `./references/retention-architecture.md`:
   - Filter every point against baseline viewer knowledge (reject obvious advice; require a non-obvious mechanism, constraint, or trade-off).
   - Layer each point with **What / Why / How**.
   - Sequence beats in **Ascending Value Order**: put the **2nd-Best point in slot #1** and the **Best point in slot #2** so viewers detect an upward value trend.
1. **Stage 1 - Bilingual Hook Machine:** Generate 5-8 hooks across `./references/hooks-21-formulas.md` and `./assets/hooks.json`, then run:
   ```bash
   python3 ./scripts/hookscore_id.py --file ./hooks.txt --packaging-brief ./packaging-brief.json --json
   ```
2. **Stage 2 - Closed-loop retention script.** Draft the Script Beats section of `./assets/script-template.md` using `./references/retention-architecture.md`. Save the narration and its production cues as `script.md`.
   - Use the five-part intro in order: **Context / Click Confirmation -> Common Belief -> Contrarian Take -> Proof -> Plan**. The plan sets up the main unresolved question at `[LOOP-OPEN:macro]`.
   - Nest 5-10 micro-loops inside the macro. For each beat, tag its question (for example, `[LOOP-OPEN:m1]`) and write **Context -> Application -> Framing**. Build **mirror tension** by showing what viewers do now and what it costs them. Delay the fix until viewers see that consequence. Close the loop at the answer (`[LOOP-CLOSE:m1]`).
   - Deliver the promised result at or after 70% of spoken words and mark it with `[LOOP-CLOSE:macro]`. End on the relief of the solved pain point. Bridge directly to the next video through the question it answers. Leave out "thanks for watching".
   ```bash
   python3 ./scripts/script_pack.py --mode beats ./script.md --wpm 155 --no-soft-sell
   ```
3. **Stage 3 - Two-Half Indonesian Anti-Slop Pass.** Choose `spoken-aku-kamu` or `spoken-saya-kalian` for narration. Audit the description separately with `written-saya-kita`. In Half 1, remove lexical and structural tells reported by the command. In Half 2, read the draft aloud, restore concrete reactions and vary the rhythm. Rerun the audit on the revised copy. See `./references/id-anti-slop-rules.md`.
   ```bash
   python3 ./scripts/metrik_id.py ./script.md --register spoken-saya-kalian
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
- **Strict register separation:** Spoken narration uses `spoken-aku-kamu` (`aku-kamu`) or `spoken-saya-kalian` (`saya/kita/kalian`, no `aku`/`kamu`/`Anda`/`penulis`); descriptions use `written-saya-kita` (`Saya/kita`) + `SUMBER`.
- **Closed-loop integrity:** Every `[LOOP-OPEN:<id>]` must close with `[LOOP-CLOSE:<id>]`, zero orphan closes, and `[LOOP-CLOSE:macro]` must not fire before 70% of spoken words.

## References & Assets

- `./references/hooks-21-formulas.md` - 21+ bilingual hook formulas and 5-dimension rubric
- `./references/retention-architecture.md` - 9-beat retention map and persistent visual world rules
- `./references/id-anti-slop-rules.md` - Indonesian register, rhythm, and two-half anti-slop checks
- `./references/long-to-short-repurpose.md` - Standalone Test and 5-7 short-form clip extraction workflow
- `./assets/hooks.json` - Machine-matched bilingual hook patterns
- `./assets/script-template.md` - 9-beat script and `SUMBER` description template
- `./scripts/hookscore_id.py` - Stage 1 hook scorer and winner-vs-flop comparator
- `./scripts/metrik_id.py` - Stage 3 Indonesian anti-slop gate
- `./scripts/script_pack.py` - Stage 2 & 4 beat, chapter, dead-air, and `SUMBER` packager
