# Prompt Contract Diff replay

Compare three fictional revisions of a prompt contract with the public checker.
The message templates, declared variables, and output taxonomy are shared by
all three cases.

| Case | Expected result |
| --- | --- |
| Revision bump only | Revision 2 keeps the original payload. The checker returns `PASS` and `version_only=true`. |
| Versioned output change | Revision 2 adds an optional text field named `reason`. The checker returns `PROMPT_CONTRACT_CHANGED` and retains the diff with `fields_added: ["reason"]`. |
| Unversioned output change | The same field is added at revision 1. The checker returns `PROMPT_CHANGE_NEEDS_REVISION` and withholds the diff. |

The replay checks the normalized prompt and taxonomy hashes, exact change
flags, and diagnostics. The reports omit prompt text. No templates are rendered
or sent to a model during the replay.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download
the six files before going offline. The replay verifies their SHA-256 pins
before copying the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/efabe6bee296e6165c61b84c77290a75d00a0885/tools/prompt-contract-diff)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/efabe6bee296e6165c61b84c77290a75d00a0885/tools/prompt-contract-diff'
for file in prompts.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `prompt_python` to the Python executable and use `checker_dir` from the
download step. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/prompt-contract-replay/replay.py --checker-dir "$2"
' sh "$prompt_python" "$checker_dir"
```

Expect `result: PASS` for the replay. The two review-required cases return
exit 1 from the checker. The replay verifies input and runtime fingerprints
after each case and removes scratch before printing. The downloaded public
files remain in `checker_dir` for reuse. Keep real prompts, schemas, and
reports in their private workspace.
