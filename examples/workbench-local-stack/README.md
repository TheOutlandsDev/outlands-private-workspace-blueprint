# Local Workbench stack

Run three fictional chats in a customized Open WebUI. The stack combines local
Ollama, the Blueprint's retrieval fixture, ClickHouse and Grafana.

## Run the seeded example

Use Linux x86-64 with Python 3.12+, Node.js 20+, Chromium runtime libraries,
Docker Engine 28+ and Docker Compose 2.33.1+, and `curl`.
Use the local Docker daemon. From the repository root:

```sh
python3.12 -I -B examples/workbench-local-stack/run.py
```

The command fetches missing public images, the pinned model, Playwright's
matching browser, and the pinned Grafana plugin. The sample requires disk
space for the cached images and model. Dependencies remain in the public
cache. If the Docker address pool is exhausted, use `--replay-subnet` and
`--access-subnet` with two unused private IPv4 subnets. To rehearse again with no dependency downloads:

```sh
python3.12 -I -B examples/workbench-local-stack/run.py \
  --offline --cache-dir ~/.cache/blueprint-workbench
```

| Fresh chat | Expected browser outcome |
| --- | --- |
| `blueprint-control` | `NOT_FOUND` with zero citations |
| `blueprint-current` | `Neri`, with the source opened at `quillbarrow-current` line 3 |
| `blueprint-integrity` | `RETRIEVAL_ERROR` with zero citations |

The browser also checks sign-in, signed-out model access denial, and the custom
focus style. The matched request uses one local Ollama generation. ClickHouse
and the provisioned Grafana panel each return one `no_match`, one `matched`,
and one `error`. The replay checks that the data contains outcome and count
fields and that the Grafana account cannot write.

## How the pieces fit

Open WebUI sends the question to a local fixture gateway. The gateway calls the
[existing retrieval replay](../retrieval-telemetry/README.md), generates an
answer with Ollama only when evidence matches, and forwards the citation to
Open WebUI. It writes only the outcome and a count to ClickHouse, which Grafana
reads through its provisioned account. The gateway accepts the three fixed
streaming fixture models and one fictional question.

The starter generates temporary credentials and binds both dashboard ports to
loopback through a fixed relay. The application services share an internal
Compose network. The verification browser blocks other origins. The command
removes its containers, networks and volumes before returning. It prints
only the seeded results, component pins and verified cleanup counts. A failure
prints the owner-local path to its diagnostic files.

## Source and dependency terms

The code in this example and the reused Blueprint fixture follow the
[repository's MIT license](../../LICENSE). The theme adds a prompt focus style
and preserves Open WebUI branding. The command fetches dependency images,
plugins, the browser and the model from their public providers. They retain
their upstream terms. [Open WebUI license](https://github.com/open-webui/open-webui/blob/v0.11.1/LICENSE) ·
[Qwen3 license](https://github.com/QwenLM/Qwen3/blob/main/LICENSE) ·
[Playwright documentation](https://playwright.dev/docs/browsers)
