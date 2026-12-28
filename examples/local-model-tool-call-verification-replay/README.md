# Local Model Tool-Call Verification replay

Review a fictional model trace for a read of one approved fixture. The checker
binds the request, execution receipt, and final answer to the same attempt and
call. A passing trace needs a completed read of the approved fixture, matching
read content, and the exact expected answer.

## Run offline

From the Blueprint root, use Python 3.10 or later. Both commands use only the
Python standard library.

```sh
python3 -I -B examples/local-model-tool-call-verification-replay/replay.py
python3 -I -B -m unittest discover -s examples/local-model-tool-call-verification-replay -p 'test_*.py'
```

The bundled [seed](seed.json) defines the approval and the declared trace
events. The replay prints `"result": "PASS"` when every seeded outcome matches.

| Case | Expected outcome |
| --- | --- |
| Missing execution receipt | `HOLD`. A request and an exact-looking answer still lack a read receipt. |
| Wrong final answer | `HOLD`. The approved read completed and the final text differs from the expected answer. |
| Complete round trip | `PASS`. The request, read receipt, and exact answer all match. |
| Receipt for another call | `HOLD`. The receipt carries a different call ID. |
| Request outside approval | `HOLD`. The request selects another fictional fixture. |
| Unconfirmed read | `HOLD`. The receipt reports that execution failed. |
| Duplicate result | `HOLD`. Repeated receipts break the expected event order. |
| Receipt from another attempt | `HOLD`. The receipt claims a different attempt ID. |
| Read content differs | `HOLD`. The receipt's content differs from the approved fixture, even with the expected final answer. |

The output contains outcome labels and reasons. The checker reads the fictional
trace from the bundled seed, so every result has `live_execution_verified` set
to false. There are no model calls, tool calls, or network requests.
