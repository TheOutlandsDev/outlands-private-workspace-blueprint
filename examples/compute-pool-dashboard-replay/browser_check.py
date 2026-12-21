"""Generate the fictional dashboard and verify its rendered states in Chromium."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
CHECK = """
<script>
(() => {
  const output = document.createElement('pre');
  output.id = 'browser-check';
  document.body.append(output);
  const cases = [
    ['pending', 'alder-dispatch-job', 'Awaiting acknowledgment', 'birch-dispatch-job', ''],
    ['timeout', 'alder-dispatch-job', 'Acceptance unknown · lease held', 'birch-dispatch-job', ''],
    ['reassigned', 'birch-dispatch-job', 'Awaiting acknowledgment', '', 'alder-dispatch-job'],
  ];
  function expect(condition, message) {
    if (!condition) throw new Error(message);
  }
  function texts(panel, selector) {
    return [...panel.querySelectorAll(selector)].map(node => {
      expect(node.getClientRects().length > 0, selector + ' is hidden');
      return node.textContent.trim();
    }).join(',');
  }
  try {
    expect(document.querySelector('.snapshot:not([hidden])').id === 'pending', 'wrong initial panel');
    const visited = [];
    for (const [id, job, status, queued, done] of cases) {
      document.querySelector('button[aria-controls="' + id + '"]').click();
      const panel = document.getElementById(id);
      expect(!panel.hidden && panel.getClientRects().length > 0, id + ' is hidden');
      expect(document.querySelectorAll('.snapshot:not([hidden])').length === 1, 'extra visible snapshot');
      expect(document.querySelectorAll('button[aria-pressed="true"]').length === 1, 'extra selected control');
      expect(document.querySelector('button[aria-pressed="true"]').getAttribute('aria-controls') === id,
             'selected control does not match visible snapshot');
      expect(texts(panel, 'h2') === 'Clover Press', 'wrong worker');
      expect(texts(panel, '.available') === '0', 'wrong available slot count');
      expect(texts(panel, '.active-job') === job, 'wrong active job');
      expect(texts(panel, '.lease') === 'lease-' + job, 'wrong active lease');
      expect(texts(panel, '.ack') === status, 'wrong acknowledgment label');
      expect(texts(panel, '.queued-job') === queued, 'wrong queue');
      expect(texts(panel, '.completed-job') === done, 'wrong completion history');
      if (!queued) expect(texts(panel, '[aria-label="Queued jobs"] .empty') === 'Queue empty', 'missing empty queue');
      if (!done) expect(texts(panel, '[aria-label="Completion history"] .empty') === 'No completed jobs',
                        'missing empty completion history');
      expect(document.documentElement.scrollWidth <= window.innerWidth, 'horizontal overflow');
      visited.push(id);
    }
    const resources = performance.getEntriesByType('resource');
    expect(resources.length === 0, 'unexpected resource requests');
    output.textContent = JSON.stringify({result: 'PASS', cases: visited, viewport: window.innerWidth,
                                         external_requests: resources.length});
  } catch (error) {
    output.textContent = JSON.stringify({result: 'FAIL', message: error.message});
  }
})();
</script>
"""


def browser_binary():
    requested = os.environ.get("COMPUTE_POOL_CHROMIUM")
    if requested:
        return requested
    for name in ("chromium", "chromium-browser", "google-chrome"):
        if executable := shutil.which(name):
            return executable
    raise SystemExit("FAIL: Chromium or Chrome was not found")


def check_viewport(browser, scratch, page, width):
    flags = [
        "--headless", "--disable-gpu", "--disable-background-networking", "--no-proxy-server",
        "--disable-dev-shm-usage", "--no-first-run", f"--window-size={width},820",
        f"--user-data-dir={scratch / f'profile-{width}'}", "--dump-dom",
    ]
    if os.geteuid() == 0:
        flags.append("--no-sandbox")
    run = subprocess.run([browser, *flags, page.as_uri()], capture_output=True, check=True,
                         text=True, encoding="utf-8", timeout=30,
                         env={**os.environ, "TMPDIR": str(scratch)})
    marker = re.search(r'<pre id="browser-check">([^<]*)</pre>', run.stdout)
    if marker is None:
        raise SystemExit("FAIL: Chromium did not produce a dashboard result")
    result = json.loads(marker[1])
    if result["result"] != "PASS":
        raise SystemExit(f"FAIL: {result['message']}")
    if result["viewport"] != width:
        raise SystemExit(f"FAIL: expected viewport {width}, observed {result['viewport']}")
    return result


def main():
    browser = browser_binary()
    dashboard = subprocess.check_output([sys.executable, "-I", "-B", str(HERE / "replay.py"), "--dashboard"],
                                        text=True, encoding="utf-8")
    # Chromium's process singleton uses a Unix socket under TMPDIR.
    with TemporaryDirectory(prefix="pool-chrome-", dir="/tmp") as directory:
        scratch = Path(directory)
        page = scratch / "dashboard-check.html"
        page.write_text(dashboard.replace("</body>", CHECK + "</body>"), encoding="utf-8")
        results = [check_viewport(browser, scratch, page, width) for width in (1280, 640)]
    if scratch.exists():
        raise SystemExit("FAIL: browser scratch directory remains")
    version = subprocess.check_output([browser, "--version"], text=True, encoding="utf-8").strip()
    print(json.dumps({"result": "PASS", "browser": version, "views": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
