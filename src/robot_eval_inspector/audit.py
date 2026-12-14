"""Audit first, then calculate metrics solely from eligible outcomes."""

from collections import Counter, defaultdict

from .inputs import TERMINAL

VALID = frozenset({"success", "failure"})


def summarize(rows):
    counts = Counter(row["outcome"] for row in rows)
    successes, failures = counts["success"], counts["failure"]
    expected, valid = len(rows), successes + failures
    observed = sum(row["observed"] for row in rows)
    return {
        "expected": expected,
        "observed": observed,
        "coverage": observed / expected if expected else None,
        "valid": valid,
        "successes": successes,
        "failures": failures,
        "success_rate": successes / valid if valid else None,
        "execution_errors": counts["error"] + counts["aborted"],
        "outcomes": dict(sorted(counts.items())),
    }


def audit(runs, records):
    by_run = defaultdict(lambda: defaultdict(list))
    issues = []
    for row in records:
        records_for_attempt = by_run[row["run_id"]][row["attempt_id"]]
        if row in records_for_attempt:
            issues.append({"kind": "duplicate_record", "run_id": row["run_id"], "attempt_id": row["attempt_id"]})
        else:
            records_for_attempt.append(row)

    for run_id in sorted(set(by_run) - runs.keys()):
        issues.append({"kind": "unplanned_run", "run_id": run_id, "attempts": by_run[run_id]})

    rows = []
    for run_id, plan in sorted(runs.items()):
        attempts = by_run.get(run_id, {})
        conflicts = [key for key, entries in attempts.items() if len(entries) > 1]
        selected = plan.get("selected_attempt_id")
        terminal = [key for key, entries in attempts.items() if entries[0]["status"] in TERMINAL]
        evidence = any(entry["status"] == "evidence-only" for items in attempts.values() for entry in items)
        if conflicts:
            outcome, reason, result = "conflict", "Conflicting rows for the same attempt", {}
        elif not attempts:
            outcome, reason, result = "missing", "No episode record", {}
        elif selected is not None and selected not in attempts:
            outcome, reason, result = "incomplete", "Selected attempt not found", {}
        elif selected is None and len(terminal) > 1:
            outcome, reason, result = "ambiguous_retry", "Select an official attempt in the manifest", {}
        elif selected is not None or terminal:
            result = attempts[selected if selected is not None else terminal[0]][0]
            outcome, reason = classify_result(result, plan)
        else:
            states = {items[0]["status"] for items in attempts.values()}
            if evidence and states == {"evidence-only"}:
                outcome, reason = "evidence-only", "Verification evidence has no policy outcome"
            elif "running" in states:
                outcome, reason = "running", "Reported running; no terminal result"
            else:
                outcome, reason = "incomplete", "No terminal result"
            result = {}
        if outcome in {"conflict", "ambiguous_retry", "protocol_mismatch"}:
            issues.append({"kind": outcome, "run_id": run_id, "message": reason})
        rows.append({
            **plan, "observed": bool(attempts), "outcome": outcome, "reason": reason,
            "result": result, "attempts": [entry for key in sorted(attempts) for entry in attempts[key]],
        })
    return rows, issues


def classify_result(result, plan):
    if any(
        field in plan.get("protocol", {}) and plan["protocol"][field] != value
        for field, value in result.get("protocol", {}).items()
    ) or (result.get("steps") is not None and result["steps"] > plan["max_steps"]):
        return "protocol_mismatch", "Result disagrees with planned protocol or step budget"
    status = result["status"]
    if status == "completed":
        terminal = result.get("terminated") is True or result.get("truncated") is True
        if result.get("success") is None or not terminal or result.get("steps") is None:
            return "incomplete", "Completed result is missing outcome, steps, or terminal flags"
        if result["success"]:
            return "success", ""
        return "failure", result.get("failure_reason") or "Unsuccessful terminal outcome"
    if status in {"error", "aborted"}:
        return status, result.get("failure_reason") or status.capitalize()
    if status == "running":
        return "running", "Selected attempt reported running"
    if status == "evidence-only":
        return status, "Verification evidence has no policy outcome"
    return "incomplete", "Selected result has no terminal outcome"


def group_metrics(rows):
    groups = {}
    for label, fields in {
        "task": ("benchmark", "task_id"),
        "perturbation": ("condition_id",),
        "seed": ("seed",),
        "task_perturbation_seed": ("benchmark", "task_id", "condition_id", "seed"),
        "cohort": ("cohort",),
    }.items():
        by_key = defaultdict(list)
        for row in rows:
            by_key[tuple(row.get(f, "(unspecified)") for f in fields)].append(row)
        groups[label] = [
            {"group": dict(zip(fields, key, strict=True)), **summarize(items)}
            for key, items in sorted(by_key.items())
        ]
    return groups
