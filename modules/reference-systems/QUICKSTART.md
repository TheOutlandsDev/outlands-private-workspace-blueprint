# Recreate the Outlands Workspace

Run the fictional Outlands Workspace locally to see how owner and reader sessions change document search and access to advisory review.

## Start the workspace

Use Bash with Python 3.10 or later, `curl`, `tar`, and `sha256sum`. The block checks `python3` first, then downloads the v0.1.2 source release, verifies the archive, and starts the workspace on loopback. Keep the terminal open while you test.

```bash
(
  set -euo pipefail
  if ! python3 -I -B -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.10 or later is required. Run python3 --version to check your version, then install a supported version and retry.' >&2
    exit 1
  fi

  release_assets='https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/releases/download/v0.1.2'
  archive='outlands-workspace-v0.1.2.tar.gz'
  archive_sha256='1750004602a0595be522ebb04606da43d83289d68e34923069e78f3160b2831d'
  work_dir="$(mktemp -d)"
  trap 'rm -rf -- "$work_dir"' EXIT

  curl --disable --fail --silent --show-error --location --proto '=https' --max-time 120 \
    --output "$work_dir/$archive" "$release_assets/$archive"
  printf '%s  %s\n' "$archive_sha256" "$work_dir/$archive" | sha256sum --check
  tar -xzf "$work_dir/$archive" -C "$work_dir"
  cd "$work_dir/outlands-workspace-v0.1.2"
  python3 -I -B modules/reference-systems/run.py workspace --serve
)
```

Wait for the checksum `OK` and the workspace URL. Open that URL in one fresh browser session. The two fictional demo accounts use the public fixture password `synthetic-only`.

## Check the two roles

1. Open the home page while signed out, then visit `/api/summary` at the same origin.
2. Return home and sign in as `fictional-owner`. Search for `lamp`, then open `/workspace/advisories`.
3. Use **Sign out**, sign in as `fictional-reader`, search for `lamp` again, and open `/workspace/advisories` directly.
4. Use **Sign out** again and revisit `/api/summary`.

| Check | Observed in the ChatGPT in-app Browser | Expected HTTP status |
| --- | --- | --- |
| Signed out before sign-in | The home page showed **Sign in**. `/api/summary` displayed `DENIED`. | `401` for `/api/summary` |
| Owner | The **SYNTHETIC** overview opened. The `lamp` results included `fictional-owner-note`. The advisory review page opened. | `200` for `/workspace/advisories` |
| Reader | The `lamp` results included `fictional-handbook` and omitted `fictional-owner-note`. The direct advisory URL showed **Access is restricted**. | `403` for `/workspace/advisories` |
| Signed out after the reader session | The page returned to **Sign in**. `/api/summary` displayed `DENIED` again. | `401` for `/api/summary` |

The Browser run verified the visible responses. The status column lists the expected codes for anyone checking the exact requests in a browser’s Network panel.

## Stop the workspace

Press Ctrl+C in the terminal that is running the demo. The shell removes the temporary directory as it exits. Reload the workspace URL and expect a connection refusal, as observed in the Browser run.

[Outlands Workspace v0.1.2 release](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/releases/tag/v0.1.2) and [SHA256SUMS](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/releases/download/v0.1.2/SHA256SUMS)

