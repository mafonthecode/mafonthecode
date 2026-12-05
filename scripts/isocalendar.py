"""Render an isometric contribution calendar with stats (Tokyo Night theme).

Env: GH_TOKEN (user token so private contributions count), OUT
"""
import datetime as dt
import json
import math
import os
import urllib.request
from collections import Counter

TOKEN = os.environ["GH_TOKEN"]
OUT = os.environ.get("OUT", "profile/isocalendar.svg")

QUERY = """
query {
  viewer {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
  }
}
"""

req = urllib.request.Request(
    "https://api.github.com/graphql",
    data=json.dumps({"query": QUERY}).encode(),
    headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=60) as r:
    body = json.load(r)
if "errors" in body:
    raise SystemExit(f"GraphQL error: {body['errors']}")

cal = body["data"]["viewer"]["contributionsCollection"]["contributionCalendar"]
weeks = [w["contributionDays"] for w in cal["weeks"]]
days = [d for w in weeks for d in w]
total = cal["totalContributions"]

# ---------- stats ----------
counts = [d["contributionCount"] for d in days]
today = dt.date.fromisoformat(days[-1]["date"])

longest = cur = 0
longest_end = None
run = 0
for d in days:
    if d["contributionCount"] > 0:
        run += 1
        if run > longest:
            longest, longest_end = run, d["date"]
    else:
        run = 0
# current streak: allow today to be empty (day not over yet)
seq = days[:-1] if days[-1]["contributionCount"] == 0 else days
for d in reversed(seq):
    if d["contributionCount"] > 0:
        cur += 1
    else:
        break

best = max(days, key=lambda d: d["contributionCount"])
active_days = sum(1 for c in counts if c > 0)
avg = total / len(days)

WD = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
by_wd = Counter()
for d in days:
    by_wd[d["weekday"]] += d["contributionCount"]
top_wd = max(by_wd, key=by_wd.get)

by_month = Counter()
for d in days:
    by_month[d["date"][:7]] += d["contributionCount"]
months = sorted(by_month)[-12:]
top_month = max(months, key=lambda m: by_month[m])


def fmt_date(s):
    return dt.date.fromisoformat(s).strftime("%b %-d, %Y")


def month_name(m, short=True):
    return dt.date.fromisoformat(m + "-01").strftime("%b" if short else "%B %Y")


# ---------- theme ----------
BG, CARD, GRID = "#1a1b27", "#1f2335", "#24283b"
TITLE, TEXT, MUTED, ACCENT = "#70a5fd", "#c0caf5", "#7a88b8", "#38bdae"
LEVELS = ["#2a2f45", "#3d59a1", "#7aa2f7", "#bb9af7", "#f7768e"]  # 0..4

nz = sorted(c for c in counts if c > 0)


def level(c):
    if c == 0 or not nz:
        return 0
    q = [nz[int(len(nz) * p)] for p in (0.25, 0.5, 0.8)]
    return 1 if c <= q[0] else 2 if c <= q[1] else 3 if c <= q[2] else 4


def shade(hexc, f):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


# ---------- isometric calendar ----------
W, H = 900, 440
CELL = 9.2
COS, SIN = math.cos(math.radians(30)), math.sin(math.radians(30))
OX, OY = 60, 125
MAXH = 70
cmax = max(counts) or 1

cubes = []
for wi, week in enumerate(weeks):
    for d in week:
        di = d["weekday"]
        c = d["contributionCount"]
        h = 2 + (math.sqrt(c / cmax) * MAXH if c else 0)
        x = OX + (wi - di) * CELL * COS + 7 * CELL * COS
        y = OY + (wi + di) * CELL * SIN
        cubes.append((wi + di, x, y, h, LEVELS[level(c)], d))

parts = []
for _, x, y, h, col, d in sorted(cubes, key=lambda t: t[0]):
    a = CELL * COS
    b = CELL * SIN
    top = f"{x:.1f},{y - h:.1f} {x + a:.1f},{y - h + b:.1f} {x:.1f},{y - h + 2 * b:.1f} {x - a:.1f},{y - h + b:.1f}"
    left = f"{x - a:.1f},{y - h + b:.1f} {x:.1f},{y - h + 2 * b:.1f} {x:.1f},{y + 2 * b:.1f} {x - a:.1f},{y + b:.1f}"
    right = f"{x + a:.1f},{y - h + b:.1f} {x:.1f},{y - h + 2 * b:.1f} {x:.1f},{y + 2 * b:.1f} {x + a:.1f},{y + b:.1f}"
    tip = f"{fmt_date(d['date'])}: {d['contributionCount']} contributions"
    parts.append(
        f'<g><title>{tip}</title>'
        f'<polygon points="{left}" fill="{shade(col, 0.72)}"/>'
        f'<polygon points="{right}" fill="{shade(col, 0.55)}"/>'
        f'<polygon points="{top}" fill="{col}"/></g>'
    )

# legend under calendar
legend = ['<g transform="translate(25,412)"><text x="0" y="9" class="small">Less</text>']
for i, c in enumerate(LEVELS):
    legend.append(f'<rect x="{32 + i * 15}" y="0" width="11" height="11" rx="2" fill="{c}"/>')
legend.append(f'<text x="{32 + 5 * 15 + 4}" y="9" class="small">More</text></g>')

# ---------- stats panel ----------
PX = 590
stats = [
    ("Total", f"{total:,}", "contributions this year"),
    ("Current streak", f"{cur} day{'s' if cur != 1 else ''}", "keep it going" if cur else "start a new one"),
    ("Longest streak", f"{longest} days", f"ended {fmt_date(longest_end)}" if longest_end else ""),
    ("Best day", f"{best['contributionCount']}", fmt_date(best["date"])),
    ("Daily average", f"{avg:.1f}", f"{active_days} active days ({active_days / len(days) * 100:.0f}%)"),
    ("Most active", WD[top_wd], f"busiest month: {month_name(top_month, False)}"),
]
panel = []
for i, (label, val, sub) in enumerate(stats):
    col, row = i % 2, i // 2
    x, y = PX + col * 150, 70 + row * 62
    panel.append(
        f'<text x="{x}" y="{y}" class="label">{label}</text>'
        f'<text x="{x}" y="{y + 22}" class="value">{val}</text>'
        f'<text x="{x}" y="{y + 37}" class="small">{sub}</text>'
    )

# weekday bars
wd_max = max(by_wd.values()) or 1
wd = [f'<text x="{PX}" y="268" class="label">By weekday</text>']
for i in range(7):
    v = by_wd[i]
    bh = 4 + v / wd_max * 40
    x = PX + i * 19
    col = LEVELS[4] if i == top_wd else LEVELS[2]
    wd.append(
        f'<g><title>{WD[i]}: {v}</title><rect x="{x}" y="{322 - bh:.1f}" width="13" height="{bh:.1f}" rx="2" fill="{col}"/></g>'
        f'<text x="{x + 6.5}" y="336" class="tiny" text-anchor="middle">{WD[i][0]}</text>'
    )

# monthly bars
m_max = max(by_month[m] for m in months) or 1
mo = [f'<text x="{PX + 150}" y="268" class="label">Last 12 months</text>']
for i, m in enumerate(months):
    v = by_month[m]
    bh = 4 + math.sqrt(v / m_max) * 40
    x = PX + 150 + i * 10.5
    col = LEVELS[4] if m == top_month else LEVELS[1 if v < m_max * 0.4 else 2]
    mo.append(
        f'<g><title>{month_name(m, False)}: {v}</title><rect x="{x}" y="{322 - bh:.1f}" width="7" height="{bh:.1f}" rx="2" fill="{col}"/></g>'
    )
mo.append(f'<text x="{PX + 150}" y="336" class="tiny">{month_name(months[0])}</text>')
mo.append(f'<text x="{PX + 150 + 11 * 10.5 + 7}" y="336" class="tiny" text-anchor="end">{month_name(months[-1])}</text>')

period = f"{fmt_date(days[0]['date'])} – {fmt_date(days[-1]['date'])}"

svg = f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="t">
<title id="t">Contribution calendar: {total} contributions, longest streak {longest} days</title>
<style>
text {{ font-family: 'Segoe UI', Ubuntu, -apple-system, Sans-Serif; }}
.header {{ font-weight: 600; font-size: 18px; fill: {TITLE}; }}
.period {{ font-size: 11px; fill: {MUTED}; }}
.label {{ font-size: 11px; fill: {ACCENT}; font-weight: 600; letter-spacing: .3px; }}
.value {{ font-size: 19px; fill: {TEXT}; font-weight: 700; }}
.small {{ font-size: 10px; fill: {MUTED}; }}
.tiny {{ font-size: 9px; fill: {MUTED}; }}
</style>
<rect x="0.5" y="0.5" rx="6" width="{W - 1}" height="{H - 1}" fill="{BG}"/>
<text x="25" y="35" class="header">Contribution Calendar</text>
<text x="25" y="52" class="period">{period}</text>
<rect x="{PX - 20}" y="45" width="{W - PX - 5}" height="{H - 70}" rx="6" fill="{CARD}"/>
<g>{''.join(parts)}</g>
{''.join(legend)}
{''.join(panel)}
{''.join(wd)}
{''.join(mo)}
</svg>
"""

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w") as f:
    f.write(svg)
print(f"total={total} cur={cur} longest={longest} best={best['contributionCount']}@{best['date']} top_wd={WD[top_wd]} top_month={top_month}")
