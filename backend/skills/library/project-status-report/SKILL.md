---
name: project-status-report
description: Write a status report for a project with progress, risks and next steps. Use it for weekly or monthly reports to a manager or a steering group.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: meetings
  inputs: The project and the period
allowed-tools: search_documents list_documents read_document find_artifacts read_artifact write_document calculate analyze_table
---

# Project status report

1. Look for what happened in the period: minutes, plans, notes and earlier status reports.
2. Decide on the overall state with these rules, and say why:
   - **Green:** time, cost and scope are as planned.
   - **Yellow:** one of them is at risk, and there is a plan for it.
   - **Red:** one of them cannot be kept without a decision from above.
3. Write at most two pages:
   - State and one sentence of reason
   - Done in this period
   - Next, with who and by when
   - Milestones as a table: planned date, expected date, state
   - Risks: what could happen, how likely, what is done about it
   - Decisions that are needed, and by when
4. Save it as a document.

## Rules

- Bad news comes first and in plain words.
- Do not call something done that is only nearly done.
- Mark what you could not find with [to be added].
