"""Verify a declared tool-call round trip with fictional read and answer evidence."""

import argparse
import json
from pathlib import Path
import re


SEED = Path(__file__).with_name("seed.json")
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
CONTRACT_FIELDS = {"attempt_id", "tool", "fixture_id", "expected_read", "expected_answer"}
BINDING_FIELDS = {"kind", "attempt_id", "call_id"}
EVENT_FIELDS = {
    "tool_request": BINDING_FIELDS | {"tool", "fixture_id"},
    "tool_result": BINDING_FIELDS | {"tool", "fixture_id", "status", "content"},
    "answer": BINDING_FIELDS | {"text"},
}
EXPECTED_ORDER = ("tool_request", "tool_result", "answer")
INCOMPLETE_TRACES = {
    (): "tool_request_missing",
    ("answer",): "tool_request_missing",
    ("tool_request",): "execution_receipt_missing",
    ("tool_request", "answer"): "execution_receipt_missing",
    ("tool_request", "tool_result"): "final_answer_missing",
}


def valid_identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def valid_contract(contract):
    return (
        isinstance(contract, dict)
        and contract.keys() == CONTRACT_FIELDS
        and contract["tool"] == "read_fixture"
        and valid_identifier(contract["attempt_id"])
        and valid_identifier(contract["fixture_id"])
        and all(isinstance(contract[key], str) and contract[key] for key in ("expected_read", "expected_answer"))
    )


def valid_event(event):
    if not isinstance(event, dict) or not isinstance(event.get("kind"), str):
        return False
    fields = EVENT_FIELDS.get(event["kind"])
    if fields is None or event.keys() != fields:
        return False
    return all(valid_identifier(event[key]) for key in fields & {"attempt_id", "call_id", "fixture_id", "tool"})


def hold(reason):
    return {"decision": "HOLD", "reason": reason}


def verify(contract, events):
    if not valid_contract(contract):
        return hold("contract_unverified")
    if not isinstance(events, list) or not all(valid_event(event) for event in events):
        return hold("trace_record_unverified")
    order = tuple(event["kind"] for event in events)
    if order != EXPECTED_ORDER:
        return hold(INCOMPLETE_TRACES.get(order, "event_order_unverified"))

    request, receipt, answer = events
    if any(event["attempt_id"] != contract["attempt_id"] for event in events):
        return hold("attempt_mismatch")
    if receipt["call_id"] != request["call_id"] or answer["call_id"] != request["call_id"]:
        return hold("call_id_mismatch")
    scope = contract["tool"], contract["fixture_id"]
    if (request["tool"], request["fixture_id"]) != scope:
        return hold("request_outside_scope")
    if (receipt["tool"], receipt["fixture_id"]) != scope:
        return hold("execution_scope_mismatch")
    if receipt["status"] != "completed":
        return hold("tool_execution_unconfirmed")
    if receipt["content"] != contract["expected_read"]:
        return hold("fixture_content_mismatch")
    if answer["text"] != contract["expected_answer"]:
        return hold("answer_mismatch")
    return {"decision": "PASS", "reason": "tool_call_verified"}


def replay(seed):
    if seed.get("fictional") is not True or not seed.get("cases") or not valid_contract(seed.get("contract")):
        raise ValueError("Expected a fictional seed with a valid contract and cases.")
    results = []
    seen = set()
    for case in seed["cases"]:
        case_id = case["id"]
        if not valid_identifier(case_id) or case_id in seen:
            raise ValueError("Expected unique case IDs.")
        seen.add(case_id)
        trace = [seed["events"][name] for name in case["trace"]]
        actual = verify(seed["contract"], trace)
        if actual != case["expected"]:
            raise ValueError(f"{case_id} did not match its expected decision.")
        results.append({"case": case_id, **actual})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        results = replay(json.loads(SEED.read_text(encoding="utf-8")))
    except (OSError, AttributeError, TypeError, ValueError, KeyError) as error:
        raise SystemExit(f"Local Model Tool-Call Verification replay failed: {error}") from None
    print(json.dumps({"result": "PASS", "fictional_fixture": True, "live_execution_verified": False,
                      "cases": results}, indent=2))


if __name__ == "__main__":
    main()
