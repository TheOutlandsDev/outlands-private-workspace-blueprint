# Candidate Evaluation Gate Planner replay

Compare fictional baseline and candidate predictions on four declared cases.
The review policy requires at least `0.75` accuracy, allows zero accuracy
regression, and allows zero increase in abstentions.

| Case | Expected result |
| --- | --- |
| Meets the gate | Accuracy improves from 2/4 to 3/4 with one abstention in each run. The candidate is eligible for manual review. |
| Misses the gate | The candidate has 2/4 correct and two abstentions. The planner retains the metrics and flags the minimum accuracy and abstention limits. |
| Wrong prompt hash | Use the passing predictions with the older prompt hash. The planner returns `CANDIDATE_PROMPT_PIN_MISMATCH` and withholds both metrics and the assessment. |

The replay checks exact counts and fractions, the cohort and taxonomy hashes,
and the whole assessment. Prompt and policy hashes identify invented strings.
Eligibility means manual review only. The replay uses recorded predictions and
performs no inference, training, release, or deployment.

## Prepare the public planner

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download
the six files before going offline. The replay verifies their SHA-256 pins
before copying the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/efabe6bee296e6165c61b84c77290a75d00a0885/tools/candidate-evaluation-gate-planner)

```sh
planner_dir="$(mktemp -d)"
planner_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/efabe6bee296e6165c61b84c77290a75d00a0885/tools/candidate-evaluation-gate-planner'
for file in gates.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$planner_dir/$file" "$planner_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `gate_python` to the Python executable and use `planner_dir` from the
download step. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/candidate-evaluation-gate-replay/replay.py --planner-dir "$2"
' sh "$gate_python" "$planner_dir"
```

Expect `result: PASS` for the replay. The two review-required cases return
exit 1 from the planner. The replay verifies input and runtime fingerprints
after each case and removes scratch before printing. The downloaded public
files remain in `planner_dir` for reuse. Keep real prompts, predictions,
evaluation records, and reports in their private workspace.
