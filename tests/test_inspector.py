import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from robot_eval_inspector.audit import audit
from robot_eval_inspector.cli import build_report, main
from robot_eval_inspector.demo import write_demo
from robot_eval_inspector.inputs import load_manifest, read_episodes, write_json
from robot_eval_inspector.libero import convert
from robot_eval_inspector.pairing import compare


class InspectorTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.manifest, self.logs = write_demo(self.directory / "fixture")
        self.runs = load_manifest(self.manifest)
        self.records, _ = read_episodes(self.logs)

    def test_demo_counts_and_relative_log_links(self):
        output = self.directory / "report"
        summary = build_report(
            self.manifest, self.logs, output, comparisons=[("baseline", "candidate", "strategy", False)],
        )
        metrics = summary["metrics"]
        self.assertEqual((metrics["expected"], metrics["observed"], metrics["valid"]), (12, 11, 10))
        self.assertEqual((metrics["outcomes"]["missing"], metrics["execution_errors"]), (1, 1))
        self.assertEqual([issue["kind"] for issue in summary["issues"]], ["duplicate_record"])
        for cohort in summary["groups"]["cohort"]:
            self.assertEqual((cohort["successes"], cohort["valid"]), (3, 5))
        comparison = summary["comparisons"][0]
        self.assertEqual(comparison["n"], 4)
        self.assertEqual(list(comparison["fourfold"].values()), [1, 1, 1, 1])
        self.assertEqual(comparison["right_minus_left_pp"], 0)
        relocated = self.directory / "relocated"
        shutil.move(output, relocated)
        self.assertIn('href="artifacts/', (relocated / "report.html").read_text())
        self.assertTrue(any("Synthetic interrupted worker" in value["result"].get("failure_reason", "")
                            for value in json.loads((relocated / "summary.json").read_text())["runs"]))
        self.assertTrue(any("Outcome failure" in path.read_text() for path in (relocated / "artifacts").iterdir()))

    def test_invalid_lines_manifest_duplicate_and_strict_exit(self):
        with self.logs.open("ab") as handle:
            handle.write(b'{broken}\n\xff\n')
        _, issues = read_episodes(self.logs)
        self.assertEqual([issue["kind"] for issue in issues], ["invalid_line", "invalid_line"])
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            status = main(["report", "--manifest", str(self.manifest), "--episodes", str(self.logs),
                           "--out", str(self.directory / "strict"), "--strict"])
        self.assertEqual(status, 1)
        self.assertTrue((self.directory / "strict/report.html").is_file())
        manifest = json.loads(self.manifest.read_text())
        manifest["runs"].append(manifest["runs"][0])
        write_json(self.manifest, manifest)
        with self.assertRaisesRegex(ValueError, "duplicate run_id"):
            load_manifest(self.manifest)

    def test_conflict_and_explicit_retry(self):
        first = self.records[0]
        rows, _ = audit(self.runs, [first, {**first, "success": False}])
        self.assertEqual(next(r for r in rows if r["run_id"] == first["run_id"])["outcome"], "conflict")
        retry = {**first, "attempt_id": "retry", "success": False}
        rows, _ = audit(self.runs, [first, retry])
        self.assertEqual(next(r for r in rows if r["run_id"] == first["run_id"])["outcome"], "ambiguous_retry")
        self.runs[first["run_id"]]["selected_attempt_id"] = "retry"
        rows, _ = audit(self.runs, [first, retry])
        self.assertEqual(next(r for r in rows if r["run_id"] == first["run_id"])["outcome"], "failure")

    def test_pairing_rejects_version_or_scenario_mismatch(self):
        policy = self.runs["candidate-1"]["protocol"]
        policy["simulator_version"] = "other"
        self.runs["candidate-2"]["protocol"]["scene_hash"] = "other"
        rows, _ = audit(self.runs, self.records)
        result = compare(rows, "baseline", "candidate")
        self.assertEqual(result["n"], 2)
        reasons = {row["reason"] for row in result["exclusions"]}
        self.assertIn("mismatch:simulator_version", reasons)
        self.assertIn("mismatch:scene_hash", reasons)

    def test_escaping_path_traversal_and_zero_valid(self):
        first = self.records[0]
        self.logs.write_text(json.dumps({**first, "status": "error", "success": None,
                                         "failure_reason": "<script>bad()</script>", "log_path": "../secret.txt"}) + "\n")
        (self.directory / "secret.txt").write_text("must not package")
        output = self.directory / "report"
        summary = build_report(self.manifest, self.logs, output)
        self.assertIsNone(summary["metrics"]["success_rate"])
        self.assertTrue(any(issue["kind"] == "invalid_artifact" for issue in summary["issues"]))
        html = (output / "report.html").read_text()
        self.assertIn("&lt;script&gt;bad()&lt;/script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertFalse((output / "artifacts").exists())

    def test_libero_evidence_never_counts_as_policy_score(self):
        source = self.directory / "libero.json"
        proof = self.directory / "evidence.json"
        write_json(source, {"runs": [{
            "id": "row-1", "suite": "libero_goal", "base_task_id": 3, "case_id": "D01",
            "case_kind": "dynamic", "seed": 142, "init_state_id": 0, "max_steps": 300,
            "split": "test", "reset_stabilization_steps": 10, "task_version": "v1",
            "observation_schema_version": "v1", "action_schema_version": "v1", "bddl_sha256": "fixture",
        }]})
        write_json(proof, {"verified_rows": [{"id": "row-1", "trigger_step": 48, "bddl_sha256": "fixture"}]})
        imported = self.directory / "import"
        convert(source, imported, [proof])
        result = build_report(imported / "manifest.json", imported / "episodes.jsonl", self.directory / "report")
        self.assertEqual(result["metrics"]["outcomes"], {"evidence-only": 1})
        self.assertEqual(result["metrics"]["observed"], 1)
        self.assertIsNone(result["metrics"]["success_rate"])
