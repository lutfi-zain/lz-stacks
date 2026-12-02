<div align="center">

# 📋 lz-jira-story-subtask

**Structured Jira Story and Subtask Development creator for Siloam Kairos (`KAIR`) via `mcp-atlassian`**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Spec: Agent Skills v1](https://img.shields.io/badge/Spec-Agent_Skills_v1-blue)](https://agentskills.io/specification)
[![Research-Backed](https://img.shields.io/badge/Research-Agile_Work_Breakdown-green)](#the-research)

</div>

---

## What It Does

`lz-jira-story-subtask` standardizes creating general Siloam Kairos (`KAIR`) Jira **Stories** (`10003`) and **Subtask Development** (`10013`) breakdowns via `mcp-atlassian` — enforcing adjacent `[A][B]` bracket naming, verified custom fields, live assignee resolution, and clean Markdown descriptions.

- **Mode A — Story + Subtask Breakdown:** Creates a new `Story` linked to an Epic (default `KAIR-304`) and scaffolds 1..N child `Subtask Development` tickets across layers (`BE`, `FE`, `DB`, `Fullstack`, `QA`, `Infra`).
- **Mode B — Subtask Under Existing Story:** Fetches an existing Story via `jira_get_issue`, inherits its bracket prefix and sibling conventions, and attaches 1..N new `Subtask Development` tickets.

> **Scope Boundary:** For production deployment release packages (`[Deployment Production][<Date>]` Story + 6-column PR/Release Checklist + Preparation subtasks), use **`lz-deployment-checklist-preparation`** instead.

## How It Works

```mermaid
flowchart TD
    A["User Request (/create-story or /create-subtask)"] --> B["Step 1: Detect Mode (Mode A vs Mode B) & Clarification Gate"]
    B --> C{"All Required Fields Present?"}
    C -->|"No"| D["Ask Missing Metadata Once (Dates, Mandays, Category, Tribe, Assignee)"]
    D --> C
    C -->|"Yes"| E["Step 2: Fetch Parent Context & Resolve Assignees via mcp-atlassian"]
    E --> F["Step 3: Validate Adjacent [A][B] Brackets & Draft Markdown Descriptions"]
    F --> G["Step 4: Present Pre-Creation Preview Table"]
    G --> H["Step 5: Execute jira_create_issue (Story then Subtasks)"]
    H --> I["Output: Created Tickets Table & Excel =HYPERLINK Formulas"]
```

## The Research

| Source / Standard | Core Principle Applied | Impact on Skill Design |
|---|---|---|
| **Agile Work Breakdown & INVEST Criteria** | Decomposing Stories into layer-specific subtasks improves estimation accuracy and parallel ownership | Enforces `BE`/`FE`/`DB`/`QA` breakdown with mandatory `Mandays Estimation` |
| **Atlassian Jira Cloud REST & MCP Schema** | Batch creation omits `parent` and `additional_fields` custom field bindings | Mandates sequential `jira_create_issue` with verified custom field IDs |
| **Release & Audit Traceability (DORA)** | Consistent ticket prefixes and resolved `accountId`s prevent orphan or untraceable work items | Enforces adjacent `[A][B]` bracket hygiene and live assignee lookup |

## Installation

```bash
npx skills add lutfi-zain/lz-stacks --skill lz-jira-story-subtask
```

## Usage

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

## File Structure

```text
lz-jira-story-subtask/
├── SKILL.md                          # Core skill instructions and 6-step workflow
├── README.md                         # This file
├── references/
│   └── jira-kair-standards.md        # Verified KAIR issue types, custom fields, naming rules & MCP payloads
└── assets/
    ├── story-template.md             # Markdown template for Story descriptions
    └── subtask-template.md           # Markdown templates for Subtask Development (Implementation & Analysis)
```

---

<div align="center">
Built with 📋 by <a href="https://github.com/lutfi-zain">Lutfi Zain</a>
</div>
