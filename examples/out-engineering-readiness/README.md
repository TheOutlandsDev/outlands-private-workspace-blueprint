# OUT Engineering release-readiness dashboard

Compare three independent evidence snapshots for the same fictional Paper Finch
release. Each snapshot uses the exact same verified export and candidate revision.

[![Branded OUT Engineering dashboard marking a previous-revision browser pass as stale and holding the release for review](../../assets/out-engineering-stale-branded.jpg)](../../assets/out-engineering-stale-branded.jpg)

*The fictional Paper Finch stale-evidence view captured in Chromium.*

| Snapshot | Expected decision | Evidence |
| --- | --- | --- |
| Current evidence | Ready for review | All three required checks passed for the candidate revision. |
| Stale evidence | Hold for review | The browser check passed for the previous revision. Rerun it for the candidate. |
| Incomplete evidence | Hold for review | The required restore check is `NOT_RUN` and has no observation. |

The replay reuses the [exact-file verifier](../release-manifest/README.md) to
check the bytes of the bundled export and the [evidence-ledger validator](../evidence-ledger/README.md)
to check the shape and status of the fictional ledger. The dashboard also checks
that a recorded pass belongs to the candidate revision. The check observations
are seeded. They establish no real test result or approval to publish.

## Render the dashboard

From the Blueprint root with Linux and Python 3.10 or newer:

```sh
python3 -I -B examples/out-engineering-readiness/replay.py
engineering_dashboard="$(mktemp --suffix=.html)"
python3 -I -B examples/out-engineering-readiness/replay.py --dashboard > "$engineering_dashboard"
printf '%s\n' "$engineering_dashboard"
```

Open the printed file in Chromium. You can switch the scenarios with a mouse or
the keyboard. The generated page can run as a local file without a server.

## Verify offline in Chromium

Use Node.js 22 or newer, installed Chromium or Chrome, and Playwright Core 1.63.0.
Prepare the test dependency before going offline:

```sh
engineering_deps="$(mktemp -d)"
npm install --prefix "$engineering_deps" --no-save --ignore-scripts playwright-core@1.63.0
export NODE_PATH="$engineering_deps/node_modules"
export OUT_ENGINEERING_CHROMIUM="$(command -v chromium || command -v google-chrome)"
```

Run inside a dedicated Linux user and network namespace with loopback only:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec node examples/out-engineering-readiness/browser_check.cjs
'
```

Expect `result: PASS` for all three cases at desktop and phone widths.
The check uses a fresh browser profile, verifies no external requests, and
removes its scratch directory. The manually rendered dashboard and dependency
directory can be removed separately when finished.
