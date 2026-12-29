# Account Portal sign-in and logout replay

Run three browser cases with the Blueprint’s disposable identity provider.
Each case starts a fresh loopback portal, issuer, and Chromium profile. The
issuer preselects an invented identity for each scenario. Clicks, redirects,
the account response, and the sign-out form run in Chromium.

[![Branded Account Portal showing the signed-in fictional Paper Finch owner page](../../assets/account-portal-paper-finch-branded.jpg)](../../assets/account-portal-paper-finch-branded.jpg)

*The fictional Paper Finch owner page captured in Chromium after sign-in.*

| Case | Expected browser result |
| --- | --- |
| Owner sign-in | The fixture sign-in completes and the account URL serves the Paper Finch owner page with HTTP 200. |
| Reader access | The fictional reader signs in. The account URL serves HTTP 403 and contains no owner content. |
| Owner sign-out | The sign-out form posts successfully. The account URL shows sign-in after reload, the session endpoint returns HTTP 401, and the server has zero sessions. |

## Prepare dependencies

Use Linux, Python 3.10 or newer, Node.js 22 or newer, installed Chromium, and
Playwright Core 1.63.0. From the repository root, use disposable directories
outside the checkout. Dependency preparation may contact PyPI and npm.

```sh
portal_deps="$(mktemp -d)"
python3 -m venv "$portal_deps/venv"
"$portal_deps/venv/bin/python" -m pip install \
  --require-hashes --only-binary=:all: -r modules/native-auth/requirements.lock
npm install --prefix "$portal_deps/browser" --no-save --ignore-scripts playwright-core@1.63.0
export NODE_PATH="$portal_deps/browser/node_modules"
export ACCOUNT_PORTAL_CHROMIUM="$(command -v chromium || command -v google-chrome)"
```

## Run offline

Use a new Linux user and network namespace with only loopback up. This requires
`unshare`, `ip`, and permitted local user namespaces.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/account-portal-replay/replay.py
' sh "$portal_deps/venv/bin/python"
```

Expect JSON with `result: PASS`, three cases, zero external browser requests,
closed listeners and removed scratch directories. Chromium's certificate
exception is scoped to the temporary fixture public key for that run.
The issuer client uses normal certificate verification with the temporary
certificate as its trust anchor. System trust and any existing browser profile
are outside the rehearsal.

The replay checks local portal logout. It does not check a production provider,
real account access, or provider-wide logout. To remove the dependencies, delete
the disposable directory created during preparation.
