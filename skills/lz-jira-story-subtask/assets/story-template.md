<!--
  Jira Story Description Template (Markdown for mcp-atlassian jira_create_issue)
  Grounded in live Siloam KAIR Stories (KAIR-1983, KAIR-2088, KAIR-2235).
  Notes:
  - Jira Cloud supports `{expand:Title}...{expand}` for collapsible blocks and
    `{status:color=green|title=Done}` for inline lozenges when needed.
  - Remove or condense optional sections only when genuinely not applicable.
  - NEVER embed raw secrets, tokens, or API keys — mask with `<REDACTED>`.
-->

# Overview & Background

<Ringkasan konteks bisnis atau teknis, latar belakang masalah/insiden (termasuk nomor tiket/trace/dokumen sumber jika ada), dan tujuan utama dari Story ini.>

# User Story

- **Sebagai:** <Role pengguna, misal: Kasir Rawat Jalan / Rawat Inap Siloam Hospitals / Pasien Self-Checkout Kiosk>
- **Saya ingin:** <Kapabilitas atau perbaikan yang diinginkan>
- **Sehingga:** <Manfaat bisnis, operasional, atau dampak stabilitas yang dicapai>

# Current State vs Target State

| State | Kondisi & Alur |
| :--- | :--- |
| **Before (Existing)** | <Perilaku sistem saat ini / pain point / akar masalah yang terjadi.> |
| **After (To-Be)** | <Perilaku sistem yang diharapkan setelah implementasi selesai.> |

# Acceptance Criteria

- [ ] **AC 1 - <Judul Kriteria>:** <Kondisi terukur yang harus terpenuhi.>
- [ ] **AC 2 - <Judul Kriteria>:** <Kondisi terukur yang harus terpenuhi.>
- [ ] **AC 3 - <Judul Kriteria>:** <Kondisi terukur yang harus terpenuhi.>

# Technical Scope & Impacted Services

| Layer | Service / Repository | Lingkup Perubahan |
| :--- | :--- | :--- |
| `BE` | `<repo-name>` | <Ringkasan perubahan endpoint, logic, atau DTO.> |
| `FE` | `<repo-name>` | <Ringkasan perubahan UI, state handling, atau integrasi API.> |
| `DB` | `<database / schema>` | <Ringkasan perubahan tabel, SP, atau parameter (hapus baris jika tidak terdampak).> |

# Non-Functional Requirements & Security

- [ ] **Security & Auth:** <Kebutuhan autentikasi, otorisasi, sanitasi input, atau manajemen secret (tanpa hardcoded credentials).>
- [ ] **Data Integrity & Reliability:** <Idempotency, transaction handling, timeout/retry policy, atau backward compatibility.>
- [ ] **Rollback Plan:** <Langkah rollback singkat (misal: revert image ECS task definition / rollback parameter DB) bila terjadi anomali.>

# References & Attachments

- **Parent Epic:** `[<EPIC_KEY>]` <Judul Epic>
- **Dokumen / Trace Terkait:** <Link Confluence, file lampiran RCA/spec, Trace ID APM, atau Story asal jika split>
