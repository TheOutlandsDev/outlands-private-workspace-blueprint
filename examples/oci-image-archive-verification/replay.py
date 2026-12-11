"""Verify the platform and descriptors of a generated OCI layout archive."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory


SEED = Path(__file__).with_name("seed.json")
INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
BLOB = re.compile(r"blobs/sha256/[0-9a-f]{64}")
ROOT_FILES = {"oci-layout", "index.json"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def descriptor(media_type, body):
    return {"mediaType": media_type, "size": len(body), "digest": "sha256:" + sha256(body).hexdigest()}


def blob_path(digest):
    return "blobs/sha256/" + digest.removeprefix("sha256:")


def add_file(archive, name, body):
    member = tarfile.TarInfo(name)
    member.size = len(body)
    member.mode = 0o644
    archive.addfile(member, BytesIO(body))


def generate_archive(path, architecture, payload):
    buffer = BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as layer:
        add_file(layer, "kite-atlas.txt", payload)
    layer_bytes = buffer.getvalue()
    layer_ref = descriptor(LAYER, layer_bytes)
    platform = {"os": "linux", "architecture": architecture}
    config = json_bytes({
        **platform, "rootfs": {"type": "layers", "diff_ids": [layer_ref["digest"]]},
    })
    config_ref = descriptor(CONFIG, config)
    manifest = json_bytes({
        "schemaVersion": 2, "mediaType": MANIFEST, "config": config_ref, "layers": [layer_ref],
    })
    manifest_ref = descriptor(MANIFEST, manifest)
    index = json_bytes({
        "schemaVersion": 2, "mediaType": INDEX, "manifests": [{**manifest_ref, "platform": platform}],
    })

    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as archive:
        for name in ("blobs", "blobs/sha256"):
            directory = tarfile.TarInfo(name)
            directory.type = tarfile.DIRTYPE
            directory.mode = 0o755
            archive.addfile(directory)
        add_file(archive, "oci-layout", json_bytes({"imageLayoutVersion": "1.0.0"}))
        add_file(archive, "index.json", index)
        for ref, body in ((manifest_ref, manifest), (config_ref, config), (layer_ref, layer_bytes)):
            add_file(archive, blob_path(ref["digest"]), body)


def read_archive(path):
    require(path.stat().st_size <= 256_000, "Archive exceeds the fixture limit.")
    contents = {}
    seen = set()
    with tarfile.open(path, "r:") as archive:
        for entry in archive:
            name = entry.name
            require(len(seen) < 16 and name not in seen, "Too many or duplicate archive entries.")
            seen.add(name)
            if entry.isdir():
                require(name in {"blobs", "blobs/sha256"}, "Unexpected archive directory.")
                continue
            require(entry.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                    and (name in ROOT_FILES or BLOB.fullmatch(name))
                    and 0 <= entry.size <= 64_000, "Unexpected archive member.")
            with archive.extractfile(entry) as payload:
                contents[name] = payload.read()
            require(len(contents[name]) == entry.size, "Incomplete archive member.")
    require(ROOT_FILES <= contents.keys(), "Missing OCI layout metadata.")
    return contents


def read_descriptor(contents, ref, media_type):
    digest, size = ref["digest"], ref["size"]
    require(ref["mediaType"] == media_type and isinstance(digest, str) and DIGEST.fullmatch(digest)
            and type(size) is int and 0 <= size <= 64_000, "Malformed OCI descriptor.")
    path = blob_path(digest)
    require(path in contents, "Missing blob for OCI descriptor.")
    data = contents[path]
    require(len(data) == size, "OCI blob size mismatch.")
    require("sha256:" + sha256(data).hexdigest() == digest, "OCI blob digest mismatch.")
    return data


def verify_archive(path, architecture):
    contents = read_archive(path)
    layout = json.loads(contents["oci-layout"])
    index = json.loads(contents["index.json"])
    require(layout["imageLayoutVersion"] == "1.0.0" and index["schemaVersion"] == 2
            and index["mediaType"] == INDEX, "Unexpected OCI layout or index.")
    platform = {"os": "linux", "architecture": architecture}
    matching = [ref for ref in index["manifests"] if ref.get("platform") == platform]
    require(len(matching) == 1, "Requested platform must identify exactly one manifest.")
    selected = matching[0]
    manifest = json.loads(read_descriptor(contents, selected, MANIFEST))
    require(manifest["schemaVersion"] == 2 and manifest["mediaType"] == MANIFEST
            and len(manifest["layers"]) == 1, "Unexpected fixture manifest.")
    config = json.loads(read_descriptor(contents, manifest["config"], CONFIG))
    layer = manifest["layers"][0]
    read_descriptor(contents, layer, LAYER)
    require(config["os"] == platform["os"] and config["architecture"] == platform["architecture"]
            and config["rootfs"] == {"type": "layers", "diff_ids": [layer["digest"]]},
            "Image config platform or uncompressed layer identity differs.")
    return selected["digest"], layer["digest"]


def change_layer_byte(path, digest):
    size = path.stat().st_size
    with tarfile.open(path, "r:") as archive:
        offset = archive.getmember(blob_path(digest)).offset_data + tarfile.BLOCKSIZE
    with path.open("r+b") as archive:
        archive.seek(offset)
        original = archive.read(1)
        require(len(original) == 1, "Fixture layer byte was unavailable.")
        archive.seek(offset)
        archive.write(bytes([original[0] ^ 1]))
    require(path.stat().st_size == size, "Changed fixture archive size differs.")


def expect_rejection(path, architecture, reason):
    try:
        verify_archive(path, architecture)
    except ValueError as error:
        require(str(error) == reason, "Archive was rejected for an unexpected reason.")
    else:
        raise ValueError("Expected this archive verification to fail.")


def replay(workspace, seed):
    approved = workspace / "linux-amd64.tar"
    other = workspace / "linux-arm64.tar"
    changed = workspace / "byte-changed.tar"
    payload = seed["payload"].encode("utf-8")
    generate_archive(approved, "amd64", payload)
    manifest, layer = verify_archive(approved, "amd64")
    require(manifest == seed["manifest_digests"]["amd64"] and layer == seed["layer_digest"],
            "Selected AMD64 content identities differ from the seed.")
    print("PASS valid archive: the AMD64 manifest, config, and layer sizes and digests matched.")

    shutil.copyfile(approved, changed)
    change_layer_byte(changed, layer)
    expect_rejection(changed, "amd64", "OCI blob digest mismatch.")
    print("PASS altered layer: a same-size byte change failed digest verification.")

    generate_archive(other, "arm64", payload)
    require(verify_archive(other, "arm64") == (seed["manifest_digests"]["arm64"], seed["layer_digest"]),
            "ARM64 control archive differs from the seed.")
    expect_rejection(other, "amd64", "Requested platform must identify exactly one manifest.")
    print("PASS wrong platform: the valid ARM64 archive was rejected for AMD64.")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="oci-archive-", dir="/tmp") as scratch:
            replay(Path(scratch), seed)
    except (OSError, tarfile.TarError, json.JSONDecodeError, KeyError, TypeError):
        raise SystemExit("Replay failed while reading the fictional OCI archive or seed.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS OCI image archive verification: 3/3 cases.")


if __name__ == "__main__":
    main()
