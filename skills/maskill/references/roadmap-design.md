# Roadmap Design and User Approval Protocol

Roadmaps turn a track's objective and diagnostic gaps into a clear, executable sequence of milestones.

## Structural Rules

1. **Phased Progression**: Organize the roadmap into 2 to 4 coherent phases moving from foundational gaps to applied mastery.
2. **Scoped Milestones**: Each phase should contain 2 to 4 concrete milestones. Every milestone must be small enough for 1 to 2 focused teaching sessions.
3. **Unique Milestone IDs**: Use short, stable identifiers such as `m1`, `m2`, `m3` (or `p1-m1`, `p1-m2`) unique across the entire track.
4. **Actionable Descriptions**: Describe the concrete capability the learner will demonstrate when the milestone is marked `done`.
5. **Tool and Resource Proposals**: Attach practical `recommended_tools` per milestone (CLIs, local sandboxes, simulators, linters, official docs, or profiling tools) aligned with the learner's `preferences.json`.

---

## Adapting to Diagnostic Results

- **Skip Verified Strengths**: Do not add introductory milestones for capabilities already verified in `progress.json` `strengths`.
- **Front-Load High-Leverage Gaps**: Place prerequisite gaps early in Phase 1 so later applied milestones build cleanly on top.
- **Match Time Budget and Depth**: Scale milestone breadth to fit `preferences.json` (`time_budget`, `depth`, `style`).

---

## Mandatory Human-in-the-Loop Approval

**Never persist `roadmap.json` without explicit user review and approval.**

1. Present the proposed roadmap concisely:
   - Phase titles and ordered milestones (`id`, `title`, outcome `description`).
   - Recommended tools/sandboxes per milestone.
   - Proposed starter word-bank terms (if any).
2. Ask the learner whether they want to:
   - Approve and save the roadmap as proposed, or
   - Adjust scope, reorder phases, swap tools, or add/remove milestones.
3. Incorporate all requested revisions and re-confirm if changes are substantial.
4. Only after explicit approval, save the roadmap via:
   ```bash
   python3 scripts/maskill_state.py roadmap set <slug> --file <roadmap.json>
   ```
   (or edit `~/.maskill/tracks/<slug>/roadmap.json` directly in no-shell mode).
5. Optionally seed starter terms via `wordbank upsert`.
