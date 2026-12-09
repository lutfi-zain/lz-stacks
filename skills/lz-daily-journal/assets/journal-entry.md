---
type: Journal Entry
title: "{{TITLE}}"
description: "{{ONE_LINE_SUMMARY}}"
tags: [journal-entry, "{{AGENT}}"]
status: stable
generated: { by: "{{ACTOR}}", at: "{{GENERATED_AT}}" }
usage_window: { from: "{{PERIOD_FROM}}", to: "{{PERIOD_TO}}" }
sources:
  - id: "{{SOURCE_ID}}"
    resource: "{{SESSION_HISTORY_PATH_OR_URI}}"
    title: "{{SESSION_TITLE}}"
    author: "{{AGENT}}"
    usage_count: {{TURN_COUNT}}
---

# Overview

Work summary for `{{TITLE}}` (`{{AGENT}}`, `{{DURATION}}`).[^{{SOURCE_ID}}]

# Work Done

- {{ITEM_1}}
- {{ITEM_2}}

# Key Findings

| Finding | Confidence | Source |
|---------|------------|--------|
| {{FINDING}} | {{LEVEL}} | [^{{SOURCE_ID}}] |

# Decisions Made

| Decision | Rationale | Alternatives |
|----------|-----------|--------------|
| {{DECISION}} | {{WHY}} | {{OTHER}} |

# Artifacts

| File | Action | Description |
|------|--------|-------------|
| {{PATH}} | {{CREATE/EDIT}} | {{DESC}} |

# Effort & Blockers

- **Time Spent:** {{HOURS}}h
- **Energy / Focus / Satisfaction:** {{ENERGY}} / {{FOCUS}} / {{SATISFACTION}}
- **Blockers:** {{BLOCKER}}

# Next Steps

- [ ] {{TASK}}

[^{{SOURCE_ID}}]: {{SESSION_TITLE}} (`{{SESSION_HISTORY_PATH_OR_URI}}`)
