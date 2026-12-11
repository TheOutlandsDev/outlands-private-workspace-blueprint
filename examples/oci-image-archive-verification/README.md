# OCI image archive verification replay

Check an archive's selected platform and verify the content at each step
from its OCI index to its manifest, config, and layer. The example generates
the fictional Kite Atlas archives locally.

## Run offline

Use Python 3.10 or later. From the Blueprint root:

```sh
python3 -I -B examples/oci-image-archive-verification/replay.py
```

| Case | Expected result |
| --- | --- |
| Valid archive | Selecting `linux/amd64` verifies the manifest, config, and layer byte lengths and SHA-256 digests. |
| Altered layer | Changing one byte in a copy keeps the archive size and layer header unchanged. Verification fails on the layer digest. |
| Wrong platform | The ARM64 archive verifies when requested as `linux/arm64`. A `linux/amd64` request for that same archive is rejected. |

## How it works

The [seed](seed.json) fixes the imaginary layer contents and the expected
manifest and layer digests. The replay creates two single-platform OCI
layouts, each with one uncompressed tar layer. It reads regular archive
entries into memory without extracting files, follows SHA-256 descriptors
from the selected manifest, and checks that the config agrees with the
requested platform and uncompressed layer digest.

The replay uses only temporary archives it generates and prints case
results. No image is imported or run.

See the OCI
[image layout](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-layout.md),
[index](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-index.md), and
[descriptor](https://github.com/opencontainers/image-spec/blob/v1.1.1/descriptor.md)
specifications for the archive structures.
