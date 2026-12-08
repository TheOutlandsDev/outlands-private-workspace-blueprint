"""Offline source check. --live probes an already-running local staging stack."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, URLError, build_opener

ROOT = Path(__file__).resolve().parent
IMAGE = "ghcr.io/open-webui/open-webui:v0.13.5@sha256:25d838c7d9a8bfa6a2e58dafa9d7cfd788d9794dd1e19e43c3bbe466c5246498"
EXPECTED_COMPOSE = {
    "name": "outlands-macos-devops",
    "services": {
        "open-webui": {
            "image": "${OPEN_WEBUI_IMAGE:?Use the reviewed ARM64 image pin}",
            "platform": "linux/arm64",
            "ports": ["127.0.0.1:3100:8080"],
            "environment": {
                "WEBUI_AUTH": "true",
                "ENABLE_SIGNUP": "false",
                "ENABLE_OPENAI_API": "false",
                "ENABLE_OLLAMA_API": "true",
                "ENABLE_AUTOMATIONS": "false",
                "OFFLINE_MODE": "true",
                "OLLAMA_BASE_URL": "http://host.docker.internal:11434",
                "WEBUI_SECRET_KEY_FILE": "/app/backend/data/.webui_secret_key",
            },
            "volumes": ["open-webui-data:/app/backend/data"],
        },
    },
    "volumes": {"open-webui-data": {}},
}
GATES = {
    "first_admin_and_signed_out_denial": "NOT_RUN",
    "webui_fictional_answer": "NOT_RUN",
    "rag_no_tasks_or_automations": "NOT_RUN",
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_source(root=ROOT):
    # Compose is written in the JSON subset of YAML for stdlib-only checks.
    compose = json.loads((root / "compose.yaml").read_text(encoding="utf-8"))
    require(compose == EXPECTED_COMPOSE, "Unexpected Compose settings.")
    require((root / ".env.example").read_text(encoding="utf-8").strip()
            == "OPEN_WEBUI_IMAGE=" + IMAGE, "Unexpected ARM64 image pin.")
    ignore = set((root / ".gitignore").read_text(encoding="utf-8").splitlines())
    require({".env", ".env.*", "!.env.example"}.issubset(ignore), "Missing env ignore rules.")
    fixture = json.loads((root / "inference.example.json").read_text(encoding="utf-8"))
    require(fixture.get("publish_checks") == GATES, "Unearned Mac publish status.")
    browser = fixture.get("expected", {})
    require(browser == {"sum": 15} and type(browser["sum"]) is int
            and "fictional line totals 12 and 3" in fixture.get("prompt", ""),
            "Unexpected browser arithmetic fixture.")
    rag = fixture.get("rag", {})
    require(rag.get("expected_with_attachment") == {"code": "TERN-4726"}
            and rag.get("expected_without_attachment") == {"code": "NOT_FOUND"}
            and rag.get("attachment_name") == "fictional-inventory.txt"
            and "TERN-4726" in rag.get("attachment_text", "")
            and "TERN-4726" not in rag.get("prompt", "")
            and "NOT_FOUND" in rag.get("prompt", "")
            and rag.get("expected_new_tasks_per_chat") == 0
            and rag.get("expected_new_automations_per_chat") == 0,
            "Unexpected RAG fixture or no-attachment control.")
    launcher = (root / "scripts/serve-ollama.sh").read_text(encoding="utf-8")
    require(all(setting in launcher for setting in (
        "OLLAMA_HOST=127.0.0.1:11434", "OLLAMA_NO_CLOUD=1", "OLLAMA_BIN", "OLLAMA_MODELS",
    )), "Missing native Ollama launcher setting.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def status(path):
    client = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with client.open("http://127.0.0.1:3100" + path, timeout=5) as result:
            return result.status
    except HTTPError as error:
        return error.code
    except URLError:
        raise SystemExit("Loopback staging is unreachable.") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Probe existing loopback staging only")
    args = parser.parse_args()
    check_source()
    print("PASS: static source checks. Mac publish gates remain unrun.")
    if args.live:
        require(status("/health") == 200, "Health probe failed.")
        require(status("/api/models") in (401, 403), "Signed-out API denial not verified.")
        print("PASS: supplemental health and signed-out probes. Browser gates require separate evidence.")
