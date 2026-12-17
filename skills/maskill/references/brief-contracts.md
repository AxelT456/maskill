# Brief Generation and Result Ingestion Contracts

`maskill` operates strictly as the **Control Plane**. Actual diagnostic interviews, lessons, and refresher exams are executed through self-contained briefs handed to sub-agents or external agents.

## 1. Assembling a Brief

Select the matching template from `assets/`:
- Diagnostic evaluation: `assets/diagnostic-brief.md`
- Scoped milestone lesson: `assets/teaching-brief.md`
- Retention / refresher exam: `assets/exam-brief.md`

Before emitting or delegating a brief, replace every `{{PLACEHOLDER}}` with live state:
1. Load global preferences (`scripts/maskill_state.py preferences get`) and fill `LANGUAGE`, `ROLE`, `DEPTH`, `STYLE`, `TIME_BUDGET`, and `TOOLS`.
2. Load track context (`status <slug>`, `roadmap show <slug>`, `wordbank list <slug>`) and fill `TRACK_SLUG`, `OBJECTIVE`, `TARGET_ROLE`, `BASELINE_LEVEL`, `MILESTONE_ID`, `MILESTONE_TITLE`, `MILESTONE_DESCRIPTION`, `RECOMMENDED_TOOLS`, `ACTIVE_GAPS`, and relevant or due terms.
3. Preserve the **Required Return Contract** JSON block verbatim so the receiving agent knows the exact schema to output.

---

## 2. Two Execution Modes

### Mode A: Sub-Agent Delegation (Preferred when supported)
- Spawn an isolated sub-agent (evaluator, tutor, or examiner) with the assembled brief.
- Let the sub-agent interact with the learner (or execute the assessment) within that scoped mission and return the final JSON Result Payload.

### Mode B: Portable External-Agent Handoff (Universal Fallback)
- Present the assembled brief directly to the learner as a copy-ready Markdown block so they can paste it into any other agent (Claude, Codex, Gemini, ChatGPT, or another session).
- Tell the learner to paste the returned JSON Result Payload back into `maskill` when finished.

---

## 3. Result Payload Contract

Every execution agent returns a JSON object conforming to `assets/result-payload.json` and validated by `scripts/validate_payload.py`.

| Field | Required | Rules |
| :--- | :--- | :--- |
| `kind` | Yes | `"diagnostic"`, `"teaching"`, or `"exam"` |
| `track` | Yes | Valid slug matching target track (`^[a-z0-9][a-z0-9-]{0,63}$`) |
| `summary` | Yes | Non-empty string (1-2 sentences) |
| `milestone_id` | Conditional | Non-empty string; required when `milestone_status` is provided |
| `milestone_status` | Optional | `"pending"`, `"in_progress"`, or `"done"` |
| `baseline_level` | Optional | `"beginner"`, `"foundational"`, `"intermediate"`, or `"advanced"` (updates `meta.json` when `kind == "diagnostic"`) |
| `score` | Optional | Finite number from `0` to `100` |
| `strengths` | Optional | List of non-empty strings |
| `gaps` | Optional | List of non-empty strings added to `active_gaps` |
| `resolved_gaps` | Optional | List of non-empty strings removed from `active_gaps` |
| `recommended_tools` | Optional | List of non-empty strings |
| `terms` | Optional | List of `{term, definition, context?, mastery?, mastery_delta?}` |

---

## 4. Validation and Ingestion Sequence

Always validate before mutating state:

```bash
python3 scripts/validate_payload.py --file <payload.json>
python3 scripts/maskill_state.py ingest <slug> --file <payload.json>
```

If validation fails, report the exact validation errors and ask the user (or agent) to fix the payload before retrying. Never partially apply an invalid payload.
