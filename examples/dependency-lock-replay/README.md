# Dependency Lock Tools replay

Turn a fictional pip installation report into a deterministic, hash-pinned
requirements file. The replay uses only Python 3's standard library.

From the Blueprint root:

~~~sh
python3 -I -B examples/dependency-lock-replay/replay.py
~~~

The [fixture](seed.json) freezes each report and its expected result.

| Case | Expected result |
| --- | --- |
| Complete report | Writes exactly two sorted, normalized pins with SHA-256 hashes. The replay compares the complete file, including its final newline. |
| Missing SHA-256 | Blocks with `MISSING_SHA256`. The first entry is valid, so checking that no file exists also catches partial output. |
| Conflicting versions | Blocks with `VERSION_CONFLICT` when two spellings of the same project resolve to different versions. No file is created. |

The converter reads each package's name, version, and archive SHA-256,
normalizes the project name, and validates every entry before opening the
output file. Identical pins collapse into one line. Two different hashes for the
same project and version cause a refusal. All case files live in a temporary
directory that is removed after the replay.

The example covers one resolved report, index-selected archives, and plain
numeric release versions. The URLs and artifact hashes are fictional. It
neither resolves dependencies nor downloads, installs, or verifies a wheel.
Keep real reports private because their download URLs and metadata can contain
private package names, registry locations, and credentials.

References: [pip installation report](https://pip.pypa.io/en/stable/reference/installation-report/),
[PyPA name normalization](https://packaging.python.org/en/latest/specifications/name-normalization/),
and [pip hash-checking mode](https://pip.pypa.io/en/stable/topics/secure-installs/#hash-checking-mode).
