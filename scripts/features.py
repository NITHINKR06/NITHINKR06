"""Upgrades to the growth-rings drawing: knots, carved names, seasons, the rings
archive with a year-end card, and the issue-driven guestbook."""
from __future__ import annotations

import calendar
import datetime as dt
import json
import math
import random
import re
import urllib.parse
import urllib.request
from pathlib import Path

from typeset import Doc, face, fit, wrap

TAU = math.tau
BARK = 30           # bark thickness on the main slice, wide enough to carve in
CARVE_SIZE = 13
CARVE_FILL, CARVE_SHADOW = "#d8b98c", "#120a05"


def _g():
    import generate  # late import: generate imports this module
    return generate


# --------------------------------------------------------------------------- #
# Shared geometry
# --------------------------------------------------------------------------- #
def edges(g: dict, bark_w: float, seed_key: str) -> tuple[list[float], list[float]]:
    """Wood edge and bark edge, matching what draw_section draws for this seed."""
    G = _g()
    M = G.M
    edge = [max(r["outer"][j] for r in g["rings"]) for j in range(M)]
    seed = G.seeded(seed_key)  # draw_section's first use of its seed is the bark
    bark = [edge[j] + bark_w * (0.8 + 0.35 * math.sin(j * 0.9 + seed.random()) * seed.random()) for j in range(M)]
    return edge, bark


def angle_index(d: dt.date) -> int:
    G = _g()
    nd = 366 if calendar.isleap(d.year) else 365
    return int(G.M * (d.timetuple().tm_yday - 1) / nd) % G.M


# --------------------------------------------------------------------------- #
# Knots: where each featured repo branched off
# --------------------------------------------------------------------------- #
def knots(cx, cy, seasons, g, edge, repos) -> tuple[str, list[dict]]:
    """Returns the knot drawing and label candidates (not yet drawn)."""
    G = _g()
    out, labels = [], []
    years = [s["label"] for s in seasons]
    for r in repos:
        c = dt.date.fromisoformat(r["created"])
        if c.year not in years:
            continue
        idx = years.index(c.year)
        j = angle_index(c)
        ring = g["rings"][idx]
        r0 = (ring["inner"][j] + ring["outer"][j]) / 2
        r1 = edge[j] - 1
        if r1 - r0 < 4:
            r0 = max(ring["inner"][j], r1 - 4)
        L, R = [], []
        for k in range(11):
            u = k / 10
            rr = r0 + (r1 - r0) * u
            half = (1.6 + 4.5 * u) / max(rr, 1) * G.M / TAU
            L.append(G.xy(cx, cy, rr, j - half))
            R.append(G.xy(cx, cy, rr, j + half))
        pts = L + R[::-1]
        out.append('<path d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + '" fill="#5b3318" opacity=".72"/>')
        a, b = G.xy(cx, cy, r0, j), G.xy(cx, cy, r1, j)
        out.append(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="#2e190b" stroke-width=".8" opacity=".6"/>')
        ang = math.degrees(TAU * j / G.M)
        out.append(f'<g transform="translate({a[0]:.1f} {a[1]:.1f}) rotate({ang:.1f})">'
                   '<ellipse rx="5" ry="8.5" fill="#3a1f0d"/>'
                   '<ellipse rx="3" ry="5.5" fill="none" stroke="#8a5530" stroke-width="1"/>'
                   '<ellipse rx="1.2" ry="2.2" fill="#1c0f06"/></g>')
        labels.append({"j": j, "name": r["name"], "created": c})
    return '<g class="late">' + "".join(out) + "</g>", labels


def overlaps(a, b, pad=6) -> bool:
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def knot_labels(doc: Doc, cx, cy, labels, bark, theme, avoid: list[tuple], W, H) -> str:
    """Draw each knot's name beside the bark, skipping any that would collide."""
    G = _g()
    out, taken = [], list(avoid)
    for lb in labels:
        j = lb["j"]
        lx, ly = G.xy(cx, cy, bark[j] + 16, j)
        right = lx >= cx
        if ly < cy - 120 and abs(lx - cx) < 160:
            ly -= 26
        t1, t2 = lb["name"], f"branched {lb['created'].strftime('%b %Y')}"
        w = max(face("italic").width(t1, 16), face("body").width(t2, 13))
        x0 = lx + 4 if right else lx - 4 - w
        box = (x0, ly - 14, x0 + w, ly + 28)
        if box[0] < 8 or box[2] > W - 8 or box[1] < 8 or box[3] > H - 8 or any(overlaps(box, t) for t in taken):
            continue
        taken.append(box)
        anchor = "start" if right else "end"
        tx = lx + 4 if right else lx - 4
        out.append(doc.text(t1, tx, ly + 5, 16, "italic", fill=theme["text"], anchor=anchor))
        out.append(doc.text(t2, tx, ly + 24, 13, "body", fill=theme["muted"], anchor=anchor))
    return '<g class="late">' + "".join(out) + "</g>"


# --------------------------------------------------------------------------- #
# Carved names
# --------------------------------------------------------------------------- #
def carve(doc: Doc, cx, cy, edge, bark, names: list[str], blocked: list[tuple[float, float]], delay0: float):
    """Carve as many of the newest names as fit around the bark, oldest first in
    reading order. Returns (svg, carved_names)."""
    G = _g()
    M = G.M
    # degree ranges to fill: the bottom half reads best, then the sides
    spans = [(100, 260), (262, 300), (60, 98)]

    def free(deg):
        return all(not (a <= deg % 360 <= b) for a, b in blocked)

    def ang_width(nm, deg):
        j = int(deg / 360 * M) % M
        r = (edge[j] + bark[j]) / 2
        return math.degrees((face("strong").width(nm, CARVE_SIZE) + 22) / max(r, 1))

    chosen = []
    capacity = sum(b - a for a, b in spans)
    used = 0.0
    for nm in reversed(names):  # newest first
        wdeg = ang_width(nm, 180)
        if used + wdeg > capacity * 0.92:
            break
        chosen.append(nm)
        used += wdeg
    chosen.reverse()

    def lay(names_in):
        out, placed = [], []
        it = iter(names_in)
        nm = next(it, None)
        for a, b in spans:
            deg = a
            while nm is not None:
                wdeg = ang_width(nm, deg)
                if deg + wdeg > b:
                    break
                if not (free(deg) and free(deg + wdeg)):
                    deg += 2
                    continue
                mid = deg + wdeg / 2
                j = int(mid / 360 * M) % M
                rr = edge[j] + (bark[j] - edge[j]) * .55
                x, y = G.xy(cx, cy, rr, mid / 360 * M)
                rot = mid - 180 if 90 < mid % 360 < 270 else mid
                sh = doc.text(nm, .7, CARVE_SIZE * .35 + .9, CARVE_SIZE, "strong", fill=CARVE_SHADOW, anchor="middle")
                tx = doc.text(nm, 0, CARVE_SIZE * .35, CARVE_SIZE, "strong", fill=CARVE_FILL, anchor="middle")
                out.append(f'<g class="carve" style="animation-delay:{delay0 + len(placed) * .12:.2f}s" '
                           f'transform="translate({x:.1f} {y:.1f}) rotate({rot:.1f})">{sh}{tx}</g>')
                placed.append(nm)
                deg += wdeg
                nm = next(it, None)
            if nm is None:
                break
        return out, placed

    # newest names win: if they don't all fit, let the oldest weather away and retry
    out, placed = lay(chosen)
    while chosen and len(placed) < len(chosen):
        chosen = chosen[1:]
        out, placed = lay(chosen)
    return "".join(out), placed


# --------------------------------------------------------------------------- #
# Seasons
# --------------------------------------------------------------------------- #
def season_of(today: dt.date, hemisphere: str = "north") -> str:
    m = today.month
    if hemisphere == "south":
        m = (m + 5) % 12 + 1
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(m, "autumn")


def is_anniversary(joined: dt.date, today: dt.date) -> bool:
    try:
        ann = joined.replace(year=today.year)
    except ValueError:  # 29 Feb
        ann = dt.date(today.year, 3, 1)
    return abs((today - ann).days) <= 3 and today.year > joined.year


SEASON_DEFS = '<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="7"/></filter>'


def season_fx(season: str, cx, cy, edge, bark, rnd: random.Random, light: bool, sprout: bool) -> tuple[str, list]:
    """Returns (svg, blocked bark degree ranges)."""
    G = _g()
    M = G.M
    out, blocked = [], []
    if season == "winter":
        a0, a1 = int(M * .87), int(M * 1.13)
        mid, half = (a0 + a1) / 2, (a1 - a0) / 2

        def thick(j):
            u = (j - mid) / half
            return max(0.0, 1 - u * u) * (11 + 3 * math.sin(j * .31) + 2 * math.sin(j * .83))

        def sm(j):
            return sum(bark[(j + k) % M] for k in range(-8, 9)) / 17
        js = range(a0, a1 + 1)
        top = [G.xy(cx, cy, max(sm(j), bark[j % M]) + thick(j), j % M) for j in js]
        bot = [G.xy(cx, cy, edge[j % M] + 1.5, j % M) for j in reversed(list(js))]
        stroke = ' stroke="#c9d3df" stroke-width=".8"' if light else ""
        out.append('<path d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in top + bot) + f'Z" fill="#f3f6fb"{stroke}/>')
        blocked.append((313, 360))
        blocked.append((0, 47))
    elif season == "autumn":
        cols = ["#c4572b", "#d9902b", "#a8401f", "#e0b13a"]
        for _ in range(9):
            a = rnd.uniform(0, TAU)
            rr = rnd.uniform(40, 250)
            x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
            out.append(f'<g transform="translate({x:.0f} {y:.0f}) rotate({rnd.uniform(0, 360):.0f}) scale({rnd.uniform(.9, 1.4):.2f})">'
                       f'<path d="M0 -16C10 -10 10 8 0 16C-10 8 -10 -10 0 -16Z" fill="{rnd.choice(cols)}"/>'
                       '<path d="M0 -14V18" stroke="#6b2d12" stroke-width="1"/></g>')
    elif season == "summer":
        for _ in range(10):
            a = rnd.uniform(0, TAU)
            rr = rnd.uniform(20, 260)
            x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
            out.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{rnd.uniform(26, 50):.0f}" ry="{rnd.uniform(12, 22):.0f}" '
                       f'transform="rotate({rnd.uniform(0, 180):.0f} {x:.0f} {y:.0f})" fill="#2a3d14" opacity=".22" filter="url(#soft)"/>')
    elif season == "spring":
        for _ in range(12):
            a = rnd.uniform(0, TAU)
            rr = rnd.uniform(30, 270)
            x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
            out.append(f'<g transform="translate({x:.0f} {y:.0f}) rotate({rnd.uniform(0, 360):.0f})">'
                       '<path d="M0 0C4 -6 10 -6 10 0C10 6 4 6 0 0Z" fill="#f6c9d4"/>'
                       '<path d="M0 0C4 -6 10 -6 10 0C10 6 4 6 0 0Z" fill="none" stroke="#d98ea3" stroke-width=".6"/></g>')
    if sprout:
        j = int(M * 0.02)
        x, y = G.xy(cx, cy, bark[j] - 2, j)
        out.append(f'<g transform="translate({x:.0f} {y:.0f}) scale(1.5)"><path d="M0 0C-2 -14 2 -26 0 -40" stroke="#5c8a2e" stroke-width="3" fill="none"/>'
                   '<path d="M0 -26C-14 -34 -22 -30 -26 -22C-16 -18 -6 -20 0 -26Z" fill="#7fb24a"/>'
                   '<path d="M0 -36C12 -46 22 -44 26 -36C16 -30 6 -30 0 -36Z" fill="#8cc152"/></g>')
        blocked.append((0, 12))
    return "".join(out), blocked


# --------------------------------------------------------------------------- #
# Rings archive and the year-end card
# --------------------------------------------------------------------------- #
def mini(data: dict, today: dt.date, upto: int, size: float, W: int = 600) -> str:
    """The tree as it stood at the end of `upto`, as a standalone slice."""
    G = _g()
    seasons = [s for s in G.user_seasons(data, today) if s["label"] <= upto]
    seasons[-1] = dict(seasons[-1], frac=1.0)
    g = G.grow(seasons, size, G.seeded(data["login"]), sigma=7)
    cx = cy = W / 2
    k = size / 280
    body = G.draw_section(cx, cy, g, G.seeded(data["login"] + "w"), BARK * k, "m", animate=False)
    edge, _ = edges(g, BARK * k, data["login"] + "w")
    repos = [r for r in data["repos"] if dt.date.fromisoformat(r["created"]).year <= upto]
    kn, _ = knots(cx, cy, seasons, g, edge, repos)
    kn = kn.replace('class="late"', "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{W}" viewBox="0 0 {W} {W}" '
            f'role="img" aria-label="{data["name"]}: the tree at the end of {upto}"><title>The tree at the end of {upto}</title>'
            f'<defs>{G.shadow_def("m")}</defs>{body}{kn}</svg>')


def year_stats(data: dict, year: int, today: dt.date) -> dict:
    G = _g()
    days = {d: c for d, c in data["days"].items() if d.startswith(f"{year}-")}
    total = sum(days.values())
    peak = max(days.items(), key=lambda kv: kv[1]) if days else (f"{year}-01-01", 0)
    best = cur = 0
    for d in sorted(days):
        cur = cur + 1 if days[d] == 0 else 0
        best = max(best, cur)
    seasons = [s for s in G.user_seasons(data, today) if s["frac"] >= 1 or s["label"] == year]
    totals = sorted((s["total"] for s in seasons), reverse=True)
    new_repos = sum(1 for c in data.get("repo_created", []) if c.startswith(f"{year}-"))
    return {"total": total, "peak": peak, "break": best, "rank": totals.index(total) + 1 if total in totals else 0,
            "rings": len([s for s in G.user_seasons(data, today) if s["label"] <= year]), "new_repos": new_repos}


def year_card(data: dict, year: int, today: dt.date) -> str:
    G = _g()
    W, H = 1280, 640
    doc = Doc()
    st = year_stats(data, year, today)
    sl = mini(data, today, year, 215)
    inner = sl[sl.index("</title>") + 8: sl.rindex("</svg>")]
    p = [f'<rect width="{W}" height="{H}" fill="#0d1117"/>', f'<g transform="translate(20 20)">{inner}</g>']
    tx = 660
    p.append(doc.text(f"My {year} in wood", tx, 150, fit(f"My {year} in wood", "display", 66, 580, 40), "display",
                      fill="#e6edf3", tracking=-1))
    p.append(doc.text(f"Ring {st['rings']} of {data['name']}’s tree", tx + 2, 196, 22, "italic", fill="#9198a1"))
    widest = st["rank"] == 1
    rows = [(f"{st['total']:,}", "contributions, the widest ring yet" if widest else
             f"contributions, ring {st['rank']} of {st['rings']} by width"),
            (dt.date.fromisoformat(st["peak"][0]).strftime("%-d %b"), f"busiest day, {st['peak'][1]} contributions")]
    if st["new_repos"]:
        rows.append((str(st["new_repos"]), "new repositories, new branches" if st["new_repos"] > 1 else "new repository, a new branch"))
    else:
        rows.append((f"{st['break']} days", "longest break of the year"))
    y = 280
    for big, small in rows:
        p.append(doc.text(big, tx, y, 40, "display", fill="#f2deb2"))
        p.append(doc.text(small, tx + 2, y + 30, 19, "body", fill="#c9d1d9"))
        y += 96
    p.append(doc.text(f"github.com/{data['login']}", tx + 2, H - 44, 17, "italic", fill="#9198a1"))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'role="img" aria-label="My {year} in wood">{doc.defs_block()}{"".join(p)}</svg>')


def write_archive(root: Path, data: dict, today: dt.date) -> list[int]:
    """rings/<year>.svg for every finished year (scaled so the tree visibly grows),
    cards/<year>.svg for the latest finished year, and a gallery page."""
    G = _g()
    seasons = G.user_seasons(data, today)
    done = [s["label"] for s in seasons if s["frac"] >= 1]
    if not done:
        return []
    rdir, cdir = root / "rings", root / "cards"
    rdir.mkdir(exist_ok=True)
    cdir.mkdir(exist_ok=True)
    full = G.grow(seasons, 280, G.seeded(data["login"]), sigma=7)
    labels = [s["label"] for s in seasons]
    for y in done:
        rad = sum(full["rings"][labels.index(y)]["outer"]) / G.M / 280 * 230
        (rdir / f"{y}.svg").write_text(mini(data, today, y, max(rad, 40)))
    last = done[-1]
    card = cdir / f"{last}.svg"
    if not card.exists():  # a year's card is made once, on the first run after it ends
        card.write_text(year_card(data, last, today))
    rows = []
    for y in reversed(done):
        st = year_stats(data, y, today)
        png = cdir / f"{y}.png"
        card_link = f", [year card](../cards/{y}.png)" if png.exists() else ""
        rows.append(f'<img src="{y}.svg" width="180" alt="The tree at the end of {y}"><br>'
                    f'**{y}**, {st["total"]:,} contributions{card_link}\n')
    (rdir / "README.md").write_text(
        f"# {data['name']}’s rings archive\n\nThe tree as it stood at the end of each year, newest first.\n\n"
        + "\n".join(rows))
    return done


# --------------------------------------------------------------------------- #
# Guestbook
# --------------------------------------------------------------------------- #
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
TITLE_RE = re.compile(r"^\s*carve\b", re.I)


def load_guestbook(root: Path) -> list[dict]:
    p = root / "guestbook.json"
    return json.loads(p.read_text()) if p.exists() else []


def _rest(token: str, method: str, url: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://api.github.com{url}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "growth-rings", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def process_guestbook(root: Path, repo: str, token: str, cfg: dict, today: dt.date) -> list[str]:
    """Carve the author of each open 'Carve…' issue, then thank them and close it.
    Only the issue author's own username is ever used, never the issue text."""
    book = load_guestbook(root)
    have = {e["login"].lower() for e in book}
    blocked = {b.lower().lstrip("@") for b in cfg.get("guestbookBlock", [])}
    added = []
    issues = _rest(token, "GET", f"/repos/{repo}/issues?state=open&per_page=100") or []
    for it in issues:
        if "pull_request" in it or not TITLE_RE.match(it.get("title") or ""):
            continue
        user = it.get("user") or {}
        login = user.get("login", "")
        if user.get("type") != "User" or not LOGIN_RE.match(login):
            msg, reason = "Only people can carve their names here, so this one stays uncarved.", "not_planned"
        elif login.lower() in blocked:
            msg, reason = "This name can't be carved here.", "not_planned"
        elif login.lower() in have:
            msg, reason = f"@{login}, your name is already carved in the bark. Thanks for coming back!", "completed"
        else:
            book.append({"login": login, "date": today.isoformat(), "issue": it["number"]})
            have.add(login.lower())
            added.append(login)
            msg, reason = (f"Thanks for stopping by, @{login}! Your name is now carved into the bark. "
                           "It may take a minute or two for the new drawing to show on the profile."), "completed"
        _rest(token, "POST", f"/repos/{repo}/issues/{it['number']}/comments", {"body": msg})
        _rest(token, "PATCH", f"/repos/{repo}/issues/{it['number']}", {"state": "closed", "state_reason": reason})
    if added:
        (root / "guestbook.json").write_text(json.dumps(book, indent=1) + "\n")
    return added


def write_guestbook_page(root: Path, book: list[dict], carved: list[str], name: str) -> None:
    carved_set = {c.lower() for c in carved}
    lines = [f"# Everyone who stopped by {name}’s tree\n",
             f"{len(book)} {'person has' if len(book) == 1 else 'people have'} signed the guestbook. "
             "When the bark fills up, the oldest names weather away from "
             "the drawing, but everyone stays on this list.\n"]
    for e in reversed(book):
        mark = ", in the bark now" if e["login"].lower() in carved_set else ""
        lines.append(f"- [@{e['login']}](https://github.com/{e['login']}), {e['date']}{mark}")
    (root / "GUESTBOOK.md").write_text("\n".join(lines) + "\n")


def carve_link(repo: str) -> str:
    q = urllib.parse.urlencode({"title": "Carve my name",
                                "body": "Press Submit. Your GitHub username will be carved into the bark "
                                        "the next time the tree is redrawn (within a few minutes)."})
    return f"https://github.com/{repo}/issues/new?{q}"
