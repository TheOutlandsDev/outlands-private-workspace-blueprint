# Offline Release & Update Workbench replay

Exercise the public Workbench CLI from package comparison through approval,
private handoff, and revocation. The replay uses two fictional packages in one
disposable SQLite workspace. Every target update checkpoint stays unperformed.

[![OUTLANDS Release & Update Workbench showing a blocked plan, verified fictional handoff, and refused export after revocation](../../assets/release-update-workbench-branded.jpg)](../../assets/release-update-workbench-branded.jpg)

*The approved handoff contains seven verified JSON records. After approval
was revoked, a second export was refused, and the original handoff and
SQLite ledger stayed byte-for-byte unchanged.*

| Seeded case | Expected result |
| --- | --- |
| Blocked plan | Five unconfirmed policy checks leave the plan blocked. Approval and export exit 2, with no handoff created. |
| Approved plan | The comparison records one add, one remove, two replacements, one unchanged file and one lock version change. The scoped approval creates one private handoff. Seven JSON payloads match the lengths and SHA-256 hashes in its manifest. |
| Revoked approval | A second export exits 2 with `CURRENT_PLAN_APPROVAL_REQUIRED`. The original handoff and the revoked ledger stay unchanged. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the required files from the public [MIT Workbench
source][source]. The replay checks the lengths and SHA-256 hashes of all 24 files
before execution and again afterward.

```sh
workbench_dir="$(mktemp -d)"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/release-update-workbench'
for file in LICENSE workbench.py releases/__init__.py releases/application.py \
  releases/artifacts.py releases/contracts.py releases/engine.py releases/journal.py \
  releases/runtime.py releases/schema.sql releases/vendor/__init__.py \
  releases/vendor/lock_diff.py releases/vendor/preflight.py releases/vendor/store_io.py \
  examples/capture-v1.json examples/capture-v2.json \
  examples/package-v1/bin/component.txt examples/package-v1/obsolete.txt \
  examples/package-v1/requirements.lock examples/package-v1/settings/sample.json \
  examples/package-v2/bin/component.txt examples/package-v2/notes.txt \
  examples/package-v2/requirements.lock examples/package-v2/settings/sample.json; do
  mkdir -p "$(dirname "$workbench_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use a writable temporary directory outside Git for the disposable workspace.
The command creates a separate network namespace.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/release-update-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks the saved plan and approval pins,
handoff contents, unchanged package fixtures and captures, and workspace
cleanup. The prepared public files stay in `workbench_dir`. Use the pinned
fictional packages for shared replays.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/release-update-workbench
