#!/usr/bin/env python3
"""Run the published Homepage image with a fictional directory and no network."""

import argparse
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
IMAGE = "ghcr.io/gethomepage/homepage@sha256:da9dca9ec258c628146bed1445da0853f2b88f0b10bafd97c091de807c363d60"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
CATALOG_PORT = 38080
DESTINATION_PORT = 38081


def catalog(seed):
    registry = {"project": seed["project"], "expected_services": list(seed["services"])}
    reconciliation = run_path(str(HERE.parent / "service-registry-reconciliation" / "replay.py"))
    running = reconciliation["reconcile"](registry, seed["capture"])["registered"]
    verified = set(seed["verified_routes"])
    if not verified <= set(running) or any(not re.fullmatch(r"[a-z][a-z0-9-]{1,50}", key) for key in running):
        raise ValueError("A fixture route does not identify a registered service.")

    cards = []
    for key, name in seed["services"].items():
        reading = seed["health"].get(key)
        current = reading is not None and 0 <= seed["clock_tick"] - reading["tick"] <= seed["max_health_age"]
        status = "Health unknown"
        if running[key] == "RUNNING" and current:
            status = "Healthy" if reading["healthy"] is True else "Unhealthy"
        card = {"description": status}
        if key in verified:
            card["href"] = f"http://127.0.0.1:{DESTINATION_PORT}/{key}"
            card["target"] = "_self"
        else:
            card["description"] += " · Link unavailable"
        cards.append({name: card})
    return [{"Paper Finch services": cards}]


def write_fixture(scratch, cards):
    config = scratch / "config"
    config.mkdir()
    bridge = scratch / "bridge"
    bridge.mkdir()
    shutil.copyfile(HERE / "bridge.cjs", bridge / "bridge.cjs")
    # Homepage reads YAML. JSON is valid YAML and lets the fixture use the stdlib.
    (config / "services.yaml").write_text(json.dumps(cards), encoding="utf-8")
    settings = {
        "title": "Paper Finch directory", "theme": "dark", "disableSearch": True,
        "disableUpdateCheck": True, "hideVersion": True,
    }
    (config / "settings.yaml").write_text(json.dumps(settings), encoding="utf-8")
    for name in ("bookmarks", "widgets", "docker", "kubernetes"):
        (config / f"{name}.yaml").write_text("[]\n", encoding="utf-8")
    return config, bridge


def docker(*args):
    result = subprocess.run([*DOCKER, *args], check=True, capture_output=True, text=True, timeout=25)
    return result.stdout.strip()


def browser_check(bridge):
    shell = """
        test "$(readlink /proc/self/ns/net)" != "$1"
        shift
        ip link set lo up
        test "$(ip -o link show | wc -l)" -eq 1
        ip -o link show dev lo >/dev/null
        test -z "$(ip -4 route show)"
        test -z "$(ip -6 route show)"
        exec node "$@"
    """
    result = subprocess.run([
        "unshare", "--user", "--map-root-user", "--net", "sh", "-eu", "-c", shell, "sh",
        os.readlink("/proc/self/ns/net"), str(HERE / "browser_check.cjs"),
        str(bridge / "homepage.sock"), str(CATALOG_PORT), str(DESTINATION_PORT),
    ], check=True, capture_output=True, text=True, timeout=90)
    return json.loads(result.stdout)


def replay(cards):
    image_id = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    with TemporaryDirectory(prefix="homepage-replay-", dir="/tmp") as directory:
        scratch = Path(directory)
        config, bridge = write_fixture(scratch, cards)
        container = docker(
            "create", "--name", scratch.name, "--pull=never", "--network=none", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
            "--env", "HOSTNAME=127.0.0.1", "--env", "NEXT_TELEMETRY_DISABLED=1",
            "--env", f"HOMEPAGE_ALLOWED_HOSTS=127.0.0.1:{CATALOG_PORT}",
            "--mount", f"type=bind,src={config},dst=/app/config",
            "--mount", f"type=bind,src={bridge},dst=/fixture-bridge",
            IMAGE,
        )
        try:
            fixture = json.loads(docker("container", "inspect", container))[0]
            host_config = fixture["HostConfig"]
            expected_mounts = {
                ("bind", str(config), "/app/config"),
                ("bind", str(bridge), "/fixture-bridge"),
            }
            actual_mounts = {(m["Type"], m["Source"], m["Destination"]) for m in fixture["Mounts"]}
            if (fixture["Image"] != image_id or host_config["NetworkMode"] != "none"
                    or host_config["PortBindings"] or actual_mounts != expected_mounts):
                raise RuntimeError("Homepage fixture isolation did not match the requested settings.")
            docker("start", container)
            docker("exec", "-d", container, "node", "/fixture-bridge/bridge.cjs")
            report = browser_check(bridge)
        finally:
            docker("rm", "-f", "-v", container)
            if docker("ps", "-aq", "--no-trunc", "--filter", f"id={container}"):
                raise RuntimeError("The disposable Homepage container remained after removal.")
    if scratch.exists():
        raise RuntimeError("Homepage scratch remained after cleanup.")
    return dict(report, image=IMAGE, container_network="none", published_ports=0,
                container_removed=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-only", action="store_true", help="Print the fictional Homepage YAML as JSON.")
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    cards = catalog(seed)
    try:
        result = cards if args.catalog_only else replay(cards)
    except subprocess.CalledProcessError as error:
        # Both processes use fixture inputs exclusively. Expose a bounded diagnostic.
        reason = (error.stderr or "").strip().splitlines()
        parser.exit(1, f"Replay failed: {reason[0] if reason else 'fixture command failed'}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
