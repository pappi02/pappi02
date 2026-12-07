"""Build the profile dashboard SVGs.

Writes, in a dark and a light version each:
  assets/header-*.svg               hero banner with a live-looking code window
  assets/stats-*.svg                activity KPIs and a 20-week contribution heatmap
  assets/languages-*.svg            language donut across original projects
  assets/project-<slug>-*.svg       one card per featured project

Standard library only. Needs GITHUB_TOKEN (the Actions token is enough) and
optionally GH_USER (defaults to the repository owner). Run with --demo to build
every card from sample data without calling GitHub (for previewing design changes).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import random
import sys
import urllib.request
from pathlib import Path

USER = os.environ.get("GH_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "pappi02"
OUT = Path(__file__).resolve().parent.parent / "assets"
NAME = os.environ.get("DISPLAY_NAME", "David Baraka Nyongesa")

FONT = "'Inter', 'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono', 'Cascadia Code', 'SFMono-Regular', Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": {
        "bg": "#05070D", "card": "#0A0F1C", "card2": "#070A13", "line": "#1A2338", "line2": "#243152",
        "text": "#EEF2FA", "muted": "#8A94AB", "faint": "#4B5672",
        "a1": "#3B82F6", "a2": "#8B5CF6", "a3": "#22D3EE", "lime": "#D4FF24", "limeInk": "#D4FF24",
        "glow": "0.55", "dots": "#141C2F", "chip": "#0E1527", "heat": ["#111827", "#1E3A8A", "#2563EB", "#60A5FA", "#D4FF24"],
        "code": {"kw": "#C084FC", "key": "#7DD3FC", "str": "#A3E635", "punc": "#94A3B8", "com": "#4B5672"},
    },
    "light": {
        "bg": "#FFFFFF", "card": "#FFFFFF", "card2": "#F6F8FC", "line": "#E3E8F2", "line2": "#CBD5E6",
        "text": "#0A0F1E", "muted": "#5A6479", "faint": "#9AA4B8",
        "a1": "#2563EB", "a2": "#7C3AED", "a3": "#0891B2", "lime": "#D4FF24", "limeInk": "#4D7C0F",
        "glow": "0.18", "dots": "#E9EEF6", "chip": "#F3F6FB", "heat": ["#EEF2F8", "#BFDBFE", "#60A5FA", "#2563EB", "#1E3A8A"],
        "code": {"kw": "#7C3AED", "key": "#0369A1", "str": "#4D7C0F", "punc": "#64748B", "com": "#94A3B8"},
    },
}

# Languages that are tooling noise rather than real project work.
IGNORED_LANGS = {"Batchfile", "Roff", "Nushell", "Procfile", "Shell", "PowerShell", "Cython", "Makefile", "Dockerfile", "Jupyter Notebook"}

# Featured work, shown as cards on the profile. Keep the blurbs short: one line, no claims the code doesn't back.
PROJECTS = [
    {"slug": "hideaway", "title": "The Hideaway Resort & Spa", "tag": "Client · Live",
     "blurb": "Booking site + admin with 2FA, Postgres and daily backups",
     "stack": ["Next.js", "Prisma", "Postgres"], "mono": "H"},
    {"slug": "elite", "title": "Elite Masquerade", "tag": "Client · Live",
     "blurb": "Events, tickets and memberships with an AI concierge",
     "stack": ["Next.js 16", "Claude API", "Tailwind"], "mono": "E"},
    {"slug": "cuts", "title": "CUTS", "tag": "Maseno University",
     "blurb": "Campus help-desk with real-time tickets and a knowledge base",
     "stack": ["Django REST", "React", "Redis"], "mono": "C"},
    {"slug": "campusconnect", "title": "CampusConnect", "tag": "Marketplace",
     "blurb": "Vendors, buyers and riders with maps and online payments",
     "stack": ["Django", "React", "Channels"], "mono": "CC"},
    {"slug": "quicklend", "title": "QuickLend", "tag": "Fintech · Live",
     "blurb": "Loans with 2FA, signed PDF agreements and QR verification",
     "stack": ["Django", "ReportLab", "Postgres"], "mono": "Q"},
    {"slug": "gents", "title": "Gents Games & Entertainment", "tag": "Client · Live",
     "blurb": "Venue site with a Supabase admin and audit log",
     "stack": ["Next.js", "Supabase", "Sentry"], "mono": "G"},
]


# ---------------------------------------------------------------- data

def gql(query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-dashboard"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch() -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    q = """
    query($login:String!, $from:DateTime!, $to:DateTime!, $after:String) {
      user(login:$login) {
        createdAt
        followers { totalCount }
        contributionsCollection(from:$from, to:$to) {
          totalCommitContributions totalPullRequestContributions totalIssueContributions
          restrictedContributionsCount
          contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
        }
        repositories(first:100, after:$after, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes { name stargazerCount languages(first:10, orderBy:{field:SIZE, direction:DESC}) { edges { size node { name color } } } }
        }
      }
    }"""
    v = {"login": USER, "from": (now - dt.timedelta(days=365)).isoformat(), "to": now.isoformat(), "after": None}
    data = gql(q, v)["user"]
    repos = data["repositories"]["nodes"]
    while data["repositories"]["pageInfo"]["hasNextPage"]:
        v["after"] = data["repositories"]["pageInfo"]["endCursor"]
        more = gql(q, v)["user"]
        repos += more["repositories"]["nodes"]
        data["repositories"]["pageInfo"] = more["repositories"]["pageInfo"]
    data["repos"] = repos
    return data


def demo_data() -> dict:
    """Sample data shaped like fetch(), for previews only."""
    rnd = random.Random(7)
    start = dt.date.today() - dt.timedelta(days=364)
    weeks, total = [], 0
    for w in range(53):
        days = []
        for d in range(7):
            day = start + dt.timedelta(days=w * 7 + d)
            if day > dt.date.today():
                break
            c = rnd.choice([0, 0, 1, 2, 3, 4, 6, 9, 12]) if w > 8 else rnd.choice([0, 0, 0, 1, 2])
            total += c
            days.append({"date": day.isoformat(), "contributionCount": c})
        weeks.append({"contributionDays": days})
    langs = [("TypeScript", "#3178c6", 9), ("Python", "#3572A5", 7), ("JavaScript", "#f1e05a", 6),
             ("CSS", "#663399", 3), ("HTML", "#e34c26", 2), ("MQL5", "#4A76B8", 1)]
    repos = [{"name": f"r{i}", "stargazerCount": 0, "languages": {"edges": [
        {"size": rnd.randint(1, 9) * 1000 * w, "node": {"name": n, "color": c}} for n, c, w in rnd.sample(langs, 3)]}} for i in range(25)]
    return {"contributionsCollection": {"totalCommitContributions": int(total * .8), "contributionCalendar": {"totalContributions": total, "weeks": weeks}},
            "repositories": {"totalCount": 25}, "repos": repos}


def streaks(days: list[dict]) -> tuple[int, int]:
    counts = [d["contributionCount"] for d in sorted(days, key=lambda d: d["date"])]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    tail = counts[:-1] if counts and counts[-1] == 0 else counts  # today may still be empty
    for c in reversed(tail):
        if not c:
            break
        current += 1
    return current, longest


def language_share(repos: list[dict]) -> list[tuple[str, str, float]]:
    """Each repo contributes its own language mix, so one huge repo can't dominate."""
    share: dict[str, float] = {}
    colors: dict[str, str] = {}
    counted = 0
    for r in repos:
        edges = [e for e in r["languages"]["edges"] if e["node"]["name"] not in IGNORED_LANGS]
        total = sum(e["size"] for e in edges)
        if not total:
            continue
        counted += 1
        for e in edges:
            n = e["node"]["name"]
            share[n] = share.get(n, 0) + e["size"] / total
            colors[n] = e["node"]["color"] or "#8A94AB"
    if not counted:
        return []
    top = sorted(share.items(), key=lambda kv: -kv[1])
    items = [(n, colors[n], s / counted) for n, s in top[:5]]
    rest = sum(s for _, s in top[5:]) / counted
    if rest > 0.005:
        items.append(("Other", "#64748B", rest))
    return items


# ---------------------------------------------------------------- svg helpers

def esc(s) -> str:
    return html.escape(str(s), quote=True)


def style(t: dict) -> str:
    return f"""<style>
  .t {{ font-family: {FONT}; fill: {t['text']}; }}
  .m {{ font-family: {FONT}; fill: {t['muted']}; }}
  .f {{ font-family: {FONT}; fill: {t['faint']}; }}
  .mono {{ font-family: {MONO}; }}
  @keyframes rise {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
  @keyframes pop {{ from {{ opacity: 0; transform: scale(.4); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes pulse {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: .3; }} }}
  @keyframes drift {{ 0%,100% {{ transform: translate(0,0); }} 50% {{ transform: translate(-36px,18px); }} }}
  @keyframes drift2 {{ 0%,100% {{ transform: translate(0,0); }} 50% {{ transform: translate(30px,-16px); }} }}
  @keyframes blink {{ 0%,49% {{ opacity: 1; }} 50%,100% {{ opacity: 0; }} }}
  @keyframes draw {{ from {{ stroke-dashoffset: var(--len); }} to {{ stroke-dashoffset: 0; }} }}
  /* Content is drawn statically so it shows in every viewer; only ambient decoration moves. */
  .pulse {{ animation: pulse 2.2s ease-in-out infinite; }}
  .drift {{ animation: drift 16s ease-in-out infinite; }}
  .drift2 {{ animation: drift2 19s ease-in-out infinite; }}
  .blink {{ animation: blink 1.1s step-end infinite; }}
  @media (prefers-reduced-motion: reduce) {{ .rise, .grow, .pop, .pulse, .drift, .drift2, .blink, .draw {{ animation: none; }} }}
</style>"""


def defs(t: dict, uid: str) -> str:
    return f"""<defs>
  <linearGradient id="{uid}-brand" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t['a1']}"/><stop offset="1" stop-color="{t['a2']}"/></linearGradient>
  <linearGradient id="{uid}-card" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['card']}"/><stop offset="1" stop-color="{t['card2']}"/></linearGradient>
  <linearGradient id="{uid}-edge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t['a1']}" stop-opacity="0"/><stop offset=".5" stop-color="{t['a1']}" stop-opacity=".9"/><stop offset="1" stop-color="{t['a2']}" stop-opacity="0"/></linearGradient>
  <radialGradient id="{uid}-glow" cx="100%" cy="0%" r="75%"><stop offset="0" stop-color="{t['a2']}" stop-opacity="{float(t['glow'])*.6:.2f}"/><stop offset="1" stop-color="{t['a2']}" stop-opacity="0"/></radialGradient>
  <pattern id="{uid}-dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1.1" fill="{t['dots']}"/></pattern>
</defs>"""


def card(w: int, h: int, t: dict, uid: str, body: str, title: str, rx: int = 18) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">
<title>{esc(title)}</title>
{defs(t, uid)}
{style(t)}
<clipPath id="{uid}-clip"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath>
<g clip-path="url(#{uid}-clip)">
  <rect width="{w}" height="{h}" fill="url(#{uid}-card)"/>
  <rect width="{w}" height="{h}" fill="url(#{uid}-glow)"/>
  <rect x="{w*.12:.0f}" y="0" width="{w*.76:.0f}" height="1.5" fill="url(#{uid}-edge)"/>
  {body}
</g>
<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="{rx}" fill="none" stroke="{t['line']}"/>
</svg>
"""


def section_title(x: int, y: int, label: str, t: dict, uid: str) -> str:
    return (f'<rect x="{x}" y="{y-11}" width="3" height="14" rx="1.5" fill="url(#{uid}-brand)"/>'
            f'<text x="{x+12}" y="{y+1}" class="t" font-size="15" font-weight="700" letter-spacing=".2">{esc(label)}</text>')


# ---------------------------------------------------------------- cards

def header(t: dict) -> str:
    w, h, uid = 1200, 340, "hd"
    c = t["code"]
    chips = ["Next.js", "React", "TypeScript", "Django", "PostgreSQL", "Vercel"]
    x, chip_svg = 64, []
    for i, label in enumerate(chips):
        cw = 26 + len(label) * 7.6
        chip_svg.append(
            f'<g class="rise" style="animation-delay:{.35 + i*.06:.2f}s"><rect x="{x:.0f}" y="232" width="{cw:.0f}" height="32" rx="16" fill="{t["chip"]}" stroke="{t["line2"]}"/>'
            f'<text x="{x + cw/2:.0f}" y="253" text-anchor="middle" class="t" font-size="13" font-weight="600">{esc(label)}</text></g>')
        x += cw + 8

    # code window
    wx, wy, ww, wh = 760, 52, 380, 236
    lines = [
        [("const ", c["kw"]), ("david", c["key"]), (" = {", c["punc"])],
        [("  role", c["key"]), (": ", c["punc"]), ('"Full-Stack Developer"', c["str"]), (",", c["punc"])],
        [("  stack", c["key"]), (": [", c["punc"]), ('"Next.js"', c["str"]), (", ", c["punc"]), ('"Django"', c["str"]), ("],", c["punc"])],
        [("  ships", c["key"]), (": ", c["punc"]), ('"booking, shops, admins"', c["str"]), (",", c["punc"])],
        [("  security", c["key"]), (": ", c["punc"]), ('"Cisco Ethical Hacker"', c["str"]), (",", c["punc"])],
        [("  based", c["key"]), (": ", c["punc"]), ('"Nairobi, KE"', c["str"]), (",", c["punc"])],
        [("};", c["punc"])],
    ]
    code = []
    for i, segs in enumerate(lines):
        y = wy + 74 + i * 22
        spans = "".join(f'<tspan fill="{col}">{esc(s)}</tspan>' for s, col in segs)
        code.append(f'<g class="rise" style="animation-delay:{.5 + i*.09:.2f}s"><text x="{wx+44}" y="{y}" class="f mono" font-size="11" text-anchor="end">{i+1}</text>'
                    f'<text x="{wx+58}" y="{y}" class="mono" font-size="13" xml:space="preserve">{spans}</text></g>')
    cursor_y = wy + 74 + (len(lines) - 1) * 22
    window = f"""
  <g class="rise" style="animation-delay:.3s">
    <rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" rx="14" fill="{t['card2']}" stroke="{t['line2']}"/>
    <rect x="{wx}" y="{wy}" width="{ww}" height="38" rx="14" fill="{t['chip']}"/>
    <rect x="{wx}" y="{wy+24}" width="{ww}" height="14" fill="{t['chip']}"/>
    <line x1="{wx}" y1="{wy+38}" x2="{wx+ww}" y2="{wy+38}" stroke="{t['line']}"/>
    <circle cx="{wx+20}" cy="{wy+19}" r="5.5" fill="#FF5F57"/><circle cx="{wx+38}" cy="{wy+19}" r="5.5" fill="#FEBC2E"/><circle cx="{wx+56}" cy="{wy+19}" r="5.5" fill="#28C840"/>
    <text x="{wx+ww/2:.0f}" y="{wy+23}" text-anchor="middle" class="m mono" font-size="11">profile.ts</text>
    {''.join(code)}
    <rect class="blink" x="{wx+82}" y="{cursor_y-12}" width="8" height="15" rx="1" fill="{t['a1']}"/>
  </g>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(NAME)}: Full-Stack Developer, Next.js and Django">
<title>{esc(NAME)}</title>
{defs(t, uid)}
<defs>
  <radialGradient id="{uid}-b1" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{t['a1']}" stop-opacity="{t['glow']}"/><stop offset="1" stop-color="{t['a1']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="{uid}-b2" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{t['a2']}" stop-opacity="{t['glow']}"/><stop offset="1" stop-color="{t['a2']}" stop-opacity="0"/></radialGradient>
  <linearGradient id="{uid}-fade" x1="0" x2="1"><stop offset="0" stop-color="{t['bg']}" stop-opacity=".92"/><stop offset=".55" stop-color="{t['bg']}" stop-opacity=".55"/><stop offset="1" stop-color="{t['bg']}" stop-opacity=".1"/></linearGradient>
  <clipPath id="{uid}-c"><rect width="{w}" height="{h}" rx="24"/></clipPath>
</defs>
{style(t)}
<g clip-path="url(#{uid}-c)">
  <rect width="{w}" height="{h}" fill="{t['bg']}"/>
  <rect width="{w}" height="{h}" fill="url(#{uid}-dots)"/>
  <g class="drift"><ellipse cx="900" cy="60" rx="420" ry="260" fill="url(#{uid}-b1)"/></g>
  <g class="drift2"><ellipse cx="1120" cy="320" rx="360" ry="220" fill="url(#{uid}-b2)"/></g>
  <rect width="{w}" height="{h}" fill="url(#{uid}-fade)"/>
  <rect x="0" y="0" width="{w}" height="2" fill="url(#{uid}-edge)"/>

  <g class="rise">
    <rect x="64" y="58" width="190" height="30" rx="15" fill="{t['chip']}" stroke="{t['line2']}"/>
    <circle cx="82" cy="73" r="7" fill="{t['lime']}" opacity=".22"/><circle class="pulse" cx="82" cy="73" r="4" fill="{t['lime']}"/>
    <text x="96" y="78" class="t" font-size="13" font-weight="600">Open to work · Nairobi</text>
  </g>
  <g class="rise" style="animation-delay:.08s"><text x="62" y="150" class="t" font-size="52" font-weight="800" letter-spacing="-1.8">{esc(NAME)}</text></g>
  <g class="rise" style="animation-delay:.16s"><text x="64" y="196" font-family="{FONT}" font-size="26" font-weight="700" fill="url(#{uid}-brand)" letter-spacing="-.4">Full-Stack Developer</text>
    <text x="330" y="196" class="m" font-size="18">· I design, build and ship production web apps</text></g>
  {''.join(chip_svg)}
  <text x="64" y="{h-30}" class="f mono" font-size="12">BSc Computer Technology · Maseno University  ·  Cisco Ethical Hacker</text>
  {window}
</g>
<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="24" fill="none" stroke="{t['line']}"/>
</svg>
"""


def stats_card(t: dict, d: dict) -> str:
    w, h, uid = 495, 270, "st"
    cc = d["contributionsCollection"]
    days = sorted((day for wk in cc["contributionCalendar"]["weeks"] for day in wk["contributionDays"]), key=lambda x: x["date"])
    cur, longest = streaks(days)
    stars = sum(r["stargazerCount"] for r in d["repos"])
    kpis = [
        ("Contributions", cc["contributionCalendar"]["totalContributions"], "12 months", t["a1"]),
        ("Commits", cc["totalCommitContributions"], "12 months", t["a2"]),
        ("Streak", cur, f"best {longest}d", t["limeInk"]),
        ("Repos", d["repositories"]["totalCount"], f"{stars}★" if stars else "public", t["a3"]),
    ]
    body = [section_title(24, 38, "Activity", t, uid),
            f'<text x="{w-24}" y="39" text-anchor="end" class="f mono" font-size="10.5">updated {dt.date.today():%d %b %Y}</text>']
    tw = (w - 48 - 3 * 8) / 4
    for i, (label, value, sub, col) in enumerate(kpis):
        x = 24 + i * (tw + 8)
        body.append(
            f'<g class="rise" style="animation-delay:{i*.07:.2f}s">'
            f'<rect x="{x:.1f}" y="56" width="{tw:.1f}" height="76" rx="12" fill="{t["bg"]}" fill-opacity=".55" stroke="{t["line"]}"/>'
            f'<circle cx="{x+14:.1f}" cy="74" r="3.5" fill="{col}"/>'
            f'<text x="{x+24:.1f}" y="78" class="m" font-size="11" font-weight="600">{esc(label)}</text>'
            f'<text x="{x+12:.1f}" y="106" class="t" font-size="24" font-weight="800" letter-spacing="-.6">{value:,}</text>'
            f'<text x="{x+12:.1f}" y="122" class="f" font-size="10.5">{esc(sub)}</text></g>')

    # 36-week heatmap of square cells
    weeks = 36
    recent = days[-(weeks * 7):]
    peak = max([x["contributionCount"] for x in recent] + [1])
    cell, gap = 9.0, 2.2
    gx0 = 24 + ((w - 48) - (weeks * (cell + gap) - gap)) / 2
    body.append(f'<text x="24" y="160" class="m" font-size="11" font-weight="600">Last 36 weeks</text>')
    body.append(f'<text x="{w-24}" y="160" text-anchor="end" class="f" font-size="10.5">more</text>')
    lx = w - 24 - 34 - 5 * 13
    for k, colr in enumerate(t["heat"]):
        body.append(f'<rect x="{lx + k*13:.1f}" y="151" width="10" height="10" rx="2.5" fill="{colr}"/>')
    body.append(f'<text x="{lx - 6:.1f}" y="160" text-anchor="end" class="f" font-size="10.5">less</text>')
    for i, day in enumerate(recent):
        col_i, row = i // 7, i % 7
        n = day["contributionCount"]
        lvl = 0 if n == 0 else min(4, 1 + int(3 * n / peak))
        body.append(f'<rect class="pop" style="animation-delay:{.3 + col_i*.015:.3f}s" x="{gx0 + col_i*(cell+gap):.1f}" y="{172 + row*(cell+gap):.1f}" '
                    f'width="{cell:.1f}" height="{cell:.1f}" rx="2" fill="{t["heat"][lvl]}"/>')
    return card(w, h, t, uid, "\n".join(body), "GitHub activity and recent contributions")


def languages_card(t: dict, d: dict) -> str:
    w, h, uid = 495, 270, "lg"
    items = language_share(d["repos"])
    body = [section_title(24, 38, "Languages", t, uid),
            f'<text x="{w-24}" y="39" text-anchor="end" class="f" font-size="10.5">averaged per project</text>']
    cx, cy, r, sw = 120, 152, 62, 22
    circ = 2 * math.pi * r
    off = 0.0
    body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["line"]}" stroke-width="{sw}"/>')
    for i, (name, color, share) in enumerate(items):
        seg = circ * share
        gapv = 2.2 if len(items) > 1 else 0
        body.append(f'<circle class="draw" style="--len:{circ:.1f};animation-delay:{.15 + i*.08:.2f}s" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
                    f'stroke-width="{sw}" stroke-dasharray="{max(seg-gapv, .1):.2f} {circ:.2f}" stroke-dashoffset="0" '
                    f'transform="rotate({-90 + off/circ*360:.2f} {cx} {cy})"/>')
        off += seg
    if items:
        top = items[0]
        body.append(f'<text x="{cx}" y="{cy-2}" text-anchor="middle" class="t" font-size="22" font-weight="800" letter-spacing="-.5">{top[2]*100:.0f}%</text>'
                    f'<text x="{cx}" y="{cy+16}" text-anchor="middle" class="m" font-size="11">{esc(top[0])}</text>')
    lx, ly = 222, 78
    for i, (name, color, share) in enumerate(items):
        y = ly + i * 29
        bw = 248 - 0
        body.append(
            f'<g class="rise" style="animation-delay:{.2 + i*.06:.2f}s">'
            f'<rect x="{lx}" y="{y-9}" width="9" height="9" rx="2.5" fill="{color}"/>'
            f'<text x="{lx+16}" y="{y}" class="t" font-size="13" font-weight="600">{esc(name)}</text>'
            f'<text x="{lx+bw}" y="{y}" text-anchor="end" class="m mono" font-size="12">{share*100:.1f}%</text>'
            f'<rect x="{lx+16}" y="{y+7}" width="{bw-16}" height="3" rx="1.5" fill="{t["line"]}"/>'
            f'<rect class="grow" style="animation-delay:{.3 + i*.06:.2f}s" x="{lx+16}" y="{y+7}" width="{max((bw-16)*share/items[0][2], 2):.1f}" height="3" rx="1.5" fill="{color}"/></g>')
    body.append(f'<text x="24" y="{h-18}" class="f" font-size="10.5">Original public repos · excludes build tooling and notebooks</text>')
    return card(w, h, t, uid, "\n".join(body), "Languages across projects")


def project_card(t: dict, p: dict) -> str:
    w, h, uid = 495, 168, f"p{p['slug']}"
    mono = p["mono"]
    body = [
        f'<rect class="pop" x="24" y="24" width="48" height="48" rx="13" fill="url(#{uid}-brand)"/>',
        f'<text x="48" y="{55 if len(mono) == 1 else 54}" text-anchor="middle" font-family="{FONT}" font-size="{22 if len(mono) == 1 else 17}" font-weight="800" fill="#FFFFFF">{esc(mono)}</text>',
        f'<g class="rise"><text x="88" y="44" class="t" font-size="17" font-weight="700" letter-spacing="-.2">{esc(p["title"])}</text>'
        f'<text x="88" y="66" class="m" font-size="12.5">{esc(p["tag"])}</text></g>',
        f'<text x="{w-26}" y="44" text-anchor="end" class="m" font-size="15">↗</text>',
        f'<g class="rise" style="animation-delay:.08s"><text x="24" y="104" class="t" font-size="13.5" fill-opacity=".86">{esc(p["blurb"])}</text></g>',
    ]
    x = 24
    for i, s in enumerate(p["stack"]):
        cw = 20 + len(s) * 6.9
        body.append(f'<g class="rise" style="animation-delay:{.14 + i*.05:.2f}s"><rect x="{x:.0f}" y="122" width="{cw:.0f}" height="24" rx="12" fill="{t["chip"]}" stroke="{t["line2"]}"/>'
                    f'<text x="{x + cw/2:.0f}" y="138" text-anchor="middle" class="m mono" font-size="11">{esc(s)}</text></g>')
        x += cw + 6
    return card(w, h, t, uid, "\n".join(body), f"{p['title']}: {p['blurb']}", rx=16)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    demo = "--demo" in sys.argv
    data = demo_data() if demo else fetch()
    for mode, t in THEMES.items():
        (OUT / f"header-{mode}.svg").write_text(header(t), encoding="utf-8")
        (OUT / f"stats-{mode}.svg").write_text(stats_card(t, data), encoding="utf-8")
        (OUT / f"languages-{mode}.svg").write_text(languages_card(t, data), encoding="utf-8")
        for p in PROJECTS:
            (OUT / f"project-{p['slug']}-{mode}.svg").write_text(project_card(t, p), encoding="utf-8")
    print("wrote", len(list(OUT.glob("*.svg"))), "cards", "(demo data)" if demo else "")


if __name__ == "__main__":
    main()
