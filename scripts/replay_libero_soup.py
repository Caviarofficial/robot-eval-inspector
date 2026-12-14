"""Replay LIBERO-Pro2.0 issue #3's soup trajectory through the upstream adapter.

Run in an isolated LIBERO runtime. Inputs stay in their original repositories.
"""

import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

import h5py
import numpy as np


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def replay(args):
    source = args.source.resolve()
    sim = source / "simulator-source"
    sim_package = sim / "libero/libero"
    sys.path.insert(0, str(source))
    sys.path.insert(0, str(sim))
    os.environ["LIBERO_PRO_ROOT"] = str(sim)
    os.environ["LIBERO_CONFIG_PATH"] = args.config
    config = {
        "benchmark_root": str(sim_package), "bddl_files": str(sim_package / "bddl_files"),
        "init_states": str(sim_package / "init_files"), "datasets": str(args.dataset.resolve().parent),
        "assets": str(sim_package / "assets"),
    }
    (Path(args.config) / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    from libero_remote.environment.libero import LiberoEnvironmentAdapter, LIBERO_SETTLING_STEPS

    with h5py.File(args.dataset, "r") as handle:
        data = handle["data"]
        group = data["demo_1"]
        source_meta = json.loads(group.attrs["source_metadata"])
        generation = json.loads(data.attrs["generation_metadata"])
        server_outcome = json.loads(group.attrs["server_outcome"])
        actions = group["actions"][:]
        recorded_pos = group["obs/robot0_eef_pos"][:]

    spec = {
        **source_meta["env_args"],
        "camera_names": ["agentview", "robot0_eye_in_hand"],
        "_bddl_path": str(args.bddl.resolve()),
    }
    if actions.shape != (460, 7) or spec["seed"] != 500002 or spec["init_state_id"] != 2:
        raise ValueError("This dataset item is not the soup trajectory from issue #3")
    bddl_hash = digest(args.bddl)
    if bddl_hash != generation["bddl_sha256"] and not args.allow_scene_difference:
        raise ValueError("BDDL hash does not match collected trajectory; a mismatch needs an explicit diagnostic run")

    env = LiberoEnvironmentAdapter()
    trace = []
    try:
        state = env.create(spec)
        initial = state["environment_reproducibility"]
        if state["action_schema"] != source_meta["action_schema"]:
            raise ValueError("Action semantics differ from the recorded trajectory")
        for index, action in enumerate(actions):
            before = state["observation"]["robot0_eef_pos"]
            state = env.step(action)
            after = state["observation"]["robot0_eef_pos"]
            trace.append({
                "step": index + 1, "success": state["success"],
                "terminated": state["terminated"], "truncated": state["truncated"],
                "reward": state["reward"],
                "eef_error_pre_m": float(np.linalg.norm(before - recorded_pos[index])),
                "eef_error_post_m": float(np.linalg.norm(after - recorded_pos[index])),
            })
            if state["terminated"] or state["truncated"]:
                break
    finally:
        env.close()

    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "step-diagnostics.jsonl").open("w", encoding="utf-8") as writer:
        for step in trace:
            writer.write(json.dumps(step, allow_nan=False) + "\n")
    result = {
        "revision": subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip(),
        "dataset_sha256": digest(args.dataset), "dataset": "libero_10/task_0/BASE/data/demo_1",
        "dataset_manifest_sha256": generation["manifest_sha256"],
        "runtime_manifest_sha256": digest(source / "assets/task_manifest.json"),
        "dataset_bddl_sha256": generation["bddl_sha256"], "runtime_bddl_sha256": bddl_hash,
        "seed": spec["seed"], "init_state_id": spec["init_state_id"],
        "settling_steps": LIBERO_SETTLING_STEPS, "camera_resolution": [spec["camera_width"], spec["camera_height"]],
        "versions": {name: version(name) for name in ("mujoco", "robosuite", "numpy", "numba", "torch", "h5py")},
        "python": platform.python_version(), "numba_disable_jit": os.environ.get("NUMBA_DISABLE_JIT", "0"),
        "recorded_outcome": server_outcome, "actions_available": len(actions), "actions_consumed": len(trace),
        "replay_outcome": trace[-1],
        "initial_state_fingerprint": initial["initial_state_fingerprint"],
        "perturbation_fingerprint": initial["perturbation_plan_fingerprint"],
    }
    (args.output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("source", "dataset", "bddl", "output"):
        parser.add_argument(f"--{path}", type=Path, required=True)
    parser.add_argument("--allow-scene-difference", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="libero-config-") as config:
        args.config = config
        replay(args)


if __name__ == "__main__":
    main()
