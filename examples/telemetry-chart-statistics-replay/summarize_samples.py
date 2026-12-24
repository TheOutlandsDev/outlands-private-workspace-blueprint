"""Invoke the pinned public chart helpers on an explicit fictional fixture."""

from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

from sentinel_monitor.charting import nice_axis_max, percentile, series_stats


# Represent non-finite inputs with strings so every fixture is standard JSON.
NONFINITE = {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}


def summarize(raw_values):
    values = [NONFINITE[value] if isinstance(value, str) else value for value in raw_values]
    stats = series_stats(values)
    return dict(
        statistics=asdict(stats) if stats is not None else None,
        median=percentile(values, 0.5),
        axis_ceiling=nice_axis_max(values),
    )


if __name__ == "__main__":
    fixture = json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps({name: summarize(values) for name, values in fixture["series"].items()},
                     indent=2, allow_nan=False))
