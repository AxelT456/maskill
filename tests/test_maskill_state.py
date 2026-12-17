"""Comprehensive unit test suite for maskill state CLI, validator, and skill bundle."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "maskill"
SCRIPTS_DIR = SKILL_DIR / "scripts"
ASSETS_DIR = SKILL_DIR / "assets"
MASKILL_STATE_SCRIPT = SCRIPTS_DIR / "maskill_state.py"
VALIDATE_PAYLOAD_SCRIPT = SCRIPTS_DIR / "validate_payload.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_payload import validate_payload  # noqa: E402


class MaskillTestBase(unittest.TestCase):
    """Base test case providing an isolated MASKILL_HOME temporary directory."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.maskill_home = Path(self._tmp.name) / "maskill-home"
        self.work_dir = Path(self._tmp.name) / "work"
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.env = os.environ.copy()
        self.env["MASKILL_HOME"] = str(self.maskill_home)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cli(
        self,
        args: list[str],
        *,
        stdin_text: str | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(MASKILL_STATE_SCRIPT), *args],
            input=stdin_text,
            text=True,
            capture_output=True,
            env=self.env,
            cwd=str(cwd or self.work_dir),
            check=False,
        )

    def run_validator(
        self,
        args: list[str],
        *,
        stdin_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATE_PAYLOAD_SCRIPT), *args],
            input=stdin_text,
            text=True,
            capture_output=True,
            env=self.env,
            cwd=str(self.work_dir),
            check=False,
        )

    def write_json(self, name: str, data: object) -> Path:
        path = self.work_dir / name
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path


class TestPreferences(MaskillTestBase):
    def test_preferences_get_defaults_and_set_merge(self) -> None:
        res_default = self.run_cli(["preferences", "get"])
        self.assertEqual(res_default.returncode, 0, res_default.stderr)
        defaults = json.loads(res_default.stdout)
        self.assertEqual(defaults["language"], "en")
        self.assertEqual(defaults["tools"], [])

        seed_file = self.write_json(
            "prefs.json",
            {
                "language": "es",
                "role": "Staff Engineer",
                "depth": "deep",
                "style": "socratic",
                "time_budget": "30m/day",
                "tools": ["Kubernetes", "Go"],
                "custom_note": "Prefer architecture diagrams",
            },
        )
        res_set = self.run_cli(
            [
                "preferences",
                "set",
                "--file",
                str(seed_file),
                "--language",
                "en",
                "--tools",
                "Docker, Terraform, Python",
            ]
        )
        self.assertEqual(res_set.returncode, 0, res_set.stderr)
        updated = json.loads(res_set.stdout)
        self.assertEqual(updated["language"], "en")
        self.assertEqual(updated["role"], "Staff Engineer")
        self.assertEqual(updated["depth"], "deep")
        self.assertEqual(updated["style"], "socratic")
        self.assertEqual(updated["time_budget"], "30m/day")
        self.assertEqual(updated["tools"], ["Docker", "Terraform", "Python"])
        self.assertEqual(updated["custom_note"], "Prefer architecture diagrams")

        res_get = self.run_cli(["preferences", "get"])
        self.assertEqual(res_get.returncode, 0)
        persisted = json.loads(res_get.stdout)
        self.assertEqual(persisted["tools"], ["Docker", "Terraform", "Python"])
        self.assertEqual(persisted["custom_note"], "Prefer architecture diagrams")


class TestTracksAndSlugValidation(MaskillTestBase):
    def test_invalid_slugs_rejected(self) -> None:
        invalid_slugs = [
            "../escape",
            "cloud/aws",
            "Cloud",
            "design patterns",
            "-leading-hyphen",
            "",
            "a" * 65,
            "bad_underscore",
        ]
        for bad_slug in invalid_slugs:
            res = self.run_cli(
                ["track", "init", "--objective", "Test objective", "--", bad_slug]
            )
            self.assertNotEqual(res.returncode, 0, f"Slug should fail: {bad_slug}")
            self.assertIn("Invalid track slug", res.stderr)

    def test_isolated_multi_track_state(self) -> None:
        r1 = self.run_cli(
            [
                "track",
                "init",
                "cloud",
                "--objective",
                "Master cloud architecture",
                "--target-role",
                "Backend Engineer",
            ]
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)

        r2 = self.run_cli(
            [
                "track",
                "init",
                "design-patterns",
                "--objective",
                "Reinforce object-oriented design patterns",
                "--level",
                "intermediate",
            ]
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)

        # Duplicate init must fail without overwriting
        dup = self.run_cli(["track", "init", "cloud", "--objective", "Overwrite"])
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("already exists", dup.stderr)

        # Upsert terms only into cloud and verify design-patterns remains untouched
        terms_file = self.write_json(
            "cloud_terms.json",
            [{"term": "VPC", "definition": "Virtual Private Cloud", "mastery": 1}],
        )
        up = self.run_cli(
            ["wordbank", "upsert", "cloud", "--file", str(terms_file), "--as-of", "2026-01-10"]
        )
        self.assertEqual(up.returncode, 0, up.stderr)

        cloud_wb = json.loads(self.run_cli(["wordbank", "list", "cloud"]).stdout)
        dp_wb = json.loads(self.run_cli(["wordbank", "list", "design-patterns"]).stdout)
        self.assertEqual(cloud_wb["count"], 1)
        self.assertEqual(dp_wb["count"], 0)

        tracks = json.loads(self.run_cli(["track", "list"]).stdout)
        self.assertEqual([t["slug"] for t in tracks], ["cloud", "design-patterns"])
        self.assertEqual(tracks[1]["baseline_level"], "intermediate")


class TestRoadmapAndWordbank(MaskillTestBase):
    def setUp(self) -> None:
        super().setUp()
        res = self.run_cli(["track", "init", "cloud", "--objective", "Learn cloud"])
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_roadmap_set_show_mark_and_errors(self) -> None:
        roadmap_data = {
            "phases": [
                {
                    "id": "phase-1",
                    "title": "Foundations",
                    "milestones": [
                        {
                            "id": "m1",
                            "title": "IAM Roles",
                            "description": "Design least-privilege roles.",
                            "recommended_tools": ["AWS IAM Policy Simulator"],
                        },
                        {
                            "id": "m2",
                            "title": "VPC Subnets",
                            "description": "Configure public and private subnets.",
                        },
                    ],
                }
            ]
        }

        res_set = self.run_cli(
            ["roadmap", "set", "cloud", "--file", "-"],
            stdin_text=json.dumps(roadmap_data),
        )
        self.assertEqual(res_set.returncode, 0, res_set.stderr)

        res_show = self.run_cli(["roadmap", "show", "cloud"])
        self.assertEqual(res_show.returncode, 0, res_show.stderr)
        shown = json.loads(res_show.stdout)
        self.assertEqual(len(shown["phases"]), 1)
        self.assertEqual(shown["phases"][0]["milestones"][0]["status"], "pending")

        res_mark_ip = self.run_cli(
            ["roadmap", "mark", "cloud", "m1", "--status", "in_progress"]
        )
        self.assertEqual(res_mark_ip.returncode, 0, res_mark_ip.stderr)
        self.assertEqual(json.loads(res_mark_ip.stdout)["status"], "in_progress")

        res_mark_done = self.run_cli(
            ["roadmap", "mark", "cloud", "m1", "--status", "done"]
        )
        self.assertEqual(res_mark_done.returncode, 0, res_mark_done.stderr)

        res_unknown = self.run_cli(
            ["roadmap", "mark", "cloud", "m99", "--status", "done"]
        )
        self.assertNotEqual(res_unknown.returncode, 0)
        self.assertIn("not found", res_unknown.stderr)

        # Duplicate milestone ID must fail
        dup_roadmap = {
            "phases": [
                {
                    "id": "p1",
                    "title": "P1",
                    "milestones": [
                        {"id": "dup", "title": "A"},
                        {"id": "dup", "title": "B"},
                    ],
                }
            ]
        }
        res_dup = self.run_cli(
            ["roadmap", "set", "cloud", "--file", "-"],
            stdin_text=json.dumps(dup_roadmap),
        )
        self.assertNotEqual(res_dup.returncode, 0)
        self.assertIn("Duplicate milestone id", res_dup.stderr)

    def test_wordbank_upsert_clamping_and_due_filtering(self) -> None:
        terms = [
            {"term": "IAM Role", "definition": "Temporary scoped identity.", "mastery": -2},
            {"term": "NAT Gateway", "definition": "Outbound internet gateway.", "mastery": 1},
            {"term": "CIDR Block", "definition": "IP address range notation.", "mastery": 9},
        ]
        res_up = self.run_cli(
            ["wordbank", "upsert", "cloud", "--file", "-", "--as-of", "2026-01-01"],
            stdin_text=json.dumps({"terms": terms}),
        )
        self.assertEqual(res_up.returncode, 0, res_up.stderr)

        all_res = json.loads(
            self.run_cli(["wordbank", "list", "cloud", "--as-of", "2026-01-01"]).stdout
        )
        by_term = {t["term"]: t for t in all_res["terms"]}
        self.assertEqual(by_term["IAM Role"]["mastery"], 0)
        self.assertEqual(by_term["IAM Role"]["next_review"], "2026-01-02")  # +1d
        self.assertEqual(by_term["NAT Gateway"]["mastery"], 1)
        self.assertEqual(by_term["NAT Gateway"]["next_review"], "2026-01-04")  # +3d
        self.assertEqual(by_term["CIDR Block"]["mastery"], 3)
        self.assertEqual(by_term["CIDR Block"]["next_review"], "2026-01-22")  # +21d

        due_jan_02 = json.loads(
            self.run_cli(
                ["wordbank", "list", "cloud", "--due", "--as-of", "2026-01-02"]
            ).stdout
        )
        self.assertEqual([t["term"] for t in due_jan_02["terms"]], ["IAM Role"])

        due_jan_05 = json.loads(
            self.run_cli(
                ["wordbank", "list", "cloud", "--due", "--as-of", "2026-01-05"]
            ).stdout
        )
        self.assertEqual(
            [t["term"] for t in due_jan_05["terms"]], ["IAM Role", "NAT Gateway"]
        )

        # Case-insensitive upsert updates existing term without duplication
        update_res = self.run_cli(
            ["wordbank", "upsert", "cloud", "--file", "-", "--as-of", "2026-01-05"],
            stdin_text=json.dumps(
                [{"term": "iam role", "definition": "Updated def.", "mastery_delta": 2}]
            ),
        )
        self.assertEqual(update_res.returncode, 0, update_res.stderr)
        after = json.loads(self.run_cli(["wordbank", "list", "cloud"]).stdout)
        self.assertEqual(after["count"], 3)
        iam = next(t for t in after["terms"] if t["term"].lower() == "iam role")
        self.assertEqual(iam["mastery"], 2)
        self.assertEqual(iam["next_review"], "2026-01-12")  # +7d


class TestValidatePayload(MaskillTestBase):
    def test_asset_result_payload_passes_validator(self) -> None:
        asset_path = ASSETS_DIR / "result-payload.json"
        payload = json.loads(asset_path.read_text(encoding="utf-8"))
        self.assertEqual(validate_payload(payload), [])

        cli_res = self.run_validator(["--file", str(asset_path)])
        self.assertEqual(cli_res.returncode, 0, cli_res.stderr)
        self.assertTrue(json.loads(cli_res.stdout)["valid"])

    def test_validate_payload_invalid_cases_and_cli_exit_codes(self) -> None:
        invalid_cases = [
            "not-an-object",
            {"kind": "quiz", "track": "cloud", "summary": "Bad kind"},
            {"kind": "exam", "track": "../bad", "summary": "Bad slug"},
            {"kind": "exam", "track": "cloud", "summary": "   "},
            {
                "kind": "teaching",
                "track": "cloud",
                "summary": "Missing milestone_id for status",
                "milestone_status": "done",
            },
            {
                "kind": "exam",
                "track": "cloud",
                "summary": "Score out of range",
                "score": 105,
            },
            {
                "kind": "exam",
                "track": "cloud",
                "summary": "Boolean score must fail",
                "score": True,
            },
            {
                "kind": "diagnostic",
                "track": "cloud",
                "summary": "Bad baseline",
                "baseline_level": "expert",
            },
            {
                "kind": "teaching",
                "track": "cloud",
                "summary": "Bad term mastery",
                "terms": [{"term": "IAM", "definition": "Auth", "mastery": 4}],
            },
            {
                "kind": "teaching",
                "track": "cloud",
                "summary": "Boolean term mastery must fail",
                "terms": [{"term": "IAM", "definition": "Auth", "mastery": False}],
            },
        ]
        for case in invalid_cases:
            errors = validate_payload(case)
            self.assertGreater(len(errors), 0, f"Expected errors for: {case}")

        cli_bad = self.run_validator(
            ["--file", "-"], stdin_text=json.dumps(invalid_cases[1])
        )
        self.assertEqual(cli_bad.returncode, 1)
        err_body = json.loads(cli_bad.stderr)
        self.assertFalse(err_body["valid"])
        self.assertTrue(err_body["errors"])


class TestIngestAndStatus(MaskillTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli(
            [
                "track",
                "init",
                "cloud",
                "--objective",
                "Master cloud backend architecture",
                "--target-role",
                "Backend Engineer",
            ]
        )
        roadmap = {
            "phases": [
                {
                    "id": "phase-1",
                    "title": "Identity and Networking",
                    "milestones": [
                        {
                            "id": "m1",
                            "title": "IAM Roles",
                            "description": "Least-privilege policies.",
                            "recommended_tools": ["AWS CLI"],
                        },
                        {
                            "id": "m2",
                            "title": "VPC Routing",
                            "description": "Subnets and route tables.",
                            "recommended_tools": ["Terraform"],
                        },
                    ],
                }
            ]
        }
        res = self.run_cli(
            ["roadmap", "set", "cloud", "--file", "-"], stdin_text=json.dumps(roadmap)
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_ingest_diagnostic_teaching_exam_end_to_end(self) -> None:
        # 1. Diagnostic payload
        diag_payload = {
            "kind": "diagnostic",
            "track": "cloud",
            "summary": "Good API foundations; needs IAM and VPC routing practice.",
            "baseline_level": "foundational",
            "score": 62,
            "strengths": ["HTTP API design"],
            "gaps": ["IAM policy evaluation order", "VPC route tables"],
            "recommended_tools": ["AWS IAM Policy Simulator"],
            "terms": [
                {
                    "term": "IAM Role",
                    "definition": "Temporary scoped identity.",
                    "context": "Compute workloads",
                    "mastery": 1,
                }
            ],
        }
        r_diag = self.run_cli(
            ["ingest", "cloud", "--file", "-", "--as-of", "2026-02-01"],
            stdin_text=json.dumps(diag_payload),
        )
        self.assertEqual(r_diag.returncode, 0, r_diag.stderr)
        diag_out = json.loads(r_diag.stdout)
        self.assertTrue(diag_out["baseline_updated"])
        self.assertEqual(diag_out["baseline_level"], "foundational")
        self.assertEqual(diag_out["active_gaps_count"], 2)

        # 2. Teaching payload (marks m1 done, resolves gap, updates/adds terms)
        teach_payload = {
            "kind": "teaching",
            "track": "cloud",
            "milestone_id": "m1",
            "milestone_status": "done",
            "summary": "Completed IAM roles workshop and policy boundary checks.",
            "strengths": ["Temporary credentials"],
            "gaps": ["Cross-account trust conditions"],
            "resolved_gaps": ["iam policy evaluation order"],
            "recommended_tools": ["Terraform"],
            "terms": [
                {
                    "term": "IAM Role",
                    "definition": "Temporary scoped identity for workloads.",
                    "mastery_delta": 1,
                },
                {
                    "term": "Explicit Deny",
                    "definition": "Policy statement overriding explicit allows.",
                    "mastery": 2,
                },
            ],
        }
        r_teach = self.run_cli(
            ["ingest", "cloud", "--file", "-", "--as-of", "2026-02-04"],
            stdin_text=json.dumps(teach_payload),
        )
        self.assertEqual(r_teach.returncode, 0, r_teach.stderr)
        teach_out = json.loads(r_teach.stdout)
        self.assertEqual(teach_out["milestone_updated"], "m1")
        self.assertEqual(teach_out["milestone_status"], "done")
        self.assertEqual(teach_out["active_gaps_count"], 2)

        # 3. Exam payload (boosts IAM Role to mastery 3 -> +21d, resolves gap)
        exam_payload = {
            "kind": "exam",
            "track": "cloud",
            "summary": "Strong retention on IAM concepts; VPC routing still open.",
            "score": 90,
            "resolved_gaps": ["Cross-account trust conditions"],
            "terms": [
                {
                    "term": "IAM Role",
                    "definition": "Temporary scoped identity for workloads.",
                    "mastery_delta": 5,  # clamped to 3
                },
                {
                    "term": "Explicit Deny",
                    "definition": "Policy statement overriding explicit allows.",
                    "mastery_delta": -5,  # clamped to 0
                },
            ],
        }
        r_exam = self.run_cli(
            ["ingest", "cloud", "--file", "-", "--as-of", "2026-02-11"],
            stdin_text=json.dumps(exam_payload),
        )
        self.assertEqual(r_exam.returncode, 0, r_exam.stderr)

        # Verify persisted state across all files
        roadmap = json.loads(self.run_cli(["roadmap", "show", "cloud"]).stdout)
        m1 = roadmap["phases"][0]["milestones"][0]
        self.assertEqual(m1["status"], "done")
        self.assertIn("Terraform", m1["recommended_tools"])

        wb = json.loads(
            self.run_cli(["wordbank", "list", "cloud", "--as-of", "2026-02-12"]).stdout
        )
        by_term = {t["term"]: t for t in wb["terms"]}
        self.assertEqual(by_term["IAM Role"]["mastery"], 3)
        self.assertEqual(by_term["IAM Role"]["review_count"], 3)
        self.assertEqual(by_term["IAM Role"]["next_review"], "2026-03-04")  # +21d
        self.assertEqual(by_term["Explicit Deny"]["mastery"], 0)
        self.assertEqual(by_term["Explicit Deny"]["next_review"], "2026-02-12")  # +1d

        # Verify status in both json and text formats
        status_json_res = self.run_cli(
            ["status", "cloud", "--format", "json", "--as-of", "2026-02-12"]
        )
        self.assertEqual(status_json_res.returncode, 0, status_json_res.stderr)
        status_data = json.loads(status_json_res.stdout)
        self.assertEqual(status_data["track_count"], 1)
        track_summary = status_data["tracks"][0]
        self.assertEqual(track_summary["milestones"]["done"], 1)
        self.assertEqual(track_summary["milestones"]["total"], 2)
        self.assertEqual(track_summary["milestones"]["percent_complete"], 50.0)
        self.assertEqual(track_summary["active_milestone"]["id"], "m2")
        self.assertEqual(track_summary["wordbank"]["due_terms"], 1)
        self.assertEqual(track_summary["open_gaps"], ["VPC route tables"])
        self.assertEqual(track_summary["sessions_logged"], 3)

        status_text_res = self.run_cli(
            ["status", "--format", "text", "--as-of", "2026-02-12"]
        )
        self.assertEqual(status_text_res.returncode, 0, status_text_res.stderr)
        self.assertIn("cloud [foundational]", status_text_res.stdout)
        self.assertIn("Milestones: 1/2 (50.0%)", status_text_res.stdout)
        self.assertIn("Active: m2 - VPC Routing (pending)", status_text_res.stdout)
        self.assertIn("Due terms: 1/2", status_text_res.stdout)

    def test_ingest_rejects_track_mismatch_and_unknown_milestone(self) -> None:
        mismatch = {
            "kind": "exam",
            "track": "design-patterns",
            "summary": "Wrong track payload.",
        }
        r_mis = self.run_cli(
            ["ingest", "cloud", "--file", "-"], stdin_text=json.dumps(mismatch)
        )
        self.assertNotEqual(r_mis.returncode, 0)
        self.assertIn("does not match target track", r_mis.stderr)

        unknown_ms = {
            "kind": "teaching",
            "track": "cloud",
            "milestone_id": "m999",
            "milestone_status": "done",
            "summary": "Unknown milestone should not mutate history.",
        }
        r_unk = self.run_cli(
            ["ingest", "cloud", "--file", "-"], stdin_text=json.dumps(unknown_ms)
        )
        self.assertNotEqual(r_unk.returncode, 0)
        self.assertIn("not found", r_unk.stderr)

        # Ensure history remained clean after rejected ingests
        status = json.loads(self.run_cli(["status", "cloud"]).stdout)
        self.assertEqual(status["tracks"][0]["sessions_logged"], 0)


class TestSkillSpecCompliance(unittest.TestCase):
    def test_skill_md_frontmatter_limits_and_relative_references(self) -> None:
        skill_md = SKILL_DIR / "SKILL.md"
        self.assertTrue(skill_md.is_file(), "skills/maskill/SKILL.md must exist")
        content = skill_md.read_text(encoding="utf-8")
        lines = content.splitlines()

        self.assertLess(len(lines), 300, "SKILL.md body must stay under 300 lines")
        self.assertEqual(lines[0].strip(), "---", "SKILL.md must start with YAML frontmatter")

        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        self.assertIsNotNone(end_idx, "SKILL.md must close YAML frontmatter with ---")

        frontmatter_lines = lines[1:end_idx]
        fields: dict[str, str] = {}
        for line in frontmatter_lines:
            if line.startswith(" ") or line.startswith("\t") or ":" not in line:
                continue
            key, raw_val = line.split(":", 1)
            fields[key.strip()] = raw_val.strip().strip('"').strip("'")

        self.assertEqual(fields.get("name"), "maskill")
        self.assertEqual(fields.get("name"), SKILL_DIR.name)
        self.assertEqual(fields.get("license"), "MIT")
        self.assertIn("metadata", fields)

        description = fields.get("description", "")
        self.assertTrue(description, "description must be non-empty")
        self.assertLessEqual(len(description), 1024, "description must be <= 1024 chars")
        self.assertFalse(
            description.startswith(("I ", "You ")),
            "description must be written in third-person",
        )

        compatibility = fields.get("compatibility", "")
        self.assertTrue(compatibility, "compatibility must be non-empty")
        self.assertLessEqual(len(compatibility), 500, "compatibility must be <= 500 chars")

        # Verify every relative path referenced in SKILL.md exists on disk
        body = "\n".join(lines[end_idx + 1 :])
        referenced_paths = set(
            re.findall(r"(?:references|assets|scripts)/[a-zA-Z0-9._-]+", body)
        )
        self.assertGreater(len(referenced_paths), 0)
        for rel_path in sorted(referenced_paths):
            target = SKILL_DIR / rel_path
            self.assertTrue(
                target.is_file(), f"Referenced file in SKILL.md does not exist: {rel_path}"
            )


if __name__ == "__main__":
    unittest.main()
