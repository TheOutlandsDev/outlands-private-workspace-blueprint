# Service Dependency Planner replay

Check a fictional startup plan before starting services. The planner orders
prerequisites first and reports which dependency blocks an invalid graph.

## Run offline

From the Blueprint root, use Python 3.10 or later.

```sh
python3 -I -B examples/service-dependency-planner/replay.py
```

The script uses the standard library and the checked-in [fixture](seed.json).
It prints JSON and exits nonzero if a result differs from the expected order
or diagnostic.

| Case | Expected result |
| --- | --- |
| Valid graph | `catalog-store` → `index-worker` → `dashboard`. The shared prerequisite appears once. |
| Missing prerequisite | `index-worker` requires the absent `catalog-store`. The startup order is empty. |
| Circular dependency | `index-worker` → `cache-worker` → `index-worker`. The startup order is empty. |

## How it works

Each key declares a fictional service. Its list names the prerequisites that
must precede it. The replay calls the public
[workspace planner](../../tools/workspace-plan/README.md), which validates the
whole graph and traverses prerequisites before the services that depend on
them. When a dependency loops back to a service already on the active path,
the diagnostic reports the closed cycle. A failure anywhere blocks the
complete startup plan, even when part of the graph could be ordered.

The replay only reads its bundled graph and the public planner code. It
prints an order and diagnostic results without accessing a host inventory,
changing deployment state, or starting any services.
