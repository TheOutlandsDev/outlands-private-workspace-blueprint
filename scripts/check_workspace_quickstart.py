"""Exercise the documented startup and provide the exact blocks for recovery CI."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener


QUICKSTART = Path(__file__).resolve().parents[1] / "modules/reference-systems/QUICKSTART.md"


def bash_blocks(markdown, heading, count):
    sections = re.findall(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", markdown, re.M | re.S)
    assert len(sections) == 1, f"Expected one {heading} section."
    blocks = re.findall(r"^```bash[ \t]*\n(.*?)^```[ \t]*$", sections[0], re.M | re.S)
    assert len(blocks) == count, f"Expected {count} Bash block(s) under {heading}."
    return blocks


def assignment(block, name, value_pattern):
    matches = list(re.finditer(rf"^[ \t]*{name}='({value_pattern})'$", block, re.M))
    assert len(matches) == 1, f"Expected one {name} assignment."
    return matches[0]


def release_asset(block):
    url = assignment(block, "release_assets", r"[^'\n]+").group(1)
    version = re.fullmatch(
        r"https://github\.com/TheOutlandsDev/outlands-private-workspace-blueprint/"
        r"releases/download/(v[0-9]+\.[0-9]+\.[0-9]+)", url,
    )
    assert version, "Expected the public Workspace release download URL."
    archive = assignment(block, "archive", r"[^'\n]+").group(1)
    assert archive == f"outlands-workspace-{version[1]}.tar.gz", "Archive name does not match its release."
    return version[1], archive


def recovery_config(markdown):
    startup, = bash_blocks(markdown, "Start the workspace", 1)
    recovery = bash_blocks(markdown, "Rehearse backup and restore", 2)
    version, archive = release_asset(startup)
    assert (version, archive) == release_asset(recovery[0]), "Startup and recovery reference different releases."
    expected_sha = assignment(startup, "archive_sha256", r"[0-9a-f]{64}").group(1)
    return {"version": version, "archive": archive, "sha256": expected_sha, "blocks": recovery}


@contextmanager
def run_block(block, scratch, log, blocked_command=None):
    env = dict(os.environ, TMPDIR=str(scratch), LC_ALL="C")
    if blocked_command:
        commands = scratch.parent / "commands"
        commands.mkdir()
        command = commands / blocked_command
        command.write_text('#!/bin/sh\nprintf "%s\\n" called > "$QUICKSTART_COMMAND_LOG"\nexit 97\n')
        command.chmod(0o700)
        env["QUICKSTART_COMMAND_LOG"] = str(scratch.parent / "command-called")
        env["PATH"] = f"{commands}{os.pathsep}{env['PATH']}"
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            ["bash", "-c", block], cwd=scratch.parent, env=env,
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        )
        try:
            yield process
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
            raise


def wait_for_workspace(process, log):
    deadline = time.monotonic() + 140
    while time.monotonic() < deadline:
        output = log.read_text(encoding="utf-8")
        match = re.search(r"http://127\.0\.0\.1:(\d+)", output)
        if match:
            return match.group(0), int(match.group(1))
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise AssertionError(f"The quickstart never printed a loopback URL. Output:\n{log.read_text()}")


def verify_startup(block, directory):
    with tempfile.TemporaryDirectory(dir=directory, prefix="startup-") as temp:
        scratch = Path(temp) / "downloads"
        scratch.mkdir()
        log = Path(temp) / "quickstart.log"
        with run_block(block, scratch, log) as process:
            origin, port = wait_for_workspace(process, log)
            output = log.read_text(encoding="utf-8")
            assert re.search(r"^.+\.tar\.gz: OK$", output, re.M), output
            opener = build_opener(ProxyHandler({}))
            with opener.open(origin, timeout=5) as response:
                assert response.status == 200 and b"Sign in" in response.read(), "Sign-in page unavailable."
            os.killpg(process.pid, signal.SIGINT)
            assert process.wait(timeout=10) in (0, -signal.SIGINT, 128 + signal.SIGINT), log.read_text()
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=3):
                    raise AssertionError("The loopback listener remained open after Ctrl+C.")
            except ConnectionRefusedError:
                pass
            assert not list(scratch.iterdir()), "The quickstart left files behind after Ctrl+C."
    print("The public download passed its checksum, served Sign in, and cleaned up after Ctrl+C.")


def verify_rejection(block, directory, blocked_command, diagnostic):
    with tempfile.TemporaryDirectory(dir=directory, prefix=f"before-{blocked_command}-") as temp:
        root = Path(temp)
        scratch = root / "downloads"
        scratch.mkdir()
        log = root / "quickstart.log"
        with run_block(block, scratch, log, blocked_command) as process:
            status = process.wait(timeout=140)
            output = log.read_text(encoding="utf-8")
            assert not (root / "command-called").exists(), f"The quickstart called {blocked_command}.\n{output}"
            assert status == 1 and re.search(diagnostic, output, re.M), output
            assert not list(scratch.iterdir()), "The rejected quickstart left files behind."


def wrong_checksum(block):
    offset = assignment(block, "archive_sha256", r"[0-9a-f]{64}").start(1)
    bad_digit = "1" if block[offset] == "0" else "0"
    return block[:offset] + bad_digit + block[offset + 1:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("supported", "unsupported", "recovery-config"))
    args = parser.parse_args()
    markdown = QUICKSTART.read_text(encoding="utf-8")
    if args.scenario == "recovery-config":
        print(json.dumps(recovery_config(markdown)))
        return
    block, = bash_blocks(markdown, "Start the workspace", 1)
    print(f"Python {sys.version.split()[0]}", flush=True)
    with tempfile.TemporaryDirectory(prefix="workspace-quickstart-ci-") as directory:
        if args.scenario == "unsupported":
            assert sys.version_info < (3, 10), "Use an actual Python interpreter below 3.10."
            verify_rejection(block, directory, "curl", r"^Python 3\.10 or later is required\.")
            print("Python below 3.10 was rejected before curl ran.")
        else:
            assert sys.version_info >= (3, 10), "Use Python 3.10 or later."
            verify_startup(block, directory)
            verify_rejection(wrong_checksum(block), directory, "tar", r"^.+\.tar\.gz: FAILED$")
            print("The changed SHA-256 was rejected after download and before tar ran.")


if __name__ == "__main__":
    main()
