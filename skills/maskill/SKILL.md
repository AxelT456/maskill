---
name: maskill
description: Orchestrates structured developer learning roadmaps, skill-gap diagnostics, isolated learning tracks, spaced-review concept word banks, and refresher exams through a lightweight local control plane. Use when a developer wants to learn a technical topic or target role, diagnose current skill gaps, create or refine a phased study roadmap, track learning progress across separate domains, review due concepts, or generate self-contained teaching and examination briefs for sub-agents or external AI agents.
license: MIT
compatibility: Requires Python 3.9+ for bundled state scripts; supports manual file editing fallback without shell access.
metadata:
  author: maskill
  version: "0.1.0"
---

# maskill — Learning Control Plane

`maskill` is a portable **Learning Control Plane** for developers. It manages global learning preferences, isolated learning tracks under `~/.maskill/` (or `$MASKILL_HOME`), phased roadmaps, spaced-review word banks, tool recommendations, and compact progress records.

## Core Architecture Rule: Control Plane vs. Execution Plane

Strictly separate orchestration from teaching and examining:

- **`maskill` (Control Plane)** owns learner preferences, track isolation, roadmap design, tool/resource proposals, brief generation, and deterministic state updates.
- **Sub-agents or external agents (Execution Plane)** run diagnostic interviews, teach scoped milestones, and administer refresher exams, returning a compact JSON **Result Payload** matching `assets/result-payload.json`.
- Never store full conversation transcripts in `~/.maskill/`. Persist only forward-looking structured state (`meta.json`, `roadmap.json`, `word-bank.json`, `progress.json`, and optional `guides/`).

## Quick State Inspection

Before taking action on an existing learner setup, inspect current state with minimal token overhead:

```bash
python3 scripts/maskill_state.py preferences get
python3 scripts/maskill_state.py status --format text
```

If shell execution is unavailable in the host environment, read and edit `~/.maskill/` files directly following `references/state-schema.md`.

---

## Workflows

### 1. Preferences Setup (Harness Layer)

Use when onboarding a learner or updating global preferences shared across all tracks and agents.

1. Check current preferences: `python3 scripts/maskill_state.py preferences get`.
2. Ask concisely for missing profile fields: preferred language, current or target role, explanation depth (`concise`, `practical`, `deep`), learning style (`hands-on`, `socratic`, `theory-first`), time budget, and preferred tools.
3. Persist updates:
   ```bash
   python3 scripts/maskill_state.py preferences set \
     --language en --role "Backend Engineer" --depth practical \
     --style hands-on --time-budget "45m/day" --tools "Docker,Terraform,Python"
   ```
4. Inject `preferences.json` into every brief generated in Workflows 2 and 4.

### 2. Track Initialization and Diagnostic Evaluation

Use when the learner introduces a new domain or role objective (for example, `cloud` or `design-patterns`).

1. Derive a safe track slug matching `^[a-z0-9][a-z0-9-]{0,63}$` and initialize the isolated track:
   ```bash
   python3 scripts/maskill_state.py track init <slug> \
     --objective "<objective>" --target-role "<role>"
   ```
2. Read `references/diagnostic-protocol.md` and `assets/diagnostic-brief.md`.
3. Assemble a **Diagnostic Brief** populated with `preferences.json` and track metadata.
4. Execute via the appropriate plane:
   - **Sub-agent mode**: Delegate the brief to an isolated evaluator sub-agent when the host runtime supports sub-agents.
   - **External-agent fallback**: Output the assembled brief so the learner can run it in any external agent and bring back the JSON Result Payload.
5. Ingest the returned diagnostic payload via Workflow 5 before drafting a roadmap.

### 3. Roadmap Design and Mandatory User Approval

Use after ingesting diagnostic results (or when the learner explicitly skips diagnosis with a known baseline level).

1. Read `references/roadmap-design.md` and inspect active gaps and strengths (`status <slug>`).
2. Draft a phased roadmap (`2-4` phases, `2-4` scoped milestones per phase) targeting open gaps, skipping verified strengths, and proposing concrete `recommended_tools` per milestone.
3. **Mandatory Human-in-the-Loop Gate**: Present the draft phases, milestones, tools, and starter word-bank terms to the learner. Ask for approval or requested edits before writing any roadmap file.
4. Once explicitly approved, save the roadmap:
   ```bash
   python3 scripts/maskill_state.py roadmap set <slug> --file <roadmap.json>
   ```
5. Optionally seed starter vocabulary with `python3 scripts/maskill_state.py wordbank upsert <slug> --file <terms.json>`.

### 4. Delegated Teaching and Refresher Exam Briefs

Use when advancing the active milestone or reviewing due word-bank concepts.

1. Inspect track status and due concepts:
   ```bash
   python3 scripts/maskill_state.py status <slug>
   python3 scripts/maskill_state.py wordbank list <slug> --due
   ```
2. Read `references/spaced-review.md` if due terms exist (recommend a refresher exam when 3+ terms are due, at a phase boundary, or on request).
3. Read `references/brief-contracts.md` and select the template:
   - Active milestone lesson -> `assets/teaching-brief.md`
   - Retention / refresher check -> `assets/exam-brief.md`
4. Populate all placeholders from `preferences.json`, `roadmap.json`, `progress.json`, and `word-bank.json`, keeping the **Required Return Contract** intact.
5. Delegate to a fresh sub-agent (tutor or examiner) if supported; otherwise present the copy-ready brief for an external agent and await the returned Result Payload.

### 5. Result Payload Validation and Ingestion

Use whenever a diagnostic, teaching, or exam Result Payload returns from a sub-agent or the learner.

1. Validate the payload strictly before mutating state:
   ```bash
   python3 scripts/validate_payload.py --file <payload.json>
   ```
2. If validation fails, report the exact errors and request a corrected payload. Do not partially update state.
3. Ingest the validated payload atomically:
   ```bash
   python3 scripts/maskill_state.py ingest <slug> --file <payload.json>
   ```
4. Confirm the updated status (`status <slug> --format text`) and propose the next logical action (approve roadmap, advance to next milestone, or schedule a refresher exam).

---

## Progressive Disclosure Index

Load supporting files only when required by the active workflow:

- `references/state-schema.md` — JSON schemas for `~/.maskill/` files and manual no-shell fallback rules.
- `references/diagnostic-protocol.md` — Role-based vs. topic-based diagnostic guidelines and baseline classification.
- `references/roadmap-design.md` — Phased roadmap sizing, tool proposals, and mandatory user approval workflow.
- `references/brief-contracts.md` — Brief assembly rules, delegation modes, and Result Payload contract.
- `references/spaced-review.md` — Mastery levels (`0-3`), review intervals (`1/3/7/21` days), and exam triggers.
- `assets/diagnostic-brief.md`, `assets/teaching-brief.md`, `assets/exam-brief.md` — Portable execution brief templates.
- `assets/result-payload.json` — Canonical valid JSON Result Payload example.
- `scripts/maskill_state.py`, `scripts/validate_payload.py` — Zero-dependency Python 3.9+ state CLI and validator.
