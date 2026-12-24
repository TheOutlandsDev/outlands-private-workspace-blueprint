"""Invoke the public evaluator with explicitly supplied fictional CPU samples."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys

from sentinel_monitor.alerts import AlertEngine
from sentinel_monitor.config import DEFAULT_CONFIG
from sentinel_monitor.models import SystemSnapshot


def evaluate_samples(samples):
    engine = AlertEngine(DEFAULT_CONFIG)
    start = datetime(2042, 1, 1, tzinfo=UTC)
    observations = []
    for sample in samples:
        elapsed = sample["elapsed_seconds"]
        cpu = sample["cpu_percent"]
        snapshot = SystemSnapshot(
            timestamp=start + timedelta(seconds=elapsed),
            cpu_percent=cpu,
            per_cpu_percent=[cpu],
            cpu_frequency_mhz=None,
            memory_total_bytes=100,
            memory_used_bytes=20,
            memory_available_bytes=80,
            memory_percent=20.0,
            swap_total_bytes=0,
            swap_used_bytes=0,
            swap_percent=0.0,
            disks=[],
            disk_read_bps=0.0,
            disk_write_bps=0.0,
            network_receive_bps=0.0,
            network_send_bps=0.0,
            gpus=[],
            hardware_sensors=[],
            processes=[],
            uptime_seconds=float(elapsed),
        )
        events = engine.evaluate(snapshot)
        observations.append(dict(
            elapsed_seconds=elapsed, severity=engine.overall_severity(),
            alert_count=len(events), active_keys=sorted(engine.active),
            emitted=[dict(key=event.key, severity=event.severity) for event in events],
        ))
    return observations


if __name__ == "__main__":
    fixture = json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps(evaluate_samples(fixture["samples"]), indent=2))
