#!/usr/bin/env python3
"""Deterministic local state CLI for the maskill Learning Control Plane."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_payload import (  # noqa: E402
    VALID_BASELINE_LEVELS,
    VALID_MILESTONE_STATUSES,
    is_valid_slug,
    validate_payload,
)

REVIEW_INTERVAL_DAYS: dict[int, int] = {
    0: 1,
    1: 3,
    2: 7,
    3: 21,
}

DEFAULT_PREFERENCES: dict[str, Any] = {
    "schema_version": 1,
    "language": "en",
    "role": "",
    "depth": "practical",
    "style": "hands-on",
    "time_budget": "",
    "tools": [],
}


class MaskillError(Exception):
    """Domain error raised for invalid input or state conditions."""


def get_maskill_home() -> Path:
    """Resolve the maskill state directory from MASKILL_HOME or ~/.maskill."""
    env_home = os.environ.get("MASKILL_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()
    return (Path.home() / ".maskill").resolve()


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_as_of_date(as_of: str | None) -> datetime.date:
    """Parse YYYY-MM-DD or return today's UTC date."""
    if not as_of:
        return datetime.datetime.now(datetime.timezone.utc).date()
    try:
        return datetime.date.fromisoformat(as_of)
    except ValueError as exc:
        raise MaskillError(f"Invalid --as-of date '{as_of}'. Expected YYYY-MM-DD.") from exc


def validate_slug_or_raise(slug: str) -> str:
    """Ensure a track slug matches the safe naming policy."""
    if not is_valid_slug(slug):
        raise MaskillError(
            f"Invalid track slug '{slug}'. Must match ^[a-z0-9][a-z0-9-]{{0,63}}$."
        )
    return slug


def atomic_write_json(path: Path, data: Any) -> None:
    """Atomically serialize JSON to path using a temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def read_json_file(path: Path) -> Any:
    """Read and parse a JSON file."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise MaskillError(f"Required state file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise MaskillError(f"Corrupted JSON in {path}: {exc}") from exc


def read_json_input(file_arg: str) -> Any:
    """Read JSON from a file path or '-' for stdin."""
    try:
        if file_arg == "-":
            raw = sys.stdin.read()
        else:
            raw = Path(file_arg).read_text(encoding="utf-8")
        return json.loads(raw)
    except FileNotFoundError as exc:
        raise MaskillError(f"Input file not found: {file_arg}") from exc
    except OSError as exc:
        raise MaskillError(f"Unable to read input '{file_arg}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise MaskillError(f"Invalid JSON input: {exc}") from exc


def get_tracks_dir() -> Path:
    return get_maskill_home() / "tracks"


def get_track_dir(slug: str, must_exist: bool = True) -> Path:
    """Resolve and verify a track directory safely inside ~/.maskill/tracks."""
    validate_slug_or_raise(slug)
    tracks_root = get_tracks_dir().resolve()
    track_dir = (tracks_root / slug).resolve()
    if track_dir.parent != tracks_root:
        raise MaskillError(f"Unsafe track path resolved for slug '{slug}'.")
    if must_exist and not (track_dir / "meta.json").is_file():
        raise MaskillError(f"Track '{slug}' does not exist.")
    return track_dir


def clamp_mastery(value: int) -> int:
    return max(0, min(3, value))


def next_review_date(as_of: datetime.date, mastery: int) -> str:
    days = REVIEW_INTERVAL_DAYS[clamp_mastery(mastery)]
    return (as_of + datetime.timedelta(days=days)).isoformat()


def _dedupe_strings(existing: list[str], additions: list[str]) -> list[str]:
    result = list(existing)
    seen = {item.strip().lower() for item in result}
    for item in additions:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _remove_strings(existing: list[str], removals: list[str]) -> tuple[list[str], list[str]]:
    remove_keys = {item.strip().lower() for item in removals if item.strip()}
    remaining: list[str] = []
    removed: list[str] = []
    for item in existing:
        if item.strip().lower() in remove_keys:
            removed.append(item)
        else:
            remaining.append(item)
    return remaining, removed


def _merge_terms(
    existing_terms: list[dict[str, Any]],
    incoming_terms: list[dict[str, Any]],
    as_of: datetime.date,
    is_review: bool,
) -> list[dict[str, Any]]:
    merged = [dict(term) for term in existing_terms]
    index_by_key: dict[str, int] = {
        str(term.get("term", "")).strip().lower(): idx for idx, term in enumerate(merged)
    }
    as_of_str = as_of.isoformat()

    for raw in incoming_terms:
        if not isinstance(raw, dict):
            raise MaskillError("Each term entry must be a JSON object.")
        term_name = raw.get("term")
        definition = raw.get("definition")
        if not isinstance(term_name, str) or not term_name.strip():
            raise MaskillError("Each term requires a non-empty 'term' string.")
        if not isinstance(definition, str) or not definition.strip():
            raise MaskillError(f"Term '{term_name}' requires a non-empty 'definition' string.")

        cleaned_term = term_name.strip()
        cleaned_def = definition.strip()
        key = cleaned_term.lower()

        raw_mastery = raw.get("mastery")
        raw_delta = raw.get("mastery_delta")
        if raw_mastery is not None:
            if isinstance(raw_mastery, bool) or not isinstance(raw_mastery, int):
                raise MaskillError(f"Term '{cleaned_term}' mastery must be an integer.")
        if raw_delta is not None:
            if isinstance(raw_delta, bool) or not isinstance(raw_delta, int):
                raise MaskillError(f"Term '{cleaned_term}' mastery_delta must be an integer.")

        context = raw.get("context")
        if context is not None and not isinstance(context, str):
            raise MaskillError(f"Term '{cleaned_term}' context must be a string.")

        explicit_next_review = raw.get("next_review")
        if explicit_next_review is not None:
            if not isinstance(explicit_next_review, str):
                raise MaskillError(f"Term '{cleaned_term}' next_review must be YYYY-MM-DD.")
            try:
                datetime.date.fromisoformat(explicit_next_review)
            except ValueError as exc:
                raise MaskillError(
                    f"Term '{cleaned_term}' has invalid next_review date '{explicit_next_review}'."
                ) from exc

        if key in index_by_key:
            entry = merged[index_by_key[key]]
            current_mastery = int(entry.get("mastery", 0))
            if raw_mastery is not None:
                new_mastery = clamp_mastery(raw_mastery)
            elif raw_delta is not None:
                new_mastery = clamp_mastery(current_mastery + raw_delta)
            else:
                new_mastery = clamp_mastery(current_mastery)

            entry["term"] = cleaned_term
            entry["definition"] = cleaned_def
            if context is not None:
                entry["context"] = context.strip()
            entry["mastery"] = new_mastery
            if is_review:
                entry["review_count"] = int(entry.get("review_count", 0)) + 1
                entry["last_reviewed"] = as_of_str
            elif "review_count" not in entry:
                entry["review_count"] = 0
                entry["last_reviewed"] = as_of_str
            entry["next_review"] = (
                explicit_next_review
                if explicit_next_review is not None
                else next_review_date(as_of, new_mastery)
            )
        else:
            if raw_mastery is not None:
                new_mastery = clamp_mastery(raw_mastery)
            elif raw_delta is not None:
                new_mastery = clamp_mastery(raw_delta)
            else:
                new_mastery = 0

            entry = {
                "term": cleaned_term,
                "definition": cleaned_def,
                "context": context.strip() if isinstance(context, str) else "",
                "mastery": new_mastery,
                "review_count": 1 if is_review else 0,
                "last_reviewed": as_of_str,
                "next_review": (
                    explicit_next_review
                    if explicit_next_review is not None
                    else next_review_date(as_of, new_mastery)
                ),
            }
            index_by_key[key] = len(merged)
            merged.append(entry)

    return merged


def _validate_and_normalize_roadmap(slug: str, raw: Any, now: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise MaskillError("Roadmap JSON must be an object containing a 'phases' list.")
    phases = raw.get("phases")
    if not isinstance(phases, list):
        raise MaskillError("Roadmap must contain a 'phases' list.")

    seen_milestone_ids: set[str] = set()
    normalized_phases: list[dict[str, Any]] = []

    for phase_idx, phase in enumerate(phases):
        if not isinstance(phase, dict):
            raise MaskillError(f"phases[{phase_idx}] must be an object.")
        phase_id = phase.get("id")
        phase_title = phase.get("title")
        if not isinstance(phase_id, str) or not phase_id.strip():
            raise MaskillError(f"phases[{phase_idx}].id must be a non-empty string.")
        if not isinstance(phase_title, str) or not phase_title.strip():
            raise MaskillError(f"phases[{phase_idx}].title must be a non-empty string.")

        milestones = phase.get("milestones")
        if not isinstance(milestones, list):
            raise MaskillError(f"phases[{phase_idx}].milestones must be a list.")

        normalized_milestones: list[dict[str, Any]] = []
        for ms_idx, ms in enumerate(milestones):
            if not isinstance(ms, dict):
                raise MaskillError(f"phases[{phase_idx}].milestones[{ms_idx}] must be an object.")
            ms_id = ms.get("id")
            ms_title = ms.get("title")
            if not isinstance(ms_id, str) or not ms_id.strip():
                raise MaskillError(
                    f"phases[{phase_idx}].milestones[{ms_idx}].id must be a non-empty string."
                )
            if not isinstance(ms_title, str) or not ms_title.strip():
                raise MaskillError(
                    f"phases[{phase_idx}].milestones[{ms_idx}].title must be a non-empty string."
                )
            ms_id_clean = ms_id.strip()
            if ms_id_clean in seen_milestone_ids:
                raise MaskillError(f"Duplicate milestone id '{ms_id_clean}' in roadmap.")
            seen_milestone_ids.add(ms_id_clean)

            status = ms.get("status", "pending")
            if status not in VALID_MILESTONE_STATUSES:
                allowed = ", ".join(sorted(VALID_MILESTONE_STATUSES))
                raise MaskillError(
                    f"Milestone '{ms_id_clean}' has invalid status '{status}'. Expected: {allowed}."
                )

            description = ms.get("description", "")
            if not isinstance(description, str):
                raise MaskillError(f"Milestone '{ms_id_clean}' description must be a string.")

            tools = ms.get("recommended_tools", [])
            if not isinstance(tools, list) or not all(
                isinstance(tool, str) and tool.strip() for tool in tools
            ):
                raise MaskillError(
                    f"Milestone '{ms_id_clean}' recommended_tools must be a list of strings."
                )

            normalized_milestones.append(
                {
                    "id": ms_id_clean,
                    "title": ms_title.strip(),
                    "description": description.strip(),
                    "status": status,
                    "recommended_tools": [tool.strip() for tool in tools],
                    "updated_at": ms.get("updated_at") or now,
                }
            )

        normalized_phases.append(
            {
                "id": phase_id.strip(),
                "title": phase_title.strip(),
                "milestones": normalized_milestones,
            }
        )

    return {
        "schema_version": 1,
        "track": slug,
        "updated_at": now,
        "phases": normalized_phases,
    }


def _find_milestone(roadmap: dict[str, Any], milestone_id: str) -> dict[str, Any] | None:
    for phase in roadmap.get("phases", []):
        for milestone in phase.get("milestones", []):
            if milestone.get("id") == milestone_id:
                return milestone
    return None


def cmd_preferences_get(_args: argparse.Namespace) -> dict[str, Any]:
    pref_path = get_maskill_home() / "preferences.json"
    if not pref_path.is_file():
        return dict(DEFAULT_PREFERENCES)
    data = read_json_file(pref_path)
    merged = dict(DEFAULT_PREFERENCES)
    if isinstance(data, dict):
        merged.update(data)
    return merged


def cmd_preferences_set(args: argparse.Namespace) -> dict[str, Any]:
    pref_path = get_maskill_home() / "preferences.json"
    current = dict(DEFAULT_PREFERENCES)
    if pref_path.is_file():
        existing = read_json_file(pref_path)
        if isinstance(existing, dict):
            current.update(existing)

    if args.file:
        incoming = read_json_input(args.file)
        if not isinstance(incoming, dict):
            raise MaskillError("Preferences JSON file must contain an object.")
        if "tools" in incoming:
            if not isinstance(incoming["tools"], list) or not all(
                isinstance(item, str) for item in incoming["tools"]
            ):
                raise MaskillError("Preferences 'tools' field must be a list of strings.")
        current.update(incoming)

    if args.language is not None:
        current["language"] = args.language.strip()
    if args.role is not None:
        current["role"] = args.role.strip()
    if args.depth is not None:
        current["depth"] = args.depth.strip()
    if args.style is not None:
        current["style"] = args.style.strip()
    if args.time_budget is not None:
        current["time_budget"] = args.time_budget.strip()
    if args.tools is not None:
        current["tools"] = [item.strip() for item in args.tools.split(",") if item.strip()]

    current["schema_version"] = 1
    current["updated_at"] = utc_now_iso()
    atomic_write_json(pref_path, current)
    return current


def cmd_track_list(_args: argparse.Namespace) -> list[dict[str, Any]]:
    tracks_root = get_tracks_dir()
    if not tracks_root.is_dir():
        return []
    tracks: list[dict[str, Any]] = []
    for child in sorted(tracks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or not is_valid_slug(child.name):
            continue
        meta_path = child / "meta.json"
        if not meta_path.is_file():
            continue
        meta = read_json_file(meta_path)
        tracks.append(
            {
                "slug": meta.get("slug", child.name),
                "objective": meta.get("objective", ""),
                "target_role": meta.get("target_role", ""),
                "baseline_level": meta.get("baseline_level"),
                "updated_at": meta.get("updated_at"),
            }
        )
    return tracks


def cmd_track_init(args: argparse.Namespace) -> dict[str, Any]:
    slug = validate_slug_or_raise(args.slug)
    objective = args.objective.strip()
    if not objective:
        raise MaskillError("--objective must be a non-empty string.")
    if args.level is not None and args.level not in VALID_BASELINE_LEVELS:
        allowed = ", ".join(sorted(VALID_BASELINE_LEVELS))
        raise MaskillError(f"Invalid --level '{args.level}'. Expected one of: {allowed}.")

    track_dir = get_track_dir(slug, must_exist=False)
    if (track_dir / "meta.json").is_file():
        raise MaskillError(f"Track '{slug}' already exists.")

    now = utc_now_iso()
    (track_dir / "guides").mkdir(parents=True, exist_ok=True)

    meta = {
        "schema_version": 1,
        "slug": slug,
        "objective": objective,
        "target_role": args.target_role.strip() if args.target_role else "",
        "baseline_level": args.level,
        "created_at": now,
        "updated_at": now,
    }
    roadmap = {
        "schema_version": 1,
        "track": slug,
        "updated_at": now,
        "phases": [],
    }
    word_bank = {
        "schema_version": 1,
        "track": slug,
        "updated_at": now,
        "terms": [],
    }
    progress = {
        "schema_version": 1,
        "track": slug,
        "updated_at": now,
        "active_gaps": [],
        "strengths": [],
        "history": [],
    }

    atomic_write_json(track_dir / "meta.json", meta)
    atomic_write_json(track_dir / "roadmap.json", roadmap)
    atomic_write_json(track_dir / "word-bank.json", word_bank)
    atomic_write_json(track_dir / "progress.json", progress)
    return meta


def cmd_roadmap_show(args: argparse.Namespace) -> dict[str, Any]:
    track_dir = get_track_dir(args.slug, must_exist=True)
    return read_json_file(track_dir / "roadmap.json")


def cmd_roadmap_set(args: argparse.Namespace) -> dict[str, Any]:
    track_dir = get_track_dir(args.slug, must_exist=True)
    raw = read_json_input(args.file)
    now = utc_now_iso()
    normalized = _validate_and_normalize_roadmap(args.slug, raw, now)
    atomic_write_json(track_dir / "roadmap.json", normalized)

    meta_path = track_dir / "meta.json"
    meta = read_json_file(meta_path)
    meta["updated_at"] = now
    atomic_write_json(meta_path, meta)
    return normalized


def cmd_roadmap_mark(args: argparse.Namespace) -> dict[str, Any]:
    if args.status not in VALID_MILESTONE_STATUSES:
        allowed = ", ".join(sorted(VALID_MILESTONE_STATUSES))
        raise MaskillError(f"Invalid status '{args.status}'. Expected one of: {allowed}.")

    track_dir = get_track_dir(args.slug, must_exist=True)
    roadmap_path = track_dir / "roadmap.json"
    roadmap = read_json_file(roadmap_path)
    milestone = _find_milestone(roadmap, args.milestone_id)
    if milestone is None:
        raise MaskillError(
            f"Milestone '{args.milestone_id}' not found in track '{args.slug}'."
        )

    now = utc_now_iso()
    milestone["status"] = args.status
    milestone["updated_at"] = now
    roadmap["updated_at"] = now
    atomic_write_json(roadmap_path, roadmap)

    meta_path = track_dir / "meta.json"
    meta = read_json_file(meta_path)
    meta["updated_at"] = now
    atomic_write_json(meta_path, meta)
    return {
        "track": args.slug,
        "milestone_id": args.milestone_id,
        "status": args.status,
        "updated_at": now,
    }


def cmd_wordbank_list(args: argparse.Namespace) -> dict[str, Any]:
    track_dir = get_track_dir(args.slug, must_exist=True)
    as_of = parse_as_of_date(args.as_of)
    as_of_str = as_of.isoformat()
    word_bank = read_json_file(track_dir / "word-bank.json")
    terms = word_bank.get("terms", [])

    if args.due:
        terms = [
            term
            for term in terms
            if isinstance(term.get("next_review"), str) and term["next_review"] <= as_of_str
        ]

    return {
        "track": args.slug,
        "as_of": as_of_str,
        "due_only": bool(args.due),
        "count": len(terms),
        "terms": terms,
    }


def cmd_wordbank_upsert(args: argparse.Namespace) -> dict[str, Any]:
    track_dir = get_track_dir(args.slug, must_exist=True)
    as_of = parse_as_of_date(args.as_of)
    raw = read_json_input(args.file)

    if isinstance(raw, list):
        incoming_terms = raw
    elif isinstance(raw, dict) and isinstance(raw.get("terms"), list):
        incoming_terms = raw["terms"]
    else:
        raise MaskillError(
            "Wordbank upsert input must be a JSON list of terms or an object with a 'terms' list."
        )

    wb_path = track_dir / "word-bank.json"
    word_bank = read_json_file(wb_path)
    merged = _merge_terms(word_bank.get("terms", []), incoming_terms, as_of, is_review=False)

    now = utc_now_iso()
    word_bank["schema_version"] = 1
    word_bank["track"] = args.slug
    word_bank["updated_at"] = now
    word_bank["terms"] = merged
    atomic_write_json(wb_path, word_bank)
    return {
        "track": args.slug,
        "total_terms": len(merged),
        "upserted": len(incoming_terms),
        "updated_at": now,
    }


def cmd_ingest(args: argparse.Namespace) -> dict[str, Any]:
    slug = validate_slug_or_raise(args.slug)
    track_dir = get_track_dir(slug, must_exist=True)
    as_of = parse_as_of_date(args.as_of)
    as_of_str = as_of.isoformat()

    payload = read_json_input(args.file)
    errors = validate_payload(payload)
    if errors:
        raise MaskillError("Payload validation failed:\n- " + "\n- ".join(errors))

    if payload["track"] != slug:
        raise MaskillError(
            f"Payload track '{payload['track']}' does not match target track '{slug}'."
        )

    meta_path = track_dir / "meta.json"
    roadmap_path = track_dir / "roadmap.json"
    wb_path = track_dir / "word-bank.json"
    progress_path = track_dir / "progress.json"

    meta = read_json_file(meta_path)
    roadmap = read_json_file(roadmap_path)
    word_bank = read_json_file(wb_path)
    progress = read_json_file(progress_path)

    milestone_id = payload.get("milestone_id")
    milestone_status = payload.get("milestone_status")
    target_milestone: dict[str, Any] | None = None
    if milestone_id is not None:
        target_milestone = _find_milestone(roadmap, milestone_id)
        if target_milestone is None and milestone_status is not None:
            raise MaskillError(
                f"Milestone '{milestone_id}' not found in track '{slug}' roadmap."
            )

    now = utc_now_iso()
    roadmap_updated = False
    if target_milestone is not None:
        if milestone_status is not None:
            target_milestone["status"] = milestone_status
            target_milestone["updated_at"] = now
            roadmap["updated_at"] = now
            roadmap_updated = True
        payload_tools = payload.get("recommended_tools") or []
        if payload_tools:
            target_milestone["recommended_tools"] = _dedupe_strings(
                target_milestone.get("recommended_tools", []), payload_tools
            )
            target_milestone["updated_at"] = now
            roadmap["updated_at"] = now
            roadmap_updated = True

    baseline_updated = False
    if payload["kind"] == "diagnostic" and payload.get("baseline_level"):
        meta["baseline_level"] = payload["baseline_level"]
        baseline_updated = True
    meta["updated_at"] = now

    incoming_terms = payload.get("terms") or []
    if incoming_terms:
        word_bank["terms"] = _merge_terms(
            word_bank.get("terms", []), incoming_terms, as_of, is_review=True
        )
        word_bank["updated_at"] = now

    current_strengths = progress.get("strengths", [])
    if payload.get("strengths"):
        current_strengths = _dedupe_strings(current_strengths, payload["strengths"])

    current_gaps = progress.get("active_gaps", [])
    added_gaps: list[str] = []
    if payload.get("gaps"):
        existing_keys = {g.strip().lower() for g in current_gaps}
        for gap in payload["gaps"]:
            cleaned = gap.strip()
            if cleaned and cleaned.lower() not in existing_keys:
                added_gaps.append(cleaned)
                existing_keys.add(cleaned.lower())
        current_gaps = _dedupe_strings(current_gaps, payload["gaps"])

    removed_gaps: list[str] = []
    if payload.get("resolved_gaps"):
        current_gaps, removed_gaps = _remove_strings(current_gaps, payload["resolved_gaps"])

    history = progress.get("history", [])
    history.append(
        {
            "timestamp": now,
            "date": as_of_str,
            "kind": payload["kind"],
            "summary": payload["summary"].strip(),
            "milestone_id": milestone_id,
            "milestone_status": milestone_status,
            "baseline_level": payload.get("baseline_level"),
            "score": payload.get("score"),
            "recommended_tools": payload.get("recommended_tools") or [],
            "gaps_added": added_gaps,
            "gaps_resolved": removed_gaps,
            "terms_updated": len(incoming_terms),
        }
    )

    progress["strengths"] = current_strengths
    progress["active_gaps"] = current_gaps
    progress["history"] = history
    progress["updated_at"] = now

    if roadmap_updated:
        atomic_write_json(roadmap_path, roadmap)
    if incoming_terms:
        atomic_write_json(wb_path, word_bank)
    atomic_write_json(progress_path, progress)
    atomic_write_json(meta_path, meta)

    return {
        "track": slug,
        "kind": payload["kind"],
        "date": as_of_str,
        "baseline_level": meta.get("baseline_level"),
        "baseline_updated": baseline_updated,
        "milestone_updated": milestone_id if roadmap_updated else None,
        "milestone_status": milestone_status if roadmap_updated else None,
        "terms_updated": len(incoming_terms),
        "active_gaps_count": len(current_gaps),
        "history_count": len(history),
    }


def _summarize_track(slug: str, as_of: datetime.date) -> dict[str, Any]:
    track_dir = get_track_dir(slug, must_exist=True)
    meta = read_json_file(track_dir / "meta.json")
    roadmap = read_json_file(track_dir / "roadmap.json")
    word_bank = read_json_file(track_dir / "word-bank.json")
    progress = read_json_file(track_dir / "progress.json")

    all_milestones: list[dict[str, Any]] = []
    for phase in roadmap.get("phases", []):
        all_milestones.extend(phase.get("milestones", []))

    total = len(all_milestones)
    done = sum(1 for ms in all_milestones if ms.get("status") == "done")
    in_progress = sum(1 for ms in all_milestones if ms.get("status") == "in_progress")
    pending = sum(1 for ms in all_milestones if ms.get("status") == "pending")
    percent = round((done / total) * 100, 1) if total > 0 else 0.0

    active_milestone: dict[str, Any] | None = None
    for desired in ("in_progress", "pending"):
        for ms in all_milestones:
            if ms.get("status") == desired:
                active_milestone = {
                    "id": ms.get("id"),
                    "title": ms.get("title"),
                    "status": ms.get("status"),
                }
                break
        if active_milestone is not None:
            break

    as_of_str = as_of.isoformat()
    terms = word_bank.get("terms", [])
    due_count = sum(
        1
        for term in terms
        if isinstance(term.get("next_review"), str) and term["next_review"] <= as_of_str
    )

    open_gaps = progress.get("active_gaps", [])
    return {
        "slug": slug,
        "objective": meta.get("objective", ""),
        "target_role": meta.get("target_role", ""),
        "baseline_level": meta.get("baseline_level"),
        "milestones": {
            "total": total,
            "done": done,
            "in_progress": in_progress,
            "pending": pending,
            "percent_complete": percent,
        },
        "active_milestone": active_milestone,
        "wordbank": {
            "total_terms": len(terms),
            "due_terms": due_count,
        },
        "open_gaps": open_gaps,
        "open_gaps_count": len(open_gaps),
        "sessions_logged": len(progress.get("history", [])),
    }


def _format_status_text(summary: dict[str, Any]) -> str:
    lines: list[str] = [f"maskill status (as of {summary['as_of']})"]
    tracks = summary["tracks"]
    if not tracks:
        lines.append("No tracks initialized.")
        return "\n".join(lines)

    for track in tracks:
        ms = track["milestones"]
        active = track["active_milestone"]
        active_str = (
            f"{active['id']} - {active['title']} ({active['status']})"
            if active
            else "none"
        )
        gaps_str = ", ".join(track["open_gaps"]) if track["open_gaps"] else "none"
        level_str = track["baseline_level"] or "unassessed"
        lines.append(
            f"- {track['slug']} [{level_str}] | "
            f"Milestones: {ms['done']}/{ms['total']} ({ms['percent_complete']}%) | "
            f"Active: {active_str} | "
            f"Due terms: {track['wordbank']['due_terms']}/{track['wordbank']['total_terms']} | "
            f"Open gaps ({track['open_gaps_count']}): {gaps_str}"
        )
    return "\n".join(lines)


def cmd_status(args: argparse.Namespace) -> dict[str, Any] | str:
    as_of = parse_as_of_date(args.as_of)
    if args.slug:
        tracks = [_summarize_track(args.slug, as_of)]
    else:
        track_list = cmd_track_list(args)
        tracks = [_summarize_track(item["slug"], as_of) for item in track_list]

    summary: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "track_count": len(tracks),
        "tracks": tracks,
    }
    if args.format == "text":
        return _format_status_text(summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="maskill_state.py",
        description="Manage isolated local learning state for maskill.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # preferences
    pref_parser = subparsers.add_parser("preferences", help="Manage global learner preferences.")
    pref_sub = pref_parser.add_subparsers(dest="subcommand", required=True)

    pref_get = pref_sub.add_parser("get", help="Display global preferences.")
    pref_get.set_defaults(func=cmd_preferences_get)

    pref_set = pref_sub.add_parser("set", help="Update global preferences.")
    pref_set.add_argument("--language", help="Preferred communication language (e.g. en, es).")
    pref_set.add_argument("--role", help="Current or target developer role.")
    pref_set.add_argument("--depth", help="Explanation depth (e.g. concise, practical, deep).")
    pref_set.add_argument("--style", help="Learning style (e.g. hands-on, socratic, theory-first).")
    pref_set.add_argument("--time-budget", dest="time_budget", help="Available study budget.")
    pref_set.add_argument("--tools", help="Comma-separated preferred tools or ecosystems.")
    pref_set.add_argument("--file", help="JSON file (or '-') to merge into preferences.")
    pref_set.set_defaults(func=cmd_preferences_set)

    # track
    track_parser = subparsers.add_parser("track", help="Manage isolated learning tracks.")
    track_sub = track_parser.add_subparsers(dest="subcommand", required=True)

    track_list = track_sub.add_parser("list", help="List initialized learning tracks.")
    track_list.set_defaults(func=cmd_track_list)

    track_init = track_sub.add_parser("init", help="Initialize a new isolated learning track.")
    track_init.add_argument("slug", help="Track slug (lowercase alphanumeric and hyphens).")
    track_init.add_argument("--objective", required=True, help="Learning objective for the track.")
    track_init.add_argument("--target-role", dest="target_role", help="Optional target role.")
    track_init.add_argument(
        "--level",
        choices=sorted(VALID_BASELINE_LEVELS),
        help="Optional initial baseline level.",
    )
    track_init.set_defaults(func=cmd_track_init)

    # roadmap
    roadmap_parser = subparsers.add_parser("roadmap", help="Inspect or update track roadmaps.")
    roadmap_sub = roadmap_parser.add_subparsers(dest="subcommand", required=True)

    roadmap_show = roadmap_sub.add_parser("show", help="Show the roadmap for a track.")
    roadmap_show.add_argument("slug", help="Track slug.")
    roadmap_show.set_defaults(func=cmd_roadmap_show)

    roadmap_set = roadmap_sub.add_parser("set", help="Save a roadmap JSON document for a track.")
    roadmap_set.add_argument("slug", help="Track slug.")
    roadmap_set.add_argument("--file", required=True, help="Roadmap JSON file path or '-' for stdin.")
    roadmap_set.set_defaults(func=cmd_roadmap_set)

    roadmap_mark = roadmap_sub.add_parser("mark", help="Update a milestone status.")
    roadmap_mark.add_argument("slug", help="Track slug.")
    roadmap_mark.add_argument("milestone_id", help="Milestone ID to update.")
    roadmap_mark.add_argument(
        "--status",
        required=True,
        choices=sorted(VALID_MILESTONE_STATUSES),
        help="New milestone status.",
    )
    roadmap_mark.set_defaults(func=cmd_roadmap_mark)

    # wordbank
    wb_parser = subparsers.add_parser("wordbank", help="Manage track concept word banks.")
    wb_sub = wb_parser.add_subparsers(dest="subcommand", required=True)

    wb_list = wb_sub.add_parser("list", help="List terms in a track word bank.")
    wb_list.add_argument("slug", help="Track slug.")
    wb_list.add_argument("--due", action="store_true", help="Return only terms due for review.")
    wb_list.add_argument("--as-of", dest="as_of", help="Reference date (YYYY-MM-DD).")
    wb_list.set_defaults(func=cmd_wordbank_list)

    wb_upsert = wb_sub.add_parser("upsert", help="Insert or update terms in a track word bank.")
    wb_upsert.add_argument("slug", help="Track slug.")
    wb_upsert.add_argument("--file", required=True, help="Terms JSON file path or '-' for stdin.")
    wb_upsert.add_argument("--as-of", dest="as_of", help="Reference date (YYYY-MM-DD).")
    wb_upsert.set_defaults(func=cmd_wordbank_upsert)

    # ingest
    ingest_parser = subparsers.add_parser(
        "ingest", help="Validate and ingest an agent result payload into a track."
    )
    ingest_parser.add_argument("slug", help="Track slug.")
    ingest_parser.add_argument(
        "--file", required=True, help="Payload JSON file path or '-' for stdin."
    )
    ingest_parser.add_argument("--as-of", dest="as_of", help="Reference date (YYYY-MM-DD).")
    ingest_parser.set_defaults(func=cmd_ingest)

    # status
    status_parser = subparsers.add_parser(
        "status", help="Show a concise summary for one track or all tracks."
    )
    status_parser.add_argument("slug", nargs="?", default=None, help="Optional track slug.")
    status_parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="Output format (default: json).",
    )
    status_parser.add_argument("--as-of", dest="as_of", help="Reference date (YYYY-MM-DD).")
    status_parser.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        output = args.func(args)
    except MaskillError as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    if isinstance(output, str):
        print(output)
    else:
        print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
