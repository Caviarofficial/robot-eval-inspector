# Independent reproduction of LIBERO-Pro2.0 issue #3

This reproduces the soup baseline described in [upstream issue #3](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/issues/3). We passed all 460 recorded actions from `libero_10/task_0/BASE/data/demo_1` to the upstream adapter on Linux x86-64 with software EGL. The source labels the episode successful at step 460. The replay used seed 500002, initial-state ID 2, two 128 × 128 cameras, and ten settling steps.

| Numba mode | Replays | Status at action 460 | Pre-step end-effector position error | Evidence |
| --- | ---: | --- | ---: | --- |
| JIT off | 2 | Success and terminal in 2/2 | 7.34 mm | [First result](jit-off-1/result.json) · [Trace](jit-off-1/step-diagnostics.jsonl) · [Repeated result](jit-off-2/result.json) · [Trace](jit-off-2/step-diagnostics.jsonl) |
| JIT on | 2 | Source actions exhausted without success or a terminal signal in 2/2 | 199.43 mm | [First result](jit-on-1/result.json) · [Trace](jit-on-1/step-diagnostics.jsonl) · [Repeated result](jit-on-2/result.json) · [Trace](jit-on-2/step-diagnostics.jsonl) |

The two traces within each mode are byte-identical. The initial-state fingerprint already differs across modes before the first recorded action. The perturbation-plan fingerprint is identical across all four runs. This localizes the first observed difference to initialization in this candidate runtime. The implementation-level cause remains undetermined.

## Provenance and limits

- The [pinned training HDF5](https://huggingface.co/datasets/zhouxueyang/LIBERO-Pro2.0-Train/resolve/6c4c5524676815a88880a7025badd17fb724f7f4/data/libero_10/task_0/BASE/episodes.hdf5) hashes to `db80c49e2b2fb1be36468796e7a218ff57e269a29d806daca767162bc7bbcde4`.
- The [upstream snapshot](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/tree/210fdf054333e22472406218d53c76bde7edf64a) provides a BDDL with precisely the SHA-256 in the HDF5 generation metadata, `8eec97d65c1429d4cc36049ae5634f87f7282293e5a594d90eee8e9b39776b56`. The full manifest digest differs from the recorded digest. Both digests are in the result files. The BDDL on the upstream main branch inspected during this work had a different digest, so checking out main can change the scene.
- The published trace contains derived diagnostics. The original HDF5, recorded actions and images, and simulator assets remain at their source. The dataset does not contain the full MuJoCo simulator state for this episode, so the replay initializes through the adapter. The comparison is limited to this one scene, seed, trajectory, and candidate runtime.

## Re-run

The reference environment used Python 3.8.10, robosuite 1.4.0, MuJoCo 3.2.3, Numba 0.58.1, NumPy 1.22.4, and PyTorch 1.11.0+cpu. Use a Linux x86-64 host with Mesa EGL and software rendering available. From the Inspector repository root:

```bash
git clone https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0.git upstream-libero
git -C upstream-libero checkout --detach 210fdf054333e22472406218d53c76bde7edf64a
curl --fail --location -o episodes.hdf5 \
  'https://huggingface.co/datasets/zhouxueyang/LIBERO-Pro2.0-Train/resolve/6c4c5524676815a88880a7025badd17fb724f7f4/data/libero_10/task_0/BASE/episodes.hdf5'
printf '%s  %s\n' db80c49e2b2fb1be36468796e7a218ff57e269a29d806daca767162bc7bbcde4 episodes.hdf5 | sha256sum -c -

uv venv --python 3.8.10 .venv-libero
uv pip install --python .venv-libero/bin/python \
  --index-url https://download.pytorch.org/whl/cpu 'torch==1.11.0+cpu'
uv pip install --python .venv-libero/bin/python -r docs/libero-issue-3/requirements.txt

scene=upstream-libero/assets/bddl/libero-pro2.0-1680-v1/libero_10/00_base/BASE__LIVING_ROOM_SCENE2_put_both_the_alphabet_soup_and_the_tomato_sauce_in_the_basket.bddl
for mode in 1 0; do
  NUMBA_DISABLE_JIT="$mode" PYOPENGL_PLATFORM=egl MUJOCO_GL=egl \
    LIBGL_ALWAYS_SOFTWARE=1 OMP_NUM_THREADS=1 \
    .venv-libero/bin/python scripts/replay_libero_soup.py \
      --source upstream-libero --dataset episodes.hdf5 --bddl "$scene" \
      --output "out/libero-jit-disable-$mode"
done
```

Each output directory contains a result summary and 460 per-action records. `eef_error_pre_m` compares the replay observation before the action with the corresponding recorded observation. The script also saves the replay position error after the action against that same recorded reference.
