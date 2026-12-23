# Approval Scope Checker replay

Review a fictional duct-pressure release at revision 2. The policy requires
the quality and release roles. The fixtures use invented reviewer IDs,
artifact declarations, and event ordinals.

| Seeded case | Expected CLI result |
| --- | --- |
| Fully covered | Exit 0 and `PASS` at ordinal 29. Both grants are active. The future revocation is listed, and the report includes a review-scope hash. |
| Revoked approval | Exit 1 and `REVIEW_REQUIRED` at ordinal 30, when the release grant is revoked. The report lists the missing release role with `APPROVAL_COVERAGE_MISSING`, retains its assessment, and withholds the review-scope hash. |
| Stale approval | Exit 1 and `REVIEW_REQUIRED`. The quality grant points to revision 1 while the selected item is revision 2. The report returns `SNAPSHOT_MISMATCH` and withholds the assessment and review-scope hash. |

The first two cases use identical events to exercise the exact revocation
boundary. The checker evaluates declared scope. Its verification flags for
artifact bytes, reviewer identity, and approval authority stay false.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/approval-scope-checker)
before going offline. The replay checks each file's byte length and SHA-256 hash
before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/approval-scope-checker'
for file in approvals.py review_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/approval-scope-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares each full report and exit
code, verifies the fixture and scratch fingerprints after each case, and removes
the scratch directory. The downloaded public checker files remain in
`checker_dir`. Keep real approvals, identities, policies, and artifacts private.
