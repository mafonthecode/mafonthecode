"""Render a "Coding Habits" card from the last 12 months of your commits (all repos).

Env: GH_TOKEN (user token so private repos count), OUT, TZ_NAME
"""
import datetime as dt
import json
import os
import statistics
import time
import urllib.error
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

TOKEN = os.environ["GH_TOKEN"]
OUT = os.environ.get("OUT", "profile/habits.svg")
TZ = ZoneInfo(os.environ.get("TZ_NAME", "Europe/Berlin"))
SINCE = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")


def gql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    if "errors" in body and not body.get("data"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


uid = gql("query { viewer { id } }")["viewer"]["id"]

REPO_LIST = """
query {
  viewer {
    contributionsCollection {
      commitContributionsByRepository(maxRepositories: 100) {
        repository { owner { login } name }
      }
    }
  }
}
"""

HISTORY = """
query($owner: String!, $name: String!, $uid: ID!, $since: GitTimestamp!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { target { ... on Commit {
      history(first: 100, after: $cursor, since: $since, author: {id: $uid}) {
        pageInfo { hasNextPage endCursor }
        nodes { authoredDate additions deletions }
      }
    } } }
  }
}
"""

repos = [
    (c["repository"]["owner"]["login"], c["repository"]["name"])
    for c in gql(REPO_LIST)["viewer"]["contributionsCollection"]["commitContributionsByRepository"]
]
commits = []
for owner, name in repos:
    cursor = None
    while True:
        data = gql(HISTORY, {"owner": owner, "name": name, "uid": uid, "since": SINCE, "cursor": cursor})
        ref = (data.get("repository") or {}).get("defaultBranchRef")
        hist = ref and ref.get("target", {}).get("history")
        if not hist:
            break
        commits += hist["nodes"]
        if not hist["pageInfo"]["hasNextPage"]:
            break
        cursor = hist["pageInfo"]["endCursor"]

if not commits:
    raise SystemExit("No commits found")

times = [dt.datetime.fromisoformat(c["authoredDate"].replace("Z", "+00:00")).astimezone(TZ) for c in commits]
n = len(times)
hours = Counter(t.hour for t in times)
wdays = Counter(t.weekday() for t in times)  # Mon=0
sizes = [c["additions"] + c["deletions"] for c in commits]
added = sum(c["additions"] for c in commits)
removed = sum(c["deletions"] for c in commits)


def human(v):
    return f"{v / 1e6:.1f}M" if v >= 1e6 else f"{v / 1e3:.0f}k" if v >= 1e3 else str(v)

PERIODS = [
    ("Morning", "06–12", range(6, 12), "🌅"),
    ("Afternoon", "12–18", range(12, 18), "☀️"),
    ("Evening", "18–24", range(18, 24), "🌆"),
    ("Night", "00–06", range(0, 6), "🌙"),
]
pc = [(name, span, sum(hours[h] for h in rng) / n * 100, emo) for name, span, rng, emo in PERIODS]
top_period = max(pc, key=lambda p: p[2])
PERSONA = {
    "Morning": ("🐦", "Early bird", "most commits land before noon"),
    "Afternoon": ("☕", "Daytime coder", "peak focus in the afternoon"),
    "Evening": ("🌆", "Evening hacker", "most code ships after work"),
    "Night": ("🦉", "Night owl", "best ideas come after midnight"),
}[top_period[0]]

peak_hour = max(hours, key=hours.get)
weekend = (wdays[5] + wdays[6]) / n * 100
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
top_wd = max(wdays, key=wdays.get)
median_size = statistics.median(sizes)
size_label = (
    "tiny, frequent commits" if median_size < 20 else
    "focused commits" if median_size < 120 else
    "big-bang commits"
)

# ---------- render ----------
BG, CARD = "#1a1b27", "#1f2335"
TITLE, TEXT, MUTED, ACCENT = "#70a5fd", "#c0caf5", "#7a88b8", "#38bdae"
BAR_BG, BAR, BAR_TOP = "#2a2f45", "#7aa2f7", "#f7768e"
W, H = 900, 250

period_rows = []
for i, (name, span, pct, emo) in enumerate(pc):
    y = 92 + i * 34
    bw = 230 * pct / 100
    col = BAR_TOP if name == top_period[0] else BAR
    period_rows.append(
        f'<text x="25" y="{y + 10}" class="text">{emo} {name}</text>'
        f'<text x="128" y="{y + 10}" class="small">{span}</text>'
        f'<rect x="170" y="{y}" width="230" height="12" rx="6" fill="{BAR_BG}"/>'
        f'<rect x="170" y="{y}" width="{max(bw, 3):.1f}" height="12" rx="6" fill="{col}"/>'
        f'<text x="410" y="{y + 10}" class="pct">{pct:.0f}%</text>'
    )

# 24h histogram
hmax = max(hours.values())
hist = []
for h in range(24):
    v = hours[h]
    bh = 3 + v / hmax * 70
    x = 480 + h * 16.5
    col = BAR_TOP if h == peak_hour else BAR
    hist.append(f'<g><title>{h:02d}:00 – {v} commits</title><rect x="{x:.1f}" y="{168 - bh:.1f}" width="11" height="{bh:.1f}" rx="2" fill="{col}"/></g>')
    if h % 6 == 0:
        hist.append(f'<text x="{x + 5.5:.1f}" y="182" class="tiny" text-anchor="middle">{h:02d}h</text>')

facts = [
    (f"{peak_hour:02d}:00", "peak hour"),
    (WD[top_wd], "favourite day"),
    (f"{weekend:.0f}%", "on weekends"),
    (f"{median_size:.0f}", "lines per commit"),
]
fact_svg = []
for i, (val, label) in enumerate(facts):
    x = 480 + i * 100
    fact_svg.append(f'<text x="{x}" y="214" class="value">{val}</text><text x="{x}" y="230" class="small">{label}</text>')

svg = f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="t">
<title id="t">Coding habits: {PERSONA[1]}, {top_period[2]:.0f}% of commits in the {top_period[0].lower()}</title>
<style>
text {{ font-family: 'Segoe UI', Ubuntu, -apple-system, Sans-Serif; }}
.header {{ font-weight: 600; font-size: 18px; fill: {TITLE}; }}
.persona {{ font-weight: 700; font-size: 15px; fill: {TEXT}; }}
.text {{ font-size: 12px; fill: {TEXT}; }}
.pct {{ font-size: 12px; fill: {TEXT}; font-weight: 600; }}
.label {{ font-size: 11px; fill: {ACCENT}; font-weight: 600; letter-spacing: .3px; }}
.value {{ font-size: 16px; fill: {TEXT}; font-weight: 700; }}
.small {{ font-size: 10px; fill: {MUTED}; }}
.tiny {{ font-size: 9px; fill: {MUTED}; }}
</style>
<rect x="0.5" y="0.5" rx="6" width="{W - 1}" height="{H - 1}" fill="{BG}"/>
<text x="25" y="35" class="header">Coding Habits</text>
<text x="25" y="62" class="persona">{PERSONA[0]} {PERSONA[1]}</text>
<text x="25" y="77" class="small">{PERSONA[2]} · {n:,} commits · +{human(added)} / −{human(removed)} lines in the last 12 months</text>
{''.join(period_rows)}
<rect x="460" y="20" width="420" height="215" rx="6" fill="{CARD}"/>
<text x="480" y="44" class="label">Commits by hour ({TZ.key})</text>
{''.join(hist)}
{''.join(fact_svg)}
</svg>
"""

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w") as f:
    f.write(svg)
print(f"commits={n} persona={PERSONA[1]} periods={[(p[0], round(p[2])) for p in pc]} peak={peak_hour} weekend={weekend:.0f}% median={median_size}")
