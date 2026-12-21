"""Verify the visible fictional board in an installed Chromium browser."""

import json
from pathlib import Path
from runpy import run_path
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
    ['first', '1', 'Imported two work items', 'Planned'],
    ['repeat', '1', 'Revision already imported', 'Planned'],
    ['outdated', '2', 'Stale revision rejected', 'Done'],
  ];
  function expect(condition, message) {
    if (!condition) throw new Error(message);
  }
  function visible(panel, selector) {
    const node = panel.querySelector(selector);
    expect(node && node.getClientRects().length > 0, selector + ' is missing or hidden');
    return node;
  }
  try {
    expect(document.querySelector('.snapshot:not([hidden])').id === 'first', 'wrong starting panel');
    const visited = [];
    for (const [id, revision, decision, column] of cases) {
      document.querySelector('button[aria-controls="' + id + '"]').click();
      const panel = document.getElementById(id);
      expect(!panel.hidden && document.querySelectorAll('.snapshot:not([hidden])').length === 1, 'extra or hidden board');
      expect(document.querySelectorAll('button[aria-pressed="true"]').length === 1, 'extra selected control');
      expect(document.querySelector('button[aria-pressed="true"]').getAttribute('aria-controls') === id, 'wrong selected control');
      expect(visible(panel, 'h2').textContent === 'Dune Field Study', 'wrong program');
      expect(visible(panel, '.revision').textContent === revision, 'wrong board revision');
      expect(visible(panel, '.incoming').textContent === '1', 'wrong incoming revision');
      expect(visible(panel, '.decision').textContent === decision, 'wrong import outcome');
      expect(panel.querySelectorAll('[data-card-id]').length === 2, 'unexpected card count');
      const draft = visible(panel, '[aria-label="' + column + '"] [data-card-id="1"]');
      const roster = visible(panel, '[aria-label="In progress"] [data-card-id="2"]');
      expect(draft.textContent === 'Draft field guide' && roster.textContent === 'Review sample roster',
             'card IDs, names, or columns changed');
      const emptyColumn = column === 'Planned' ? 'Done' : 'Planned';
      expect(visible(panel, '[aria-label="' + emptyColumn + '"] .empty').textContent === 'No cards',
             'unexpected card in the empty column');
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


def main():
    runner = run_path(str(HERE.parent / "compute-pool-dashboard-replay" / "browser_check.py"))
    browser = runner["browser_binary"]()
    board = subprocess.check_output(
        [sys.executable, "-I", "-B", str(HERE / "replay.py"), "--board"], text=True, encoding="utf-8"
    )
    # Chromium's process singleton needs a short temporary socket path.
    with TemporaryDirectory(prefix="program-chrome-", dir="/tmp") as directory:
        scratch = Path(directory)
        page = scratch / "board-check.html"
        page.write_text(board.replace("</body>", CHECK + "</body>"), encoding="utf-8")
        views = [runner["check_viewport"](browser, scratch, page, width) for width in (1280, 640)]
    if scratch.exists():
        raise SystemExit("FAIL: browser scratch directory remains")
    version = subprocess.check_output([browser, "--version"], text=True, encoding="utf-8").strip()
    print(json.dumps({"result": "PASS", "browser": version, "views": views, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
