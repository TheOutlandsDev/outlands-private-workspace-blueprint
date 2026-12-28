# Recreate the Outlands Workspace

Start the Blueprint’s integrated workspace on your own Linux machine. The demo
uses fictional documents, inventory, and advisories. You can sign in as an owner
or a reader and see what each role can access.

Use Bash, Python 3.12, `curl`, `tar`, `sha256sum`, and a browser. The download
needs internet access. Once downloaded, the demo runs locally with Python’s
standard library. It uses memory-only state and listens on `127.0.0.1`.

## 1. Download and verify Blueprint

This exercise uses the
[reviewed Blueprint commit](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/2c25933437417c0e770aa9cd5670822db1b80650).
The commands create a fresh temporary directory, verify the archive before
extracting it, and enter the extracted checkout. If a command fails, stop there.

```bash
pin='2c25933437417c0e770aa9cd5670822db1b80650'
archive_sha256='05d0c74656f416dab6b2f2cadb637cee1a5110a3aba11ddbf0dedd3543073372'
work_dir="$(mktemp -d)" &&
  curl --disable --fail --silent --show-error --location --proto '=https' --max-time 120 \
    --output "$work_dir/blueprint.tar.gz" \
    "https://codeload.github.com/TheOutlandsDev/outlands-private-workspace-blueprint/tar.gz/$pin" &&
  printf '%s  %s\n' "$archive_sha256" "$work_dir/blueprint.tar.gz" | sha256sum --check &&
  tar -xzf "$work_dir/blueprint.tar.gz" -C "$work_dir" &&
  cd "$work_dir/outlands-private-workspace-blueprint-$pin" &&
  printf 'Temporary workspace directory: %s\n' "$work_dir"
```

Expect `blueprint.tar.gz: OK` on the checksum line, with its full path. If the
checksum differs, stop and confirm the download against this pinned guide.

## 2. Start the demo

Run `python3 --version` first. If it prints `Python 3.12.x`, use the command
below as written. Otherwise, try `python3.12 --version` or run `--version` with
the full path to an installed Python 3.12 executable. Replace `python3` in the
command below with the executable you verified. If you use a full path, put it
in quotes. Stop here if you cannot find a Python 3.12 interpreter.

```bash
python3 -I -B modules/reference-systems/run.py workspace --serve
```

Open the exact `http://127.0.0.1:` address printed in the terminal. Keep the
terminal open while you use the workspace. Keep this demo on loopback. Its
public fixture credentials are for this exercise only. Leave port forwarding,
public tunnels, and reverse proxies disabled for this demo.

## 3. Check owner, reader, and signed-out access

Use the same browser and sign out between roles. For the API checks, append the
given path to the local address printed by the server.

| State | Try | Expected result |
| --- | --- | --- |
| Signed out | Open the home page, then `/api/summary`. | The home page shows **Sign in**. The API denies access with HTTP 401. |
| Owner | Sign in as `fictional-owner` with `synthetic-only`. Search `lamp`, then open `/workspace/advisories`. | The overview is labeled **SYNTHETIC**. Search includes `fictional-owner-note`, and the advisory page opens. |
| Reader | Sign out. Sign in as `fictional-reader` with `synthetic-only`. Search `lamp`, then open `/workspace/advisories`. | Search includes `fictional-handbook` and omits `fictional-owner-note`. The advisory page denies access with HTTP 403. |
| Signed out again | Click **Sign out** and revisit `/api/summary`. | The API denies access with HTTP 401. |

If any access result differs, stop the demo and record the role, route, and
status. Use the [security reporting guide](../SECURITY.md) for sensitive findings.

## 4. Stop and clean up

Press **Ctrl+C** in the terminal running the demo, then reload the local address
to confirm it stops responding. The in-memory session ends with the process.
Run `cd /` to move outside the temporary workspace. Then remove only the exact
temporary workspace directory printed during setup, including the extracted
files and downloaded archive.

For a reader-owned deployment, continue with the [staged setup guide](26-workspace-setup.md).
That guide uses a separate private working directory for configuration,
credentials, access decisions, and recovery. The
[integrated workspace guide](../modules/reference-systems/WORKSPACE.md) has more
fictional exercises and the optional local persistence walkthrough.
