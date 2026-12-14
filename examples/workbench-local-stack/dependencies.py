"""Stage only checksum-pinned public browser, plugin and model dependencies."""
from hashlib import file_digest
import json
import re
import secrets
import tarfile


MODEL = "qwen3:0.6b"
MODEL_SHA256 = "7df6b6e09427a769808717c0a93cadc4ae99ed4eb8bf5ca557c90846becea435"
MODEL_URL = "https://registry.ollama.ai/v2/library/qwen3"
PLAYWRIGHT = "1.64.1"
BROWSER_PACKAGE = f"playwright-core-{PLAYWRIGHT}.tgz"
BROWSER_PACKAGE_SHA256 = "3af03703c967c95037454f2283f709d53ce804a4776d4219d319f5bbcc2a0185"


def sha256(path):
    with path.open("rb") as data:
        return file_digest(data, "sha256").hexdigest()


def fetch(run, path, url, digest, offline):
    if not path.is_file():
        if offline:
            raise RuntimeError(f"Missing public cached artifact: {path.name}")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        pending = path.with_name(f".{path.name}.{secrets.token_hex(8)}.part")
        try:
            run("download-public-artifact", "curl", "--disable", "--fail", "--silent", "--show-error",
                "--location", "--proto", "=https", "--proto-redir", "=https", "--max-time", "300",
                "--output", pending, url, seconds=310)
            if sha256(pending) != digest:
                raise RuntimeError(f"Download digest differs: {path.name}")
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
    if path.is_symlink() or sha256(path) != digest:
        raise RuntimeError(f"Unexpected cached artifact: {path.name}")
    return path


def prepare(example, cache, offline):
    """Stage launcher-owned runtime files from public cache inputs."""
    if offline and not cache.is_dir():
        raise RuntimeError("Provide a populated public dependency cache.")
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    models = cache / "ollama-models"
    manifest = fetch(example.run, models / "manifests/registry.ollama.ai/library/qwen3/0.6b",
                     MODEL_URL + "/manifests/0.6b", MODEL_SHA256, offline)
    model = json.loads(manifest.read_text())
    for record in [model["config"], *model["layers"]]:
        digest = record["digest"]
        if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
            raise RuntimeError("Unexpected model layer digest.")
        blob = fetch(example.run, models / "blobs" / digest.replace(":", "-"),
                     MODEL_URL + "/blobs/" + digest, digest[7:], offline)
        if blob.stat().st_size != record["size"]:
            raise RuntimeError("Model layer size differs.")

    archive = fetch(example.run, cache / BROWSER_PACKAGE,
                    "https://registry.npmjs.org/playwright-core/-/" + BROWSER_PACKAGE,
                    BROWSER_PACKAGE_SHA256, offline)
    with tarfile.open(archive) as package:
        package.extractall(example.scratch / "browser", filter="data")
    package_dir = example.scratch / "browser/package"
    metadata = json.loads((package_dir / "package.json").read_text())
    if metadata["version"] != PLAYWRIGHT:
        raise RuntimeError("Playwright package identity differs.")
    browser, = [item for item in json.loads((package_dir / "browsers.json").read_text())["browsers"]
                if item["name"] == "chromium-headless-shell"]
    install = cache / "browsers"
    example.env.update(PLAYWRIGHT_CORE=str(package_dir), PLAYWRIGHT_BROWSERS_PATH=str(install),
                       BLUEPRINT_MODEL_DIR=str(models))
    shell = install / ("chromium_headless_shell-" + browser["revision"]) / "chrome-headless-shell-linux64/chrome-headless-shell"
    if not shell.is_file():
        if offline:
            raise RuntimeError("Missing Playwright's pinned Chromium headless shell.")
        example.run("install-chromium", "node", package_dir / "cli.js", "install", "chromium",
                    "--only-shell", seconds=310)
    version = example.run("chromium-version", shell, "--version").strip()
    if browser["browserVersion"] not in version:
        raise RuntimeError("Chromium version differs from Playwright's pin.")
    return {"playwright": PLAYWRIGHT, "chromium": browser["browserVersion"], "model": MODEL,
            "model_manifest_sha256": MODEL_SHA256}
