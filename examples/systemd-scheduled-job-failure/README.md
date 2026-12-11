# systemd scheduled job failure handling replay

Use fictional Lantern Index receipts to check a scheduled job result and
whether its success or failure path completed for that run.

## Run offline

From the Blueprint root, use Python 3.10 or later with its standard library.

```sh
python3 -I -B examples/systemd-scheduled-job-failure/replay.py
```

The runner reads [the checked-in seed](seed.json) and exits zero when all three
observed outcomes match the frozen expectations. It starts no jobs, services,
or timers and reads no journals.

| Case | Expected result |
| --- | --- |
| Successful job | `success`. The process exits `0` and its success receipt is complete for the same run. |
| Deliberate failure with a completed handler | `failure_handled`. The process exits `1`, the handler completes for that run, and there is no success receipt for it. |
| Stale handler receipt | `hold`. The process exits `1`, but the only completed handler receipt belongs to an older run. |

## How it works

In systemd, [`OnFailure=`](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html#OnFailure=)
activates other units when the job unit enters the failed state. This replay
uses normalized, fictional evidence about the job and the separate handler.
The job record has a unit name, original run ID, exit kind, and exit status.
Receipts carry the originating job and run ID, the receipt kind, and its
completion state. In this fixture format the run ID is an explicit correlation
value attached to each receipt.

The evaluator requires a recorded process exit and binds each receipt to both
the job and run ID. Missing or incomplete evidence, a contradictory same-run
receipt, and exit statuses outside the fixture's two paths yield `hold`.
A `failure_handled` result still records a failed job. It confirms that the
fixture contains the expected completion evidence for its failure path.

The result describes the seeded evidence. Real unit files, schedules, journals,
and service state belong outside this example.
