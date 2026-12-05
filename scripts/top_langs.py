"""Render a "Most Used Languages" SVG across ALL owned repos (public + private).

Env: GH_TOKEN (needs repo scope for private repos), GH_USER, OUT, HIDE, COUNT
"""
import json
import os
import urllib.request
from collections import Counter
from html import escape

TOKEN = os.environ["GH_TOKEN"]
OUT = os.environ.get("OUT", "profile/top-langs.svg")
HIDE = {h.strip().lower() for h in os.environ.get("HIDE", "").split(",") if h.strip()}
COUNT = int(os.environ.get("COUNT", "8"))

QUERY = """
query($cursor: String) {
  viewer {
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false) {
      pageInfo { hasNextPage endCursor }
      nodes { languages(first: 20) { edges { size node { name color } } } }
    }
  }
}
"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["viewer"]["repositories"]


sizes, colors, cursor = Counter(), {}, None
while True:
    page = gql({"cursor": cursor})
    for repo in page["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name.lower() in HIDE:
                continue
            sizes[name] += e["size"]
            colors[name] = e["node"]["color"] or "#858585"
    if not page["pageInfo"]["hasNextPage"]:
        break
    cursor = page["pageInfo"]["endCursor"]

if not sizes:
    raise SystemExit("No language data found")

top = sizes.most_common(COUNT)
total = sum(s for _, s in top)
langs = [(n, s / total * 100, colors[n]) for n, s in top]

# Tokyo Night compact layout, same look as github-readme-stats
W, PAD, BAR_W = 300, 25, 250
rows = (len(langs) + 1) // 2
H = 90 + rows * 25

bar, x = [], 0.0
for n, pct, c in langs:
    w = BAR_W * pct / 100
    bar.append(f'<rect x="{x:.2f}" y="0" width="{w:.2f}" height="8" fill="{c}"/>')
    x += w

items = []
for i, (n, pct, c) in enumerate(langs):
    col, row = i % 2, i // 2
    tx, ty = col * 150, row * 25
    items.append(
        f'<g transform="translate({tx},{ty})">'
        f'<circle cx="5" cy="6" r="5" fill="{c}"/>'
        f'<text x="15" y="10" class="lang">{escape(n)} {pct:.2f}%</text></g>'
    )

svg = f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="t">
<title id="t">Most Used Languages</title>
<style>
.header {{ font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
.lang {{ font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #38bdae; }}
</style>
<rect x="0.5" y="0.5" rx="4.5" width="{W - 1}" height="{H - 1}" fill="#1a1b27"/>
<text x="{PAD}" y="35" class="header">Most Used Languages</text>
<svg x="{PAD}" y="55" width="{BAR_W}" height="8"><mask id="m"><rect width="{BAR_W}" height="8" rx="5" fill="white"/></mask><g mask="url(#m)">{''.join(bar)}</g></svg>
<g transform="translate({PAD},80)">{''.join(items)}</g>
</svg>
"""

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w") as f:
    f.write(svg)
print("\n".join(f"{n}: {p:.2f}%" for n, p, _ in langs))
