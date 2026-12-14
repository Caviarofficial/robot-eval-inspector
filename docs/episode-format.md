# Episode exchange format v1

The UTF-8 JSON manifest is an object with `schema_version: 1` and a `runs` array. Every planned run has a unique string `run_id`, string `benchmark`, `task_id`, `condition_id`, and `init_state_id`, an integer `seed`, and a positive integer `max_steps`. A run can also declare `cohort`, `pair_id`, `selected_attempt_id`, `split`, and `reset_stabilization_steps`. Unknown fields are retained. The manifest may contain a top-level `provenance` object.

Each UTF-8 JSONL record is one attempt and must identify `run_id`, `attempt_id`, and `status`. A scored terminal uses `status: "completed"`, integer `steps` within the planned budget, boolean `success`, and at least one of `terminated` or `truncated` set to true according to the benchmark scoring protocol. Other statuses are `error`, `aborted`, `running`, `incomplete`, and `evidence-only`. They carry a null or omitted success value. Optional fields include `failure_reason`, `log_path`, `video_path`, and the protocol observed by the runner.

The manifest defines the official protocol. Its `protocol` object needs all of these string identifiers for pairing:

- `benchmark_version`, `simulator_version`, `strategy_version`
- `observation_schema`, `action_schema`, `scoring_rule`
- `base_scene_hash`, `scene_hash`

Pair members share `pair_id` and use different `cohort` values. Pair IDs are explicit; use a reproducible identifier for the seed and initial scenario. Strategy mode permits different strategy versions on a common condition. Perturbation mode keeps the strategy fixed and permits a different condition; with `--allow-scene-change`, it also permits a different scene hash for declared scene-changing interventions. The base scene hash remains equal. Matching also requires equal task, benchmark, seed, initial state, horizon, split, and stabilization budget. Both sides need a single valid result. A protocol field present in an episode result must agree with its corresponding manifest field.

The log and video fields are relative paths below the source artifact root (by default, the episode file's directory). Only existing, resolved in-root files are copied alongside the report. Video files must be MP4, WebM, or GIF. Do not include private paths, credentials, or third-party files in a public report bundle.
