#!/usr/bin/env python3
"""Growth rings: your GitHub history drawn as a cross-section of a tree.

One ring per year since you joined. Busier years grow wider rings, and each
ring bulges where that year was busiest. Old years darken into heartwood, the
current year is a pale ring still growing clockwise toward today, and your
longest break shows as a crack that runs in to the year it happened.
Featured repositories become small branch cross-sections grown from their own
commit history.

  GITHUB_TOKEN=... python scripts/generate.py      # real data
  python scripts/generate.py --demo                # made-up data, no network
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import sys
import urllib.request
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from typeset import Doc, face, fit, wrap, FACES  # noqa: E402
import features as F  # noqa: E402

CODE = Path(__file__).resolve().parent.parent
ROOT = Path.cwd()          # the profile repo; set by --repo-root
OUT = ROOT / "generated"
TAU = math.tau
M = 360  # samples around each ring

THEMES = {  # only the lettering changes; wood is wood
    "dark": {"text": "#e6edf3", "muted": "#9198a1", "line": "#c9d1d9"},
    "light": {"text": "#1f2328", "muted": "#59636e", "line": "#3d444d"},
}
WOOD = {
    "heart_early": ("#8a5230", "#a76a3e"), "heart_late": ("#5a3218", "#764423"),
    "sap_early": ("#dfb67c", "#ecca97"), "sap_late": ("#b5803f", "#c69455"),
    "fresh": "#f2deb2", "bark": "#3a2a1f", "bark_hi": "#5b4433", "bark_lo": "#22170f",
    "pith": "#4a2a16", "crack": "#1c120b",
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def lerp_hex(a: str, b: str, t: float) -> str:
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def seeded(login: str) -> random.Random:
    return random.Random(int(hashlib.sha1(login.encode()).hexdigest()[:8], 16))


def circular_smooth(vals: list[float], sigma: float) -> list[float]:
    n = len(vals)
    if n == 0:
        return []
    r = max(1, int(sigma * 3))
    ker = [math.exp(-(k * k) / (2 * sigma * sigma)) for k in range(-r, r + 1)]
    s = sum(ker)
    return [sum(vals[(i + k) % n] * ker[k + r] for k in range(-r, r + 1)) / s for i in range(n)]


def resample(vals: list[float], m: int) -> list[float]:
    n = len(vals)
    return [vals[min(n - 1, int(j * n / m))] for j in range(m)]


def xy(cx, cy, r, j):
    th = TAU * j / M
    return cx + r * math.sin(th), cy - r * math.cos(th)


def closed_path(cx, cy, radii, step: int | None = None) -> str:
    """Smooth closed curve through polar samples (Catmull-Rom as cubic Béziers)."""
    pts = [xy(cx, cy, r, j) for j, r in enumerate(radii)]
    step = step or (4 if max(radii) > 160 else 8)  # thin the samples; the curve stays smooth
    pts = pts[::step]
    n = len(pts)
    d = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d.append(f"C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}")
    return "".join(d) + "Z"


def fmt_n(n: int) -> str:
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 10_000 else f"{n:,}"


def month_name(m: int) -> str:
    return calendar.month_name[m]


# --------------------------------------------------------------------------- #
# Growing a cross-section
# --------------------------------------------------------------------------- #
def grow(seasons: list[dict], radius: float, seed: random.Random, sigma: float, vary: float = .58,
         taper: float = .09, floor: float = .12, ecc_amt: float = .22) -> dict:
    """seasons: [{label, values (activity through the year), total, frac (0-1 of year
    elapsed; 1 for complete years)}], innermost first. Returns ring boundaries in px
    around a pith at the origin, scaled so the outer edge averages `radius`."""
    n = len(seasons)
    rates = [math.sqrt(s["total"] / max(s["frac"], 0.08)) for s in seasons]
    top = max(rates) or 1.0
    widths = [max(r / top, 0.2) for r in rates]
    phi = seed.uniform(0, TAU)  # direction the pith drifts away from
    rings, inner = [], [0.35] * M  # pith radius in raw units
    for i, s in enumerate(seasons):
        vals = s["values"]
        sm = circular_smooth(resample(vals, M) if vals else [0.0] * M, sigma)
        mx = max(sm) or 1.0
        phases = [seed.uniform(0, TAU) for _ in range(6)]
        amps = [seed.uniform(.006, .018) for _ in range(6)]
        outer = []
        for j in range(M):
            th = TAU * j / M
            f = (1 - vary) + vary * sm[j] / mx
            if s["frac"] < 1:  # still growing: taper in at New Year, out at today
                pos = j / M
                ss = lambda x: x * x * (3 - 2 * x)  # smoothstep
                g = ss(min(1.0, pos / taper)) * ss(max(0.0, min(1.0, (s["frac"] - pos) / taper)))
                f *= floor + (1 - floor) * g  # the unfinished part thins, it doesn't vanish
            ecc = 1 + ecc_amt * math.cos(th - phi)
            wob = sum(a * math.sin((k + 3) * th + p) for k, (a, p) in enumerate(zip(amps, phases)))
            outer.append(inner[j] + widths[i] * max(f * ecc + wob * (f > 0.05), 0))
        rings.append({"inner": inner, "outer": outer, "width": widths[i], **s})
        inner = outer
    env = [max(r["outer"][j] for r in rings) for j in range(M)]
    k = radius / (sum(env) / M)
    for r in rings:
        r["inner"] = [v * k for v in r["inner"]]
        r["outer"] = [v * k for v in r["outer"]]
    return {"rings": rings, "phi": phi}


def grow_user(seasons: list[dict], radius: float, login: str) -> dict:
    """The main tree. Few rings get a rounder, calmer shape so a young account
    doesn't come out as a lumpy potato; the unfinished ring thins instead of denting."""
    n = len(seasons)
    return grow(seasons, radius, seeded(login), sigma=11, vary=.42 if n >= 6 else .32,
                floor=.5, ecc_amt=.2 if n >= 7 else .1)


def month_marks(r: dict) -> list[float]:
    """Where the faint grain lines sit inside a ring: one per month (or per value),
    spaced by how much happened, so busy months read as wider grain."""
    vals = r.get("values") or []
    if len(vals) >= 24:  # daily values: fold into 12 months
        k = len(vals) / 12
        vals = [sum(vals[int(i * k):int((i + 1) * k)]) for i in range(12)]
    if r["frac"] < 1 and len(vals) >= 2:
        vals = vals[:max(1, int(r["frac"] * len(vals) + .5))]
    if len(vals) < 2:
        return [.35, .65]
    tot = sum(vals)
    if tot <= 0:
        return [(i + 1) / len(vals) for i in range(len(vals) - 1)]
    out, run = [], 0.0
    for v in vals[:-1]:
        run += v
        out.append(.08 + .84 * run / tot)
    return out


def draw_section(cx, cy, g: dict, seed: random.Random, bark_w: float, uid: str,
                 heartwood: bool = True, crack: tuple | None = None, animate: bool = True) -> str:
    rings = g["rings"]
    n = len(rings)
    edge = [max(r["outer"][j] for r in rings) for j in range(M)]
    bark = [edge[j] + bark_w * (0.8 + 0.35 * math.sin(j * 0.9 + seed.random()) * seed.random()) for j in range(M)]
    out = [f'<g filter="url(#{uid}sh)">']
    # bark as a band (outer edge minus the wood's edge), so the trunk starts hollow
    # and the rings visibly fill it from the pith outward
    out.append(f'<path d="{closed_path(cx, cy, bark)}{closed_path(cx, cy, [e - 1 for e in edge])}" '
               f'fill="{WOOD["bark"]}" fill-rule="evenodd"/>')
    # bark fissures
    fis = []
    for j in range(0, M, 2):
        if seed.random() < .7:
            r0 = edge[j] + bark_w * seed.uniform(.15, .4)
            r1 = bark[j] - bark_w * seed.uniform(.05, .3)
            a, b = xy(cx, cy, r0, j), xy(cx, cy, r1, j + seed.uniform(-.6, .6))
            fis.append(f"M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}")
    out.append(f'<path d="{"".join(fis)}" stroke="{WOOD["bark_lo"]}" stroke-width="1.4" stroke-linecap="round"/>')
    out.append(f'<path d="{closed_path(cx, cy, [e + 1.2 for e in edge])}" fill="none" stroke="{WOOD["bark_hi"]}" stroke-width="2.4"/>')
    out.append("</g>")

    sap_n = max(2, round(n * 0.4)) if heartwood else n
    wood = []
    for i in range(n - 1, -1, -1):
        r = rings[i]
        is_sap = i >= n - sap_n
        t = i / max(n - 1, 1)
        if r["frac"] < 1:
            early, late = WOOD["fresh"], None  # no latewood yet: the season isn't over
        elif is_sap:
            tt = (i - (n - sap_n)) / max(sap_n - 1, 1)
            early = lerp_hex(*WOOD["sap_early"], tt)
            late = lerp_hex(*WOOD["sap_late"], tt)
        else:
            tt = i / max(n - sap_n - 1, 1)
            early = lerp_hex(*WOOD["heart_early"], tt)
            late = lerp_hex(*WOOD["heart_late"], tt)
        inner, outer = r["inner"], r["outer"]
        parts = []
        if late:
            parts.append(f'<path d="{closed_path(cx, cy, outer)}" fill="{late}"/>')
            lw = [a + (b - a) * 0.8 for a, b in zip(inner, outer)]
            parts.append(f'<path d="{closed_path(cx, cy, lw)}" fill="{early}"/>')
            grain = "".join(closed_path(cx, cy, [a + (b - a) * .8 * q for a, b in zip(inner, outer)], 8)
                            for q in month_marks(r))
            parts.append(f'<path d="{grain}" fill="none" stroke="{late}" stroke-width=".7" opacity=".38"/>')
        else:
            parts.append(f'<path d="{closed_path(cx, cy, [max(a, b) for a, b in zip(inner, outer)])}" fill="{early}"/>')
            grain = "".join(closed_path(cx, cy, [a + max(b - a, 0) * q for a, b in zip(inner, outer)], 8)
                            for q in month_marks(r))
            parts.append(f'<path d="{grain}" fill="none" stroke="#d4b27a" stroke-width=".7" opacity=".5"/>')
        delay = f' style="animation-delay:{0.15 + i * 0.14:.2f}s"' if animate else ""
        wood.append(f'<g class="ring"{delay}>{"".join(parts)}</g>')
    out += wood
    # pith
    out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{max(2.5, rings[0]["outer"][0] * .18):.1f}" '
               f'ry="{max(2, rings[0]["outer"][0] * .14):.1f}" fill="{WOOD["pith"]}" class="late"/>')
    # medullary rays and drying checks, clipped to the wood
    rays = []
    for _ in range(int(40 + edge[0] / 4)):
        j = seed.uniform(0, M)
        jj = int(j) % M
        r0 = seed.uniform(.15, .7) * edge[jj]
        r1 = min(edge[jj] * seed.uniform(.75, .98), edge[jj])
        a, b = xy(cx, cy, r0, j), xy(cx, cy, r1, j)
        rays.append(f"M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}")
    out.append(f'<clipPath id="{uid}cl"><path d="{closed_path(cx, cy, edge)}"/></clipPath>')
    out.append(f'<g clip-path="url(#{uid}cl)" class="late"><path d="{"".join(rays)}" stroke="#fff4e0" '
               f'stroke-width=".8" opacity=".09"/>')
    if crack:
        j0, ring_i = crack
        tip = (rings[ring_i]["inner"][j0] + rings[ring_i]["outer"][j0]) / 2
        tip = max(tip, edge[j0] - .42 * sum(edge) / M)  # a drying check, not a split log
        steps = 9
        left, right = [], []
        for s in range(steps + 1):
            u = s / steps
            r = bark[j0] + 2 - (bark[j0] + 2 - tip) * u
            half = (1 - u) ** 1.2 * 4.2 / max(r, 1) * M / TAU
            jit = seed.uniform(-.35, .35) if 0 < s < steps else 0
            left.append(xy(cx, cy, r, j0 - half + jit))
            right.append(xy(cx, cy, r, j0 + half + jit))
        pts = left + right[::-1]
        out.append(f'</g><path class="late" d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
                   + f'Z" fill="{WOOD["crack"]}"/>')
    else:
        out.append("</g>")
    return "".join(out)


def shadow_def(uid: str) -> str:
    return (f'<filter id="{uid}sh" x="-20%" y="-20%" width="140%" height="150%">'
            f'<feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#000" flood-opacity=".28"/></filter>')


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def gql(token: str, query: str, variables: dict | None = None) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "growth-rings"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]


USER_Q = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name login bio location createdAt
    pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository {
      name nameWithOwner description url stargazerCount createdAt primaryLanguage { name } } } }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes { name nameWithOwner description url stargazerCount createdAt primaryLanguage { name } }
    }
  }
}"""


def fetch(login: str, token: str, cfg: dict, today: dt.date) -> dict:
    user, repos, cursor = None, [], None
    while True:
        u = gql(token, USER_Q, {"login": login, "cursor": cursor})["user"]
        if u is None:
            raise SystemExit(f"No GitHub user named {login}")
        user = user or u
        repos += u["repositories"]["nodes"]
        if not u["repositories"]["pageInfo"]["hasNextPage"]:
            break
        cursor = u["repositories"]["pageInfo"]["endCursor"]

    joined = dt.date.fromisoformat(user["createdAt"][:10])
    first_year = max(joined.year, today.year - 24)
    aliases = "\n".join(
        f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{min(dt.date(y, 12, 31), today)}T23:59:59Z") '
        f'{{ contributionCalendar {{ weeks {{ contributionDays {{ date contributionCount }} }} }} }}'
        for y in range(first_year, today.year + 1))
    cal = gql(token, f'query($login: String!) {{ user(login: $login) {{ {aliases} }} }}', {"login": login})["user"]
    days = {}
    for key, v in cal.items():
        for w in v["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]

    by_name = {r["name"].lower(): r for r in repos}
    names = cfg.get("featured") or []
    featured = ([by_name[n.lower()] for n in names if n.lower() in by_name] if names
                else [r for r in user["pinnedItems"]["nodes"] if r])
    if not featured:
        featured = sorted(repos, key=lambda r: -r["stargazerCount"])[:4]
    out_repos = []
    for r in featured[:6]:
        owner, name = r["nameWithOwner"].split("/", 1)
        created = dt.date.fromisoformat(r["createdAt"][:10])
        y0 = max(created.year, today.year - 9)
        months = [(y, m) for y in range(y0, today.year + 1) for m in range(1, 13)
                  if (y, m) <= (today.year, today.month)]
        hist = "\n".join(
            f'm{y}_{m:02d}: history(since: "{y}-{m:02d}-01T00:00:00Z", '
            f'until: "{(y + (m == 12))}-{(m % 12) + 1:02d}-01T00:00:00Z") {{ totalCount }}'
            for y, m in months)
        q = (f'query {{ repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ '
             f'defaultBranchRef {{ target {{ ... on Commit {{ {hist} }} }} }} }} }}')
        ref = gql(token, q)["repository"]["defaultBranchRef"]
        counts = {}
        if ref and ref["target"]:
            for k, v in ref["target"].items():
                y, m = k[1:].split("_")
                counts[(int(y), int(m))] = v["totalCount"]
        out_repos.append({
            "name": r["name"], "full": r["nameWithOwner"], "url": r["url"],
            "description": r.get("description") or "", "stars": r["stargazerCount"],
            "language": (r.get("primaryLanguage") or {}).get("name") or "",
            "created": created.isoformat(), "monthly": counts})
    return {"login": user["login"], "name": cfg.get("name") or user["name"] or user["login"],
            "bio": user.get("bio") or "", "location": user.get("location") or "",
            "joined": joined.isoformat(), "days": days, "repos": out_repos,
            "repo_created": [r["createdAt"][:10] for r in repos]}


def demo(cfg: dict, today: dt.date) -> dict:
    rnd = random.Random(11)
    login = cfg.get("login") or "your-username"
    joined = dt.date(2017, 3, 9)
    yearly = {2017: 190, 2018: 240, 2019: 520, 2020: 980, 2021: 1450, 2022: 1180,
              2023: 640, 2024: 1580, 2025: 2140, 2026: 1990}
    days = {}
    for y, tot in yearly.items():
        start = max(dt.date(y, 1, 1), joined)
        end = min(dt.date(y, 12, 31), today)
        n = (end - start).days + 1
        ph = rnd.uniform(0, TAU)
        weights = []
        for i in range(n):
            d = start + dt.timedelta(i)
            s = 1 + .75 * math.sin(TAU * d.timetuple().tm_yday / 365 * rnd.choice([1, 2]) + ph)
            wk = .3 if d.weekday() >= 5 else 1
            gap = (y == 2023 and dt.date(2023, 6, 20) <= d <= dt.date(2023, 8, 24))
            weights.append(0 if gap or rnd.random() < .07 else max(s, .05) * wk * rnd.uniform(.3, 1.7))
        sw = sum(weights) or 1
        for i, w in enumerate(weights):
            days[(start + dt.timedelta(i)).isoformat()] = int(round(w / sw * tot * rnd.uniform(.85, 1.15)))
    specs = [("tidewater", "Streaming change-data-capture from Postgres to anything that speaks HTTP.", 1840, "Go", 2020),
             ("quillmark", "A tiny Markdown editor that keeps your notes as plain files in git.", 912, "TypeScript", 2022),
             ("lattice-ui", "Accessible headless React components with zero runtime styling.", 436, "TypeScript", 2023),
             ("pgsnap", "Point-in-time snapshots of Postgres schemas for painless code review.", 128, "Rust", 2025)]
    names = cfg.get("featured") or [s[0] for s in specs]
    repos = []
    for i, nm in enumerate(names[:6]):
        _, desc, stars, lang, y0 = specs[i % 4]
        monthly = {}
        for y in range(y0, today.year + 1):
            base = rnd.uniform(10, 60) * (1 + (y - y0) * .3)
            for m in range(1, 13):
                if (y, m) <= (today.year, today.month):
                    monthly[(y, m)] = int(base * rnd.uniform(.2, 1.8))
        repos.append({"name": nm, "full": f"{login}/{nm}", "url": f"https://github.com/{login}/{nm}",
                      "description": desc, "stars": stars, "language": lang,
                      "created": f"{y0}-04-02", "monthly": monthly})
    months = ["03-08", "01-17", "07-30", "09-20", "05-11", "11-02"]
    for i, r in enumerate(repos):
        r["created"] = f"{r['created'][:4]}-{months[i % 6]}"
    return {"login": login, "name": cfg.get("name") or login, "bio": "", "location": "",
            "joined": joined.isoformat(), "days": days, "repos": repos,
            "repo_created": [r["created"] for r in repos] + ["2026-02-03", "2026-10-21"]}


# --------------------------------------------------------------------------- #
# Seasons from data
# --------------------------------------------------------------------------- #
def user_seasons(data: dict, today: dt.date) -> list[dict]:
    joined = dt.date.fromisoformat(data["joined"])
    out = []
    for y in range(max(joined.year, today.year - 24), today.year + 1):
        ndays = 366 if calendar.isleap(y) else 365
        vals = [data["days"].get((dt.date(y, 1, 1) + dt.timedelta(i)).isoformat(), 0) for i in range(ndays)]
        frac = 1.0 if y < today.year else (today.timetuple().tm_yday / ndays)
        out.append({"label": y, "values": [float(v) for v in vals], "total": sum(vals), "frac": frac})
    return out


def repo_unit(repo: dict, today: dt.date) -> int:
    """Months per ring: young repos get a ring a month, so they still show growth."""
    c = dt.date.fromisoformat(repo["created"])
    age = (today.year - c.year) * 12 + today.month - c.month + 1
    return 12 if age >= 36 else 3 if age >= 12 else 1


def repo_seasons(repo: dict, today: dt.date) -> list[dict]:
    c = dt.date.fromisoformat(repo["created"])
    unit = repo_unit(repo, today)
    months = []
    y, m = (c.year, 1) if unit == 12 else (c.year, c.month)
    while (y, m) <= (today.year, today.month):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    counts = [float(repo["monthly"].get(k, 0)) for k in months]
    if unit == 12:  # months before the repo existed take the first real month's value
        first = next((i for i, k in enumerate(months) if k >= (c.year, c.month)), 0)
        counts = [counts[first]] * first + counts[first:]
    month_frac = (today.day - 1) / calendar.monthrange(today.year, today.month)[1]
    out = []
    for i in range(0, len(months), unit):
        vals = counts[i:i + unit]
        span = months[i:i + unit]
        frac = 1.0 if i + unit < len(months) else min(1.0, (len(span) - 1 + month_frac) / unit)
        out.append({"label": span[0][0] if unit == 12 else f"{span[0][0]}-{span[0][1]:02d}",
                    "values": vals if len(vals) > 1 else vals * 2, "total": sum(vals), "frac": frac})
    return out


def longest_pause(data: dict, today: dt.date):
    joined = dt.date.fromisoformat(data["joined"])
    best, cur, start = (0, None, None), 0, None
    d = joined + dt.timedelta(days=180)
    while d < today:
        if data["days"].get(d.isoformat(), 0) == 0:
            if cur == 0:
                start = d
            cur += 1
            if cur > best[0]:
                best = (cur, start, d)
        else:
            cur = 0
        d += dt.timedelta(1)
    return best


# --------------------------------------------------------------------------- #
# Callouts
# --------------------------------------------------------------------------- #
def place(callouts: list[dict], lo: float, hi: float, gap: float) -> None:
    """Keep labels near their feature, inside [lo, hi], at least `gap` apart."""
    callouts.sort(key=lambda c: c["want"])
    for c in callouts:
        c["y"] = min(max(c["want"], lo), hi)
    for i in range(1, len(callouts)):
        callouts[i]["y"] = max(callouts[i]["y"], callouts[i - 1]["y"] + gap)
    if callouts and callouts[-1]["y"] > hi:
        callouts[-1]["y"] = hi
        for i in range(len(callouts) - 2, -1, -1):
            callouts[i]["y"] = min(callouts[i]["y"], callouts[i + 1]["y"] - gap)


def draw_callouts(doc: Doc, cs: list[dict], theme: dict, left_x: float, right_x: float) -> str:
    out = []
    for c in cs:
        fx, fy, side, y = c["fx"], c["fy"], c["side"], c["y"]
        ex = left_x + 14 if side == "L" else right_x - 14
        tx = left_x if side == "L" else right_x
        lead = f'M{fx:.1f} {fy:.1f}L{ex:.1f} {y - 6:.1f}L{tx + (-6 if side == "L" else 6):.1f} {y - 6:.1f}'
        out.append(f'<path d="{lead}" fill="none" stroke="#1c120b" stroke-width="3" opacity=".35"/>'
                   f'<path d="{lead}" fill="none" stroke="{theme["line"]}" stroke-width="1.1"/>'
                   f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="5.5" fill="none" stroke="#1c120b" stroke-width="3" opacity=".35"/>'
                   f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="4.5" fill="none" stroke="{theme["line"]}" stroke-width="1.4"/>'
                   f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="1.6" fill="{theme["line"]}"/>')
        anchor = "end" if side == "L" else "start"
        tx2 = tx - 12 if side == "L" else tx + 12
        room = (tx2 - 40) if side == "L" else (1200 - 36 - tx2)
        ts = fit(c["title"], "italic", 21, room, 16)
        out.append(doc.text(c["title"], tx2, y, ts, "italic", fill=theme["text"], anchor=anchor))
        for k, line in enumerate(wrap(c["sub"], "body", 17, room, 2)):
            out.append(doc.text(line, tx2, y + 25 + k * 22, 17, "body", fill=theme["muted"], anchor=anchor))
    return '<g class="late">' + "".join(out) + "</g>"


# --------------------------------------------------------------------------- #
# Plates
# --------------------------------------------------------------------------- #
CSS = ("<style>"
       ".ring{transform-box:view-box;transform-origin:var(--o);animation:grow .9s cubic-bezier(.2,.75,.25,1) both}"
       "@keyframes grow{from{opacity:0;transform:scale(.9)}}"
       ".late{animation:fade .8s both;animation-delay:var(--late)}"
       "@keyframes fade{from{opacity:0}}"
       ".carve{animation:fade .6s both}"
       "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
       "</style>")


def hero(data: dict, cfg: dict, theme: dict, today: dt.date, names: list[str] | None = None,
         season: str = "", sprout: bool = False) -> tuple[str, list[str]]:
    W, H = 1200, 860
    doc = Doc()
    seasons = user_seasons(data, today)
    cx, cy, R = 640, 460, 268
    g = grow_user(seasons, R, data["login"])
    rings = g["rings"]
    n = len(rings)

    pause = longest_pause(data, today)
    crack = None
    if pause[0] >= 14 and pause[1]:
        mid = pause[1] + (pause[2] - pause[1]) / 2
        ri = next(i for i, s in enumerate(seasons) if s["label"] == mid.year)
        ndays = 366 if calendar.isleap(mid.year) else 365
        crack = (int(M * (mid.timetuple().tm_yday - 1) / ndays) % M, ri)

    late_at = 0.15 + n * 0.14 + 0.4
    p = [f'<g style="--o:{cx}px {cy}px;--late:{late_at:.2f}s">',
         draw_section(cx, cy, g, seeded(data["login"] + "w"), F.BARK, "h", crack=crack)]
    edge, bark = F.edges(g, F.BARK, data["login"] + "w")
    light = theme is THEMES["light"]
    fx_svg, blocked = F.season_fx(season, cx, cy, edge, bark, random.Random(today.toordinal()), light, sprout)
    p.append(fx_svg)
    knot_svg, knot_cands = F.knots(cx, cy, seasons, g, edge, data["repos"])
    p.append(knot_svg)
    carved_svg, carved = F.carve(doc, cx, cy, edge, bark, names or [], blocked, late_at + .4)
    p.append(carved_svg)

    # name block
    name = data["name"]
    ns = fit(name, "display", 86, 640, 44)
    p.append(doc.text(name, 56, 122, ns, "display", fill=theme["text"], tracking=-1.2))
    y = 172
    for line in wrap(cfg.get("tagline") or data.get("bio", ""), "body", 23, 360, 3):
        p.append(doc.text(line, 58, y, 23, "body", fill=theme["text"]))
        y += 32
    meta = [m for m in (cfg.get("location") or data.get("location"), cfg.get("status")) if m]
    y += 8
    for m in meta:
        p.append(doc.text(m, 58, y, 19, "italic", fill=theme["muted"]))
        y += 27

    # callouts
    bark_x = [xy(cx, cy, bark[j], j)[0] for j in range(M)]
    edge_l, edge_r = min(bark_x) - 26, max(bark_x) + 26
    cs = []
    joined = dt.date.fromisoformat(data["joined"])
    cs.append({"fx": cx, "fy": cy, "pith": True, "title": "Joined GitHub",
               "sub": f"{month_name(joined.month)} {joined.year}"})
    complete = [i for i, r in enumerate(rings) if r["frac"] >= 1]
    if complete:
        wi = max(complete, key=lambda i: seasons[i]["total"])
        r = rings[wi]
        j = max(range(M), key=lambda j: r["outer"][j] - r["inner"][j])
        fx, fy = xy(cx, cy, (r["inner"][j] + r["outer"][j]) / 2, j)
        cs.append({"fx": fx, "fy": fy, "title": f"Widest ring, {seasons[wi]['label']}",
                   "sub": f"{seasons[wi]['total']:,} contributions"})
    if crack:
        j0, _ = crack
        fx, fy = xy(cx, cy, (rings[-1]["outer"][j0] + 12), j0)
        a_, b_ = pause[1], pause[2]
        span = (a_.strftime("%B %Y") if (a_.year, a_.month) == (b_.year, b_.month)
                else f"{a_.strftime('%b')} to {b_.strftime('%b %Y')}" if a_.year == b_.year
                else f"{a_.strftime('%b %Y')} to {b_.strftime('%b %Y')}")
        cs.append({"fx": fx, "fy": fy, "title": f"Longest break, {pause[0]} days", "sub": span})
    cur = rings[-1]
    if cur["frac"] < 1:
        jt = max(0, int(cur["frac"] * M) - 6)
        fx, fy = xy(cx, cy, (cur["inner"][jt] + cur["outer"][jt]) / 2, jt)
        cs.append({"fx": fx, "fy": fy, "title": f"{seasons[-1]['label']}, still growing",
                   "sub": f"{seasons[-1]['total']:,} contributions so far"})
    # Left column holds the name and legend, so only features well left of centre
    # (and the pith) label on the left; everything else labels on the right.
    for c in cs:
        c["side"] = "L" if (c.get("pith") or c["fx"] < cx - R * .35) else "R"
        c["want"] = c["fy"] + 6
    L = [c for c in cs if c["side"] == "L"]
    Rr = [c for c in cs if c["side"] == "R"]
    if L:
        place(L, max(y + 70, 330), 640, 78)
    if Rr:
        place(Rr, 150, 800, 78)
    p.append(draw_callouts(doc, L + Rr, theme, edge_l, edge_r))
    avoid = [(40, 40, 56 + face("display").width(name, ns), y)]  # name block
    for c in L + Rr:
        w = max(face("italic").width(c["title"], 21), face("body").width(c["sub"], 17))
        x0 = (edge_l - 12 - w) if c["side"] == "L" else (edge_r + 12)
        avoid.append((x0, c["y"] - 22, x0 + w, c["y"] + 50))
    avoid.append((40, 690, 380, 790))  # legend

    # core sample: the legend
    ky = 720
    for line in wrap("Read from the centre out: one ring for each year, wider for busier years.",
                     "italic", 17, 300, 2):
        p.append(doc.text(line, 58, ky, 17, "italic", fill=theme["muted"]))
        ky += 23
    sx, sw, sy, sh = 58, 300, ky + 4, 20
    mean_w = [sum(r["outer"][j] - r["inner"][j] for j in range(M)) / M for r in rings]
    tot_w = sum(mean_w) or 1
    xx = sx
    core, labels = [f'<g class="late">'], []
    for i, mw in enumerate(mean_w):
        segw = sw * mw / tot_w
        sap = i >= n - max(2, round(n * .4))
        col = WOOD["fresh"] if rings[i]["frac"] < 1 else lerp_hex(*(WOOD["sap_early"] if sap else WOOD["heart_early"]), .5)
        late = lerp_hex(*(WOOD["sap_late"] if sap else WOOD["heart_late"]), .5)
        core.append(f'<rect x="{xx:.1f}" y="{sy}" width="{segw:.1f}" height="{sh}" fill="{col}"/>')
        if rings[i]["frac"] >= 1:
            core.append(f'<rect x="{xx + segw * .82:.1f}" y="{sy}" width="{segw * .18:.1f}" height="{sh}" fill="{late}"/>')
        labels.append((xx + segw / 2, str(seasons[i]["label"]), i in (0, n - 1)))
        xx += segw
    core.append(f'<rect x="{sx + sw:.1f}" y="{sy}" width="8" height="{sh}" fill="{WOOD["bark"]}"/>')
    last_x = -1e9
    keep = [l for l in labels if l[2]] + [l for l in labels if not l[2]]
    shown = []
    for x, t, must in keep:  # ends first, then whatever fits between them
        if all(abs(x - sx2) >= 40 for sx2 in shown):
            shown.append(x)
            core.append(doc.text(t, x, sy + sh + 20, 14, "body", fill=theme["muted"], anchor="middle"))
    core.append("</g>")
    p += core
    p.append(F.knot_labels(doc, cx, cy, knot_cands, bark, theme, avoid, W, H))

    total = sum(s["total"] for s in seasons)
    title = (f"{name}: {n} years on GitHub drawn as tree rings, {total:,} contributions in all. "
             + " ".join(f"{c['title']}: {c['sub']}." for c in cs))
    if carved:
        title += f" Carved in the bark: {', '.join('@' + c for c in carved)}."
    defs = shadow_def("h") + F.SEASON_DEFS
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>{CSS}'
            f'<defs>{defs}</defs>{doc.defs_block()}{"".join(p)}</g></svg>'), carved


def repo_age_months(repo: dict, today: dt.date) -> int:
    c = dt.date.fromisoformat(repo["created"])
    return (today.year - c.year) * 12 + today.month - c.month + 1


def specimen(repo: dict, theme: dict, today: dt.date, idx: int, max_age: int) -> str:
    W, H = 600, 300
    doc = Doc()
    seasons = repo_seasons(repo, today)
    n = len(seasons)
    R = 56 + 44 * min(math.sqrt(repo_age_months(repo, today) / max(max_age, 1)), 1)
    cx, cy = 132, 150
    g = grow(seasons, R, seeded(repo["full"]), sigma=45, vary=.25, taper=.06, floor=.6, ecc_amt=.12)
    late = 0.15 + n * 0.14 + .3
    p = [f'<g style="--o:{cx}px {cy}px;--late:{late:.2f}s">',
         draw_section(cx, cy, g, seeded(repo["full"] + "w"), 9, f"s{idx}", heartwood=n >= 5)]
    tx = 282
    ns = fit(repo["name"], "display", 36, 300, 22)
    p.append(doc.text(repo["name"], tx, 108, ns, "display", fill=theme["text"], tracking=-.4))
    c = dt.date.fromisoformat(repo["created"])
    y0 = c.year
    unit = {1: "month", 3: "quarter", 12: "year"}[repo_unit(repo, today)]
    tail = ", ".join(x for x in (repo["language"], f"{fmt_n(repo['stars'])} star{'s' if repo['stars'] != 1 else ''}") if x)
    meta_lines = [f"Branched {c.strftime('%B %Y')}", "1 ring so far" if n == 1 else f"{n} rings, one a {unit}"]
    meta_lines += [tail] if tail else []
    desc_lines = wrap(repo["description"] or "No description yet.", "body", 18, 284, 3)
    y = 142
    for line in desc_lines:
        p.append(doc.text(line, tx, y, 18, "body", fill=theme["text"]))
        y += 25
    y += 14
    for line in meta_lines:
        p.append(doc.text(line, tx, y, 16, "italic", fill=theme["muted"]))
        y += 23
    title = f"{repo['name']}: {repo['description']} Grown since {y0}; {repo['stars']} stars. Opens the repository."
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>{CSS}'
            f'<defs>{shadow_def(f"s{idx}")}</defs>{doc.defs_block()}{"".join(p)}</g></svg>')


# --------------------------------------------------------------------------- #
# README
# --------------------------------------------------------------------------- #
def pic(name: str, alt: str, width: str, href: str | None = None) -> str:
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="generated/{name}-dark.svg">'
           f'<source media="(prefers-color-scheme: light)" srcset="generated/{name}-light.svg">'
           f'<img src="generated/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>')
    return f'<a href="{href}">{img}</a>' if href else img


def update_readme(data: dict, years: int, repo: str, guestbook: dict | None, archive: bool) -> None:
    alt = f"{data['name']}: {years} years on GitHub, drawn as tree rings"
    rows = [f'<p>{pic("rings", alt, "100%")}</p>']
    links = []
    if guestbook is not None:
        n = guestbook["count"]
        links.append(f'<a href="{F.carve_link(repo)}"><b>Carve your name in this tree</b></a>')
        if n:
            links.append(f'<a href="GUESTBOOK.md">{n} {"person has" if n == 1 else "people have"} so far</a>')
    if archive:
        links.append('<a href="rings/README.md">Rings archive</a>')
    if links:
        rows.append('<p align="center">' + " &emsp; ".join(links) + "</p>")
    tiles = [pic(f"repo-{i}", f"{r['name']}: {r['description']}", "50%", r["url"])
             for i, r in enumerate(data["repos"])]
    if tiles:
        rows.append("<p>" + "".join(tiles) + "</p>")
    block = "\n\n".join(rows)
    path = ROOT / "README.md"
    text = path.read_text() if path.exists() else "<!-- rings:start -->\n<!-- rings:end -->\n"
    path.write_text(re.sub(r"<!-- rings:start -->.*?<!-- rings:end -->",
                           lambda _: f"<!-- rings:start -->\n{block}\n<!-- rings:end -->", text, flags=re.S))


def env_overrides(cfg: dict) -> dict:
    """Settings from the GitHub Action's inputs (GR_*), over profile.config.json."""
    out = dict(cfg)
    for key, env in [("name", "GR_NAME"), ("tagline", "GR_TAGLINE"), ("location", "GR_LOCATION"),
                     ("status", "GR_STATUS"), ("hemisphere", "GR_HEMISPHERE")]:
        if os.environ.get(env):
            out[key] = os.environ[env]
    if os.environ.get("GR_FEATURED"):
        out["featured"] = [x.strip() for x in os.environ["GR_FEATURED"].split(",") if x.strip()]
    for key, env in [("guestbook", "GR_GUESTBOOK"), ("seasons", "GR_SEASONS"), ("archive", "GR_ARCHIVE")]:
        v = os.environ.get(env, "").strip().lower()
        if v in ("true", "false"):
            out[key] = v == "true"
    return out


DEMO_GUESTS = ["mosswright", "tern-labs", "quietbyte", "jules-ok", "ferrofox", "pinecone42", "ada-r", "lowtide"]


def main() -> None:
    global ROOT, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="made-up history, no network")
    ap.add_argument("--repo-root", default=".", help="the profile repository to write into")
    ap.add_argument("--config", help="defaults to <repo-root>/profile.config.json")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (for previews)")
    ap.add_argument("--data", help="draw from a saved history JSON instead of the API (for testing)")
    a = ap.parse_args()
    ROOT = Path(a.repo_root).resolve()
    OUT = ROOT / "generated"
    cfg_path = Path(a.config) if a.config else ROOT / "profile.config.json"
    cfg = env_overrides(json.loads(cfg_path.read_text()) if cfg_path.exists() else {})
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    use_guestbook = cfg.get("guestbook", True)
    use_seasons = cfg.get("seasons", True)
    use_archive = cfg.get("archive", True)
    repo = os.environ.get("GITHUB_REPOSITORY") or f"{cfg.get('login', 'your-username')}/{cfg.get('login', 'your-username')}"

    if a.data:
        data = json.loads(Path(a.data).read_text())
        for r in data["repos"]:
            r["monthly"] = {tuple(int(x) for x in k.split("-")): v for k, v in r["monthly"].items()}
        book = F.load_guestbook(ROOT)
    elif a.demo:
        data = demo(cfg, today)
        book = F.load_guestbook(ROOT) or [{"login": n, "date": "2026-12-01", "issue": 0} for n in DEMO_GUESTS]
    else:
        token = os.environ.get("GITHUB_TOKEN")
        login = os.environ.get("GITHUB_REPOSITORY_OWNER") or cfg.get("login")
        if not token or not login:
            sys.exit("Set GITHUB_TOKEN, and 'login' in profile.config.json when running locally; or use --demo")
        if use_guestbook and os.environ.get("GR_REPO_TOKEN") and os.environ.get("GITHUB_REPOSITORY"):
            added = F.process_guestbook(ROOT, repo, os.environ["GR_REPO_TOKEN"], cfg, today)
            if added:
                print("Carved:", ", ".join(added))
        book = F.load_guestbook(ROOT)
        data = fetch(login, token, cfg, today)

    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    season = F.season_of(today, cfg.get("hemisphere", "north")) if use_seasons else ""
    sprout = use_seasons and F.is_anniversary(dt.date.fromisoformat(data["joined"]), today)
    names = [e["login"] for e in book] if use_guestbook else []
    max_rings = max((repo_age_months(r, today) for r in data["repos"]), default=1)
    carved = []
    for tname, theme in THEMES.items():
        FACES.clear()
        svg, carved = hero(data, cfg, theme, today, ["@" + n for n in names], season, sprout)
        (OUT / f"rings-{tname}.svg").write_text(svg)
        for i, r in enumerate(data["repos"]):
            (OUT / f"repo-{i}-{tname}.svg").write_text(specimen(r, theme, today, i, max_rings))
    if use_guestbook and book:
        F.write_guestbook_page(ROOT, book, [c.lstrip("@") for c in carved], data["name"])
    done = F.write_archive(ROOT, data, today) if use_archive else []
    years = len(user_seasons(data, today))
    update_readme(data, years, repo, {"count": len(book)} if use_guestbook else None, bool(done))
    print(f"Grew {years} rings and {len(data['repos'])} branches; {len(carved)} names in the bark; "
          f"season {season or 'off'}; archive {done[-1] if done else 'none'}")


if __name__ == "__main__":
    main()
