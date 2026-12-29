# Daily Cockpit refresh replay

Review due tasks, open incidents, and held workers in a read-only dashboard.
The replay keeps the time and value of each last verified count when its
fictional feed drops out.

![OUTLANDS Daily Cockpit at 08:10 UTC showing zero current tasks, zero stale incidents last verified at 08:05 UTC, and one current held worker](../../assets/daily-cockpit-0810.jpg)

*Branded capture of the fictional 08:10 UTC partial refresh. The incident
count retains its 08:05 UTC observation time while tasks and workers show
current counts.*

## Run offline

On Linux with Python 3.10 or later, generate the self-contained cockpit from
the Blueprint root and open the printed HTML file in Chromium.

~~~sh
cockpit_path="$(mktemp --suffix=.html)"
python3 -I -B examples/daily-cockpit-replay/render.py > "$cockpit_path"
printf '%s\n' "$cockpit_path"
~~~

Inspect the initial view and click **Refresh snapshot** twice. The
[fixture](seed.json) freezes the counts and timestamps in UTC.

| Case | Due tasks | Open incidents | Held workers |
| --- | --- | --- | --- |
| Initial load, 08:00 | 2 current | 1 current | 1 current |
| Complete refresh, 08:05 | 1 current | 0 current | 2 current |
| Partial refresh, 08:10 | 0 current | 0 stale, last verified at 08:05 | 1 current |

Keep the same page open across refreshes. Reloading restarts the replay.
The refresh button disables after the final snapshot.

## Verify in Chromium

With Node.js and Playwright Core already available on the module path and
its Chromium headless browser cached locally, run the browser check from the
Blueprint root. It opens the file, clicks through both refreshes, and checks
each count and last verified time at desktop and narrow widths.

~~~sh
node examples/daily-cockpit-replay/browser_check.cjs "$cockpit_path"
~~~

The page bundles the fictional snapshots and its script. A present metric
updates its count and last verified time, including a measured zero. An
omitted metric keeps its previous count and time with a **Stale** label.
Without a previous observation it is **Unavailable**. The replay keeps state
in the open page and makes no network requests.
