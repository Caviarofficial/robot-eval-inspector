"""Versioned manifest and append-only episode log readers."""

import hashlib
import json
from pathlib import Path

PROTOCOL_FIELDS = (
    "benchmark_version", "simulator_version", "strategy_version",
    "observation_schema", "action_schema", "scoring_rule",
    "base_scene_hash", "scene_hash",
)
RUN_FIELDS = ("run_id", "benchmark", "task_id", "condition_id", "init_state_id")
TERMINAL = frozenset({"completed", "error", "aborted"})
STATUSES = TERMINAL | {"running", "incomplete", "evidence-only"}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def required_string(row, field):
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def load_manifest(path: Path):
    manifest = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    if not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        raise ValueError("manifest must declare schema_version 1")
    runs = manifest.get("runs")
    if not isinstance(runs, list):
        raise ValueError("manifest runs must be a list")
    indexed = {}
    for number, row in enumerate(runs, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("run must be an object")
            run_id = required_string(row, "run_id")
            for field in RUN_FIELDS[1:]:
                required_string(row, field)
            for optional in ("cohort", "pair_id", "selected_attempt_id"):
                if optional in row:
                    required_string(row, optional)
            if type(row.get("seed")) is not int or type(row.get("max_steps")) is not int or row["max_steps"] < 1:
                raise ValueError("seed must be an integer and max_steps a positive integer")
            if not isinstance(row.get("protocol", {}), dict):
                raise ValueError("protocol must be an object")
            if run_id in indexed:
                raise ValueError(f"duplicate run_id {run_id}")
        except ValueError as exc:
            raise ValueError(f"manifest run {number}: {exc}") from exc
        indexed[run_id] = row
    return indexed


def validate_episode(row):
    if not isinstance(row, dict):
        raise ValueError("episode must be an object")
    for field in ("run_id", "attempt_id", "status"):
        required_string(row, field)
    status = row["status"]
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    success = row.get("success")
    steps = row.get("steps")
    if success is not None and (status != "completed" or type(success) is not bool):
        raise ValueError("success must be a boolean on completed records, or null")
    if steps is not None and (type(steps) is not int or steps < 0):
        raise ValueError("steps must be a nonnegative integer or null")
    for flag in ("terminated", "truncated"):
        if row.get(flag) is not None and type(row[flag]) is not bool:
            raise ValueError(f"{flag} must be a boolean or null")
    for field in ("log_path", "video_path", "failure_reason"):
        if row.get(field) is not None and not isinstance(row[field], str):
            raise ValueError(f"{field} must be a string or null")
    if not isinstance(row.get("protocol", {}), dict):
        raise ValueError("protocol must be an object")


def read_episodes(path: Path):
    issues = []
    records = []
    with path.open("rb") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, parse_constant=reject_constant)
                validate_episode(row)
            except (ValueError, UnicodeError) as exc:
                issues.append({"kind": "invalid_line", "line": number, "message": str(exc)})
                continue
            records.append(row)
    return records, issues


def reject_constant(value):
    raise ValueError(f"non-finite JSON value {value}")


def write_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
