# Release Preflight replay

Plan a fictional duct-pressure release against a disposable current directory.
The replay uses reviewed fixture manifests and launcher specifications with
fixed SHA-256 pins. The candidate script is inert input to the checker.

| Seeded case | Expected result |
| --- | --- |
| Verified update plan | The plan lists one `ADD`, one `REPLACE`, and one `UNCHANGED`. The launcher specification passes with runtime acceptance `NOT_TESTED`. |
| Changed candidate | A separate candidate starts with one byte changed from the pinned inventory. Preflight exits 2 with `CANDIDATE_MISMATCH` and creates no plan. |
| Unlisted launcher target | The original candidate verifies, but a separately pinned launcher points to a file outside the manifest. Preflight exits 2 with `EXECUTABLE_NOT_IN_MANIFEST` and creates no report. |

The checker leaves the unlisted current file alone. The replay fingerprints
the candidate, changed candidate, current directory, control files, fixtures,
and runtime before and after each call. It removes the scratch workspace after
the checks. Keep actual packages, launch settings, and deployment data private.

## Prepare the public tool

Use Linux with Python 3.12–3.15, `curl`, and `unshare`. Download the
[pinned MIT Release Preflight 0.1.0 source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/b7ad428dd8eba54c1019a477043e0ca42c93b1d4/tools/release-preflight)
before going offline. The replay verifies the byte length and SHA-256 hash of
each runtime and notice file.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/b7ad428dd8eba54c1019a477043e0ca42c93b1d4/tools/release-preflight'
for file in preflight.py preflight_windows.py LICENSE THIRD-PARTY-NOTICES.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/release-preflight-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. The generated update plan is a
review artifact. The replay makes no deployment or launcher invocation.
