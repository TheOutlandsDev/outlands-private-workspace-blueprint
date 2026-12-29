"""Preview retention against fictional catalog and restore evidence."""

from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
SEED = HERE / "seed.json"
CATALOG = HERE / "catalog.json"
SCOPE = ("workload", "lineage", "controller", "catalog_revision")
IDENTITY = ("point_id", "artifact_id", "sha256", "checkpoint", "worker", "store")
EXPECTED = {
    "obsolete_point_with_verified_fallback": ("pass", "ready_for_retention_review", ["fixture-point-prior"]),
    "fallback_restore_receipt_stale": ("hold", "independent_fallback_unverified", []),
    "only_independent_fallback_removed": ("blocked", "no_independent_fallback_remaining", []),
}


def matches(expected, receipt, keys):
    return all(receipt.get(key) == expected[key] for key in keys)


def fresh(tick, earliest, now, max_age):
    return type(tick) is int and earliest <= tick <= now and now - tick <= max_age


def verified(plan, point, receipt):
    return (
        isinstance(receipt, dict)
        and receipt.get("outcome") == "verified"
        and matches(plan, receipt, SCOPE)
        and matches(point, receipt, IDENTITY)
        and fresh(receipt.get("restored_at"), point["captured_at"],
                  plan["reviewed_at"], plan["restore_max_age"])
    )


def assess(plan, catalog, receipts, removals):
    default_id = plan["current_default"]
    if (catalog.get("complete") is not True or not matches(plan, catalog, SCOPE)
            or catalog.get("current_default") != default_id
            or not fresh(catalog.get("observed_at"), plan["promoted_at"],
                         plan["reviewed_at"], plan["catalog_max_age"])):
        return "hold", "catalog_unverified", []

    points = {point["point_id"]: point for point in catalog["points"]}
    if len(points) != len(catalog["points"]) or default_id not in points:
        return "hold", "catalog_points_unverified", []
    removal_ids = set(removals)
    if not removal_ids or len(removal_ids) != len(removals) or not removal_ids <= points.keys():
        return "hold", "removal_set_unverified", []
    if default_id in removal_ids:
        return "blocked", "current_default_targeted", []

    current = points[default_id]
    if not verified(plan, current, receipts.get(default_id)):
        return "hold", "current_default_unverified", []
    independent = {
        point_id: point for point_id, point in points.items()
        if point_id not in removal_ids and point["worker"] != current["worker"]
    }
    if not independent:
        return "blocked", "no_independent_fallback_remaining", []

    fallbacks = sorted(
        point_id for point_id, point in independent.items()
        if verified(plan, point, receipts.get(point_id))
    )
    if not fallbacks:
        return "hold", "independent_fallback_unverified", []
    return "pass", "ready_for_retention_review", fallbacks


def main():
    fixture_bytes = SEED.read_bytes()
    catalog_bytes = CATALOG.read_bytes()
    seed = json.loads(fixture_bytes)
    catalog = json.loads(catalog_bytes)
    outcomes = {}
    for case in seed["cases"]:
        name = case["name"]
        if name in outcomes:
            raise SystemExit(f"Duplicate seeded case: {name}")
        receipts = seed["restore_receipts"] | case["receipt_overrides"]
        outcomes[name] = assess(seed["plan"], catalog, receipts, case["remove"])

    if outcomes != EXPECTED:
        raise SystemExit(f"Unexpected seeded retention outcomes: {outcomes}")
    if SEED.read_bytes() != fixture_bytes or CATALOG.read_bytes() != catalog_bytes:
        raise SystemExit("Fixture or catalog bytes changed during replay")

    print(json.dumps({
        "result": "PASS",
        "reviewed_at": seed["plan"]["reviewed_at"],
        "catalog_default": catalog["current_default"],
        "catalog_point_count": len(catalog["points"]),
        "cases": [
            {
                "case": case["name"],
                "decision": outcomes[case["name"]][0],
                "reason": outcomes[case["name"]][1],
                "proposed_removals": case["remove"],
                "verified_independent_fallbacks": outcomes[case["name"]][2],
            }
            for case in seed["cases"]
        ],
        "fixture_sha256": sha256(fixture_bytes).hexdigest(),
        "catalog_sha256": sha256(catalog_bytes).hexdigest(),
        "fixture_hash_unchanged": True,
        "catalog_hash_unchanged": True,
        "deletions": 0,
        "prunes": 0,
        "restores": 0,
        "catalog_changes": 0,
        "live_storage_writes": 0,
        "cluster_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
