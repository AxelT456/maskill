#!/usr/bin/env python3
"""Validate structured result payloads returned by teaching or evaluation agents."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
VALID_KINDS = frozenset({"diagnostic", "teaching", "exam"})
VALID_MILESTONE_STATUSES = frozenset({"pending", "in_progress", "done"})
VALID_BASELINE_LEVELS = frozenset({"beginner", "foundational", "intermediate", "advanced"})


def is_valid_slug(value: Any) -> bool:
    """Return True if value is a safe, spec-compliant track slug."""
    return isinstance(value, str) and bool(SLUG_PATTERN.fullmatch(value))


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_int_not_bool(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number_not_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def _validate_string_list(data: dict[str, Any], field: str, errors: list[str]) -> None:
    if field not in data or data[field] is None:
        return
    value = data[field]
    if not isinstance(value, list):
        errors.append(f"Field '{field}' must be a list of non-empty strings.")
        return
    for index, item in enumerate(value):
        if not _is_non_empty_str(item):
            errors.append(f"Field '{field}[{index}]' must be a non-empty string.")


def _validate_terms(data: dict[str, Any], errors: list[str]) -> None:
    if "terms" not in data or data["terms"] is None:
        return
    terms = data["terms"]
    if not isinstance(terms, list):
        errors.append("Field 'terms' must be a list of term objects.")
        return

    for index, entry in enumerate(terms):
        prefix = f"terms[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"Field '{prefix}' must be an object.")
            continue

        if not _is_non_empty_str(entry.get("term")):
            errors.append(f"Field '{prefix}.term' is required and must be a non-empty string.")

        if not _is_non_empty_str(entry.get("definition")):
            errors.append(
                f"Field '{prefix}.definition' is required and must be a non-empty string."
            )

        if "context" in entry and entry["context"] is not None:
            if not isinstance(entry["context"], str):
                errors.append(f"Field '{prefix}.context' must be a string.")

        if "mastery" in entry and entry["mastery"] is not None:
            mastery = entry["mastery"]
            if not _is_int_not_bool(mastery) or not (0 <= mastery <= 3):
                errors.append(f"Field '{prefix}.mastery' must be an integer between 0 and 3.")

        if "mastery_delta" in entry and entry["mastery_delta"] is not None:
            delta = entry["mastery_delta"]
            if not _is_int_not_bool(delta):
                errors.append(f"Field '{prefix}.mastery_delta' must be an integer.")


def validate_payload(data: Any) -> list[str]:
    """Validate a result payload dictionary and return a list of error messages."""
    errors: list[str] = []

    if not isinstance(data, dict):
        return ["Payload must be a JSON object."]

    kind = data.get("kind")
    if kind not in VALID_KINDS:
        allowed = ", ".join(sorted(VALID_KINDS))
        errors.append(f"Field 'kind' is required and must be one of: {allowed}.")

    track = data.get("track")
    if not is_valid_slug(track):
        errors.append(
            "Field 'track' is required and must match ^[a-z0-9][a-z0-9-]{0,63}$."
        )

    summary = data.get("summary")
    if not _is_non_empty_str(summary):
        errors.append("Field 'summary' is required and must be a non-empty string.")

    milestone_id = data.get("milestone_id")
    if "milestone_id" in data and milestone_id is not None:
        if not _is_non_empty_str(milestone_id):
            errors.append("Field 'milestone_id' must be a non-empty string.")

    milestone_status = data.get("milestone_status")
    if "milestone_status" in data and milestone_status is not None:
        if milestone_status not in VALID_MILESTONE_STATUSES:
            allowed = ", ".join(sorted(VALID_MILESTONE_STATUSES))
            errors.append(f"Field 'milestone_status' must be one of: {allowed}.")
        if not _is_non_empty_str(milestone_id):
            errors.append("Field 'milestone_id' is required when 'milestone_status' is provided.")

    if "baseline_level" in data and data["baseline_level"] is not None:
        baseline_level = data["baseline_level"]
        if baseline_level not in VALID_BASELINE_LEVELS:
            allowed = ", ".join(sorted(VALID_BASELINE_LEVELS))
            errors.append(f"Field 'baseline_level' must be one of: {allowed}.")

    if "score" in data and data["score"] is not None:
        score = data["score"]
        if not _is_number_not_bool(score) or not (0 <= float(score) <= 100):
            errors.append("Field 'score' must be a finite number between 0 and 100.")

    for list_field in ("strengths", "gaps", "resolved_gaps", "recommended_tools"):
        _validate_string_list(data, list_field, errors)

    _validate_terms(data, errors)

    return errors


def _read_json_input(file_arg: str) -> Any:
    if file_arg == "-":
        raw = sys.stdin.read()
    else:
        path = Path(file_arg)
        raw = path.read_text(encoding="utf-8")
    return json.loads(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a maskill agent result payload JSON document."
    )
    parser.add_argument(
        "--file",
        default="-",
        help="Path to the JSON payload file, or '-' to read from stdin (default: '-').",
    )
    args = parser.parse_args(argv)

    try:
        payload = _read_json_input(args.file)
    except FileNotFoundError:
        result = {"valid": False, "errors": [f"Input file not found: {args.file}"]}
        print(json.dumps(result, indent=2), file=sys.stderr)
        return 1
    except OSError as exc:
        result = {"valid": False, "errors": [f"Failed to read input: {exc}"]}
        print(json.dumps(result, indent=2), file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        result = {"valid": False, "errors": [f"Invalid JSON: {exc}"]}
        print(json.dumps(result, indent=2), file=sys.stderr)
        return 1

    errors = validate_payload(payload)
    if errors:
        result = {"valid": False, "errors": errors}
        print(json.dumps(result, indent=2), file=sys.stderr)
        return 1

    print(json.dumps({"valid": True, "errors": []}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
