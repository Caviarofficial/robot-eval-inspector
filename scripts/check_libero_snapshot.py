"""Check the pinned upstream manifests without packaging their source data."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc
from urllib.parse import quote
from urllib.request import urlopen

from robot_eval_inspector.cli import build_report
from robot_eval_inspector.inputs import load_manifest
from robot_eval_inspector.libero import convert

BASE = ("https://raw.githubusercontent.com/Caviarofficial/pyrua-libero-pro2-reproduction/"
        "ebc8a98e7148c2811774440a553cc14452054c9c/handoff/pro2-full-20261213/")
FILES = ("全清单6752.json", "held-out清单1356.json", "accepted-evidence/libero_goal-t3-s142.json")


def check(directory):
    sources = []
    for name in FILES:
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(BASE + quote(name), timeout=30) as response:
            path.write_bytes(response.read())
        sources.append(path)

    full, held = directory / "all", directory / "held"
    convert(sources[0], full, sources[2:])
    convert(sources[1], held, [])
    all_ids = load_manifest(full / "manifest.json")
    held_ids = load_manifest(held / "manifest.json")
    assert (len(all_ids), len(held_ids)) == (6752, 1356)
    assert held_ids.keys() <= all_ids.keys()
    tracemalloc.start()
    started = perf_counter()
    summary = build_report(full / "manifest.json", full / "episodes.jsonl", directory / "report")
    elapsed = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert summary["metrics"]["valid"] == 0
    assert summary["metrics"]["outcomes"].get("evidence-only") == 3
    print(json.dumps({
        "full_unique_ids": len(all_ids), "held_out_unique_ids": len(held_ids), "is_subset": True,
        "evidence_only": 3, "valid_policy_results": 0, "report_seconds": round(elapsed, 3),
        "python_traced_peak_mib": round(peak / 1024**2, 2),
    }, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        check(Path(sys.argv[1]))
    else:
        with TemporaryDirectory() as temp:
            check(Path(temp))
