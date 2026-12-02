<!--
  Jira Subtask Development Description Templates (Markdown for mcp-atlassian jira_create_issue)
  Grounded in live Siloam KAIR Subtask Development tickets:
  - Variant A (Implementation / Fixing / Review / Testing): KAIR-2206, KAIR-2090
  - Variant B (Analysis / Investigation / Troubleshoot): KAIR-1984, KAIR-2207, KAIR-2218

  Select ONLY ONE variant below and strip this comment block before passing to `jira_create_issue`.
  NEVER embed real credentials or secrets in curl/payload blocks — always use `<REDACTED>`.
-->

<!-- ======================== VARIANT A: IMPLEMENTATION / FIXING / REVIEW / TESTING ======================== -->

# Executive Summary

- **Issue / Objective:** <Ringkasan objektif implementasi, bugfix, code review, atau testing pada service/modul target.>
- **Parent Story:** [<PARENT_STORY_KEY>](https://ict-siloamhospitals.atlassian.net/browse/<PARENT_STORY_KEY>)
- **Target Service / Repository:** `<repo-name>`
- **Mandays Estimation:** `<N>` mandays
- **Scope:** <Ringkasan singkat fitur/endpoint/komponen yang dikerjakan.>

---

# Technical Scope & Detail Task

- **Layer & Target:** `<BE | FE | DB | Fullstack | QA | Infra>` — `<repo-name>`
- **Impacted Files / Endpoints / Objects:**
  - `<Controller / Service / Component / Endpoint / Table>`
- **Implementation Notes / Contract:**
  - <Detail kontrak API, payload, aturan bisnis, atau catatan integrasi.>

```bash
# Opsional: contoh request/curl referensi (selalu mask credential dengan <REDACTED>)
```

---

# Acceptance & Verification Checklist

- [ ] Implementasi sesuai spesifikasi & Acceptance Criteria pada Parent Story `<PARENT_STORY_KEY>`.
- [ ] Lolos pengecekan **SonarQube / Code Quality** serta unit/integration testing tanpa regression.
- [ ] Tidak ada credential, API key, atau secret yang di-hardcode di repository atau client.

<!-- ======================== VARIANT B: ANALYSIS / INVESTIGATION / TROUBLESHOOT ======================== -->

# Executive Summary

- **Issue / Objective:** <Ringkasan insiden, anomali, atau topik investigasi (cantumkan unit/org_id, invoice/admission ID, waktu kejadian, atau trace ID jika ada).>
- **Root Cause Analysis:** <Akar masalah yang ditemukan atau hipotesis awal yang diinvestigasi.>
- **Impact & Severity:** `<Critical | High | Medium | Low>` — <Dampak ke operasional/kasir/pasien atau environment terdampak.>
- **Investigated Scope:** <Cluster ECS, CloudWatch/Elastic APM index, repository & file kode, serta database/tabel yang diperiksa.>

---

# Final Verdict & Recommendation

- **Verdict:** <Kesimpulan utama (misal: Valid Bug / Config Drift / Upstream Contract Change / False Positive).>
- **Action Plan / Fix Strategy:**
  1. <Langkah mitigasi / perbaikan prioritas 1.>
  2. <Langkah perbaikan jangka panjang / pencegahan.>
- **Target Services:** `<repo-1>`, `<repo-2>`
- **Risk & Effort:** <Tingkat risiko> — Estimasi: `<N>` mandays

---

# Detailed Report & Artifact

- **Attached File / Reference:** `<nama_file_laporan.md>` (lihat tab Attachments atau path referensi terkait)
- **Parent Story:** [<PARENT_STORY_KEY>](https://ict-siloamhospitals.atlassian.net/browse/<PARENT_STORY_KEY>)
