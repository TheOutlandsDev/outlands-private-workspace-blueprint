# Identity Administration access-grant replay

Verify three fictional access changes in Chromium against a disposable
loopback service. Each case uses a fresh SQLite ledger and a browser
session seeded by the harness. The service checks the current grant on each
application request.

[![Branded Identity Administration Revoked evidence showing an HTTP 403 response and the fictional revocation audit row](../../assets/identity-administration-revoked-branded.jpg)](../../assets/identity-administration-revoked-branded.jpg)

*The fictional Print Queue request is denied at tick 24, before the grant's original expiry. The audit row shows who revoked the grant and when.*

| Case | Expected result |
| --- | --- |
| Granted | The signed-in observer can open Print Queue once the grant is recorded. Maintenance still returns HTTP 403. |
| Expired | The last request before expiry returns HTTP 200. At the exact expiry tick, the same signed-in session gets HTTP 403. |
| Revoked | The next request after revocation returns HTTP 403 before the original expiry. The audit record identifies the fictional grant, actor, and tick. |

The administrator actions and the clock are driven through a private fixture
process pipe. The HTTP service exposes only read-only checks. Sessions are
synthetic, and the replay requires no production identity provider,
credentials, or access policy. The [Account Portal replay](../account-portal-replay/README.md)
covers the separate browser sign-in and logout flow.

## Prepare the browser dependency

Use Linux, Python 3.10 or newer with SQLite, Node.js 22 or newer, installed
Chromium or Chrome, Playwright Core 1.63.0, `unshare`, and `ip`.
Install the browser test dependency before going offline:

```sh
identity_deps="$(mktemp -d)"
npm install --prefix "$identity_deps" --no-save --ignore-scripts playwright-core@1.63.0
export NODE_PATH="$identity_deps/node_modules"
export IDENTITY_GRANT_CHROMIUM="$(command -v chromium || command -v google-chrome)"
```

## Run offline from the Blueprint root

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec node examples/identity-grant-replay/replay.cjs
'
```

Expect `result: PASS`. The replay checks the app scope, the unchanged
signed-in session, the audit rows, and zero external browser requests. It
verifies each listener stops and removes the ledgers and browser profile.
The separately prepared browser dependency directory remains available
for later runs.
