---
name: lz-jira-story-subtask
description: >
  Create structured Jira Story and Subtask Development tickets in Siloam Kairos
  (KAIR) via mcp-atlassian. Supports two modes — Mode A scaffolds a new Story
  with 1..N child Subtask Development breakdowns (BE, FE, DB, Fullstack, QA,
  Analysis), and Mode B fetches an existing Story to attach 1..N new Subtask
  Development tickets inheriting its bracket prefix and context. Enforces KAIR
  bracket naming, mandatory custom fields, assignee lookup, and Markdown
  templates. Load this skill when asked to "/create-story", "/create-subtask",
  "create jira story", "create subtask development", "add subtask under story",
  "break down story into subtasks", "buat story jira", "buat subtask development",
  or "tambah subtask ke story". Do NOT load for production deployment release
  packages or [Deployment Production] checklists (use
  lz-deployment-checklist-preparation instead).
license: MIT
---

# Jira Story & Subtask Development Creator

Standardized workflow for creating general Siloam Kairos (`KAIR`) Jira Stories and `Subtask Development` breakdowns via `mcp-atlassian` — enforcing observed Kairos bracket naming, verified custom fields, accurate assignee resolution, and clean Markdown descriptions.

## When to Use

- **Mode A (Story + Subtask Breakdown):** User wants to create a new feature, bugfix, remediation, or improvement `Story` together with 1..N child `Subtask Development` tickets (e.g., BE, FE, DB, Analysis, Testing).
- **Mode B (Subtask Under Existing Story):** User provides an existing Story key or Jira URL (e.g., `KAIR-1983`, `KAIR-1849`, `KAIR-1035`) and wants to attach 1..N new `Subtask Development` (or other valid KAIR subtask type) ticket(s) under it.
- **Explicit triggers:** `/create-story`, `/create-subtask`, *"create jira story"*, *"create subtask development"*, *"add subtask under story"*, *"break down story into subtasks"*, *"buat story jira"*, *"buat subtask development"*, *"tambah subtask ke story"*.

## When NOT to Use

- **Production Deployment Packages & Checklists:** Creating `[Deployment Production][<DD Month YYYY>]` Parent Stories, `Checklist -` subtasks (PR/Release/Query/Secret tables), or `Deployment Preparation -` subtasks — use `lz-deployment-checklist-preparation` instead.
- **Root-Cause Investigation / Debugging:** Analyzing AWS ECS logs, APM traces, or DB incidents — use `lz-kairos-debugger` first, then optionally invoke this skill to log the resulting Story/Subtask.
- **Architecture / Spec Documentation Only:** Writing OKF bundles or standalone tech docs without creating Jira issues — use `okf` or `lz-tech-doc-architect`.

## Inputs

Collect only what is missing via the Interactive Clarification Gate (never fabricate required metadata):

| Input | Mode A (Story + Subtasks) | Mode B (Existing Story) | Default / Notes |
| :--- | :---: | :---: | :--- |
| **Project Key** | Required | Inferred from Story key | Default `KAIR` (confirm if other project) |
| **Parent Epic** | Optional | Inherited (read-only) | Default `KAIR-304` (*BAU & Improvement*) in `KAIR`; confirm override |
| **Parent Story Key / URL** | Generated in Step 5 | **Required** | e.g., `KAIR-1983` or `https://ict-siloamhospitals.atlassian.net/browse/KAIR-1983` |
| **Scope / Goal & Breakdown** | **Required** | **Required** | Feature/issue summary, target layer(s) (`BE`, `FE`, `DB`, `Fullstack`, `QA`, `Infra`), repo(s), and task list |
| **Subtask Issue Type** | Optional | Optional | Default `Subtask Development` (`10013`); supports other KAIR subtask types if explicitly requested |
| **Assignee(s)** | Required / Confirm | Required / Confirm | Display name or email — **always** resolve `accountId` via `mcp-atlassian` |
| **Start Date (`customfield_10015`)** | Recommended | **Mandatory** on Subtask | ISO `YYYY-MM-DD` (confirm if not given) |
| **Expected Finish Date (`customfield_10203`)** | Recommended | **Mandatory** on Subtask | ISO `YYYY-MM-DD` (confirm if not given) |
| **Mandays Estimation (`customfield_10279`)** | Optional on Story / **Mandatory** on Subtask | **Mandatory** on Subtask | Positive number/float (e.g., `0.5`, `0.75`, `1`, `2`, `3`) |
| **Task Category (`customfield_10201`)** | Recommended | **Mandatory** on Subtask | `Product` (`10379`) or `BAU` (`10383`) |
| **Tribe. (`customfield_10136`)** | Recommended | **Mandatory** on Subtask | Default `PAS` (`10138`) in `KAIR`; confirm override (`Corp Function`, `AI`, etc.) |
| **Description Style** | Optional | Optional | Story uses `./assets/story-template.md`; Subtask picks Implementation vs Analysis variant in `./assets/subtask-template.md` |

## Output Structure

After creating the Jira ticket(s), present a concise summary containing:

1. **Created Tickets Table:**

| Key | Type | Summary | Parent | Assignee | Mandays | Link |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `KAIR-XXXX` | Story | `[PAY][<Module>] <Title>` | `KAIR-304` | `<Name>` | — | [KAIR-XXXX](https://ict-siloamhospitals.atlassian.net/browse/KAIR-XXXX) |
| `KAIR-XXXY` | Subtask Development | `[<Feature>][PAY] BE - <repo> - <Task>` | `KAIR-XXXX` | `<Name>` | `1` | [KAIR-XXXY](https://ict-siloamhospitals.atlassian.net/browse/KAIR-XXXY) |

2. **Copy-Paste Excel / Google Sheets Formulas** (optional quick block, semicolon delimiter per Siloam sheet convention):

```excel
=HYPERLINK("https://ict-siloamhospitals.atlassian.net/browse/KAIR-XXXX"; "KAIR-XXXX")
=HYPERLINK("https://ict-siloamhospitals.atlassian.net/browse/KAIR-XXXY"; "KAIR-XXXY")
```

## Process

Before calling any Jira write tool, load `./references/jira-kair-standards.md` for verified IDs, custom field payloads, and bracket rules.

### Step 1 — Detect Mode & Run Interactive Clarification Gate

1. **Determine Mode:**
   - **Mode A:** User wants a new `Story` (with or without child subtasks).
   - **Mode B:** User gives an existing `Story` key/URL to attach 1..N subtasks under.
   - If ambiguous (e.g., *"buatkan subtask untuk fitur X"* with no Story key), ask explicitly whether to create a new Story (Mode A) or attach under an existing Story key (Mode B).
2. **Ask Only Missing Required Fields in One Compact Turn:**
   - Do not guess dates, mandays, assignees, or Task Category (`Product` vs `BAU`).
   - Group all missing questions cleanly (use `ask_question` or a short numbered list):
     - Mode / Parent Story key (if Mode B) or Parent Epic (Mode A, default `KAIR-304`)
     - Scope, affected layer (`BE`, `FE`, `DB`, `Fullstack`, `QA`, `Infra`), and repo name(s)
     - Assignee(s) per ticket (or confirm `"me"` for current authenticated user)
     - `Start date`, `Expected Finish Date`, `Mandays Estimation` per subtask, `Task Category` (`Product` / `BAU`), and `Tribe.` (default `PAS` for `KAIR`)
   - If the user already supplied all required values in their prompt, skip asking redundant questions.

### Step 2 — Fetch Live Context & Resolve Assignees

1. **Mode B — Inspect Parent Story First:**
   - Call `jira_get_issue(issue_key="<STORY_KEY>", fields="summary,issuetype,parent,assignee,description,subtasks,customfield_10136,customfield_10015,customfield_10203,customfield_10201,customfield_10279")`.
   - Verify the target issue is a valid non-subtask parent (e.g., `Story`, `Bug`). Reject attaching a subtask to another subtask or an Epic directly.
   - Extract:
     - Existing bracket prefix(es) from the Parent Story summary and any existing sibling subtasks so new subtasks stay 100% consistent.
     - Existing `Tribe.`, `Task Category`, and sprint/date context as suggested defaults (still confirm if user specified different values).
2. **Mode A — Verify Epic (if non-default or explicitly provided):**
   - If user specifies an Epic other than `KAIR-304`, validate it with `jira_get_issue(issue_key="<EPIC_KEY>", fields="summary,issuetype")` to confirm `issuetype == "Epic"`.
3. **Resolve Every Assignee (NEVER Guess Account IDs):**
   - If assignee is the user themselves (*"saya"*, *"me"*, *"assign ke aku"*): call `jira_get_user_profile(user_identifier="me")`.
   - For any other name/email: call `jira_search_assignable_users(project_key="<PROJECT_KEY>", query="<name-or-email>")` (or `issue_key` in Mode B).
   - If multiple users match, ask the user to disambiguate before creating tickets.
   - If zero users match, ask the user for the exact email/display name; never pass an unverified string.

### Step 3 — Construct & Validate Bracket Naming and Descriptions

1. **Enforce Strict `KAIR` Bracket Naming (see `./references/jira-kair-standards.md`):**
   - **Zero space or hyphen between adjacent brackets:** `[A][B] ...` — NEVER `[A] [B]` or `[A] - [B]`.
   - **Balanced brackets & parentheses:** Check every `[` has `]` and every `(` has `)`.
   - **Never use `[Deployment Production]`:** Reserved exclusively for `lz-deployment-checklist-preparation`.
   - **Story Summary Patterns (Mode A):**
     - Standard feature/module: `[<Domain>][<Module>] <Concise Action/Goal>` (e.g., `[PAY][Gateway] Penyelarasan Secret UserDataJwt dan Pencegahan Error Invalid Role`).
     - Incident/topic-first: `[<Short Topic>][<Domain>] <Concise Action/Goal>` (e.g., `[GetReportTempInvoice Timeout][PAY] Penanganan Timeout 30s Cetak Kwitansi Sementara`).
   - **Subtask Development Summary Pattern (Mode A & Mode B):**
     - Canonical format: `[<Feature/Short Topic>][<Domain>] <Layer> - <repo-or-db> - <ActivityType> <Concise Task>`
     - Example (BE): `[Medical Record Emergency][PAY] BE - pay-kairos-wrapper-emr - Creating Wrapper API GET Emergency List Data`
     - Example (FE): `[Nobu QRIS Upgrade][PAY] FE - pay-kairos-ui - Development Penanganan State Pending pada Layar Kasir`
     - Example (Analysis): `[UserData Secret Sync][PAY] BE - pay-kairos-gateway - Analysis & Troubleshoot Investigasi Forensik Insiden Invalid Role`
     - Example (DB): `[Funddock SCO Integration][PAY] DB - paymentsystem (ms_parameter_level2) - Investigasi & Sinkronisasi Midtrans Server Key`
     - In **Mode B**, align the bracket prefix with existing sibling subtasks on the Parent Story when consistent; normalize broken/unbalanced brackets while preserving the feature tag.
2. **Draft Clean Markdown Descriptions:**
   - Load `./assets/story-template.md` for new Stories (Mode A). Fill all known sections factually; omit or mark `[TBD]` only where confirmed optional.
   - Load `./assets/subtask-template.md` for Subtasks:
     - Use **Variant A (Implementation / Fixing / Review / Testing)** for build/fix/QA tasks.
     - Use **Variant B (Analysis / Investigation / Troubleshoot)** for RCA, audit, or research tasks.
     - If the user explicitly requests a minimal or empty description (e.g., quick tracking ticket), honor that preference.
   - Never hardcode real credentials, tokens, or secrets in descriptions (redact with `<REDACTED>`).

### Step 4 — Pre-Creation Confirmation Plan

Before invoking `jira_create_issue`, present a compact preview table of all ticket(s) to be created (Summary, Issue Type, Parent, Assignee, Dates, Mandays, Task Category, Tribe) and ask for confirmation unless the user explicitly instructed to create immediately with complete parameters.

### Step 5 — Execute Ticket Creation via `mcp-atlassian`

1. **Always use `jira_create_issue` (NOT `jira_batch_create_issues`):**
   - `jira_batch_create_issues` does not expose `additional_fields` for `parent` or `KAIR` custom fields (`customfield_10136`, `10015`, `10203`, `10201`, `10279`).
2. **Mode A Execution Order:**
   - First create the Parent `Story` with `issue_type="Story"` and `additional_fields` containing `parent` (Epic key, e.g., `"KAIR-304"`) plus Story custom fields (`customfield_10136`, `customfield_10015`, `customfield_10203`, `customfield_10201`; omit `customfield_10279` unless user explicitly requested Story-level mandays).
   - Capture the newly returned `<STORY_KEY>`.
   - Then create each child `Subtask Development` with `issue_type="Subtask Development"` (or requested KAIR subtask type) and `additional_fields` containing `"parent": "<STORY_KEY>"` plus all 5 mandatory custom fields (`customfield_10136`, `customfield_10015`, `customfield_10203`, `customfield_10201`, `customfield_10279`).
3. **Mode B Execution Order:**
   - Directly create 1..N child `Subtask Development` ticket(s) via `jira_create_issue` with `additional_fields` setting `"parent": "<EXISTING_STORY_KEY>"` and all 5 mandatory custom fields.
4. **Error Handling:**
   - If Jira rejects a custom field or option ID, inspect the returned error, verify schema via `jira_get_create_fields(project_key="<KEY>", issue_type_id="<ID>")`, inform the user, and retry only after correcting the payload.

### Step 6 — Verify & Deliver Final Summary

1. Confirm every `jira_create_issue` call returned a valid key (`KAIR-XXXX`) and browse URL.
2. Output the structured Created Tickets Table + optional copy-paste Excel `=HYPERLINK(...)` formulas per `## Output Structure`.

## Critical Rules

- **NEVER overlap with deployment checklists:** If the user asks for `[Deployment Production]`, deployment checklists, PR/Release tables, or production release packaging, stop and route to `lz-deployment-checklist-preparation`.
- **NEVER guess assignee account IDs:** Always resolve via `jira_search_assignable_users` or `jira_get_user_profile(user_identifier="me")`.
- **NEVER create a `Subtask Development` without all 5 workflow fields:** Always include `parent`, `customfield_10136` (Tribe.), `customfield_10015` (Start date), `customfield_10203` (Expected Finish Date), `customfield_10201` (Task Category), and `customfield_10279` (Mandays Estimation).
- **NEVER use generic `issue_type="Subtask"` in `KAIR`:** Always pass the exact `KAIR` subtask name (`"Subtask Development"` by default, or another verified `KAIR` subtask type from `./references/jira-kair-standards.md`).
- **NEVER use `jira_batch_create_issues` for `KAIR` Story/Subtask creation:** Use `jira_create_issue` so `parent` and `additional_fields` custom fields are reliably persisted.
- **NEVER violate bracket hygiene:** Enforce adjacent brackets `[A][B]` (zero space/hyphen between `][`), balanced delimiters, and consistent prefix inheritance between Story and Subtasks.
- **NEVER include raw secrets or credentials** in Jira descriptions or curl snippets (always mask as `<REDACTED>`).
- **NEVER fabricate dates, mandays, or scope:** Use the Interactive Clarification Gate whenever required inputs are missing.

## References & Assets

- `./references/jira-kair-standards.md` — Verified `KAIR` issue type IDs, custom field & option IDs, Story vs Subtask field matrix, real bracket naming patterns (valid vs invalid), and `mcp-atlassian` JSON payload recipes.
- `./assets/story-template.md` — Markdown description template for `Story` grounded in live `KAIR` tickets.
- `./assets/subtask-template.md` — Markdown description templates for `Subtask Development` (Implementation/Fix and Analysis/Troubleshoot variants).
