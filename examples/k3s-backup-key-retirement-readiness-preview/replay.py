"""Review fictional restore evidence for a proposed backup key retirement."""

from hashlib import sha256
import json
from pathlib import Path


SEED = Path(__file__).with_name("seed.json")
SCOPE = ("proposal", "workload", "lineage", "controller", "catalog_revision")
POINT = ("point_id", "checkpoint", "worker", "store")
COPY = (*POINT, "copy_id", "artifact_id", "sha256", "key_version")
EXPECTED = {
    "default_and_fallback_verified": ("pass", "ready_for_retirement_review", None),
    "replacement_copy_restore_missing": ("hold", "replacement_restore_unverified", "fixture-point-prior"),
    "fallback_depends_on_retiring_version": ("blocked", "depends_on_retiring_version", "fixture-point-prior"),
}


def matches(expected, observed, fields):
    return isinstance(observed, dict) and all(observed.get(field) == expected[field] for field in fields)


def fresh(tick, earliest, now, max_age):
    return type(tick) is int and earliest <= tick <= now and now - tick <= max_age


def restore_verified(plan, copy, receipt):
    return (
        matches(plan, receipt, SCOPE)
        and matches(copy, receipt, COPY)
        and receipt.get("outcome") == "verified"
        and fresh(receipt.get("restored_at"), max(plan["rotation_at"], copy["created_at"]),
                  plan["reviewed_at"], plan["max_age"])
    )


def assess(plan, inventory, copies, receipts):
    if (not matches(plan, inventory, SCOPE) or inventory.get("complete") is not True
            or not fresh(inventory.get("observed_at"), plan["rotation_at"],
                         plan["reviewed_at"], plan["max_age"])):
        return "hold", "copy_inventory_unverified", None

    retained = set(plan["retained_versions"])
    retiring = plan["retiring_version"]
    if retiring in retained or not retained:
        return "hold", "key_version_plan_unverified", None
    default, fallback = plan["required_points"]
    if default["point_id"] == fallback["point_id"] or default["worker"] == fallback["worker"]:
        return "hold", "independent_recovery_points_unverified", None

    for point in plan["required_points"]:
        point_id = point["point_id"]
        candidates = [copy for copy in copies if matches(point, copy, POINT)]
        if not candidates or not all(matches(plan, copy, SCOPE) for copy in candidates):
            return "hold", "recovery_point_copies_unverified", point_id
        if len({copy["copy_id"] for copy in candidates}) != len(candidates):
            return "hold", "copy_inventory_ambiguous", point_id
        versions = {copy["key_version"] for copy in candidates}
        if versions == {retiring}:
            return "blocked", "depends_on_retiring_version", point_id
        if not versions <= retained | {retiring}:
            return "hold", "copy_key_version_unverified", point_id
        if not any(
            copy["key_version"] in retained
            and fresh(copy.get("created_at"), plan["rotation_at"], inventory["observed_at"],
                      plan["max_age"])
            and any(restore_verified(plan, copy, receipt) for receipt in receipts)
            for copy in candidates
        ):
            return "hold", "replacement_restore_unverified", point_id

    return "pass", "ready_for_retirement_review", None


def main():
    original = SEED.read_bytes()
    seed = json.loads(original)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        copies = [seed["copies"][key] for key in case["copies"]]
        receipts = [seed["restore_receipts"][key] for key in case["restore_receipts"]]
        outcomes[name] = assess(seed["plan"], seed["inventory"], copies, receipts)

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded key retirement outcomes: {outcomes}")
    if SEED.read_bytes() != original:
        raise SystemExit("Fixture bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "cases": [
            {"case": name, "decision": decision, "reason": reason, "affected_point": point}
            for name, (decision, reason, point) in outcomes.items()
        ],
        "fixture_sha256": sha256(original).hexdigest(),
        "fixture_hash_unchanged": True,
        "key_reads": 0,
        "key_changes": 0,
        "live_restores": 0,
        "catalog_changes": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
