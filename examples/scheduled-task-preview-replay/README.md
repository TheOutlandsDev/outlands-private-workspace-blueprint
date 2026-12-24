# Scheduled Task Preview replay

Preview fictional saved task records with a fixed UTC display offset of
`-04:00`. The CLI reads the supplied records and prints its preview to stdout.
It does not start a job or register a schedule.

| Seeded case | Expected CLI result |
| --- | --- |
| Midnight rollover | Exit 0. The preview shows a warning at Jan 1 11:55 PM and the expected restart at Jan 2 12:10 AM. |
| Running maintenance | Exit 0. The saved restart task displays `RUNNING` and the runtime remains in `maintenance`. Disabled and uninstalled tasks are omitted. |
| Missing time-zone offset | Exit 2 with empty stdout and the diagnostic `error: next_run must be an ISO 8601 timestamp with a UTC offset`. |

`RUNNING` reflects the saved task record. Keep real task names, schedules, and
operational records private.

## Prepare the public preview

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT source and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/scheduled-task-preview)
before going offline. The replay verifies each download's length and SHA-256.

```sh
preview_dir="$(mktemp -d)"
mkdir "$preview_dir/scheduled_task_preview"
preview_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/scheduled-task-preview'
for file in LICENSE scheduled_task_preview/__init__.py scheduled_task_preview/__main__.py scheduled_task_preview/preview.py; do
  curl -q --fail --silent --show-error --location \
    --output "$preview_dir/$file" "$preview_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/scheduled-task-preview-replay/replay.py \
  --preview-dir "$preview_dir"
```

Expect `"result": "PASS"`. The replay compares the exit code and exact stdout
and stderr for each case, checks the fixture and scratch fingerprints, and
removes its scratch directory. The downloaded preview stays in `preview_dir`.
