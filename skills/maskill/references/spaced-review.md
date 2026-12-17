# Word-Bank Mastery Scale and Spaced-Review Policy

Each track maintains its own isolated concept dictionary in `~/.maskill/tracks/<slug>/word-bank.json`. Spaced review schedules refresher exams automatically without bloating context with full transcripts.

## Mastery Scale (`0` to `3`)

| Level | Label | Meaning | Next Review Interval |
| :--- | :--- | :--- | :--- |
| `0` | New | Newly introduced or missed in review; cannot recall or explain accurately. | **+1 day** |
| `1` | Familiar | Recognizes the concept and recalls basic meaning with hints or minor errors. | **+3 days** |
| `2` | Practiced | Explains accurately and applies the concept correctly in standard scenarios. | **+7 days** |
| `3` | Mastered | Applies confidently across edge cases and articulates architectural tradeoffs. | **+21 days** |

## Mastery Update Rules

- Values are always clamped to `[0, 3]`.
- When an agent returns an explicit `mastery` integer (`0..3`), `maskill_state.py` sets the term to that clamped level.
- When an agent returns `mastery_delta` (for example `+1` for strong recall or `-1` for a missed exam question), `maskill_state.py` adds the delta to the existing mastery and clamps to `[0, 3]`.
- Every `ingest` call that touches a term increments `review_count`, sets `last_reviewed` to the session date (`--as-of` or UTC today), and recomputes `next_review = date + interval[mastery]`.

## Checking Due Terms

Query terms due on or before today (or a specific date):

```bash
python3 scripts/maskill_state.py wordbank list <slug> --due
```

## When to Trigger a Refresher Exam

Recommend or generate an **Exam Brief** (`assets/exam-brief.md`) when any of the following hold:
1. **Due Term Threshold**: 3 or more terms in the track are due (`next_review <= today`).
2. **Phase Boundary**: All milestones in a roadmap phase are marked `done`, making a quick retention check valuable before advancing.
3. **Explicit Request**: The learner asks for a quiz, refresher, or knowledge check on a track or set of active gaps.

Keep refresher exams short (5 to 10 minutes), focused on due terms and active gaps, and always ingest the returned `exam` Result Payload so mastery levels and `next_review` dates advance.
