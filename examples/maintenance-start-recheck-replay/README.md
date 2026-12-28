# Maintenance Start Recheck replay

Recheck a fictional service immediately before a planned restart. The replay checks a declared approval for the exact plan, target, running instance, and action. It then evaluates a fresh, complete session count for the same scope. It reads only the bundled fixture and requires Python 3.10 or newer.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/maintenance-start-recheck-replay/replay.py
python3 -I -B -m unittest discover -s examples/maintenance-start-recheck-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| The exact restart is approved and a fresh, complete recheck finds zero sessions | `READY_FOR_REVIEW` |
| A session is active at the recheck after an empty planning check | `DEFER` |
| The recheck is missing, incomplete, stale, future-dated, or scoped to a different plan, target, or instance | `HOLD` |
| Approval is missing, expired, outside its window, or scoped to another operation | `HOLD` |
| The recheck was made at planning time or before approval or window opening | `HOLD` |

All times are relative fixture ticks. The approval window includes its opening and excludes its expiration. Recheck evidence must be collected after planning, at or after approval issuance and opening, and at most five ticks before evaluation. The planning session count is recorded for context. The fresh count governs the decision.

`READY_FOR_REVIEW` describes only the supplied evidence at the evaluation tick. The program starts no maintenance, reserves no window, and reports `execution_performed: false`. A top-level `PASS` means every fixture matched its expected decision and reason.
