# Measure whether local inference saves hosted work

Use a fictional task with a deterministic answer key before adding local inference to a coding workflow. A service receipt with three fields works well. Freeze the input, field types, required facts, and formatting rules before the first turn.

Compare three ways to finish the same task.

| Mode | Where the work happens | Measure |
| --- | --- | --- |
| Hosted-only | The hosted assistant completes the task. | Exact fields, hosted usage, and elapsed time. |
| Hosted with local assistance | The hosted assistant stays in charge and calls a local helper when eligible. | Exact fields, local calls, hosted usage including fallback, and elapsed time. |
| Direct local | An explicitly selected local model completes the task. | Exact fields, repairs, manual review, and any hosted follow-up. |

Record content accuracy and formatting separately. For JSON, score field names, values, and types before counting a pass. A bounded repair such as removing one enclosing Markdown fence can be measured separately. A missing fact or wrong value still fails its original check. Keep each original and revised score.

For example, suppose a fictional hosted-only turn passes all three fields with 1,000 hosted tokens. An assisted turn passes the same checks with 1,300 hosted tokens after a fallback. A direct-local turn passes all checks and requires zero hosted calls. The example shows one avoided hosted turn for the direct-local task. The assisted task used 300 more hosted tokens. Compare a series of matched tasks before generalizing either result.

Test an ordinary task, an eligible task, and a busy or unavailable helper. Keep paid fallback explicit. A useful run record contains the chosen mode, completed route, score, repair count, elapsed time, and usage totals. Keep prompt and response bodies out of routine measurement records.
