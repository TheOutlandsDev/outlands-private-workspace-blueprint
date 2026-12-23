# Review Queue Contract Checker replay

Check a fictional queue for the same duct-pressure release and policy used in
the [Approval Scope Checker replay](../approval-scope-replay/README.md). Each
queue entry declares its own role coverage. The checker evaluates whether the
selected revision is ready for a human to review.

| Seeded case | Expected CLI result |
| --- | --- |
| Ready for review | Exit 0 and `PASS`. One entry matches revision 2, declares both required roles, and has no blockers. The assessment marks it ready for manual review and includes a review-scope hash. |
| Blocked despite full coverage | Exit 1 and `REVIEW_REQUIRED` with `DECLARED_BLOCKERS_PRESENT`. The entry still covers both roles. The checker retains the assessment, lists the blocker, and withholds the scope hash. |
| Competing entries | Exit 1 and `REVIEW_REQUIRED` with `SLOT_AMBIGUOUS` on the second entry. Both entry IDs point to the same item revision. The checker withholds the assessment, cohort hashes, and scope hash. |

The reports keep the identity, approval authority, and artifact byte
verification flags false. Keep real queue records and review artifacts private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/review-queue-contract-checker)
before going offline. The replay checks each file's byte length and SHA-256
hash before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/review-queue-contract-checker'
for file in queues.py review_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/review-queue-contract-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares each full report and exit
code, verifies the fixture and scratch fingerprints after each case, and removes
the scratch directory. The downloaded public checker files remain in
`checker_dir`.
