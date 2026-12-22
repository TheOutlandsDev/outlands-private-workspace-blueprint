# Score & Abstention Policy Checker replay

Run the public checker against three fictional score records with minimum score
`0.75`, minimum winning margin `0.10`, and an abstain-on-tie policy.

| Case | Expected result |
| --- | --- |
| Exactly at both thresholds | With `inspect=0.75` and `park=0.65`, the computed label is `inspect` and agrees with the declaration. |
| Tied scores | At `0.80` for both labels, the checker reports the tie and the margin shortfall. The declared abstention agrees. |
| Incorrectly declared winner | With `inspect=0.75` and `park=0.66`, the margin is `0.09`. The checker computes an abstention and retains the decision details in a `REVIEW_REQUIRED` report. |

The replay checks the exact decision report and normalized policy hash. This is
a check of the supplied policy and scores. Confidence calibration and label
truth remain unverified.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download
the six files before going offline. The replay verifies each SHA-256 pin
before copying the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/efabe6bee296e6165c61b84c77290a75d00a0885/tools/score-abstention-policy-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/efabe6bee296e6165c61b84c77290a75d00a0885/tools/score-abstention-policy-checker'
for file in scores.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `score_python` to the Python executable and use `checker_dir` from the
download step. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/score-abstention-replay/replay.py --checker-dir "$2"
' sh "$score_python" "$checker_dir"
```

Expect `result: PASS`. The incorrect declaration returns exit 1 from the
checker. The replay checks input and runtime fingerprints after each case
and removes scratch before printing. The downloaded public files remain
in `checker_dir` for reuse. Keep real scores, policies, and reports in their
private workspace.
