"""Draw assets/activity-graph.svg and assets/streak.svg (Tokyo Night).

Counts = GitHub contribution calendar + commits to cykler01/cykler-caelestia
(GitHub doesn't count those because the repo is a fork).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import Counter
from datetime import date, timedelta

USER = os.environ.get("GH_USER", "imnuclr")
EXTRA_REPOS = ["https://github.com/cykler01/cykler-caelestia"]
EXTRA_AUTHORS = ["charlieclarke-@outlook.com", "imnuclr"]
DAYS = 31

BG, BLUE, PURPLE, TEAL, GRID = "#1a1b27", "#70a5fd", "#bf91f3", "#38bdae", "#2a2d3e"
FONT = "Segoe UI, Ubuntu, sans-serif"


# ---------- data ----------

def gql(query):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    return json.load(urllib.request.urlopen(req))["data"]


def calendar():
    created = gql('{user(login:"%s"){createdAt}}' % USER)["user"]["createdAt"][:10]
    start, today = date.fromisoformat(created), date.today()
    counts = Counter()
    while start <= today:
        end = min(start + timedelta(days=364), today)
        q = ('{user(login:"%s"){contributionsCollection(from:"%sT00:00:00Z",to:"%sT23:59:59Z")'
             '{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}') % (USER, start, end)
        weeks = gql(q)["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        for w in weeks:
            for d in w["contributionDays"]:
                counts[d["date"]] += d["contributionCount"]
        start = end + timedelta(days=1)
    return counts, date.fromisoformat(created)


def extra_commits():
    counts = Counter()
    for url in EXTRA_REPOS:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "clone", "-q", "--bare", "--filter=blob:none", url, tmp], check=True)
            args = ["git", "-C", tmp, "log", "--all", "--format=%ad", "--date=short"]
            args += [f"--author={a}" for a in EXTRA_AUTHORS]
            out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
            counts.update(out.split())
    return counts


# ---------- activity graph ----------

def render_graph(days):
    W, H = 900, 320
    left, right, top, bottom = 60, 30, 60, 50
    pw, ph = W - left - right, H - top - bottom
    peak = max(max(c for _, c in days), 1)
    # log scale so one huge day doesn't flatten everything else
    nice = [0, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000]
    ymax = next(n for n in nice if n >= peak)
    f = lambda c: math.log10(1 + c) / math.log10(1 + ymax)

    pts = [(left + pw * i / (len(days) - 1), top + ph * (1 - f(c))) for i, (_, c) in enumerate(days)]
    base = top + ph
    # smooth Catmull-Rom curve, control points clamped so it never overshoots
    curve = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        lo, hi = min(p1[1], p2[1]), max(p1[1], p2[1])
        clamp = lambda y: max(lo, min(hi, y))
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, clamp(p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, clamp(p2[1] - (p3[1] - p1[1]) / 6))
        curve += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    area = f"{curve} L{left + pw},{base} L{left},{base} Z"

    ticks = []
    for n in nice:
        if n > ymax:
            break
        y = top + ph * (1 - f(n))
        if ticks and ticks[-1][1] - y < 24:
            if n != ymax:
                continue
            ticks.pop()
        ticks.append((n, y))

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
        f'<rect width="{W}" height="{H}" rx="6" fill="{BG}"/>',
        f'<text x="{W / 2}" y="34" text-anchor="middle" fill="{BLUE}" font-size="20" font-weight="600">imnuclr\'s Contribution Graph</text>',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{BLUE}" stop-opacity="0.35"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/>'
        "</linearGradient></defs>",
    ]
    for v, y in ticks:
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + pw}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" fill="{TEAL}" font-size="12">{v}</text>')
    for i, (day, _) in enumerate(days):
        if i % 2 == 0:
            out.append(f'<text x="{pts[i][0]:.1f}" y="{base + 20}" text-anchor="middle" fill="{TEAL}" font-size="11">{int(day[8:])}</text>')
    out.append(f'<text x="{W / 2}" y="{H - 8}" text-anchor="middle" fill="{TEAL}" font-size="12">Days</text>')
    out.append(f'<text x="16" y="{top + ph / 2}" text-anchor="middle" fill="{TEAL}" font-size="12" transform="rotate(-90 16 {top + ph / 2})">Contributions</text>')
    out.append(f'<path d="{area}" fill="url(#g)"/>')
    out.append(f'<path d="{curve}" fill="none" stroke="{BLUE}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
    out.append("</svg>")
    return "\n".join(out)


# ---------- streak card ----------

def fmt(d, with_year=False):
    s = f"{d.strftime('%b')} {d.day}"
    return f"{s}, {d.year}" if with_year else s


def span(a, b):
    yr = a.year != b.year or a.year != date.today().year
    return fmt(a, yr) if a == b else f"{fmt(a, yr)} - {fmt(b, yr)}"


def streaks(counts, first, today):
    longest, cur_len, cur_start = (0, first, first), 0, first
    d = first
    while d <= today:
        if counts.get(d.isoformat(), 0) > 0:
            if cur_len == 0:
                cur_start = d
            cur_len += 1
            if cur_len > longest[0]:
                longest = (cur_len, cur_start, d)
        elif d != today:  # today isn't over yet, so a 0 today doesn't break the streak
            cur_len = 0
        d += timedelta(days=1)
    end = today if counts.get(today.isoformat(), 0) else today - timedelta(days=1)
    return (cur_len, cur_start, end), longest


def render_streak(counts, first, today):
    total = sum(counts.values())
    (cl, cs, ce), (ll, ls, le) = streaks(counts, first, today)
    W, H = 495, 195
    col = lambda i: W * (2 * i + 1) / 6
    cur_dates = span(cs, ce) if cl else fmt(today)
    long_dates = span(ls, le) if ll else "-"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">
<rect width="{W}" height="{H}" rx="4.5" fill="{BG}"/>
<line x1="{W / 3}" y1="28" x2="{W / 3}" y2="170" stroke="{GRID}" stroke-width="1"/>
<line x1="{2 * W / 3}" y1="28" x2="{2 * W / 3}" y2="170" stroke="{GRID}" stroke-width="1"/>
<text x="{col(0)}" y="79" text-anchor="middle" fill="{BLUE}" font-size="28" font-weight="700">{total:,}</text>
<text x="{col(0)}" y="115" text-anchor="middle" fill="{BLUE}" font-size="14">Total Contributions</text>
<text x="{col(0)}" y="145" text-anchor="middle" fill="{TEAL}" font-size="12">{fmt(first, True)} - Present</text>
<circle cx="{col(1)}" cy="71" r="40" fill="none" stroke="{BLUE}" stroke-width="5"/>
<rect x="{col(1) - 14}" y="22" width="28" height="22" fill="{BG}"/>
<path transform="translate({col(1) - 8} 19)" fill="{BLUE}" d="M8 0C9 4 13 6 13 11a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-6 1-10zm0 9c-1 1-2 2-2 3a2 2 0 0 0 4 0c0-1-1-2-2-3z"/>
<text x="{col(1)}" y="81" text-anchor="middle" fill="{PURPLE}" font-size="28" font-weight="700">{cl}</text>
<text x="{col(1)}" y="140" text-anchor="middle" fill="{PURPLE}" font-size="14" font-weight="700">Current Streak</text>
<text x="{col(1)}" y="166" text-anchor="middle" fill="{TEAL}" font-size="12">{cur_dates}</text>
<text x="{col(2)}" y="79" text-anchor="middle" fill="{BLUE}" font-size="28" font-weight="700">{ll}</text>
<text x="{col(2)}" y="115" text-anchor="middle" fill="{BLUE}" font-size="14">Longest Streak</text>
<text x="{col(2)}" y="145" text-anchor="middle" fill="{TEAL}" font-size="12">{long_dates}</text>
</svg>'''


if __name__ == "__main__":
    today = date.today()
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        import random
        random.seed(1)
        first = date(2025, 12, 2)
        counts = Counter({(today - timedelta(days=i)).isoformat(): random.choice([0, 0, 1, 3, 7, 20, 80])
                          for i in range(120)})
    else:
        counts, first = calendar()
        counts.update(extra_commits())
    days = [(d.isoformat(), counts.get(d.isoformat(), 0))
            for d in (today - timedelta(days=i) for i in range(DAYS - 1, -1, -1))]
    os.makedirs("assets", exist_ok=True)
    with open("assets/activity-graph.svg", "w") as fh:
        fh.write(render_graph(days))
    with open("assets/streak.svg", "w") as fh:
        fh.write(render_streak(counts, first, today))
    print(f"total {sum(counts.values())}, last {DAYS} days: {[c for _, c in days]}")
