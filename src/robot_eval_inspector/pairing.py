"""Compare exact matched runs while reporting every exclusion."""

from collections import Counter, defaultdict

from .audit import VALID
from .inputs import PROTOCOL_FIELDS


def compare(rows, left, right, mode="strategy", *, allow_scene_change=False):
    if left == right:
        raise ValueError("comparison cohorts must be different")
    if mode not in {"strategy", "perturbation"}:
        raise ValueError("comparison mode must be strategy or perturbation")
    if mode != "perturbation" and allow_scene_change:
        raise ValueError("only perturbation comparisons may allow scene changes")

    pairs = defaultdict(lambda: defaultdict(list))
    exclusions = []
    for row in rows:
        cohort = row.get("cohort")
        if cohort not in (left, right):
            continue
        pair_id = row.get("pair_id")
        if not pair_id:
            exclusions.append({"run_ids": [row["run_id"]], "reason": "missing_pair_id"})
            continue
        pairs[pair_id][cohort].append(row)

    counts = Counter(dict.fromkeys(("both_success", "left_only", "right_only", "both_failure"), 0))
    matched = []
    for pair_id, sides in sorted(pairs.items()):
        a, b = sides[left], sides[right]
        ids = [r["run_id"] for r in a + b]
        if len(a) > 1 or len(b) > 1:
            reason = "ambiguous_side"
        elif not a or not b:
            reason = "missing_side"
        else:
            reason = mismatch(a[0], b[0], mode, allow_scene_change)
        if reason:
            exclusions.append({"pair_id": pair_id, "run_ids": ids, "reason": reason})
            continue
        outcomes = (a[0]["outcome"], b[0]["outcome"])
        category = {
            ("success", "success"): "both_success", ("success", "failure"): "left_only",
            ("failure", "success"): "right_only", ("failure", "failure"): "both_failure",
        }[outcomes]
        counts[category] += 1
        matched.append({"pair_id": pair_id, "run_ids": ids, "category": category})
    n = len(matched)
    return {
        "left": left, "right": right, "mode": mode, "allow_scene_change": allow_scene_change,
        "n": n, "fourfold": dict(counts),
        "right_minus_left_pp": 100 * (counts["right_only"] - counts["left_only"]) / n if n else None,
        "matched": matched, "exclusions": exclusions,
    }


def mismatch(a, b, mode, allow_scene_change):
    for field in ("benchmark", "task_id", "seed", "init_state_id", "max_steps", "reset_stabilization_steps", "split"):
        if a.get(field) != b.get(field):
            return f"mismatch:{field}"
    pa, pb = a.get("protocol", {}), b.get("protocol", {})
    allowed = {"strategy_version"} if mode == "strategy" else set()
    if allow_scene_change:
        allowed.add("scene_hash")
    for field in PROTOCOL_FIELDS:
        if not all(isinstance(p.get(field), str) and p[field].strip() for p in (pa, pb)):
            return f"missing_protocol:{field}"
        if field not in allowed and pa[field] != pb[field]:
            return f"mismatch:{field}"
    if mode == "strategy" and a["condition_id"] != b["condition_id"]:
        return "mismatch:condition_id"
    if a["outcome"] not in VALID or b["outcome"] not in VALID:
        return f"ineligible_outcome:{a['outcome']}/{b['outcome']}"
    return None
