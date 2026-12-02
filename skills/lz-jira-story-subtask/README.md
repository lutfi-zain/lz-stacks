# lz-jira-story-subtask

Agent skill for creating structured Jira **Story** and **Subtask Development** tickets in Siloam Hospitals Kairos (`KAIR`) via `mcp-atlassian`, grounded in live `KAIR` Jira conventions.

## Capabilities

- **Mode A — Story + Subtask Breakdown:** Creates a new `Story` (`10003`) linked to an Epic (default `KAIR-304` *BAU & Improvement*) and scaffolds 1..N child `Subtask Development` (`10013`) tickets across layers (`BE`, `FE`, `DB`, `Fullstack`, `QA`, `Infra`).
- **Mode B — Subtask Under Existing Story:** Fetches an existing Story via `jira_get_issue`, inspects its context and sibling subtask naming conventions, and creates 1..N child `Subtask Development` (or other valid `KAIR` subtask type) tickets linked to that Story.
- **Interactive Clarification Gate:** Prompts concisely for missing required details (mode, scope/layer/repo, assignee, dates, mandays, Task Category, Tribe) without guessing.
- **Strict KAIR Standards:** Enforces adjacent `[A][B]` bracket naming, resolves every assignee via `jira_search_assignable_users` / `jira_get_user_profile`, populates mandatory workflow custom fields (`customfield_10136`, `10015`, `10203`, `10201`, `10279`), and outputs Jira links plus Excel `=HYPERLINK(...)` formulas.

> **Scope Boundary:** For production deployment release packages (`[Deployment Production][<Date>]` Story + 6-column PR/Release Checklist + Preparation subtasks), use **`lz-deployment-checklist-preparation`** instead.

## Directory Structure

```text
lz-jira-story-subtask/
├── SKILL.md                          # Core skill instructions and workflow
├── README.md                         # Human-readable overview & usage examples
├── references/
│   └── jira-kair-standards.md        # Live-verified KAIR issue types, custom fields, naming rules & MCP payloads
└── assets/
    ├── story-template.md             # Markdown template for Story descriptions
    └── subtask-template.md           # Markdown templates for Subtask Development (Implementation & Analysis variants)
```

## Quick Start Examples

### Mode A — Create a New Story + Subtask Development Breakdown

```text
/create-story
Buatkan Story di KAIR (Epic KAIR-304) tentang perbaikan timeout cetak kwitansi sementara
pada endpoint GetReportTempInvoice beserta 2 Subtask Development:
1. BE - pay-kairos-wrapper-hope (1 md) assign ke Lutfi
2. FE - pay-kairos-ui (0.5 md) assign ke Bimantara
Category: BAU, Start: 2026-11-24, Finish: 2026-11-27, Tribe: PAS.
```

### Mode B — Attach Subtask Development Under an Existing Story

```text
/create-subtask
Tambahkan 1 Subtask Development (Analysis & Troubleshoot) di bawah Story KAIR-1035
untuk investigasi timeout callback Nobu QRIS di his-payment-service (BE).
Assignee: saya, Mandays: 0.5, Category: BAU, Start: 2026-11-24, Finish: 2026-11-24.
```

## Trigger Phrases

- `/create-story`, `/create-subtask`
- `"create jira story"`, `"create subtask development"`, `"add subtask under story"`, `"break down story into subtasks"`
- `"buat story jira"`, `"buat subtask development"`, `"tambah subtask ke story"`
