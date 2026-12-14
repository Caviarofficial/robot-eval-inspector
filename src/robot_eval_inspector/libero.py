"""Convert pinned PyRUA LIBERO manifests and verification evidence."""

import json
from pathlib import Path

from .inputs import digest, write_json


def convert(manifest_path: Path, output: Path, evidence_paths, catalogue_path=None):
    source = json.loads(manifest_path.read_text(encoding="utf-8"))
    labels = json.loads(catalogue_path.read_text(encoding="utf-8")) if catalogue_path else {}
    runs = []
    for row in source["runs"]:
        scene_hash = row["bddl_sha256"]
        runs.append({
            "run_id": row["id"], "benchmark": "LIBERO-Pro2.0",
            "task_id": f"{row['suite']}/{row['base_task_id']}",
            "condition_id": labels.get(row["case_id"], "unknown"),
            "seed": row["seed"], "init_state_id": str(row["init_state_id"]),
            "max_steps": row["max_steps"], "case_id": row["case_id"],
            "case_kind": row["case_kind"], "split": row["split"],
            "reset_stabilization_steps": row["reset_stabilization_steps"],
            "protocol": {
                "benchmark_version": row["task_version"], "scene_hash": scene_hash,
                "observation_schema": row["observation_schema_version"],
                "action_schema": row["action_schema_version"],
            },
        })
    evidence = []
    for path in evidence_paths:
        raw = json.loads(path.read_text(encoding="utf-8"))
        content_hash = digest(path)
        for row in raw["verified_rows"]:
            evidence.append({
                "run_id": row["id"], "attempt_id": f"evidence-{content_hash}",
                "status": "evidence-only", "success": None, "steps": None,
                "protocol": {"scene_hash": row["bddl_sha256"]},
                "evidence": {key: value for key, value in row.items() if key != "id"},
            })
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "manifest.json", {
        "schema_version": 1, "provenance": {"manifest_sha256": digest(manifest_path)}, "runs": runs,
    })
    with (output / "episodes.jsonl").open("w", encoding="utf-8") as handle:
        for row in evidence:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
