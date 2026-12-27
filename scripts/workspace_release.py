"""Publish or verify the Workspace archive used by the manual release workflow."""

import argparse
from dataclasses import dataclass
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ReleaseError(Exception):
    pass


class HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Authenticated API calls must never forward their token to a redirect.
        if req.has_header("Authorization") or urlsplit(newurl).scheme != "https":
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class Release:
    version: str
    commit: str
    checksum: str

    @property
    def archive(self):
        return f"outlands-workspace-{self.version}.tar.gz"

    def validate(self):
        if not re.fullmatch(r"v(0|[1-9][0-9]{0,5})(\.(0|[1-9][0-9]{0,5})){2}", self.version):
            raise ReleaseError("Use a release version such as v0.1.1.")
        if not re.fullmatch(r"[0-9a-f]{40}", self.commit):
            raise ReleaseError("Use a full lowercase 40-character source commit SHA.")
        if not re.fullmatch(r"[0-9a-f]{64}", self.checksum):
            raise ReleaseError("Use a full lowercase 64-character SHA-256 checksum.")


def fetch(url, *, token=None, method="GET", data=None, content_type=None, missing_ok=False):
    headers = {"User-Agent": "outlands-workspace-release"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(url, headers=headers, method=method, data=data)
    try:
        with build_opener(HTTPSRedirects()).open(request, timeout=60) as response:
            return response.read()
    except HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise ReleaseError(f"{method} {urlsplit(url).path} returned HTTP {error.code}.") from error
    except URLError as error:
        raise ReleaseError(f"{method} {urlsplit(url).path} failed: {error.reason}") from error


def api(path, *, token=None, method="GET", payload=None, missing_ok=False):
    repo = os.environ["GITHUB_REPOSITORY"]
    data = json.dumps(payload).encode() if payload is not None else None
    response = fetch(
        f"https://api.github.com/repos/{repo}/{path}",
        token=token, method=method, data=data, content_type="application/json",
        missing_ok=missing_ok,
    )
    return None if response is None else json.loads(response)


def verify_archive(release, directory):
    archive = directory / release.archive
    manifest = (directory / "SHA256SUMS").read_bytes()
    if manifest != f"{release.checksum}  {release.archive}\n".encode():
        raise ReleaseError("SHA256SUMS does not match the reviewed checksum and archive name.")
    with archive.open("rb") as file:
        digest = hashlib.sha256()
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != release.checksum:
        raise ReleaseError("The archive SHA-256 does not match the reviewed checksum.")
    with gzip.open(archive, "rb") as file:
        # git archive stores the commit ID in the global PAX header and its data block.
        git_header = file.read(1024)
    pin = subprocess.run(["git", "get-tar-commit-id"], input=git_header, capture_output=True, check=False)
    if pin.returncode != 0 or pin.stdout.decode().strip() != release.commit:
        raise ReleaseError("The archive does not contain the pinned source commit.")
    return manifest


def verify_asset_metadata(release, manifest, metadata):
    expected = {
        release.archive: f"sha256:{release.checksum}",
        "SHA256SUMS": f"sha256:{hashlib.sha256(manifest).hexdigest()}",
    }
    assets = metadata["assets"]
    actual = {asset["name"]: asset["digest"] for asset in assets if asset["state"] == "uploaded"}
    if len(assets) != len(expected) or actual != expected:
        raise ReleaseError("GitHub release assets do not match the reviewed archive and SHA256SUMS.")


def require_unused_version(release, token=None):
    published = api(f"releases/tags/{release.version}", token=token, missing_ok=True)
    tag = api(f"git/ref/tags/{release.version}", token=token, missing_ok=True)
    existing = [name for name, value in (("release", published), ("tag", tag)) if value is not None]
    if existing:
        raise ReleaseError(f"Refusing to overwrite {release.version}: existing {' and '.join(existing)}.")
    if token:
        page = 1
        while True:
            releases = api(f"releases?per_page=100&page={page}", token=token)
            if any(item["tag_name"] == release.version for item in releases):
                raise ReleaseError(f"Refusing to overwrite {release.version}: existing draft release.")
            if len(releases) < 100:
                break
            page += 1


def resolve_artifact(release, run_id, token):
    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ReleaseError("Supply the numeric run ID of a successful release dry run.")
    run = api(f"actions/runs/{run_id}", token=token)
    if (run["path"] != ".github/workflows/workspace-release-dry-run.yml"
            or run["head_branch"] != "main" or run["event"] != "workflow_dispatch"
            or run["status"] != "completed" or run["conclusion"] != "success"):
        raise ReleaseError("Use a completed, successful Workspace release dry run from main.")
    attempt = run["run_attempt"]
    jobs = api(f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100", token=token)["jobs"]
    required = {
        "Build the pinned source archive",
        "Verify archive in Chromium (Python 3.10)",
        "Verify archive in Chromium (Python 3.12)",
    }
    if not required <= {job["name"] for job in jobs if job["conclusion"] == "success"}:
        raise ReleaseError("The dry-run attempt must build the archive and pass both Python jobs.")
    name = f"outlands-workspace-{release.version}-source-attempt-{attempt}"
    artifacts = api(f"actions/runs/{run_id}/artifacts?{urlencode({'name': name})}", token=token)["artifacts"]
    matches = [artifact for artifact in artifacts if artifact["name"] == name and not artifact["expired"]]
    if len(matches) != 1:
        raise ReleaseError("The dry run must have exactly one unexpired artifact for this version.")
    return matches[0]["id"]


def publish(release, directory, token):
    if (os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("PUBLISH_CONFIRMATION") != release.version):
        raise ReleaseError("Publishing requires a manual run from main and confirmation of the exact version.")
    notes = os.environ.get("RELEASE_NOTES", "")
    if not notes.strip():
        raise ReleaseError("Supply the reviewed release notes.")
    manifest = verify_archive(release, directory)
    comparison = api(f"compare/{release.commit}...main", token=token)
    if comparison["merge_base_commit"]["sha"] != release.commit:
        raise ReleaseError("The source commit must be in main history.")
    require_unused_version(release, token)

    draft = api("releases", token=token, method="POST", payload={
        "tag_name": release.version, "target_commitish": release.commit,
        "name": f"Outlands Workspace {release.version}", "body": notes,
        "draft": True, "prerelease": False, "generate_release_notes": False,
    })
    release_id = draft["id"]
    if not draft["draft"] or draft["tag_name"] != release.version or draft["target_commitish"] != release.commit:
        raise ReleaseError("GitHub did not create a draft for the requested version and source commit.")
    print(f"Created draft {release_id}. If staging fails, inspect this draft before retrying.", flush=True)
    repo = os.environ["GITHUB_REPOSITORY"]
    for name, content_type in [(release.archive, "application/gzip"), ("SHA256SUMS", "text/plain")]:
        query = urlencode({"name": name})
        fetch(
            f"https://uploads.github.com/repos/{repo}/releases/{release_id}/assets?{query}",
            token=token, method="POST", data=(directory / name).read_bytes(), content_type=content_type,
        )

    draft = api(f"releases/{release_id}", token=token)
    if not draft["draft"] or draft["tag_name"] != release.version or draft["target_commitish"] != release.commit:
        raise ReleaseError("The staged draft no longer matches the requested version and source commit.")
    if draft["body"] != notes:
        raise ReleaseError("The staged draft notes no longer match the reviewed notes.")
    verify_asset_metadata(release, manifest, draft)
    # Claim the tag by creation only. A concurrent tag causes a conflict, never a ref update.
    api("git/refs", token=token, method="POST", payload={
        "ref": f"refs/tags/{release.version}", "sha": release.commit,
    })
    published = api(f"releases/{release_id}", token=token, method="PATCH", payload={"draft": False})
    if published["draft"] or not published["published_at"]:
        raise ReleaseError("GitHub has not confirmed publication. Inspect the staged release and tag.")
    print(published["html_url"])


def download_public_asset(url):
    for attempt in range(3):
        try:
            return fetch(url)
        except ReleaseError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def verify_public(release, directory):
    repo = os.environ["GITHUB_REPOSITORY"]
    # Use the runner token for API rate limits. Asset downloads remain anonymous.
    token = os.environ.get("GH_TOKEN")
    metadata = api(f"releases/tags/{release.version}", token=token)
    tag = api(f"git/ref/tags/{release.version}", token=token)["object"]
    if (metadata["draft"] or metadata["prerelease"] or metadata["tag_name"] != release.version
            or tag["type"] != "commit" or tag["sha"] != release.commit):
        raise ReleaseError("The public release or tag does not match the pinned source commit.")
    directory.mkdir(parents=True)
    for name in (release.archive, "SHA256SUMS"):
        url = f"https://github.com/{repo}/releases/download/{release.version}/{name}"
        (directory / name).write_bytes(download_public_asset(url))
    manifest = verify_archive(release, directory)
    verify_asset_metadata(release, manifest, metadata)
    print(f"Anonymous download, checksum, and source commit verified for {release.version}.")


def expect_block(check, reason):
    try:
        check()
    except ReleaseError as error:
        if str(error) != reason:
            raise
        print(f"Blocked as expected. {error}")
        return
    raise ReleaseError(f"The release guard did not reject: {reason}")


def rehearse_guards(release, directory):
    wrong_prefix = "1" if release.checksum.startswith("0") else "0"
    wrong_sha = Release(release.version, release.commit, wrong_prefix + release.checksum[1:])
    expect_block(
        lambda: verify_archive(wrong_sha, directory),
        "SHA256SUMS does not match the reviewed checksum and archive name.",
    )
    with tempfile.TemporaryDirectory() as scratch:
        changed = Path(scratch)
        (changed / "SHA256SUMS").write_bytes((directory / "SHA256SUMS").read_bytes())
        (changed / release.archive).write_bytes((directory / release.archive).read_bytes() + b"changed")
        expect_block(
            lambda: verify_archive(release, changed),
            "The archive SHA-256 does not match the reviewed checksum.",
        )
    expect_block(
        lambda: require_unused_version(release, os.environ.get("GH_TOKEN")),
        f"Refusing to overwrite {release.version}: existing release and tag.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("resolve-artifact").add_argument("run_id")
    for name in ("publish", "verify-public", "rehearse-guards"):
        commands.add_parser(name).add_argument("directory", type=Path)
    args = parser.parse_args()
    release = Release(os.environ["RELEASE_VERSION"], os.environ["SOURCE_COMMIT"], os.environ["EXPECTED_SHA256"])
    try:
        release.validate()
        if args.command == "resolve-artifact":
            print(resolve_artifact(release, args.run_id, os.environ["GH_TOKEN"]))
        elif args.command == "publish":
            publish(release, args.directory, os.environ["GH_TOKEN"])
        elif args.command == "verify-public":
            verify_public(release, args.directory)
        elif args.command == "rehearse-guards":
            rehearse_guards(release, args.directory)
    except (ReleaseError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
