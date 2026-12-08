# macOS v1 rehearsal for native Ollama and Open WebUI

This is an Apple Silicon test kit. It uses native Ollama, one Open WebUI
container in Docker Desktop, and fresh staging data. All three Mac gates in
the [fixture](inference.example.json) are recorded as unrun.

## 1. Prepare isolated staging

Use an approved Apple Silicon Mac with Git, Python 3, Docker Desktop with
Compose, and native Ollama. Choose a reviewed local Ollama model and a local
embedding model for the RAG portion. Run the commands from this directory.
Confirm the active Docker context is your local Docker Desktop context.

~~~sh
test "$(uname -s):$(uname -m)" = Darwin:arm64
docker context show
python3 -I -B check_example.py
sh -n scripts/serve-ollama.sh
docker ps -aq --filter 'label=com.docker.compose.project=outlands-macos-devops'
docker volume ls --format '{{.Name}}' | grep -Fx outlands-macos-devops_open-webui-data
lsof -nP -iTCP:3100 -sTCP:LISTEN
~~~

The final three checks should have no matches. Use an unused project, named
volume, and WebUI port. In a separate terminal in this directory, run
**sh scripts/serve-ollama.sh** to start the native Ollama staging process.
If you reuse an existing Ollama listener, independently verify that it binds
only to loopback and has cloud features disabled. Stop the rehearsal if Docker
Desktop cannot reach that listener through host.docker.internal.

In your main terminal define the Compose command, verify the effective image
matches the exact ARM64 pin, and start the fresh staging project.

~~~sh
mac_compose() {
  docker compose --project-name outlands-macos-devops \
    --env-file .env.example -f compose.yaml "$@"
}

mac_compose config --quiet &&
  test "$(mac_compose config --images)" = "$(cut -d= -f2- .env.example)" &&
  mac_compose up -d --wait
mac_compose port open-webui 8080
mac_compose exec -T open-webui curl -q --noproxy '*' \
  -fsS --max-time 5 -o /dev/null -w '%{http_code}\n' \
  http://host.docker.internal:11434/api/version
~~~

Expect the WebUI port to be 127.0.0.1:3100 and Ollama to return HTTP 200. The
image pin identifies the upstream Linux ARM64 manifest for v0.13.5.

Save your evidence in a private folder outside the checkout. The following
commands create a fresh owner-only evidence directory and print its location.

~~~sh
umask 077
EVIDENCE="$(mktemp -d "$HOME/outlands-mac-evidence.XXXXXXXX")"
printf '%s\n' "$EVIDENCE"
~~~

## 2. Gate 1 — Fresh first admin and signed-out denial

1. Open http://127.0.0.1:3100 in a fresh browser profile with the supplied
   signup-disabled template. Use the first-admin setup with throwaway local
   credentials. Sign out, sign back in, and record both outcomes. If first-admin
   setup is blocked on the fresh volume, record the failure.
2. In a separate signed-out session, request http://127.0.0.1:3100/api/models.
   Record the Network panel status. Expect HTTP 401 or 403.
3. Verify the signing key survives a restart of just this staging container.
   Save the boolean match only. Keep the key and comparison values private.
   After the restart, confirm that signup is still disabled in the Admin
   settings and repeat the signed-out request.

~~~sh
set +x
key_hash() {
  mac_compose exec -T open-webui \
    sha256sum /app/backend/data/.webui_secret_key | awk '{print $1}'
}
before="$(key_hash)"
mac_compose restart open-webui
~~~

Wait for http://127.0.0.1:3100/health to return HTTP 200, then run:

~~~sh
after="$(key_hash)"
if [ "${#before}" -eq 64 ] && [ "$before" = "$after" ]; then
  printf '%s\n' 'signing_key_match=true' > "$EVIDENCE/key-check.txt"
else
  printf '%s\n' 'signing_key_match=false' > "$EVIDENCE/key-check.txt"
fi
unset before after
~~~

The supplemental API probe is
**python3 -I -B check_example.py --live**.

## 3. Gate 2 — Fictional answer in the browser

Start a new WebUI chat with the local model. Paste the top-level **prompt**
from [the fixture](inference.example.json). Save the fictional answer. The
parsed response must be a JSON object with one field, **sum**, with integer
value **15**.

## 4. Gate 3 — RAG control and task creation

Use [the fictional RAG fixture](inference.example.json) and run the
no-attachment control first. Run the attachment case in a second, fresh chat.
Use the same local model and settings in both chats, turn Builtin Tools off
for each, and avoid shared knowledge collections and earlier chat context.

| Chat | Setup | Expected answer |
| --- | --- | --- |
| Control | Send the fixture's RAG prompt without a file. | {"code":"NOT_FOUND"} |
| Attachment | Create the named file with the fixture's exact attachment text. Attach it, confirm it has been ingested, and send the identical RAG prompt. | {"code":"TERN-4726"} |

Before submitting in either chat, open Developer Tools **Network**, enable
Preserve log, and filter for **chat/completions**. After the reply, open the
response to **POST /api/chat/completions**. Record the HTTP status and count
the distinct values in **task_ids**. Save only the count. Open WebUI can
register a normal completion task even with Builtin Tools off. Any returned
task ID fails the literal zero-task requirement. An empty active-task list
after the reply cannot establish zero creation, because completed tasks are
removed. Keep the gate unrun if task creation evidence is incomplete.

For automation evidence, use the [automation counter](scripts/automation-count.py)
only after verifying this is the fresh ARM64 staging project. It creates
count-only SQLite triggers in the disposable staging volume and counts
committed automation inserts and automation-run records. A later deletion
does not erase a counted insert. Keep the instrumentation outside other
WebUI databases.

~~~sh
automation_count() {
  mac_compose exec -T \
    -e OUTLANDS_MAC_GATE_COUNTER=outlands-macos-devops \
    open-webui python - "$1" < scripts/automation-count.py
}

automation_count arm > "$EVIDENCE/automation-arm.json"
automation_count read > "$EVIDENCE/rag-control-before.json"
# Open the fresh control chat, submit, and wait for its reply.
automation_count read > "$EVIDENCE/rag-control-after.json"

automation_count read > "$EVIDENCE/rag-attachment-before.json"
# Open the fresh attachment chat, attach the file, submit, and wait for its reply.
automation_count read > "$EVIDENCE/rag-attachment-after.json"
~~~

Subtract each before count from its corresponding after count. If the helper
fails, record automation activity as unverified. Record the time window,
Builtin Tools setting, attachment and ingestion status, fictional answer,
completion task count, new automations, and recorded runs for each chat.
Pass requires both expected answers and verified zero new tasks and
automations. Wrong answers or positive creation counts fail the gate.

## 5. Save evidence and stop staging

Record the tested Git commit, image digest, macOS and Docker versions, local
model, and each gate verdict. Keep only synthetic answers, counts, HTTP
statuses, and pass or fail notes in the shareable receipt. Keep credentials,
key material, browser exports, raw logs, database files, and volumes private.

~~~sh
mac_compose down
~~~

The stop command retains the staging volume. This kit uses the Blueprint's
[MIT license](../../LICENSE). The Open WebUI image, Ollama, and local models
are obtained separately under their respective terms.
