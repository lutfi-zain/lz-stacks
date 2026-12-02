# Jira KAIR Standards & Custom Fields Reference

Real-data-grounded reference for creating `Story` and `Subtask Development` tickets in Siloam Hospitals Kairos (`KAIR`) on `https://ict-siloamhospitals.atlassian.net` via `mcp-atlassian`.

---

## 1. Instance & Default Context

| Property | Value |
| :--- | :--- |
| **Jira Cloud Base URL** | `https://ict-siloamhospitals.atlassian.net` |
| **Default Project Key** | `KAIR` (Kairos PAY) |
| **Browse URL Pattern** | `https://ict-siloamhospitals.atlassian.net/browse/<KEY>` |
| **Excel Formula Format** | `=HYPERLINK("https://ict-siloamhospitals.atlassian.net/browse/<KEY>"; "<KEY>")` |
| **Default Epic (Mode A)** | `KAIR-304` — *BAU & Improvement* (override if user specifies another Epic, e.g., `KAIR-1770` for EMR Cashier) |
| **Common Backlog Parent Story (Mode B)** | `KAIR-1035` — `[TASKS] Backlog & Analysis Q3 & Q4` (commonly used for standalone ad-hoc RCA/analysis subtasks) |

---

## 2. Verified `KAIR` Issue Types (`jira_get_project_issue_types`)

Always pass the **exact issue type name** to `jira_create_issue(issue_type=...)` — never use generic `"Subtask"` in `KAIR`.

| Issue Type Name | ID | Hierarchy | Usage in This Skill |
| :--- | :---: | :---: | :--- |
| `Epic` | `10000` | Level 1 (Epic) | Parent container for Stories (e.g., `KAIR-304`, `KAIR-1770`) |
| `Story` | `10003` | Level 0 (Standard) | **Mode A Parent** & **Mode B Target Parent** |
| `Bug` | `10006` | Level 0 (Standard) | Valid parent if user attaches subtasks to an existing Bug |
| `Stage` | `10018` | Level 0 (Standard) | Project stage tracking |
| `Subtask Development` | `10013` | Level -1 (Subtask) | **Default subtask type** for BE, FE, DB, Fullstack, Analysis, Code Review, and dev testing |
| `Subtask QA` | `10012` | Level -1 (Subtask) | Dedicated QA test execution subtask (when explicitly requested) |
| `Subtask UIUX` | `10010` | Level -1 (Subtask) | UI/UX design subtask (when explicitly requested) |
| `Subtask DevSecOps` | `10029` | Level -1 (Subtask) | Infra / CI-CD / security ops subtask (when explicitly requested) |
| `Subtask Product` | `10022` | Level -1 (Subtask) | Product closure / acceptance subtask (e.g., status update) |
| `Subtask Data` | `10011` | Level -1 (Subtask) | Data engineering subtask |
| `Subtask AI` | `10106` | Level -1 (Subtask) | AI/ML engineering subtask |
| `Subtask Data Quality` | `10107` | Level -1 (Subtask) | Data quality verification subtask |

---

## 3. Custom Field IDs & Verified Option IDs

> **Cloud API Note:** `jira_get_field_options` can return `[]` on Siloam Jira Cloud because options are scoped to project contexts. Rely on the verified option IDs below (confirmed from live `KAIR` tickets). If a user requests a Tribe not listed below (e.g., `Clinical` observed on `KAIR-2041`), inspect an existing ticket in that Tribe via `jira_get_issue` or check create metadata before guessing an ID.

| Display Name | Field ID | JSON Type | Verified Values / Option IDs | Example Payload (`additional_fields`) |
| :--- | :--- | :--- | :--- | :--- |
| **Parent** | `parent` | String (Issue Key) | Epic key (for Story) or Story key (for Subtask) | `"parent": "KAIR-304"` or `"parent": "KAIR-1983"` |
| **Tribe.** | `customfield_10136` | Array of Option Objects | `10138` = **PAS** (default in `KAIR`), `10137` = **Corp Function**, `10372` = **AI** | `"customfield_10136": [{"id": "10138"}]` |
| **Start date** | `customfield_10015` | Date String (`YYYY-MM-DD`) | ISO date | `"customfield_10015": "2026-11-23"` |
| **Expected Finish Date** | `customfield_10203` | Date String (`YYYY-MM-DD`) | ISO date (`>= Start date`) | `"customfield_10203": "2026-11-30"` |
| **Task Category** | `customfield_10201` | Option Object | `10379` = **Product**, `10383` = **BAU** | `"customfield_10201": {"id": "10379"}` |
| **Mandays Estimation** | `customfield_10279` | Number (float/int) | Positive decimal/int (e.g., `0.5`, `0.75`, `1`, `2`, `3`) | `"customfield_10279": 1.0` |

---

## 4. Story vs. Subtask Development Field Matrix

| Field | `Story` (`10003`) | `Subtask Development` (`10013`) | Notes |
| :--- | :--- | :--- | :--- |
| `project_key` | **Required (Schema)** | **Required (Schema)** | Default `"KAIR"` |
| `issue_type` | `"Story"` | `"Subtask Development"` | Exact name string |
| `summary` | **Required (Schema)** | **Required (Schema)** | Must pass bracket validation (§5) |
| `parent` | Optional (Recommended) | **Required (Schema)** | Epic for Story (`KAIR-304` default); Story key for Subtask |
| `assignee` | Recommended | **Recommended / Confirm** | Always resolve via `jira_search_assignable_users` or `jira_get_user_profile("me")` |
| `description` | Recommended (Template) | Recommended (Template) | Markdown; see `./assets/story-template.md` & `./assets/subtask-template.md` |
| `customfield_10136` (`Tribe.`) | Recommended | **Mandatory (Workflow)** | Default `[{"id": "10138"}]` (`PAS`) |
| `customfield_10015` (`Start date`) | Recommended | **Mandatory (Workflow)** | `YYYY-MM-DD` |
| `customfield_10203` (`Expected Finish Date`) | Recommended | **Mandatory (Workflow)** | `YYYY-MM-DD` |
| `customfield_10201` (`Task Category`) | Recommended | **Mandatory (Workflow)** | `Product` (`10379`) or `BAU` (`10383`) |
| `customfield_10279` (`Mandays Estimation`) | Optional (usually omitted/null) | **Mandatory (Workflow)** | Only set on Story if user explicitly requests Story-level roll-up |
| `priority` | Optional | Optional | Default `Medium`; set `{"priority": {"name": "High"}}` for P1/urgent fixes |

---

## 5. Observed Bracket Naming Conventions (`KAIR` Ground Truth)

### A. Story Naming Patterns (Mode A)

Use **2 adjacent brackets** with **zero space or hyphen between `][`**, followed by 1 space and a concise action/goal:

1. **Pattern S1 — Domain-First (Standard Feature / Enhancement / Fix):**
   `[<Domain>][<Module/Feature>] <Concise Action/Goal>`
   - Real examples:
     - `KAIR-2088`: `[PAY][NobuQRIS] Migrasi Kontrak Nobu QRIS MPM v1.4.5 dan Perbaikan Penanganan Inquiry Status Pending`
     - `KAIR-1983`: `[PAY][Gateway] Penyelarasan Secret UserDataJwt dan Pencegahan Error Invalid Role`
     - `KAIR-2118`: `[PAY][Report] Perbaikan Perhitungan Sub Total Amount Invoice Non-LOB2`
     - `KAIR-2082`: `[PAY][Queue Management] Fix Empty Data on Invoiced Admission Navigation`
     - `KAIR-2235`: `[PAY][SonarCloud] Remediasi Score Security Ekosistem Repo PAY Menuju Rating A (Batch 1 - Security)`
2. **Pattern S2 — Topic-First (Incident / Operational / BAU Remediation):**
   `[<Short Topic>][<Domain>] <Concise Action/Goal>`
   - Real examples:
     - `KAIR-2106`: `[GetReportTempInvoice Timeout][PAY] Penanganan Timeout 30s Cetak Kwitansi Sementara pada GetReportTempInvoice`
     - `KAIR-2098`: `[ChangePayer Pincang][PAY PAS] Penataan Urutan Eksekusi Recalculate Order Sebelum Update Header Admission`
     - `KAIR-2113`: `[Rotate 8x8 Key][PAY] Rotasi API Key 8x8 pada Integrasi Notifikasi WhatsApp`

### B. Subtask Development Naming Patterns (Mode A & Mode B)

**Canonical Pattern (Preferred):**
`[<Feature/Short Topic>][<Domain>] <Layer> - <repo-or-db> - <ActivityType> <Concise Task>`

- **Standard `<Layer>` values:** `BE`, `FE`, `DB`, `Fullstack`, `QA`, `Infra`.
- **Standard `<repo-or-db>` values:** Exact repository name (e.g., `pay-kairos-ui`, `pay-kairos-gateway`, `pay-kairos-wrapper-emr`, `pay-kairos-digital-payment`, `his-payment-service`, `pas-kairos-be-admission-services`) or DB target (e.g., `paymentsystem`, `paymentsystem (ms_parameter_level2)`).
- **Standard `<ActivityType>` tokens:** `Creating`, `Development`, `Fixing`, `Analysis & Troubleshoot`, `Code Review`, `Testing & QA`, `Review & Testing`, `Configure`, `Enhance`, `Implement`.

Real verified examples from `KAIR`:
- **BE Implementation (`KAIR-2206`, parent `KAIR-1849`):**
  `[Medical Record Emergency][PAY] BE - pay-kairos-wrapper-emr - Creating Wrapper API GET Emergency List Data`
- **BE Bugfix (`KAIR-2090`, parent `KAIR-2088`):**
  `[Nobu QRIS Upgrade][PAY] BE - pay-kairos-digital-payment - Fixing Pemindahan TerminalId ke AdditionalInfo pada V1 dan V2 Generate QRIS`
- **FE Implementation (`KAIR-2095`, parent `KAIR-2088`):**
  `[Nobu QRIS Upgrade][PAY] FE - pay-kairos-ui - Development Penanganan State Pending dan Notifikasi Status QRIS pada Layar Kasir`
- **FE Fix with Module Tag (`KAIR-1926`):**
  `[BIMC Feedback][Membership] FE - pay-kairos-ui - Patient Identification - Fix Data Membership Dissapear after 2nd Pop Up, Implement Parent Badge`
- **Analysis / Forensic RCA (`KAIR-1984`, parent `KAIR-1983`; `KAIR-2207`, parent `KAIR-1035`):**
  `[UserData Secret Sync][PAY] BE - pay-kairos-gateway - Analysis & Troubleshoot Investigasi Forensik Insiden Invalid Role Pasca Deploy Production`
  `[SCO QRIS Nobu][PAY] BE - his-payment-service - Analysis & Troubleshoot Investigasi QRIS Nobu Tidak Auto-Settle Setelah Pembayaran SHBB (NextMQ 403)`
- **DB Analysis / Sync (`KAIR-2218`, parent `KAIR-1379`; `KAIR-2215`, parent `KAIR-1035`):**
  `[Funddock SCO Integration][PAY] DB - paymentsystem (ms_parameter_level2) - Investigasi & Sinkronisasi Midtrans Server Key Org 46 & 47 (Preprod & UAT) Terkait Callback Signature Error`
- **Code Review / Testing & QA (`KAIR-2096`, `KAIR-2102`):**
  `[Nobu QRIS Upgrade][PAY] BE - pay-kairos-digital-payment - Code Review Penyesuaian DTO Kontrak Nobu dan Pencegahan False Success`
  `[ChangePayer Pincang][PAY PAS] BE - pas-kairos-be-admission-services - Testing & QA Validasi Skenario Bulk Edit Payer dan Verifikasi Status PayerNetAmount`

**Mode B Sibling Consistency Rule:**
When adding subtasks to an existing Story, inspect its existing `subtasks` first. Reuse the established `[<Feature>][<Domain>]` prefix used by its sibling subtasks (e.g., `KAIR-1983` Story uses `[PAY][Gateway]` while its subtasks `KAIR-1984..1987` consistently use `[UserData Secret Sync][PAY]`). If the existing Story has single-bracket subtasks (e.g., `[Update Latest Price After Discount] FE - pay-kairos-ui - Implement Refetch` in `KAIR-2220`), normalize to 2 brackets `[<Feature>][PAY]` unless the user explicitly asks to preserve the single-bracket style.

### C. Valid vs. Invalid Summary Examples

| Status | Example | Reason |
| :---: | :--- | :--- |
| **VALID** | `[PAY][Gateway] Penyelarasan Secret UserDataJwt` | Adjacent brackets, zero space between `][`, clear domain + module |
| **VALID** | `[Nobu QRIS Upgrade][PAY] BE - his-payment-service - Fixing Koreksi Tipe ValidTime` | Adjacent brackets + Layer + Repo + Activity + concise task |
| **INVALID** | `[PAY] [Gateway] Penyelarasan Secret UserDataJwt` | Space between `]` and `[` |
| **INVALID** | `[EMR Cashier] - [EMR] Create API Endpoint` | Hyphen separator between brackets (legacy anti-pattern) |
| **INVALID** | `[Go Live][PAY] Go Live Configuration for BIMC (47, 46` | Unclosed parenthesis (always verify balanced delimiters) |
| **INVALID** | `Fix bug payment gateway` | Missing bracket tags, layer, and repository |
| **INVALID** | `[Deployment Production][19 November 2026] Checklist - ...` | Reserved exclusively for `lz-deployment-checklist-preparation` |

---

## 6. `mcp-atlassian` Tool Call Recipes

### A. Fetch Existing Story (Mode B)

```json
{
  "tool": "jira_get_issue",
  "arguments": {
    "issue_key": "KAIR-1983",
    "fields": "summary,issuetype,parent,assignee,description,subtasks,customfield_10136,customfield_10015,customfield_10203,customfield_10201,customfield_10279"
  }
}
```

### B. Resolve Assignee Account ID

For another teammate:
```json
{
  "tool": "jira_search_assignable_users",
  "arguments": {
    "project_key": "KAIR",
    "query": "lutfi"
  }
}
```

For the current authenticated user (*"me"* / *"saya"*):
```json
{
  "tool": "jira_get_user_profile",
  "arguments": {
    "user_identifier": "me"
  }
}
```

### C. Create Parent Story (Mode A)

```json
{
  "tool": "jira_create_issue",
  "arguments": {
    "project_key": "KAIR",
    "issue_type": "Story",
    "summary": "[PAY][Gateway] Penyelarasan Secret UserDataJwt dan Pencegahan Error Invalid Role",
    "assignee": "accountid:<RESOLVED_ACCOUNT_ID>",
    "description": "<Markdown rendered from ./assets/story-template.md>",
    "additional_fields": "{\"parent\": \"KAIR-304\", \"customfield_10136\": [{\"id\": \"10138\"}], \"customfield_10015\": \"2026-11-23\", \"customfield_10203\": \"2026-11-30\", \"customfield_10201\": {\"id\": \"10379\"}}"
  }
}
```

### D. Create Subtask Development (Mode A & Mode B)

```json
{
  "tool": "jira_create_issue",
  "arguments": {
    "project_key": "KAIR",
    "issue_type": "Subtask Development",
    "summary": "[UserData Secret Sync][PAY] BE - pay-kairos-gateway - Fixing Sinkronisasi Secret UserDataJwt",
    "assignee": "accountid:<RESOLVED_ACCOUNT_ID>",
    "description": "<Markdown rendered from ./assets/subtask-template.md>",
    "additional_fields": "{\"parent\": \"KAIR-1983\", \"customfield_10136\": [{\"id\": \"10138\"}], \"customfield_10015\": \"2026-11-23\", \"customfield_10203\": \"2026-11-25\", \"customfield_10201\": {\"id\": \"10379\"}, \"customfield_10279\": 1.0}"
  }
}
```

> **Why NOT `jira_batch_create_issues`?**
> The `mcp-atlassian` `jira_batch_create_issues` schema only accepts `project_key`, `summary`, `issue_type`, `description`, `assignee`, and `components` — it does **not** accept `additional_fields` for `parent` or custom fields (`customfield_10136`, `10015`, `10203`, `10201`, `10279`). Always call `jira_create_issue` per ticket so parent linking and mandatory workflow fields succeed cleanly.

---

## 7. Skill Boundary Matrix (Zero Trigger Overlap)

| Scenario | Correct Skill |
| :--- | :--- |
| Create a general feature/bugfix/improvement `Story` + child `Subtask Development` breakdown | **`lz-jira-story-subtask`** (Mode A) |
| Add 1..N `Subtask Development` (or QA/UIUX/DevSecOps) tickets under an existing `Story` | **`lz-jira-story-subtask`** (Mode B) |
| Scaffold `[Deployment Production][<DD Month YYYY>]` Story + `Checklist -` (6-col PR/Release + Query + Secret) + optional `Deployment Preparation -` subtasks | `lz-deployment-checklist-preparation` |
| Investigate production incident / ECS logs / APM traces (RCA) | `lz-kairos-debugger` |
