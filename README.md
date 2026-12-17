# maskill

`maskill` is a portable [Agent Skill](https://github.com/agentskills/agentskills) that acts as a **Learning Control Plane** for developers. It separates curriculum orchestration and local progress tracking from lesson delivery and assessment execution.

## Control Plane vs. Execution Plane

- **Control Plane (`maskill`)**: Manages global learner preferences (`~/.maskill/preferences.json`), isolated per-domain learning tracks (`~/.maskill/tracks/<slug>/`), phased roadmaps, spaced-review word banks, tool recommendations, and agent-agnostic execution briefs.
- **Execution Plane (Sub-agents or External Agents)**: Runs diagnostic interviews, scoped lessons, and refresher exams from a self-contained brief, then returns a compact JSON **Result Payload**. `maskill` validates and ingests that payload atomically to update milestones, gaps, and review dates without persisting bulky transcripts.

## Repository Layout

```text
maskill/
├── README.md
├── LICENSE
├── tests/
│   └── test_maskill_state.py          # Zero-dependency unittest suite
└── skills/
    └── maskill/                       # Distributable Agent Skill bundle
        ├── SKILL.md                   # Control-plane instructions (<300 lines)
        ├── references/                # Progressive-disclosure guides
        │   ├── state-schema.md
        │   ├── diagnostic-protocol.md
        │   ├── roadmap-design.md
        │   ├── brief-contracts.md
        │   └── spaced-review.md
        ├── assets/                    # Reusable brief & payload templates
        │   ├── diagnostic-brief.md
        │   ├── teaching-brief.md
        │   ├── exam-brief.md
        │   └── result-payload.json
        └── scripts/                   # Python 3.9+ stdlib-only CLIs
            ├── maskill_state.py
            └── validate_payload.py
```

## Installation Across Agents

Copy or symlink `skills/maskill/` into your agent's skills directory:

- **Antigravity**:
  ```bash
  ln -s "$(pwd)/skills/maskill" ~/.gemini/config/skills/maskill
  ```
- **Claude Code**:
  ```bash
  mkdir -p ~/.claude/skills
  ln -s "$(pwd)/skills/maskill" ~/.claude/skills/maskill
  ```
- **Codex**:
  ```bash
  mkdir -p ~/.codex/skills
  ln -s "$(pwd)/skills/maskill" ~/.codex/skills/maskill
  ```
- **Gemini CLI**:
  ```bash
  mkdir -p ~/.gemini/skills
  ln -s "$(pwd)/skills/maskill" ~/.gemini/skills/maskill
  ```

## Quickstart

Runtime state defaults to `~/.maskill/` and can be overridden with `MASKILL_HOME`.

```bash
# 1. Configure global learner preferences
python3 skills/maskill/scripts/maskill_state.py preferences set \
  --language en --role "Backend Engineer" --depth practical \
  --style hands-on --time-budget "45m/day" --tools "Docker,Terraform,Python"

# 2. Initialize an isolated learning track
python3 skills/maskill/scripts/maskill_state.py track init cloud \
  --objective "Master cloud architecture for backend engineering" \
  --target-role "Backend Engineer"

# 3. Validate a returned Result Payload
python3 skills/maskill/scripts/validate_payload.py \
  --file skills/maskill/assets/result-payload.json

# 4. Ingest a Result Payload and inspect track status
python3 skills/maskill/scripts/maskill_state.py ingest cloud \
  --file payload.json
python3 skills/maskill/scripts/maskill_state.py status --format text
```

## Running Tests

All scripts and tests use the Python 3.9+ standard library with zero external dependencies:

```bash
python3 -m unittest discover -s tests -v
```
