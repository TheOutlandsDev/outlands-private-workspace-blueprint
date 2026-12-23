# Hash Journal replay

Create and verify a two-event journal for a fictional publication review. The
replay checks the generated files against separately prepared fixture heads,
record counts, and SHA-256 hashes.

| Seeded case | Expected result |
| --- | --- |
| Complete journal | Create and append succeed, and anchored verification returns `VALID_HEAD_MATCHED` with two records. The first file stays byte-for-byte unchanged. |
| Edited event | One event changes in a separate copy. Verification exits 2 with `HASH_MISMATCH`. |
| Missing final event | The complete first record passes unanchored verification. The original two-record head yields `EXPECTED_HEAD_MISMATCH`, and the count alone yields `EXPECTED_COUNT_MISMATCH`. |

The journal stores event text in clear text. Keep actual journals, event text,
and trusted heads and counts in private storage. These checks demonstrate
consistency and agreement with separately retained anchors.

## Prepare the pinned source and SDK

Use Linux x86-64 with Python 3.12 or newer, `curl`, and `unshare`. Download the
[pinned MIT Hash Journal 0.2.0 source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/9be1626e9c50fbbdfcf1c6e1176b082a6e37294e/tools/hash-journal)
and the [Microsoft .NET SDK 10.0.404](https://dotnet.microsoft.com/en-us/download/dotnet/10.0)
before going offline. The replay checks each source file's size and SHA-256.

```sh
work="$(mktemp -d)"
mkdir "$work/source" "$work/sdk" || exit 1
source_url='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/9be1626e9c50fbbdfcf1c6e1176b082a6e37294e/tools/hash-journal'
for file in Cli.cs Core.cs Program.cs HashJournal.csproj NuGet.Config LICENSE THIRD-PARTY-NOTICES.txt; do
  curl -q --fail --silent --show-error --location \
    --output "$work/source/$file" "$source_url/$file" || exit 1
done
archive="$work/dotnet-sdk.tar.gz"
curl -q --fail --silent --show-error --location --output "$archive" \
  'https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.404/dotnet-sdk-10.0.404-linux-x64.tar.gz' || exit 1
sdk_pin='577d0eb17fec33d029104c5c63a1ab0accc3e28776274abef2218dbac5af18d2109b5406d26b31d76f5c245215e3ba0926a94c20246c672c41847c9e1eb1dc50'
printf '%s  %s\n' "$sdk_pin" "$archive" | sha512sum -c - || exit 1
tar --extract --file "$archive" --directory "$work/sdk" --no-same-owner || exit 1
```

## Build and replay offline

Use the same shell and start in the Blueprint root. The fresh Linux network
namespace has only a loopback interface. The replay checks the SDK version,
restores from the SDK reference packs with NuGet feeds cleared, and builds
with artifacts and SDK process state in a disposable directory.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/hash-journal-replay/replay.py \
  --source-dir "$work/source" --dotnet "$work/sdk/dotnet"
```

Expect `"result": "PASS"` from the replay. The staged source, fixtures, and
created journal versions are checked for changes. The replay removes the
build and journal scratch directory. The downloaded source and SDK remain
in `work`.
