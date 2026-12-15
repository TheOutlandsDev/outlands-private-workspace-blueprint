"""Render the verified fictional capacity decisions as a static HTML page."""
from html import escape


GIB = 1 << 30
REASONS = {
    "minimum_met": "The worker is ready and the target volume meets the job requirement.",
    "worker_draining": "New work is held during drain.",
    "target_headroom_unverified": "There is no verified reading for the target volume.",
    "below_minimum": "The measured space on the target volume is below the job requirement.",
}


def capacity(size):
    if size is None:
        return "Unverified"
    if size % GIB == 0:
        return f"{size // GIB:,} GiB"
    return f"{size:,} bytes"


def render(report):
    cards = []
    for row in report["cases"]:
        worker = escape(row["worker"])
        decision = escape(row["decision"])
        state = escape(row["worker_state"].capitalize())
        target = escape(row["target_filesystem"])
        lease = escape(row["existing_lease"] or "None")
        reason = REASONS[row["reason"]]
        cards.append(f"""<article aria-label="{worker}">
<h2>{worker}</h2>
<p class="decision {decision}">{decision.capitalize()}</p>
<p class="reason">{reason}</p>
<dl>
<div><dt>Worker state</dt><dd>{state}</dd></div>
<div><dt>Target volume</dt><dd>{target}</dd></div>
<div><dt>Measured free space</dt><dd>{capacity(row["available_bytes"])}</dd></div>
<div><dt>Existing lease</dt><dd>{lease}</dd></div>
</dl>
</article>""")
    cards_html = "\n".join(cards)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Resource Capacity</title>
<style>
:root {{ color-scheme: light; font: 16px/1.6 system-ui, sans-serif; color: #173342; background: #eef3f4 }}
body {{ margin: 0 }}
main {{ width: min(72rem, calc(100% - 2.5rem)); margin-inline: auto; padding: clamp(2rem, 6vw, 4.5rem) 0 }}
header {{ padding: 0 0 1.25rem 1.1rem; border-left: 3px solid #21636f; margin-bottom: 1.5rem }}
h1 {{ margin: 0; font-size: clamp(2rem, 5vw, 3.15rem); line-height: 1.1; letter-spacing: -.035em }}
header p {{ margin: .65rem 0 0; color: #385360 }}
.workers {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); gap: 1rem }}
article {{ min-width: 0; background: #fff; border: 1px solid #b9cad2; border-radius: .8rem; padding: 1.25rem }}
h2 {{ margin: 0; font-size: 1.15rem; overflow-wrap: anywhere }}
.decision {{ margin: .35rem 0 .2rem; font-weight: 750 }}
.eligible {{ color: #185c45 }} .hold {{ color: #804009 }}
.reason {{ margin: .2rem 0 1rem; color: #385360; min-height: 3.2em }}
dl {{ margin: 0 }}
dl div {{ display: flex; align-items: baseline; justify-content: space-between; gap: .7rem; padding: .55rem 0; border-top: 1px solid #d7e3e8 }}
dt {{ color: #385360 }}
dd {{ margin: 0; text-align: right; font-weight: 650; overflow-wrap: anywhere }}
</style>
</head>
<body>
<main>
<header><h1>Resource Capacity</h1>
<p>The fictional job requires <strong>{capacity(report["required_bytes"])}</strong> of free space on its target volume.</p>
</header>
<section class="workers" aria-label="Fictional workers">
{cards_html}
</section>
</main>
</body>
</html>"""
