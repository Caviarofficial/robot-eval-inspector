"""Command-line entry point."""

import argparse
from pathlib import Path
import sys

from .audit import audit, group_metrics, summarize
from .demo import write_demo
from .inputs import digest, load_manifest, read_episodes
from .libero import convert
from .pairing import compare
from .report import package_artifacts, write_report


def build_report(manifest, episodes, output, artifact_root=None, comparisons=()):
    runs = load_manifest(manifest)
    logs, input_issues = read_episodes(episodes)
    rows, audit_issues = audit(runs, logs)
    results = [compare(rows, left, right, mode, allow_scene_change=allow) for left, right, mode, allow in comparisons]
    output.mkdir(parents=True, exist_ok=True)
    packaged, artifact_issues = package_artifacts(rows, artifact_root or episodes.parent, output)
    summary = {
        "schema_version": 1,
        "inputs_sha256": {"manifest": digest(manifest), "episodes": digest(episodes)},
        "metrics": summarize(rows), "groups": group_metrics(rows),
        "issues": input_issues + audit_issues + artifact_issues, "comparisons": results,
    }
    summary["audit_issue_count"] = len(summary["issues"]) + sum(
        row["outcome"] not in {"success", "failure", "evidence-only"} for row in rows
    ) + sum(len(result["exclusions"]) for result in results)
    write_report(output, summary, rows, packaged)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(prog="robot-eval-inspector")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Create and report on the bundled synthetic fixture")
    demo.add_argument("--out", required=True, type=Path)
    report = commands.add_parser("report", help="Audit a manifest and JSONL episode log")
    for name in ("manifest", "episodes", "out"):
        report.add_argument(f"--{name}", required=True, type=Path)
    report.add_argument("--artifact-root", type=Path)
    report.add_argument("--compare", nargs=2, metavar=("LEFT", "RIGHT"), action="append", default=[])
    report.add_argument("--mode", choices=("strategy", "perturbation"), default="strategy")
    report.add_argument("--allow-scene-change", action="store_true")
    report.add_argument("--strict", action="store_true", help="Write the report then fail CI when the audit finds issues")
    libero = commands.add_parser("import-libero", help="Normalize a PyRUA manifest and optional verification evidence")
    libero.add_argument("--manifest", required=True, type=Path)
    libero.add_argument("--evidence", action="append", type=Path, default=[])
    libero.add_argument("--catalogue", type=Path, help="JSON mapping of case ID to verified perturbation label")
    libero.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "import-libero":
            convert(args.manifest, args.out, args.evidence, args.catalogue)
            print(args.out / "manifest.json")
            return 0
        if args.command == "demo":
            manifest, episodes = write_demo(args.out / "fixture")
            summary = build_report(manifest, episodes, args.out, comparisons=[("baseline", "candidate", "strategy", False)])
        else:
            summary = build_report(
                args.manifest, args.episodes, args.out, args.artifact_root,
                [(a, b, args.mode, args.allow_scene_change) for a, b in args.compare],
            )
        print(args.out / "report.html")
        return 1 if getattr(args, "strict", False) and summary["audit_issue_count"] else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"robot-eval-inspector: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
