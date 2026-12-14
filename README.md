# Robot Eval Inspector

Audit robot evaluation runs and generate offline reports with matched comparisons. The expected-run manifest drives the audit, so missing trials, repeated records, ambiguous retries, and runtime failures remain visible before scoring.

[![Full demo report showing run coverage, grouped metrics, matched comparisons, and episodes needing review](docs/full-demo-report.png)](docs/full-demo-report.png)

## Try it

With Python 3.11+ and [uv](https://docs.astral.sh/uv/), from the repository:

```bash
uv run robot-eval-inspector demo --out out/inspector-demo
```

Open `out/inspector-demo/report.html` in a browser. The report works offline, including its copied sample logs. It reports 11 observed of 12 planned runs, one missing episode, one execution error, and one duplicate log line. Each side scores 3 of 5 valid trials. The four eligible pairs yield one outcome in each cell of the paired table. The input [manifest](examples/manifest.json), [episode log](examples/episodes.jsonl), and [sample logs](examples/logs) are available separately.

## Audit your own results

```bash
uv run robot-eval-inspector report \
  --manifest examples/manifest.json --episodes examples/episodes.jsonl \
  --compare baseline candidate --out out/inspector-report
```

The report includes coverage, success among valid terminals, task/condition/seed summaries, excluded pairs with reasons, and attempts with links to their logs. The default comparison holds the task and protocol fixed and varies the strategy. Add `--mode perturbation` for a fixed-strategy robustness comparison. Repeat `--compare` to add more contrasts. See the [episode contract](docs/episode-format.md) for identity, eligibility, and retry rules.

Exit codes are 0 for a generated report, 1 for audit findings when `--strict` is selected, and 2 for an input or execution error. The strict mode still writes the report, including missing data and pair exclusions. Only completed, uniquely resolved results enter metrics. Use `selected_attempt_id` when more than one recorded attempt has a terminal status.

## LIBERO-Pro2.0 import

```bash
uv run robot-eval-inspector import-libero \
  --manifest path/to/manifest.json --evidence path/to/verification.json \
  --out out/normalized
uv run robot-eval-inspector report --manifest out/normalized/manifest.json \
  --episodes out/normalized/episodes.jsonl --out out/libero-audit
```

The adapter preserves source IDs, split, base task, variant, seed and initial-state identity. Use `--catalogue` with a reviewed JSON map from case ID to fine-grained perturbation label; absent labels remain `unknown`. Verification evidence does not score a policy. Add separately verified terminal outcome records in the [exchange format](docs/episode-format.md) before interpreting success or matched differences, and provide the complete protocol required for comparisons.

## Independent LIBERO-Pro2.0 reproduction

The [issue #3 evidence](docs/libero-issue-3/README.md) contains the pinned setup, a replay command, and four checked traces for the soup baseline. Both JIT-off replays succeeded. Both JIT-on replays exhausted the recorded actions without success.

The [MuJoCo Reach Robustness Demo](https://github.com/Caviarofficial/mujoco-reach-robustness) produces compatible manifest and episode files directly. To rerun the test suite, use `uv run python -m unittest discover -s tests -v`.
