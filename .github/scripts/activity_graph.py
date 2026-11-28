"""Draw activity-graph.svg and streak.svg in a GitHub-style theme (follows light/dark mode).

Counts = GitHub contribution calendar + commits to cykler01/cykler-caelestia
(GitHub doesn't count those because the repo is a fork).
"""
import json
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

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
# GitHub colours, light first, dark overrides via media query
STYLE = """<style>
.bg{fill:#ffffff;stroke:#d0d7de}
.t{fill:#1f2328}.m{fill:#59636e}.g{stroke:#eaeef2}
.bar{fill:#2da44e}.bar0{fill:#ebedf0}.acc{fill:#2da44e}.ring{stroke:#2da44e}.div{stroke:#d0d7de}
@media (prefers-color-scheme:dark){
.bg{fill:#0d1117;stroke:#30363d}
.t{fill:#e6edf3}.m{fill:#9198a1}.g{stroke:#21262d}
.bar{fill:#39d353}.bar0{fill:#161b22}.acc{fill:#39d353}.ring{stroke:#39d353}.div{stroke:#30363d}
}
</style>"""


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

def axis(values):
    """Linear scale with round ticks that ignores one-off spikes (those bars get clipped and labelled)."""
    nz = sorted(v for v in values if v > 0)
    if not nz:
        return 4, 1
    typical = nz[int(len(nz) * 0.8)] if len(nz) > 1 else nz[0]
    cap = max(4, typical * 1.2)
    if nz[-1] <= cap * 1.3:
        cap = nz[-1]
    for step in [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000]:
        if cap / step <= 5:
            n = -(-cap // step)
            return int(n * step), step
    return int(cap), int(cap)


def render_graph(days):
    W, H = 840, 280
    left, right, top, bottom = 48, 24, 92, 40
    pw, ph = W - left - right, H - top - bottom
    vals = [c for _, c in days]
    ymax, step = axis(vals)
    slot = pw / len(days)
    bw = slot * 0.68
    total = sum(vals)

    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
        STYLE,
        f'<rect class="bg" x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="6" stroke-width="1"/>',
        f'<text class="t" x="{left}" y="34" font-size="16" font-weight="600">Contributions</text>',
        f'<text class="m" x="{left}" y="52" font-size="12">Last {DAYS} days</text>',
        f'<text class="t" x="{W - right}" y="34" font-size="16" font-weight="600" text-anchor="end">{total:,}</text>',
        f'<text class="m" x="{W - right}" y="52" font-size="12" text-anchor="end">total</text>',
    ]
    for v in range(0, ymax + 1, step):
        y = top + ph * (1 - v / ymax)
        o.append(f'<line class="g" x1="{left}" y1="{y:.1f}" x2="{W - right}" y2="{y:.1f}" stroke-width="1"/>')
        o.append(f'<text class="m" x="{left - 8}" y="{y + 4:.1f}" font-size="11" text-anchor="end">{v}</text>')
    base = top + ph
    for i, (d, c) in enumerate(days):
        x = left + slot * i + (slot - bw) / 2
        if c == 0:
            o.append(f'<rect class="bar0" x="{x:.1f}" y="{base - 3}" width="{bw:.1f}" height="3" rx="1.5"/>')
            continue
        h = max(3, ph * min(c, ymax) / ymax)
        o.append(f'<rect class="bar" x="{x:.1f}" y="{base - h:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="2.5"/>')
        if c > ymax:  # clipped spike: break mark + real value
            o.append(f'<rect class="bg" x="{x - 1:.1f}" y="{top + 8:.1f}" width="{bw + 2:.1f}" height="4" stroke="none"/>')
            o.append(f'<text class="t" x="{x + bw / 2:.1f}" y="{top - 8}" font-size="11" font-weight="600" text-anchor="middle">{c}</text>')
    for i, (d, _) in enumerate(days):
        dd = date.fromisoformat(d)
        if dd.day == 1 or i == 0 or (i % 7 == 0 and i < len(days) - 3) or i == len(days) - 1:
            x = left + slot * i + slot / 2
            o.append(f'<text class="m" x="{x:.1f}" y="{base + 20}" font-size="11" text-anchor="middle">{dd.strftime("%b")} {dd.day}</text>')
    o.append("</svg>")
    return "\n".join(o)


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
    W, H = 840, 120
    col = lambda i: W * (2 * i + 1) / 6
    cells = [
        (f"{total:,}", "Total contributions", f"Since {fmt(first, True)}"),
        (f"{cl} day{'s' if cl != 1 else ''}", "Current streak", span(cs, ce) if cl else "-"),
        (f"{ll} day{'s' if ll != 1 else ''}", "Longest streak", span(ls, le) if ll else "-"),
    ]
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
        STYLE,
        f'<rect class="bg" x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="6" stroke-width="1"/>',
        f'<line class="div" x1="{W / 3}" y1="24" x2="{W / 3}" y2="{H - 24}" stroke-width="1"/>',
        f'<line class="div" x1="{2 * W / 3}" y1="24" x2="{2 * W / 3}" y2="{H - 24}" stroke-width="1"/>',
    ]
    for i, (big, label, sub) in enumerate(cells):
        cls = "acc" if i == 1 else "t"
        o.append(f'<text class="{cls}" x="{col(i)}" y="52" font-size="26" font-weight="600" text-anchor="middle">{big}</text>')
        o.append(f'<text class="t" x="{col(i)}" y="76" font-size="13" text-anchor="middle">{label}</text>')
        o.append(f'<text class="m" x="{col(i)}" y="95" font-size="11" text-anchor="middle">{sub}</text>')
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    today = date.today()
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        first = date(2025, 12, 2)
        demo = [83, 78, 70, 0, 2, 2, 6, 1, 1, 4, 0, 17, 3, 2, 8, 20, 0, 20, 0, 7, 6, 0, 8, 0, 0, 0, 6, 3, 0, 4, 1]
        counts = Counter({(today - timedelta(days=len(demo) - 1 - i)).isoformat(): c for i, c in enumerate(demo)})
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
