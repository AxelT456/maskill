# Diagnostic Evaluation Protocol

Diagnostics calibrate a learner's true starting point before designing a roadmap so milestones target real gaps rather than repeating known material.

## Diagnostic Modes

### 1. Role-Based Diagnostic
Use when the objective targets a professional role (for example, *"Cloud architecture for Backend Engineers"* or *"Platform Engineering"*).
- Probe core pillars expected for the target role (e.g., architecture, security, operations, debugging, and tradeoffs).
- Ask applied scenario questions grounded in realistic engineering decisions rather than abstract definitions.

### 2. Topic-Based Diagnostic
Use when the objective focuses on a bounded technical subject (for example, *"Design Patterns"*, *"Kubernetes Networking"*, or *"PostgreSQL Indexing"*).
- Probe conceptual accuracy, when to apply vs. avoid the technique, failure modes, and refactoring or troubleshooting judgment.

---

## Baseline Level Classification

Assign exactly one baseline level in the diagnostic Result Payload:

| Level | Signal Criteria |
| :--- | :--- |
| `beginner` | Unfamiliar with core vocabulary and mental models; needs foundational concepts and guided examples first. |
| `foundational` | Understands basic definitions and simple usage, but struggles with tradeoffs, architecture, or debugging edge cases. |
| `intermediate` | Applies concepts reliably in standard scenarios; gaps lie in scale, failure modes, nuanced tradeoffs, or adjacent tooling. |
| `advanced` | Strong applied judgment across complex scenarios; needs targeted depth, edge-case drills, or specialized patterns. |

---

## Gap Extraction Guidelines

Good gaps are specific, verifiable, and directly convertible into roadmap milestones:
- **Prefer**: `"Designing least-privilege IAM assume-role trust policies"` over `"Learn IAM"`.
- **Prefer**: `"Choosing between Strategy and State patterns under changing invariants"` over `"Design patterns weak"`.
- Limit initial diagnostic gaps to the 3 to 7 highest-leverage items so the resulting roadmap remains focused.
- Extract 3 to 6 starter `terms` that surfaced during the evaluation, assigning initial `mastery` (`0` missed, `1` partial recall, `2` applied correctly, `3` mastered with tradeoffs).

## Execution Rule

`maskill` does **not** run extended diagnostic interviews inside the control-plane thread by default:
1. Build a Diagnostic Brief using `assets/diagnostic-brief.md` with injected preferences and track context.
2. Delegate to an evaluator sub-agent when available, or hand the portable brief to the user for an external agent.
3. Only run the diagnostic inline if the user explicitly asks to stay in a single conversation without delegation.
4. Ingest the returned JSON Result Payload using `scripts/maskill_state.py ingest <slug> --file <path>` before proposing a roadmap.
