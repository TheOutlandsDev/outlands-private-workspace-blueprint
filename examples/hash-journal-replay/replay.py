#!/usr/bin/env python3
"""Build and replay the pinned public Hash Journal against fictional events."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parent / "fixtures"
SDK_VERSION = "10.0.404"
PINNED_FILES = {
    "Cli.cs": (3961, "855b50c3c46a1b61d979f13156e8827c3547190c6e853d3c0c4da4fdbda216dc"),
    "Core.cs": (14283, "88c220828a37a353cefb5bafa4d497d97f79bc23fec742775ba65b70f6a792cc"),
    "HashJournal.csproj": (577, "948fdcb49ce6e5e96572799a138a1665aaf03baf8d7845d3bdcd8bd4bed1a965"),
    "NuGet.Config": (205, "97a7a5c7b12664ba69ce0ad32626723e5b36c2a3cea36fa696b477705619c5e9"),
    "Program.cs": (78, "c228d745c0edcbf7eac51db28356ad73403fa41fe99ca6ee794613a44a1a15cb"),
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "THIRD-PARTY-NOTICES.txt": (1373, "e10df3f89bf4fe7a5f162aa59138de4337ad8c9413855f6bbc6c4f0b5a872212"),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        is_file = stat.S_ISREG(info.st_mode)
        require(is_file or stat.S_ISDIR(info.st_mode), "Unexpected replay entry type.")
        entries[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            digest(path.read_bytes()) if is_file else None,
        )
    return entries


def stage_source(source, staged):
    staged.mkdir()
    for name, (size, expected_digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular public source file: {name}")
        with path.open("rb") as handle:
            raw = handle.read(size + 1)
        require(len(raw) == size and digest(raw) == expected_digest, f"Pinned Hash Journal source did not match: {name}")
        (staged / name).write_bytes(raw)


def sdk_environment(dotnet, scratch):
    temporary = scratch / "sdk-temp"
    temporary.mkdir()
    return dict(
        os.environ, DOTNET_ROOT=str(dotnet.parent), DOTNET_CLI_HOME=str(scratch / "sdk-home"),
        TMPDIR=str(temporary), TMP=str(temporary), TEMP=str(temporary),
        NUGET_PACKAGES=str(scratch / "packages"), DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_ADD_GLOBAL_TOOLS_TO_PATH="false", DOTNET_GENERATE_ASPNET_CERTIFICATE="false",
        DOTNET_CLI_USE_MSBUILD_SERVER="0", MSBUILDDISABLENODEREUSE="1",
        DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="true",
        DOTNET_NOLOGO="1",
    )


def run_process(command, cwd, env, timeout):
    return subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout)


def build_app(dotnet, staged, builds, env):
    source_before = fingerprint(staged)
    version = run_process([str(dotnet), "--version"], staged, env, 20)
    require(version.returncode == 0 and version.stdout.strip() == SDK_VERSION.encode("ascii") and not version.stderr,
            "The selected .NET SDK did not report 10.0.404.")
    commands = (
        ["restore", "HashJournal.csproj", "--configfile", "NuGet.Config", "--artifacts-path", str(builds), "-p:NuGetAudit=false"],
        ["build", "HashJournal.csproj", "-c", "Release", "--artifacts-path", str(builds), "--no-restore",
         "-p:UseSharedCompilation=false"],
    )
    for command in commands:
        result = run_process([str(dotnet), *command], staged, env, 90)
        require(result.returncode == 0, f"{command[0]} failed:\n{(result.stdout + result.stderr).decode(errors='replace')}")
        require(fingerprint(staged) == source_before, f"{command[0]} changed the pinned source.")
    app = builds / "bin/HashJournal/release/Outlands.HashJournal.dll"
    require(app.is_file(), "The offline build did not produce the expected CLI.")
    return app


def success(command, anchor, *, anchored=False):
    return dict(status="VALID_HEAD_MATCHED" if anchored else "VALID_UNANCHORED", command=command,
                count=anchor["count"], head=anchor["head"], anchor="HEAD_MATCHED" if anchored else "UNANCHORED",
                expectedCountMatched=True if anchored else None, outputWritten=command != "verify")


def error(code):
    return dict(status="ERROR", code=code)


def check_cli(dotnet, app, env, inputs, args, exit_code, expected):
    before = [fingerprint(path) for path in inputs]
    result = run_process([str(dotnet), str(app), *args], app.parent, env, 20)
    require([fingerprint(path) for path in inputs] == before, f"{args[0]} changed an existing input.")
    require(result.returncode == exit_code, f"{args[0]} returned unexpected exit {result.returncode}.")
    sent, other = (result.stdout, result.stderr) if exit_code == 0 else (result.stderr, result.stdout)
    require(not other, f"{args[0]} wrote to the unexpected stream.")
    report = json.loads(sent)
    require(report == expected, f"{args[0]} returned unexpected metadata.")
    return dict(exit_code=exit_code, report=report)


def anchored(path, anchor):
    return ["verify", "--input", str(path), "--expected-head", anchor["head"],
            "--expected-count", str(anchor["count"])]


def replay(dotnet, source):
    fixture_state = fingerprint(FIXTURES)
    require(fixture_state.keys() == {".", "anchors.json", "events.json"}, "Unexpected fixture inventory.")
    seed = json.loads((FIXTURES / "events.json").read_bytes())
    first_text, final_text = seed["events"]
    first_anchor, final_anchor = json.loads((FIXTURES / "anchors.json").read_bytes())
    require(first_anchor["count"] == 1 and final_anchor["count"] == 2, "Unexpected seeded journal counts.")

    with TemporaryDirectory(prefix="hash-journal-replay-") as directory:
        scratch = Path(directory).resolve()
        staged, builds, journals = (scratch / name for name in ("source", "build", "journals"))
        journals.mkdir()
        stage_source(source, staged)
        env = sdk_environment(dotnet, scratch)
        app = build_app(dotnet, staged, builds, env)
        first, full, edited, prefix = (journals / f"{name}.jsonl" for name in ("first", "full", "edited", "prefix"))
        inputs = (FIXTURES, staged, app.parent)
        create = check_cli(dotnet, app, env, inputs,
                           ["create", "--output", str(first), "--text", first_text], 0, success("create", first_anchor))
        first_raw = first.read_bytes()
        require(digest(first_raw) == first_anchor["journal_sha256"], "First journal bytes differed from the fixture.")
        append = check_cli(dotnet, app, env, (*inputs, first),
                           ["append", "--input", str(first), "--output", str(full), "--text", final_text],
                           0, success("append", final_anchor))
        full_raw = full.read_bytes()
        require(digest(full_raw) == final_anchor["journal_sha256"] and full_raw.startswith(first_raw),
                "Appended journal bytes differed from the two-record fixture.")
        verify = check_cli(dotnet, app, env, (*inputs, journals), anchored(full, final_anchor),
                           0, success("verify", final_anchor, anchored=True))

        needle = json.dumps(final_text).encode("ascii")
        replacement = json.dumps(seed["edited_final_event"]).encode("ascii")
        require(needle != replacement and full_raw.count(needle) == 1, "Unexpected edited-event fixture.")
        edited.write_bytes(full_raw.replace(needle, replacement, 1))
        prefix.write_bytes(full_raw.splitlines(keepends=True)[0])
        require(prefix.read_bytes() == first_raw, "The missing-tail fixture did not preserve one complete record.")
        protected = (*inputs, journals)

        edited_result = check_cli(dotnet, app, env, protected, anchored(edited, final_anchor),
                                  2, error("HASH_MISMATCH"))
        prefix_baseline = check_cli(dotnet, app, env, protected, ["verify", "--input", str(prefix)],
                                   0, success("verify", first_anchor))
        missing_tail = check_cli(dotnet, app, env, protected, anchored(prefix, final_anchor),
                                 2, error("EXPECTED_HEAD_MISMATCH"))
        count_only = check_cli(dotnet, app, env, protected,
                               ["verify", "--input", str(prefix), "--expected-count", str(final_anchor["count"])],
                               2, error("EXPECTED_COUNT_MISMATCH"))
        require(first.read_bytes() == first_raw and full.read_bytes() == full_raw,
                "The created journal versions did not stay unchanged.")

    require(fingerprint(FIXTURES) == fixture_state, "The replay changed its fixtures.")
    require(not scratch.exists(), "Replay scratch was not removed.")
    return dict(result="PASS", sdk_version=SDK_VERSION, offline_build_passed=True, cases={
        "complete-journal": dict(create=create, append=append, verify=verify),
        "edited-event": edited_result,
        "missing-final-event": dict(unanchored=prefix_baseline, anchored=missing_tail, count_only=count_only),
    }, source_unchanged=True, fixture_hashes_unchanged=True, first_version_unchanged=True,
        journal_versions_unchanged=True, scratch_removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path, help="Pinned public Hash Journal source files")
    parser.add_argument("--dotnet", required=True, type=Path, help="Executable from the verified .NET 10.0.404 SDK")
    args = parser.parse_args()
    print(json.dumps(replay(args.dotnet.resolve(), args.source_dir), indent=2))


if __name__ == "__main__":
    main()
