# Annotation Export Handoff Checker replay

Check a fictional handoff for two approved box annotations on one declared HVAC
panel image. The image's declared content hash comes from the invented string
`fictional-hvac-panel-a`. The fixtures contain metadata only.

| Case | Expected CLI result |
| --- | --- |
| Matching handoff | Exit 0 and `PASS`. One image and two approved annotations match the plan, with one annotation for each label. The checker reports eligibility for manual export review and returns the selected-annotations hash. |
| Wrong label counts | Exit 1 and `REVIEW_REQUIRED` with `LABEL_COUNTS_MISMATCH`. The total remains two. The handoff expects both annotations under `filter`, but the declared annotations contain one `filter` and one `vent`. The checker retains the actual counts and withholds the selected-annotations hash. |
| Stale category mapping | Exit 1 and `REVIEW_REQUIRED` with `SCOPE_PIN_MISMATCH`. The `vent` category changes from index 7 to 8 after the handoff is pinned. The checker withholds the assessment and the qualified hashes. |

The checker compares declarations for manual review and exports no assets.
Keep real images, annotations, category mappings, and approval records private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/annotation-export-handoff-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/annotation-export-handoff-checker'
for file in handoff.py visual_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/annotation-export-handoff-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete reports, compares
fixture and scratch fingerprints after each case, and removes the scratch
directory. The downloaded public files remain in `checker_dir` for reuse.
