# Offline Document & Template Workbench replay

Use the public Workbench CLI to preview a fictional document, build a DOCX
from the reviewed preview, and inspect the document's package and XML.

[![OUTLANDS Document & Template Workbench showing verified fictional DOCX content and a refused build](../../assets/document-template-workbench-branded.jpg)](../../assets/document-template-workbench-branded.jpg)

*The evidence view shows content read from the generated DOCX. Two fictional
items total 7, all eight OOXML parts verify, and a wrong preview hash leaves
the saved DOCX and SQLite ledger unchanged.*

| Seeded case | Expected result |
| --- | --- |
| Preview | Include Summary and Requested items, omit Review notes, and show two item rows with total quantity 7. |
| Reviewed build | Create one DOCX pinned to the reviewed preview. Verify its SHA-256, all eight OOXML parts, section text, item cells, and total. |
| Wrong preview hash | Exit 2 with `PREVIEW_NOT_REGISTERED_OR_PIN_MISMATCH`. The existing DOCX and SQLite ledger stay unchanged, and no new build appears. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the required files from the public [MIT Workbench
source][source]. The replay checks all 16 file lengths and SHA-256 hashes before
and after execution.

```sh
workbench_dir="$(mktemp -d)"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/document-template-workbench'
for file in LICENSE workbench.py examples/template-request.json examples/template.json examples/values.json \
  documents/__init__.py documents/application.py documents/artifacts.py documents/contracts.py \
  documents/journal.py documents/model.py documents/ooxml.py documents/runtime.py documents/schema.sql \
  documents/vendor/__init__.py documents/vendor/store_io.py; do
  mkdir -p "$(dirname "$workbench_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use writable temporary storage outside Git. The command creates a separate
network namespace.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/document-template-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks that the fixture hashes stay
unchanged and removes the generated DOCX and disposable SQLite workspace on
exit. The prepared public files stay in `workbench_dir`. The DOCX checks cover
package structure and content. Visual layout requires a separate viewer check.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/document-template-workbench
