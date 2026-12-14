# Bahasa Indonesia Anti-Slop & Linguistic Humanizer Gate

Audited deterministically by `python3 ./scripts/metrik_id.py` before any Indonesian or bilingual script ships.

## 9 Mandatory Diagnostic Rules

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
   - `--register written-saya-kita`: For YouTube descriptions and corporate copy using `Saya`/`kita` plus a structured `SUMBER` block.
