#!/usr/bin/env python3
"""Draw a GitHub profile as an engineering drawing of your year.

Reads profile.config.json, pulls your public GitHub data through the GraphQL API,
and writes dark and light SVGs to generated/ plus the tile block in README.md.

Text is converted to vector outlines (shaped with HarfBuzz, so kerning is right),
so the lettering looks identical on every OS and needs no web fonts, which
GitHub's image sandbox would block anyway.

Usage:
  GITHUB_TOKEN=... python scripts/generate.py          # real data
  python scripts/generate.py --demo                    # made-up data, no network
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import re
import sys
import urllib.request
from html import escape
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
OUT = ROOT / "generated"

# --------------------------------------------------------------------------- #
# Themes
# --------------------------------------------------------------------------- #
THEMES = {
    "dark": {  # cyanotype: Prussian-blue paper, pale ink, red pencil
        "paper": "#143a7b",
        "ink": "#e6eefb",
        "red": "#ff8a73",
    },
    "light": {  # blue ink on drafting film
        "paper": "#f4f7fb",
        "ink": "#173f86",
        "red": "#d2412c",
    },
}

# --------------------------------------------------------------------------- #
# Type: HarfBuzz shaping + glyph outlines
# --------------------------------------------------------------------------- #
class Face:
    def __init__(self, style: str):
        self.subs = []
        for sub in ("latin", "latin-ext"):
            path = FONTS / f"archivo-{style}-{sub}.ttf"
            tt = TTFont(path)
            blob = hb.Blob.from_file_path(str(path))
            hbface = hb.Face(blob)
            font = hb.Font(hbface)
            self.subs.append({
                "key": f"{style}{sub.replace('-', '')}",
                "tt": tt,
                "hb": font,
                "cmap": tt.getBestCmap(),
                "order": tt.getGlyphOrder(),
                "gs": tt.getGlyphSet(),
            })
        self.upm = self.subs[0]["tt"]["head"].unitsPerEm
        self._paths: dict[str, str] = {}

    def _runs(self, text: str):
        """Split text into runs that one subset font can render."""
        runs = []
        for ch in text:
            idx = 0
            for i, s in enumerate(self.subs):
                if ord(ch) in s["cmap"]:
                    idx = i
                    break
            if runs and runs[-1][0] == idx:
                runs[-1][1] += ch
            else:
                runs.append([idx, ch])
        return runs

    def shape(self, text: str):
        """Return [(glyph_id_key, x_advance_units, glyph_name, sub_index)]."""
        out = []
        for idx, run in self._runs(text):
            s = self.subs[idx]
            buf = hb.Buffer()
            buf.add_str(run)
            buf.guess_segment_properties()
            hb.shape(s["hb"], buf, {"kern": True, "liga": True})
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
                name = s["order"][info.codepoint]
                out.append((idx, name, pos.x_offset, pos.x_advance))
        return out

    def width(self, text: str, size: float, tracking: float = 0) -> float:
        units = sum(g[3] for g in self.shape(text))
        n = len(text)
        return units * size / self.upm + tracking * max(n - 1, 0)

    def glyph_path(self, idx: int, name: str) -> str:
        key = (idx, name)
        if key not in self._paths:
            s = self.subs[idx]
            pen = SVGPathPen(s["gs"])
            s["gs"][name].draw(pen)
            self._paths[key] = pen.getCommands()
        return self._paths[key]


FACES: dict[str, Face] = {}


def face(style: str) -> Face:
    if style not in FACES:
        FACES[style] = Face(style)
    return FACES[style]


class Doc:
    """Collects glyph <path> defs so each glyph is stored once per SVG."""

    def __init__(self):
        self.defs: dict[str, str] = {}

    def text(self, s: str, x: float, y: float, size: float, style: str = "body",
             fill: str = "var(--ink)", anchor: str = "start", tracking: float = 0,
             extra: str = "", opacity: float | None = None) -> str:
        if not s:
            return ""
        f = face(style)
        k = size / f.upm
        w = f.width(s, size, tracking)
        if anchor == "middle":
            x -= w / 2
        elif anchor == "end":
            x -= w
        uses, pen = [], 0.0
        track_units = tracking / k
        for idx, name, xoff, adv in f.shape(s):
            gid = f"{f.subs[idx]['key']}_{re.sub(r'[^A-Za-z0-9]', '_', name)}"
            d = f.glyph_path(idx, name)
            if d:
                if gid not in self.defs:
                    self.defs[gid] = f'<path id="{gid}" d="{d}"/>'
                uses.append(f'<use href="#{gid}" x="{pen + xoff:.0f}"/>')
            pen += adv + track_units
        op = f' opacity="{opacity}"' if opacity is not None else ""
        return (f'<g transform="translate({x:.2f},{y:.2f}) scale({k:.5f},{-k:.5f})" '
                f'fill="{fill}"{op} {extra}>{"".join(uses)}</g>')

    def defs_block(self) -> str:
        return "<defs>" + "".join(self.defs.values()) + "</defs>"


def fit(s: str, style: str, size: float, max_w: float, min_size: float) -> float:
    """Largest size <= size at which s fits max_w."""
    f = face(style)
    while size > min_size and f.width(s, size) > max_w:
        size -= 1
    return size


def wrap(s: str, style: str, size: float, max_w: float, max_lines: int) -> list[str]:
    f = face(style)
    words, lines, cur = (s or "").split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if f.width(trial, size) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and f.width(last + "…", size) > max_w:
            last = last[:-1].rstrip()
        lines[-1] = last.rstrip(",.;:") + "…"
    return lines


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name login bio location followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes { ... on Repository {
        name nameWithOwner description url stargazerCount forkCount pushedAt
        primaryLanguage { name }
      } }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER,
                 isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name nameWithOwner description url stargazerCount forkCount pushedAt
        primaryLanguage { name }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def gql(token: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-drawing"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def simplify_repo(r: dict) -> dict:
    return {
        "name": r["name"],
        "full": r["nameWithOwner"],
        "description": r.get("description") or "",
        "url": r["url"],
        "stars": r["stargazerCount"],
        "forks": r["forkCount"],
        "pushed": r["pushedAt"][:10],
        "language": (r.get("primaryLanguage") or {}).get("name") or "",
    }


def fetch(login: str, token: str, cfg: dict) -> dict:
    user, repos, cursor = None, [], None
    while True:
        u = gql(token, {"login": login, "cursor": cursor})
        if u is None:
            raise SystemExit(f"No GitHub user named {login}")
        user = user or u
        repos += u["repositories"]["nodes"]
        page = u["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]

    days = [(d["date"], d["contributionCount"])
            for w in user["contributionsCollection"]["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]

    exclude = set(cfg.get("excludeLanguages", []))
    langs: dict[str, int] = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n not in exclude:
                langs[n] = langs.get(n, 0) + e["size"]

    by_name = {r["name"].lower(): r for r in repos}
    featured_names = cfg.get("featured") or []
    if featured_names:
        featured = [by_name[n.lower()] for n in featured_names if n.lower() in by_name]
    else:
        featured = [r for r in user["pinnedItems"]["nodes"] if r]
    if not featured:
        featured = sorted(repos, key=lambda r: -r["stargazerCount"])[:4]

    others = [r for r in repos if r["name"].lower() != login.lower()]
    recent = max(others, key=lambda r: r["pushedAt"], default=None)

    return {
        "login": user["login"],
        "name": cfg.get("name") or user["name"] or user["login"],
        "bio": user.get("bio") or "",
        "location": user.get("location") or "",
        "followers": user["followers"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "days": days,
        "languages": sorted(langs.items(), key=lambda kv: -kv[1]),
        "featured": [simplify_repo(r) for r in featured[:6]],
        "recent": simplify_repo(recent) if recent else None,
    }


def demo(cfg: dict) -> dict:
    rnd = random.Random(7)
    login = cfg.get("login") or "your-username"
    today = dt.date(2026, 12, 16)
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    days, d = [], start
    weekday_bias = [0.9, 1.25, 1.35, 1.2, 1.0, 0.35, 0.3]  # Mon..Sun
    while d <= today:
        week = (d - start).days // 7
        season = 0.6 + 0.5 * math.sin(week / 53 * math.pi * 2.2 + 0.6) + week / 90
        vacation = 30 <= week <= 32
        lam = 0 if vacation else max(0.0, season * weekday_bias[d.weekday()] * 7.5)
        c = 0 if rnd.random() < 0.18 else int(rnd.expovariate(1 / lam)) if lam else 0
        if rnd.random() < 0.012:
            c += rnd.randint(18, 30)
        days.append((d.isoformat(), c))
        d += dt.timedelta(days=1)
    names = cfg.get("featured") or ["tidewater", "quillmark", "lattice-ui", "pgsnap"]
    descs = [
        "Streaming change-data-capture from Postgres to anything that speaks HTTP.",
        "A tiny Markdown editor that keeps your notes as plain files in git.",
        "Accessible headless React components with zero runtime styling.",
        "Point-in-time snapshots of Postgres schemas for painless code review.",
    ]
    langs = ["Go", "TypeScript", "TypeScript", "Rust"]
    stars = [1840, 912, 436, 128]
    featured = [{
        "name": n, "full": f"{login}/{n}", "description": descs[i % 4],
        "url": f"https://github.com/{login}/{n}", "stars": stars[i % 4],
        "forks": stars[i % 4] // 9, "pushed": f"2026-12-{(14 - i * 3):02d}",
        "language": langs[i % 4],
    } for i, n in enumerate(names[:6])]
    return {
        "login": login,
        "name": cfg.get("name") or login,
        "followers": 412,
        "stars": 3516,
        "days": days,
        "languages": [("TypeScript", 820_000), ("Go", 540_000), ("Rust", 210_000),
                      ("Python", 120_000), ("Shell", 40_000), ("Dockerfile", 12_000)],
        "featured": featured,
        "recent": featured[0],
    }


# --------------------------------------------------------------------------- #
# Derived numbers
# --------------------------------------------------------------------------- #
def derive(data: dict) -> dict:
    days = data["days"]
    total = sum(c for _, c in days)
    peak = max(days, key=lambda x: x[1]) if days else ("", 0)
    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    cur, seq = 0, list(days)
    if seq and seq[-1][1] == 0:
        seq = seq[:-1]  # today may simply not have commits yet
    for _, c in reversed(seq):
        if not c:
            break
        cur += 1
    wk = [0.0] * 7
    n = [0] * 7
    for ds, c in days:
        i = dt.date.fromisoformat(ds).weekday()
        wk[i] += c
        n[i] += 1
    avg = [wk[i] / n[i] if n[i] else 0 for i in range(7)]
    return {"total": total, "peak": peak, "longest": longest, "current": cur, "weekday": avg}


def mix(theme: dict, a: float) -> str:
    """Ink laid over paper at opacity a, as a solid colour."""
    p = [int(theme["paper"][i:i + 2], 16) for i in (1, 3, 5)]
    k = [int(theme["ink"][i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(pp + (kk - pp) * a):02x}" for pp, kk in zip(p, k))


def fmt_n(n: int) -> str:
    if n >= 10_000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return f"{n:,}"


def fmt_d(iso: str) -> str:
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b')} {d.year}"


def fmt_dm(iso: str) -> str:
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b')}"


# --------------------------------------------------------------------------- #
# Shared drawing bits
# --------------------------------------------------------------------------- #
def css(theme: dict, extra: str = "") -> str:
    return (
        "<style>"
        f":root{{--paper:{theme['paper']};--ink:{theme['ink']};--red:{theme['red']}}}"
        f"{extra}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )


def sheet(w: int, h: int, minor: int = 20, major: int = 100, gid: str = "grid") -> str:
    """Paper, drafting grid and frame; 8px transparent margin outside the frame."""
    return f"""
<pattern id="{gid}m" width="{minor}" height="{minor}" patternUnits="userSpaceOnUse">
  <path d="M{minor} 0H0V{minor}" fill="none" stroke="var(--ink)" stroke-width=".5" opacity=".07"/></pattern>
<pattern id="{gid}M" width="{major}" height="{major}" patternUnits="userSpaceOnUse">
  <rect width="{major}" height="{major}" fill="url(#{gid}m)"/>
  <path d="M{major} 0H0V{major}" fill="none" stroke="var(--ink)" stroke-width=".7" opacity=".12"/></pattern>
<rect x="8" y="8" width="{w - 16}" height="{h - 16}" fill="var(--paper)"/>
<rect x="8" y="8" width="{w - 16}" height="{h - 16}" fill="url(#{gid}M)"/>
<rect x="16.5" y="16.5" width="{w - 33}" height="{h - 33}" fill="none" stroke="var(--ink)" stroke-width="1.2" opacity=".85"/>
"""


HATCHES = ["solid", "diag", "cross", "dots", "horiz", "open"]


def hatch_defs() -> str:
    s = 'stroke="var(--ink)" stroke-width="1.3"'
    return f"""
<pattern id="h-solid" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="var(--ink)" opacity=".85"/></pattern>
<pattern id="h-diag" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V7" {s}/></pattern>
<pattern id="h-cross" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V8M0 0H8" {s}/></pattern>
<pattern id="h-dots" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.25" fill="var(--ink)"/></pattern>
<pattern id="h-horiz" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0 3H6" {s}/></pattern>
<pattern id="h-open" width="6" height="6" patternUnits="userSpaceOnUse"><rect width="6" height="6" fill="none"/></pattern>
"""


def svg(w: int, h: int, title: str, body: str, doc: Doc, theme: dict, extra_css: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">'
            f"<title>{escape(title)}</title>{css(theme, extra_css)}{doc.defs_block()}{body}</svg>")


# --------------------------------------------------------------------------- #
# Hero: the year as an isometric city
# --------------------------------------------------------------------------- #
def hero(data: dict, der: dict, cfg: dict, theme: dict) -> str:
    W, H = 1200, 680
    doc = Doc()
    days = data["days"]
    # Calendar grid: weeks start on Sunday in GitHub's calendar
    first = dt.date.fromisoformat(days[0][0])
    cells = []
    for ds, c in days:
        d = dt.date.fromisoformat(ds)
        idx = (d - first).days + (first.weekday() + 1) % 7
        cells.append((idx // 7, idx % 7, c, ds))
    nweeks = max(w for w, *_ in cells) + 1

    s = 14.0
    cx, cy = s * math.cos(math.pi / 6), s * 0.5
    ox = 1150 - (nweeks + 7) * cx
    oy = 560.0
    hmax = 150.0
    mx = max(der["peak"][1], 1)

    def P(w, d, z=0.0):
        return ox + (w + d) * cx, oy + (d - w) * cy - z

    def poly(pts, **attrs):
        a = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
        return '<path d="M' + "L".join(f"{x:.0f} {y:.0f}" if abs(x - round(x)) < .05 and abs(y - round(y)) < .05 else f"{x:.1f} {y:.1f}" for x, y in pts) + f'Z" {a}/>'

    parts = []
    # ground slab outline
    parts.append(poly([P(0, 0), P(nweeks, 0), P(nweeks, 7), P(0, 7)],
                      fill="var(--ink)", fill_opacity=".04", stroke="var(--ink)",
                      stroke_width=".8", stroke_dasharray="4 3", opacity=".7"))

    towers = []
    for w, d, c, ds in sorted(cells, key=lambda t: (t[1] - t[0], t[0])):
        if c == 0:
            parts.append(poly([P(w + .35, d + .35), P(w + .65, d + .35), P(w + .65, d + .65), P(w + .35, d + .65)],
                              fill="var(--ink)", opacity=".22"))
            continue
        t = (c / mx) ** 0.75
        h = 5 + hmax * t
        top = [P(w, d, h), P(w + 1, d, h), P(w + 1, d + 1, h), P(w, d + 1, h)]
        left = [P(w, d, 0), P(w, d + 1, 0), P(w, d + 1, h), P(w, d, h)]
        front = [P(w, d + 1, 0), P(w + 1, d + 1, 0), P(w + 1, d + 1, h), P(w, d + 1, h)]
        st = f'stroke="{theme["ink"]}" stroke-width=".7" stroke-linejoin="round"'
        g = (f'<g class="t" style="animation-delay:{0.25 + w * 0.028:.3f}s" {st}>'
             + poly(left, fill=mix(theme, .16))
             + poly(front, fill=mix(theme, .32))
             + poly(top, fill=mix(theme, .45 + .5 * t))
             + "</g>")
        parts.append(g)
        towers.append((w, d, c, ds, h))

    # Month labels lying on the ground plane, along the front edge
    iso = "matrix(0.866,-0.5,0.866,0.5,{x:.1f},{y:.1f})"
    seen = set()
    for w, d, c, ds in cells:
        m = ds[:7]
        if d == 0 and m not in seen and ds[8:] <= "07":
            seen.add(m)
            if w > nweeks - 2:
                continue
            x, y = P(w, 7.45)
            label = dt.date.fromisoformat(ds).strftime("%b")
            parts.append(f'<g transform="{iso.format(x=x, y=y)}">'
                         + doc.text(label, 0, 13, 15, "note", opacity=.8) + "</g>")

    # Dimension line along the whole year
    a, b = P(0, 9.6), P(nweeks, 9.6)
    a1, b1 = P(0, 7.2), P(nweeks, 7.2)
    a2, b2 = P(0, 10.2), P(nweeks, 10.2)
    ux, uy = (b[0] - a[0]), (b[1] - a[1])
    L = math.hypot(ux, uy)
    ux, uy = ux / L, uy / L
    ah = lambda p, sgn: (f'<path d="M{p[0]:.1f} {p[1]:.1f}l{sgn * (ux * 11 - uy * 3.5):.1f} {sgn * (uy * 11 + ux * 3.5):.1f}'
                         f'l{sgn * (uy * 7):.1f} {sgn * (-ux * 7):.1f}Z" fill="var(--ink)"/>')
    parts.append(f'<g opacity=".85"><path d="M{a1[0]:.1f} {a1[1]:.1f}L{a2[0]:.1f} {a2[1]:.1f}M{b1[0]:.1f} {b1[1]:.1f}L{b2[0]:.1f} {b2[1]:.1f}'
                 f'M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="var(--ink)" stroke-width=".9"/>'
                 + ah(a, 1) + ah(b, -1) + "</g>")
    dim = f"{fmt_n(der['total'])} contributions in the last year"
    mid = P(nweeks / 2, 9.6)
    tw = face("strong").width(dim, 19)
    parts.append(f'<g transform="{iso.format(x=mid[0], y=mid[1])}">'
                 f'<rect x="{-tw / 2 - 8:.1f}" y="-13" width="{tw + 16:.1f}" height="24" fill="var(--paper)"/>'
                 + doc.text(dim, 0, 7, 19, "strong", anchor="middle") + "</g>")

    # Name block, top-left
    name = data["name"]
    nsize = fit(name, "display", 78, 600, 40)
    parts.append(doc.text(name, 60, 132, nsize, "display", tracking=-1.5))
    y = 186
    for line in wrap(cfg.get("tagline") or data.get("bio", ""), "body", 24, 520, 2):
        parts.append(doc.text(line, 62, y, 24, "body"))
        y += 33
    y += 14
    location = cfg.get("location") or data.get("location")
    if location:
        parts.append(doc.text(location, 62, y, 19, "note", opacity=.8))
        y += 28
    if data.get("recent"):
        r = data["recent"]
        parts.append(doc.text(f"Lately working on {r['name']}, last push {fmt_dm(r['pushed'])}",
                              62, y, 19, "note", opacity=.8))
        y += 28
    if cfg.get("status"):
        parts.append(f'<circle cx="69" cy="{y - 6}" r="5" fill="none" stroke="var(--red)" stroke-width="2"/>')
        parts.append(doc.text(cfg["status"], 84, y, 19, "strong", fill="var(--red)"))
        y += 28
    name_box = (40, 60, 60 + max(face("display").width(name, nsize), 540), y)

    # Red-pencil annotation on the busiest day
    if towers:
        pw, pd, pc, pds, ph = max(towers, key=lambda t: t[2])
        tx, ty = P(pw + .5, pd + .5, ph)
        l1 = f"Busiest day, {fmt_d(pds)}"
        l2 = f"{pc} contributions"
        lw = max(face("note").width(l1, 19), face("strong").width(l2, 21))
        ex, ey = tx - 70, ty - 64
        lx = ex - 10 - lw
        if lx < name_box[2] and ey - 30 < name_box[3]:  # would hit the name block
            ex, ey = tx + 60, ty - 70
            lx = ex + 10
        ex = max(min(ex, W - 40), 40)
        ey = max(ey, 60)
        anchor_l = lx < ex
        parts.append(
            f'<g class="note"><path class="lead" d="M{tx:.1f} {ty:.1f}L{ex + (0 if anchor_l else 0):.1f} {ey:.1f}"'
            f' stroke="var(--red)" stroke-width="1.6" fill="none" pathLength="1"/>'
            f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="7" fill="none" stroke="var(--red)" stroke-width="1.6"/>'
            + doc.text(l1, (ex - 10) if anchor_l else (ex + 10), ey - 26, 19, "note",
                       fill="var(--red)", anchor="end" if anchor_l else "start")
            + doc.text(l2, (ex - 10) if anchor_l else (ex + 10), ey + 2, 21, "strong",
                       fill="var(--red)", anchor="end" if anchor_l else "start")
            + "</g>")

    # Key, lower-left
    key = (f"One tower per day. Height follows that day's contributions; "
           f"the tallest is {der['peak'][1]}. Empty squares are days off.")
    ky = H - 16.5 - 30 - 24 * (len(wrap(key, "note", 17, 380, 3)) - 1)
    for line in wrap(key, "note", 17, 380, 3):
        parts.append(doc.text(line, 62, ky, 17, "note", opacity=.7))
        ky += 24

    # Title block, bottom-right corner of the frame
    bx, by, bw, bh = W - 16.5 - 420, H - 16.5 - 112, 420, 112
    tb = [f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="var(--paper)" stroke="var(--ink)" stroke-width="1.2"/>',
          f'<path d="M{bx + 210} {by}V{by + bh}M{bx} {by + 56}H{bx + bw}" stroke="var(--ink)" stroke-width=".8"/>']
    cellsx = [("Drawn by", f"@{data['login']}"), ("Updated", fmt_d(dt.date.today().isoformat())),
              ("Stars earned", fmt_n(data["stars"])), ("Followers", fmt_n(data["followers"]))]
    for i, (lab, val) in enumerate(cellsx):
        x0 = bx + 14 + (i % 2) * 210
        y0 = by + (i // 2) * 56
        tb.append(doc.text(lab, x0, y0 + 20, 15, "note", opacity=.7))
        vs = fit(val, "strong", 21, 182, 14)
        tb.append(doc.text(val, x0, y0 + 45, vs, "strong"))
    parts += tb

    anim = (".t{transform-box:fill-box;transform-origin:50% 100%;animation:rise .8s cubic-bezier(.2,.8,.2,1) both}"
            "@keyframes rise{from{transform:scaleY(0)}}"
            ".lead{stroke-dasharray:1;stroke-dashoffset:1;animation:draw .7s 2s ease-out forwards}"
            "@keyframes draw{to{stroke-dashoffset:0}}"
            ".note>g,.note>circle{opacity:0;animation:fade .5s 2.4s forwards}"
            "@keyframes fade{to{opacity:1}}")
    body = sheet(W, H, gid="hg") + "".join(parts)
    title = (f"{name}. {der['total']:,} GitHub contributions in the last year, drawn as an isometric city; "
             f"busiest day {fmt_d(der['peak'][0]) if der['peak'][0] else 'n/a'}.")
    return svg(W, H, title, body, doc, theme, anim)


# --------------------------------------------------------------------------- #
# Half sheets
# --------------------------------------------------------------------------- #
def rhythm(data: dict, der: dict, theme: dict) -> str:
    W, H = 600, 340
    doc = Doc()
    p = [sheet(W, H, gid="rg"), hatch_defs()]
    p.append(doc.text("Weekly rhythm", 40, 64, 24, "strong"))
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    avg = der["weekday"]
    mx = max(avg) or 1
    best = names[avg.index(max(avg))] if any(avg) else ""
    x0, base, bw, gap, hm = 40, 270, 30, 12, 150
    p.append(f'<path d="M{x0 - 6} {base}H{x0 + 7 * (bw + gap) - gap + 6}" stroke="var(--ink)" stroke-width="1"/>')
    for i, v in enumerate(avg):
        h = max(2, hm * v / mx)
        x = x0 + i * (bw + gap)
        fill = "url(#h-solid)" if names[i] == best else "url(#h-diag)"
        p.append(f'<rect x="{x}" y="{base - h:.1f}" width="{bw}" height="{h:.1f}" fill="{fill}" stroke="var(--ink)" stroke-width="1"/>')
        p.append(doc.text(names[i][0], x + bw / 2, base + 26, 17, "note", anchor="middle", opacity=.8))
    if best:
        full = {"Mon": "Mondays", "Tue": "Tuesdays", "Wed": "Wednesdays", "Thu": "Thursdays",
                "Fri": "Fridays", "Sat": "Saturdays", "Sun": "Sundays"}[best]
        p.append(doc.text(f"Busiest on {full}", 40, 96, 18, "note", opacity=.8))
    # streaks
    rx = 360
    p.append(f'<path d="M{rx - 24} 110V290" stroke="var(--ink)" stroke-width=".8" opacity=".5"/>')
    p.append(doc.text(str(der["current"]), rx, 190, 84, "display", tracking=-2))
    p.append(doc.text("day streak" if der["current"] == 1 else "days in a row", rx + 2, 222, 19, "body"))
    p.append(doc.text("right now", rx + 2, 246, 19, "body", opacity=.75))
    p.append(doc.text(f"Longest run: {der['longest']} days", rx + 2, 288, 17, "note", opacity=.8))
    title = f"Weekly rhythm: busiest on {best}. Current streak {der['current']} days, longest {der['longest']} days."
    return svg(W, H, title, "".join(p), doc, theme)


def languages(data: dict, theme: dict) -> str:
    W, H = 600, 340
    doc = Doc()
    p = [sheet(W, H, gid="lg"), hatch_defs()]
    p.append(doc.text("Languages", 40, 64, 24, "strong"))
    p.append(doc.text("Share of code across public repositories", 40, 96, 18, "note", opacity=.8))
    langs = data["languages"]
    total = sum(b for _, b in langs) or 1
    top = langs[:5]
    rest = sum(b for _, b in langs[5:])
    items = [(n, b / total) for n, b in top] + ([("Other", rest / total)] if rest else [])
    x, y, w, h = 40, 128, 520, 36
    cur = x
    for i, (n, frac) in enumerate(items):
        seg = w * frac
        p.append(f'<rect x="{cur:.1f}" y="{y}" width="{seg:.1f}" height="{h}" fill="url(#h-{HATCHES[i]})"/>')
        cur += seg
        if i < len(items) - 1:
            p.append(f'<path d="M{cur:.1f} {y - 8}V{y + h}" stroke="var(--ink)" stroke-width="1"/>')
    p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="var(--ink)" stroke-width="1.2"/>')
    p.append(f'<path d="M{x} {y - 8}V{y}M{x + w} {y - 8}V{y}" stroke="var(--ink)" stroke-width="1"/>')
    for i, (n, frac) in enumerate(items):
        col, row = i % 2, i // 2
        lx, ly = 40 + col * 270, 214 + row * 38
        p.append(f'<rect x="{lx}" y="{ly - 15}" width="22" height="18" fill="url(#h-{HATCHES[i]})" stroke="var(--ink)" stroke-width="1"/>')
        pct = f"{frac * 100:.0f}%" if frac >= .01 else "<1%"
        nm = n if face("body").width(n, 19) < 170 else wrap(n, "body", 19, 160, 1)[0]
        p.append(doc.text(nm, lx + 34, ly, 19, "body"))
        p.append(doc.text(pct, lx + 250, ly, 19, "strong", anchor="end"))
    title = "Languages: " + ", ".join(f"{n} {f * 100:.0f}%" for n, f in items)
    return svg(W, H, title, "".join(p), doc, theme)


def repo_card(r: dict, max_stars: int, theme: dict, idx: int) -> str:
    W, H = 600, 260
    doc = Doc()
    p = [sheet(W, H, gid=f"c{idx}"), hatch_defs()]
    nsize = fit(r["name"], "display", 32, 520, 20)
    p.append(doc.text(r["name"], 40, 72, nsize, "display", tracking=-.6))
    y = 108
    for line in wrap(r["description"] or "No description yet.", "body", 19, 520, 2):
        p.append(doc.text(line, 40, y, 19, "body", opacity=.92))
        y += 27
    # stars as a dimension line, proportional to the most-starred featured repo
    frac = math.sqrt(r["stars"] / max(max_stars, 1)) if r["stars"] else 0
    L = 90 + 430 * frac
    x0, yy = 40, 202
    p.append(f'<g stroke="var(--ink)" stroke-width="1"><path d="M{x0} {yy - 12}V{yy + 8}M{x0 + L:.1f} {yy - 12}V{yy + 8}M{x0} {yy}H{x0 + L:.1f}"/></g>'
             f'<path d="M{x0} {yy}l10 -3.5v7Z M{x0 + L:.1f} {yy}l-10 -3.5v7Z" fill="var(--ink)"/>')
    star = f"{fmt_n(r['stars'])} star" + ("" if r["stars"] == 1 else "s")
    sw = face("strong").width(star, 18)
    p.append(f'<rect x="{x0 + L / 2 - sw / 2 - 8:.1f}" y="{yy - 13}" width="{sw + 16:.1f}" height="24" fill="var(--paper)"/>')
    p.append(doc.text(star, x0 + L / 2, yy + 6, 18, "strong", anchor="middle"))
    meta = ", ".join(x for x in [r["language"], f"{fmt_n(r['forks'])} forks", f"updated {fmt_dm(r['pushed'])}"] if x)
    p.append(doc.text(meta, 40, 236, 16, "note", opacity=.75))
    p.append(doc.text(r["full"], W - 40, 236, 16, "note", anchor="end", opacity=.6))
    title = f"{r['name']}: {r['description']} {r['stars']} stars. Opens the repository."
    return svg(W, H, title, "".join(p), doc, theme)


# --------------------------------------------------------------------------- #
# README block
# --------------------------------------------------------------------------- #
def pic(name: str, alt: str, width: str, href: str | None = None) -> str:
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="generated/{name}-dark.svg">'
           f'<source media="(prefers-color-scheme: light)" srcset="generated/{name}-light.svg">'
           f'<img src="generated/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>')
    return f'<a href="{href}">{img}</a>' if href else img


def readme_block(data: dict, der: dict) -> str:
    # One paragraph, no whitespace between tiles: the 100% and 50% widths wrap the
    # rows by themselves, and the 8px margin inside each SVG gives even gutters.
    tiles = [pic("hero", f"{data['name']}: {der['total']:,} contributions in the last year, drawn as a city", "100%"),
             pic("rhythm", "Weekly rhythm and streaks", "50%"),
             pic("languages", "Languages used", "50%")]
    tiles += [pic(f"repo-{i}", f"{r['name']}: {r['description']}", "50%", r["url"])
              for i, r in enumerate(data["featured"])]
    return "<p>" + "".join(tiles) + "</p>"


def update_readme(block: str) -> None:
    path = ROOT / "README.md"
    text = path.read_text() if path.exists() else "<!-- profile:start -->\n<!-- profile:end -->\n"
    new = re.sub(r"<!-- profile:start -->.*?<!-- profile:end -->",
                 lambda _: f"<!-- profile:start -->\n{block}\n<!-- profile:end -->", text, flags=re.S)
    path.write_text(new)


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="use made-up data, no network")
    ap.add_argument("--config", default=str(ROOT / "profile.config.json"))
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text())

    if args.demo:
        data = demo(cfg)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        login = os.environ.get("GITHUB_REPOSITORY_OWNER") or cfg.get("login")
        if not token or not login:
            sys.exit("Set GITHUB_TOKEN, and 'login' in profile.config.json when running locally; or use --demo")
        data = fetch(login, token, cfg)

    der = derive(data)
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("repo-*.svg"):
        old.unlink()
    max_stars = max((r["stars"] for r in data["featured"]), default=1)
    for tname, theme in THEMES.items():
        FACES.clear()
        files = {
            "hero": hero(data, der, cfg, theme),
            "rhythm": rhythm(data, der, theme),
            "languages": languages(data, theme),
        }
        for i, r in enumerate(data["featured"]):
            files[f"repo-{i}"] = repo_card(r, max_stars, theme, i)
        for n, content in files.items():
            (OUT / f"{n}-{tname}.svg").write_text(content)
    update_readme(readme_block(data, der))
    print(f"Drew {len(data['featured'])} repos, {der['total']} contributions, peak {der['peak']}")


if __name__ == "__main__":
    main()
