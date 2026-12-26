# Recreate the Outlands Workspace

Run the fictional Outlands Workspace locally to see how owner and reader sessions change document search and access to advisory review.

## Start the workspace

Use Bash with Python 3.12, `curl`, `tar`, and `sha256sum`. Run this block in a terminal. It downloads the pinned public source, verifies the archive, then starts the workspace on loopback. Keep the terminal open while you test.

```bash
(
  set -euo pipefail
  pin='2c25933437417c0e770aa9cd5670822db1b80650'
  archive_sha256='05d0c74656f416dab6b2f2cadb637cee1a5110a3aba11ddbf0dedd3543073372'
  work_dir="$(mktemp -d)"
  trap 'rm -rf -- "$work_dir"' EXIT

  curl --disable --fail --silent --show-error --location --proto '=https' --max-time 120 \
    --output "$work_dir/blueprint.tar.gz" \
    "https://codeload.github.com/TheOutlandsDev/outlands-private-workspace-blueprint/tar.gz/$pin"
  printf '%s  %s\n' "$archive_sha256" "$work_dir/blueprint.tar.gz" | sha256sum --check
  tar -xzf "$work_dir/blueprint.tar.gz" -C "$work_dir"
  cd "$work_dir/outlands-private-workspace-blueprint-$pin"
  python3.12 -I -B modules/reference-systems/run.py workspace --serve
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

[Pinned Blueprint source](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/tree/2c25933437417c0e770aa9cd5670822db1b80650)

