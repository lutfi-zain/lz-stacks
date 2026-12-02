<div align="center">

# 🎓 lz-itts-lms

**Zero-overhead automation and monitoring CLI for ITTS Civitas LMS**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Spec: Agent Skills v1](https://img.shields.io/badge/Spec-Agent_Skills_v1-blue)](https://agentskills.io/specification)
[![Python: 3.8+](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Research-Backed](https://img.shields.io/badge/Research-REST_API_%26_PoW_Analysis-green)](#the-research)

</div>

---

## What It Does

`lz-itts-lms` provides fast, deterministic monitoring, schedule tracking, assignment deadline alerts, CBT exam status checks, attendance calculation, and grade querying for the **Institut Teknologi Tangerang Selatan (ITTS)** Civitas LMS portal (`https://lms.itts.ac.id`).

Unlike slow browser scrapers that get tripped by frontend bot protection (TryCap PoW), this skill interfaces directly with the backend Kong REST API gateway (`/v2/`), completing queries in under 200ms.

## How It Works

```mermaid
flowchart TD
    A["User Prompt (cek lms / tugas / jadwal / nilai)"] --> B["Load Credentials (Env Vars or --username/--password)"]
    B --> C{"Cached Session Token Valid?"}
    C -->|"No / Expired (18h)"| D["POST /v2/access_token (college-id: 042015)"]
    C -->|"Yes"| E["Dispatch Subcommand (dashboard / classes / exams / tasks / attendance / grades)"]
    D --> E
    E --> F["Query Kong REST Gateway (/v2/lms/*)"]
    F --> G["Output: Urgency-Sorted Markdown Summary & Alerts"]
```

## The Research

| Source / Standard | Core Principle Applied | Impact on Skill Design |
|---|---|---|
| **Fielding — *REST Architectural Styles* (2000)** | Direct stateless resource access over HTTP outperforms DOM scraping in latency and reliability | Eliminates headless browser overhead (< 200ms per query) |
| **OAuth 2.0 Password Grant & Token Caching (RFC 6749)** | Short-lived bearer tokens cached outside version control prevent repeated auth roundtrips | Stores 18h tokens in `~/.local/state/itts-lms/session.json` with `0600` permissions |
| **OWASP Secrets Management Cheat Sheet** | Never embed credentials or tokens in source repositories or documentation | Enforces env vars (`ITTS_LMS_USERNAME`, `ITTS_LMS_PASSWORD`) and read-only defaults |

## Quick Start

### 1. Configure Authentication

Provide your student credentials via environment variables (or pass `--username` and `--password` on first run):

```bash
export ITTS_LMS_USERNAME="<NIM>"
export ITTS_LMS_PASSWORD="<PASSWORD>"
```

### 2. Available Commands

```bash
# Executive summary: classes, active quizzes, and alerts
python3 ./scripts/lms.py dashboard

# View enrolled courses, SKS, lecturers, and schedules
python3 ./scripts/lms.py classes

# Check upcoming and ongoing quizzes / exams with remaining time
python3 ./scripts/lms.py exams

# Check pending assignments across all courses
python3 ./scripts/lms.py tasks

# View attendance records and presence percentage
python3 ./scripts/lms.py attendance

# List 16 meeting sessions for a course
python3 ./scripts/lms.py meetings <CLASS_ID>

# List and download lecture materials
python3 ./scripts/lms.py materials <CLASS_ID>

# Check semester academic grades
python3 ./scripts/lms.py grades
```

## Installation

```bash
npx skills add lutfi-zain/lz-stacks --skill lz-itts-lms
```

## Usage

```text
/skill:lz-itts-lms

# Example prompts:
"cek lms itts hari ini"
"ada tugas lms itts yang mau deadline?"
"cek jadwal kuliah itts semester ini"
"cek absensi itts dan nilai"
```

## File Structure

```text
lz-itts-lms/
├── SKILL.md                          # Core skill instructions and workflow
├── README.md                         # This file
├── scripts/
│   └── lms.py                        # Zero-dependency Python 3 REST CLI
└── references/
    └── api-specification.md          # Backend Kong REST API endpoint catalog
```

---

<div align="center">
Built with 🎓 by <a href="https://github.com/lutfi-zain">Lutfi Zain</a>
</div>
