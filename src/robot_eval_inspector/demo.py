"""A public, synthetic fixture with exact expected outcomes."""

import json

from .inputs import write_json


def write_demo(output):
    output.mkdir(parents=True, exist_ok=True)
    (output / "logs").mkdir(exist_ok=True)
    runs, episodes = [], []
    pairs = [
        ("success", "success"), ("success", "failure"),
        ("failure", "success"), ("failure", "failure"),
        ("success", "missing"), ("error", "success"),
    ]
    for seed, outcomes in enumerate(pairs, 1):
        for cohort, outcome in zip(("baseline", "candidate"), outcomes, strict=True):
            run_id = f"{cohort}-{seed}"
            runs.append({
                "run_id": run_id, "benchmark": "SyntheticReach",
                "task_id": "reach-near" if seed <= 3 else "reach-far",
                "condition_id": "clean", "cohort": cohort, "pair_id": f"scene-{seed}",
                "seed": seed, "init_state_id": f"initial-{seed}", "max_steps": 50,
                "protocol": {
                    "benchmark_version": "1", "simulator_version": "fixture-v1",
                    "strategy_version": cohort, "observation_schema": "xyz-v1",
                    "action_schema": "xyz-v1", "scoring_rule": "final-success-v1",
                    "base_scene_hash": f"scene-{seed}", "scene_hash": f"scene-{seed}",
                },
            })
            if outcome == "missing":
                continue
            result = {
                "run_id": run_id, "attempt_id": "1",
                "status": "error" if outcome == "error" else "completed",
                "success": None if outcome == "error" else outcome == "success",
                "steps": 12 if outcome == "error" else 50,
                "terminated": False, "truncated": outcome != "error",
                "log_path": f"logs/{run_id}.txt",
            }
            if outcome != "success":
                result["failure_reason"] = "Synthetic interrupted worker" if outcome == "error" else "Target missed at the final step"
            (output / result["log_path"]).write_text(f"Synthetic fixture\nRun {run_id}\nOutcome {outcome}\n", encoding="utf-8")
            episodes.append(result)
    episodes.append(episodes[3].copy())
    manifest = output / "manifest.json"
    logs = output / "episodes.jsonl"
    write_json(manifest, {"schema_version": 1, "runs": runs})
    with logs.open("w", encoding="utf-8") as stream:
        for row in episodes:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    return manifest, logs
