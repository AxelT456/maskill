# Local State Schema and Manual Fallback Rules

`maskill` stores all runtime learning state outside the skill bundle under `~/.maskill/` (or `$MASKILL_HOME` when set). Each learning domain lives in its own isolated track folder under `tracks/<slug>/`.

## Directory Layout

```text
~/.maskill/
├── preferences.json
└── tracks/
    └── <slug>/
        ├── meta.json
        ├── roadmap.json
        ├── word-bank.json
        ├── progress.json
        └── guides/
```

- **Slug Rules**: Must match `^[a-z0-9][a-z0-9-]{0,63}$` (lowercase letters, digits, hyphens; no spaces, uppercase, slashes, or `..`).
- **No Transcripts**: Never persist full conversation transcripts. Store only compact structured summaries, gaps, roadmap status, and word-bank entries.

---

## 1. `preferences.json`

Shared globally across all tracks and injected into every generated brief.

```json
{
  "schema_version": 1,
  "language": "en",
  "role": "Backend Engineer",
  "depth": "practical",
  "style": "hands-on",
  "time_budget": "45 minutes/day",
  "tools": ["Docker", "Terraform", "Python"],
  "updated_at": "2026-12-17T18:00:00Z"
}
```

## 2. `tracks/<slug>/meta.json`

Defines the isolated track's scope and assessed baseline level.

```json
{
  "schema_version": 1,
  "slug": "cloud",
  "objective": "Learn cloud architecture for backend engineering",
  "target_role": "Backend Engineer",
  "baseline_level": "foundational",
  "created_at": "2026-12-17T18:00:00Z",
  "updated_at": "2026-12-17T18:00:00Z"
}
```

Valid `baseline_level` values: `null`, `"beginner"`, `"foundational"`, `"intermediate"`, `"advanced"`.

## 3. `tracks/<slug>/roadmap.json`

Defines ordered phases and milestones. Milestone `id` values must be unique across the entire roadmap.

```json
{
  "schema_version": 1,
  "track": "cloud",
  "updated_at": "2026-12-17T18:00:00Z",
  "phases": [
    {
      "id": "phase-1",
      "title": "Identity and Networking Foundations",
      "milestones": [
        {
          "id": "m1",
          "title": "IAM Least Privilege and Roles",
          "description": "Design scoped IAM roles and evaluate policy boundaries.",
          "status": "pending",
          "recommended_tools": ["AWS IAM Policy Simulator", "Terraform"],
          "updated_at": "2026-12-17T18:00:00Z"
        }
      ]
    }
  ]
}
```

Valid milestone `status` values: `"pending"`, `"in_progress"`, `"done"`.

## 4. `tracks/<slug>/word-bank.json`

Tracks domain terminology and spaced-review scheduling.

```json
{
  "schema_version": 1,
  "track": "cloud",
  "updated_at": "2026-12-17T18:00:00Z",
  "terms": [
    {
      "term": "IAM Role",
      "definition": "An identity with scoped permissions that workloads or users temporarily assume.",
      "context": "Preferred over static access keys for compute workloads.",
      "mastery": 1,
      "review_count": 1,
      "last_reviewed": "2026-12-17",
      "next_review": "2026-12-20"
    }
  ]
}
```

- Term matching is case-insensitive on `term`.
- `mastery` is clamped to integer `0..3`.
- `last_reviewed` and `next_review` use ISO date `YYYY-MM-DD`.

## 5. `tracks/<slug>/progress.json`

Stores active gaps, verified strengths, and a compact append-only session history.

```json
{
  "schema_version": 1,
  "track": "cloud",
  "updated_at": "2026-12-17T18:00:00Z",
  "active_gaps": ["VPC route table peering"],
  "strengths": ["HTTP API design"],
  "history": [
    {
      "timestamp": "2026-12-17T18:00:00Z",
      "date": "2026-12-17",
      "kind": "diagnostic",
      "summary": "Strong HTTP API skills; needs IAM and VPC routing practice.",
      "milestone_id": null,
      "milestone_status": null,
      "baseline_level": "foundational",
      "score": 68,
      "recommended_tools": ["AWS IAM Policy Simulator"],
      "gaps_added": ["VPC route table peering"],
      "gaps_resolved": [],
      "terms_updated": 1
    }
  ]
}
```

---

## Manual Fallback Rules (No Shell / No Python Access)

When the host agent cannot run `scripts/maskill_state.py` or `scripts/validate_payload.py`:

1. Read and edit the JSON files directly under `~/.maskill/` using file tools, preserving the exact schemas above.
2. Validate slugs manually (`^[a-z0-9][a-z0-9-]{0,63}$`) before creating any folder under `~/.maskill/tracks/`.
3. Before updating track files from an agent Result Payload, verify manually:
   - `kind` is `"diagnostic"`, `"teaching"`, or `"exam"`.
   - `track` exactly matches the target track slug.
   - `summary` is non-empty.
   - `milestone_status` (if present) is `"pending"`, `"in_progress"`, or `"done"`, and `milestone_id` exists in `roadmap.json`.
   - `score` (if present) is numeric `0..100`.
   - `terms` entries have non-empty `term` and `definition`, and `mastery` clamped to `0..3`.
4. Compute `next_review` using UTC date plus spaced-review interval (`0 -> +1d`, `1 -> +3d`, `2 -> +7d`, `3 -> +21d`).
5. Always write complete valid JSON documents and update `updated_at` in UTC ISO-8601 format.
