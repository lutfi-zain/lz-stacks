# Bahasa Indonesia Anti-Slop & Linguistic Humanizer Gate

Audited deterministically by `python3 ./scripts/metrik_id.py` before any Indonesian or bilingual script ships.

## Lexical, Rhythm, and Register Checks

1. **Zero Em-Dash (U+2014) & En-Dash (U+2013):** Use commas, periods, colons, or ASCII hyphens only when grammatically required.
2. **Penyangkalan Antisipatif (Target = 0):** Ban `"bukan X, melainkan Y"`, `"bukan sekadar X, tapi/melainkan Y"`, `"X, bukan berarti Y"`, `"ini bukan soal X, ini soal Y"`. State the claim directly.
3. **Nominalisasi + Verba Ringan (<= 1 per 100 words):** Replace `melakukan pengukuran/analisis/pengujian` with `mengukur/menganalisis/menguji`; `memberikan dampak/kontribusi` with `berdampak/berkontribusi`; `mengalami peningkatan/penurunan` with `meningkat/menurun`.
4. **Kalke / Pinjam Terjemah (Translationese):**
   - Ban `yang mana` and `dimana` as relative pronouns (`which`/`where`); use `yang` or `tempat`.
   - Ban `merupakan` as default copula when `adalah` or direct predication works.
   - Ban paired conjunctions (`Meskipun ..., tetapi ...`, `Walaupun ..., namun ...`, `Karena ..., maka ...`).
   - Ban double causation (`karena ... sehingga ...`) and subject-dropping prepositions (`Dalam/Pada/Bagi ... menunjukkan`).
5. **Konektor Bertumpuk (<= 3 per 100 words & <= 50% paragraph openers):** Limit sentence-initial `Selain itu`, `Namun demikian`, `Di sisi lain`, `Oleh karena itu`, `Dengan demikian`, `Lebih lanjut`, `Sementara itu`, `Oleh sebab itu`, `Konsekuensinya`, `Sedangkan`.
6. **Kosakata Bergengsi Tanpa Fungsi & Klise:** Flag `mengoptimalkan` (non-math), `mengimplementasikan` (use `memakai`/`menerapkan`), `merealisasikan`, `mengakomodasi`, `holistik`, `komprehensif`, `krusial`, `esensial`, `fundamental`, `masif`, `di era digital saat ini`, `seiring perkembangan teknologi`, `tidak dapat dipungkiri`, `memegang peranan penting`, `dengan demikian dapat disimpulkan`, and chatbot residue (`Tentu, berikut`, `Semoga membantu`).
7. **Triplet Clusters, Parallel Nominalized Lists & `seperti` Enumerations:** Avoid `A, B, dan C` filler triads, 4+ list items starting uniformly with `-nya`/`me-`/`pe-an`, and limit `seperti` enumerations to `<= 1` per 1000 words.
8. **Sentence Rhythm / Burstiness:** Mean sentence length `<= 24` words, Std Dev `>= 6.0` words (breaks flat 20-28 word monotone cadence), plus Kepadatan Kata Pemadat diagnostic (`73-139` range).
9. **Register Consistency:**
   - `--register spoken-aku-kamu`: Requires `aku`/`kamu` spoken tone; flags stiff `Anda`, `penulis`, or leaked `Saya` (outside quotes).
   - `--register spoken-saya-kalian`: Use `saya` for the host, `kalian` for the audience, and `kita` for a shared action. The gate flags leaked `aku`, `kamu`, stiff `Anda`, and `penulis` outside direct quotes.
   - `--register written-saya-kita`: For YouTube descriptions and corporate copy using `Saya`/`kita` plus a structured `SUMBER` block.

## Structural Anti-Slop Checks

10. **Staged Openers (`staged_openers`):** Flag essay-style staged transitions and fake candor (`sebelum kita membuka`, `sekarang kita masuk ke`, `tapi tunggu dulu`, `saya mau jujur`, `aku mau jujur`, `nah, ini bagian yang membedakan`, `mari kita bahas lebih dalam`). Cut straight into the claim or mirror tension.
11. **Numbered Essay Lists (`numbered_essay_list`):** Flag 3+ sequential essay-list markers (`pertama, ... kedua, ... ketiga,`, `keluhan pertama ... keluhan kedua ... keluhan ketiga`, or `satu, ... dua, ... tiga,`). Replace with causal `But-Therefore` pivots or concrete scenes.
12. **Anaphora Stacks (`anaphora_stacks`):** Flag 3+ consecutive spoken sentences opening with the exact same 2-word prefix (for example `Kita punya... Kita punya... Kita punya...`). Vary sentence openings and rhythm.

## Two-Half Anti-Slop Pass

1. **Half 1 - Strip lexical and structural tells.** Run `python3 ./scripts/metrik_id.py ./script.md --register spoken-saya-kalian --json` with the narration's register. Use each rule ID and sample to find the line. Cut the staged opener, turn a numbered list into a sequence of actions and consequences, and break up repeated sentence openings. Keep the underlying facts and citations.
2. **Half 2 - Restore the human voice.** Read the edit aloud while following the on-screen action. Let the host react to something the viewer can see, follow a short reaction with a longer explanation, and choose words the speaker would use in conversation. Keep the selected pronouns. Rerun the same command on the final wording.

For example, replace "Saya mau jujur, keluhan pertama soal datanya" with an observation grounded in the demo: "Lho, cicilan kedua ikut hilang. Coba lihat nomor transfernya." Use the reaction only when the screen actually shows that result.
