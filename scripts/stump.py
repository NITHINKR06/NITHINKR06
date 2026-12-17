"""The stump: an isometric tree stump that is the whole profile.

top face rings   -> past years, wider when busier
outer ring       -> this year, one tower per day (the contribution grid bent into a ring)
roots            -> skills, thicker when more projects use them, tools at the tip
flags            -> projects, planted where each one began
Hover (CSS only, works when the SVG is opened directly or inlined):
  a tower rises and lights while the others sink; a root lights its projects' flags;
  a flag shows its project's description.
"""
from __future__ import annotations

import datetime as dt
import math
from html import escape

from typeset import Doc, face, fit, wrap

W, H = 1200, 860
CX, CY = 812, 372           # centre of the top face
R = 330                     # top-face radius in plan
D = 64                      # depth of the bark side
K = 0.7071
SANS = "system-ui,-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"

THEMES = {
    "timber": dict(bg="#0d1117", grid="#ffffff", grid_op=.035, ink="#f1e8d2", muted="#9aa1ad", faint="#6b7280",
                   rings=["#e9cd9f", "#ddb57c"], late="#b9884e", pith="#7a4f27", band="#f2dcb3",
                   bark="#4a2f1b", bark_line="#2e1c10", bark_top="#6b4426",
                   t_top="#fff3d9", t_left="#e6cfa3", t_right="#c9ab76", t_edge="#8a6a3e", tile="#e2c793",
                   hi_top="#ffb38a", hi_left="#f08a5d", hi_right="#d46c41", accent="#ff8a5c",
                   root="#5a3a22", root_edge="#3a2414", line="#b9a98a", box="#161b22", box_line="#3a3f48",
                   label_bg="#1b1f27", label_ink="#ffffff"),
    "blueprint": dict(bg="#1c4a96", grid="#ffffff", grid_op=.09, ink="#ffffff", muted="#cfdcf2", faint="#9fb6dd",
                      rings=["#2a5aa8", "#2453a0"], late="#9fbbe6", pith="#e8f0ff", band="#2f62b2",
                      bark="#173f82", bark_line="#8fb0e3", bark_top="#5d86c9",
                      t_top="#d8e6fb", t_left="#9dbbe8", t_right="#7499d6", t_edge="#ffffff", tile="#5d86c9",
                      hi_top="#ffd0bd", hi_left="#ff9b78", hi_right="#ef7a55", accent="#ff8c6b",
                      root="#173f82", root_edge="#cfdcf2", line="#cfdcf2", box="#1c4a96", box_line="#cfdcf2",
                      label_bg="#0f2c5c", label_ink="#ffffff"),
}
SKILL_COLORS = {"Security": "#ff8c6b", "AI": "#c3a6ff", "Web": "#7fc4ff", "Tools": "#8fe3c4"}


def P(u: float, v: float, z: float = 0) -> tuple[float, float]:
    """Plan (u, v) and height z to screen."""
    return CX + (u - v) * K, CY + (u + v) * K * .5 - z


def polar(r: float, th: float) -> tuple[float, float]:
    return r * math.cos(th), r * math.sin(th)


def pts(ps) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)


def ellipse(r: float, z: float = 0, **attrs) -> str:
    x, y = P(0, 0, z)
    a = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{r:.1f}" ry="{r / 2:.1f}" {a}/>'


def box(u, v, s, h, th, cls_top="top"):
    """An axis-aligned block in plan: footprint s x s centred on (u, v), height h."""
    a, b = s / 2, s / 2
    base = [(u - a, v - b), (u + a, v - b), (u + a, v + b), (u - a, v + b)]
    top = [P(x, y, h) for x, y in base]
    # visible sides: the +u face (right) and +v face (left) in this projection
    left = [P(u - a, v + b, h), P(u + a, v + b, h), P(u + a, v + b, 0), P(u - a, v + b, 0)]
    right = [P(u + a, v - b, h), P(u + a, v + b, h), P(u + a, v + b, 0), P(u + a, v - b, 0)]
    e = f'stroke="{th["t_edge"]}" stroke-width=".6" stroke-linejoin="round"'
    return (f'<polygon class="l" points="{pts(left)}" fill="{th["t_left"]}" {e}/>'
            f'<polygon class="r" points="{pts(right)}" fill="{th["t_right"]}" {e}/>'
            f'<polygon class="{cls_top}" points="{pts(top)}" fill="{th["t_top"]}" {e}/>')


def stump(data: dict, cfg: dict, today: dt.date, theme: str = "timber") -> str:
    th = THEMES[theme]
    doc = Doc()
    out: list[str] = []
    add = out.append
    days = {dt.date.fromisoformat(k): v for k, v in data["days"].items()}
    joined = dt.date.fromisoformat(data["joined"])
    year = today.year
    totals: dict[int, int] = {}
    for d, n in days.items():
        totals[d.year] = totals.get(d.year, 0) + n
    past = [y for y in range(joined.year, year)][-5:]

    # ------------------------------------------------------------ plan geometry
    pith = 16
    band_in, rows, row_gap = R - 108, 7, 14.5        # this year's band: 7 weekday rows
    radii, r = [], pith
    mx = max((totals.get(y, 0) for y in past), default=1) or 1
    widths = {y: 14 + 60 * math.sqrt(totals.get(y, 0) / mx) for y in past}
    scale = (band_in - 8 - pith) / max(sum(widths.values()), 1)
    for y in past:
        radii.append((y, r, r + widths[y] * scale))
        r += widths[y] * scale
    TH0 = math.radians(225)                            # 1 January sits at the back

    def ang(d: dt.date) -> float:
        n = (dt.date(d.year, 12, 31) - dt.date(d.year, 1, 1)).days + 1
        return TH0 + 2 * math.pi * ((d - dt.date(d.year, 1, 1)).days + .5) / n

    # ------------------------------------------------------------ background
    add(f'<rect width="{W}" height="{H}" rx="14" fill="{th["bg"]}"/>')
    grid = "".join(f'M{x} 0V{H}' for x in range(0, W, 40)) + "".join(f'M0 {y}H{W}' for y in range(0, H, 40))
    add(f'<path d="{grid}" stroke="{th["grid"]}" stroke-opacity="{th["grid_op"]}" stroke-width="1"/>')
    add(f'<rect x="14" y="14" width="{W - 28}" height="{H - 28}" rx="6" fill="none" stroke="{th["muted"]}" '
        f'stroke-opacity=".45" stroke-width="1.5"/>')

    # ------------------------------------------------------------ roots (skills), drawn first so the stump overlaps
    skills: dict[str, str] = cfg["skills"]
    projects = sorted(cfg["projects"], key=lambda p: p["created"])
    uses = {s: sum(1 for p in projects if s in p["lines"]) for s in skills}
    spread = {1: (52,), 2: (92, 12), 3: (100, 52, 6), 4: (118, 80, 34, -4)}
    root_angles = [math.radians(a) for a in spread.get(min(len(skills), 4), (100, 52, 6))]
    skills = dict(list(skills.items())[:4])
    root_svg = []
    for (s, tools), a0 in zip(skills.items(), root_angles):
        col = SKILL_COLORS.get(s, th["accent"])
        L = 150 + 18 * uses[s]
        w0 = 9 + 3 * uses[s]
        cl = []
        for i in range(25):
            t = i / 24
            rr = R - 30 + L * t
            aa = a0 + .22 * math.sin(t * 2.2) * (1 if a0 < math.radians(60) else -1)
            u, v = polar(rr, aa)
            cl.append(P(u, v, -D + 2))
        left, right = [], []
        for i, (x, y) in enumerate(cl):
            x2, y2 = cl[min(i + 1, len(cl) - 1)]
            x1, y1 = cl[max(i - 1, 0)]
            dx, dy = x2 - x1, y2 - y1
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n, dx / n
            w = (w0 * (1 - i / 24) ** .8 + 1.2) / 2
            left.append((x + nx * w, y + ny * w))
            right.append((x - nx * w, y - ny * w))
        shape = left + right[::-1]
        # rootlets
        lets = ""
        for f in (.45, .7):
            i = int(24 * f)
            x, y = cl[i]
            dx = (cl[i + 1][0] - cl[i - 1][0])
            dy = (cl[i + 1][1] - cl[i - 1][1])
            n = math.hypot(dx, dy) or 1
            side = 1 if f < .6 else -1
            ex, ey = x + (dx / n) * 26 - dy / n * 18 * side, y + (dy / n) * 26 + dx / n * 18 * side
            lets += f'<path d="M{x:.1f} {y:.1f}Q{(x + ex) / 2 + 4:.1f} {(y + ey) / 2:.1f} {ex:.1f} {ey:.1f}" ' \
                    f'stroke="{th["root"]}" stroke-width="3" stroke-linecap="round" fill="none"/>'
        tx, ty = cl[-1]
        anchor = "middle"
        tl = wrap(tools, "body", 15, 230, 2)
        lw = max(face("body").width(t_, 15) for t_ in tl + [s])
        lx = min(max(tx, 24 + lw / 2), W - 24 - lw / 2)
        ly = ty + 28
        label = (doc.text(s, lx, ly, 22, "strong", fill=col, anchor=anchor)
                 + "".join(doc.text(line, lx, ly + 22 + k * 19, 15, "body", fill=th["muted"], anchor=anchor)
                           for k, line in enumerate(wrap(tools, "body", 15, 230, 2)))
                 + doc.text(f"{uses[s]} project{'s' if uses[s] != 1 else ''}", lx, ly + 22 + 19 * len(wrap(tools, "body", 15, 230, 2)),
                            14, "italic", fill=th["faint"], anchor=anchor))
        slug = s.lower().replace(" ", "-")
        hit_h = 22 + 19 * len(tl) + 22
        cl_d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in cl)
        hit = (f'<path d="{cl_d}" stroke="#000" stroke-opacity="0" stroke-width="26" fill="none" pointer-events="stroke"/>'
               f'<rect x="{lx - lw / 2 - 10:.1f}" y="{ly - 24:.1f}" width="{lw + 20:.1f}" height="{hit_h + 14:.1f}" '
               f'fill="#000" fill-opacity="0"/>')
        root_svg.append(f'<g class="root r-{slug}"><title>{escape(s)}: {escape(tools)}</title>{hit}{lets}'
                        f'<polygon points="{pts(shape)}" fill="{th["root"]}" stroke="{th["root_edge"]}" stroke-width="1.2"/>'
                        f'<circle class="tip" cx="{tx:.1f}" cy="{ty:.1f}" r="4.5" fill="{col}"/>{label}</g>')

    # ------------------------------------------------------------ stump body
    bx0, by0 = P(0, 0)
    side = (f'M{bx0 - R:.1f} {by0:.1f}A{R} {R / 2} 0 0 0 {bx0 + R:.1f} {by0:.1f}'
            f'V{by0 + D:.1f}A{R} {R / 2} 0 0 1 {bx0 - R:.1f} {by0 + D:.1f}Z')
    body = [f'<path d="{side}" fill="{th["bark"]}"/>']
    ridges = ""
    for k in range(70):
        a = math.radians(-180 + k * 180 / 69)
        x = bx0 + R * math.cos(a + math.pi) * -1
        x = bx0 + R * math.cos(math.radians(180 - k * 180 / 69))
        ytop = by0 + (R / 2) * math.sin(math.radians(180 - k * 180 / 69))
        ytop = by0 + (R / 2) * math.sqrt(max(0, 1 - ((x - bx0) / R) ** 2))
        jitter = (k * 37 % 11) - 5
        ridges += f'M{x:.1f} {ytop + 4:.1f}l{jitter * .3:.1f} {D - 8 + jitter * .4:.1f}'
    body.append(f'<path d="{ridges}" stroke="{th["bark_line"]}" stroke-width="1.6" stroke-linecap="round" opacity=".7"/>')
    body.append(ellipse(R + 8, 0, fill=th["bark_top"]))
    body.append(ellipse(R, 0, fill=th["band"]))
    # past-year rings, outermost first
    for i, (y, r0, r1) in enumerate(reversed(radii)):
        body.append(ellipse(r1, 0, fill=th["rings"][i % 2], stroke=th["late"], stroke_width="1.6"))
    body.append(ellipse(pith, 0, fill=th["pith"]))
    # fine grain inside each year band
    grain = ""
    for y, r0, r1 in radii:
        for f in (.33, .66):
            rr = r0 + (r1 - r0) * f
            grain += ellipse(rr, 0, fill="none", stroke=th["late"], stroke_width=".6", opacity=".45")
    body.append(grain)
    # this year's band edge
    body.append(ellipse(band_in - 4, 0, fill="none", stroke=th["late"], stroke_width="1.6"))
    # a drying crack from the bark inward
    ca = math.radians(150)
    crack = [P(*polar(R - 2, ca)), P(*polar(R - 40, ca + .02)), P(*polar(R - 64, ca - .015)), P(*polar(R - 90, ca + .01))]
    body.append(f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in crack)}" stroke="{th["bark_line"]}" '
                f'stroke-width="2.2" fill="none" stroke-linecap="round"/>')

    # month ticks and names round the rim
    months = ""
    for m in range(1, 13):
        a = ang(dt.date(year, m, 1)) - math.pi / 365
        x1, y1 = P(*polar(R + 2, a))
        x2, y2 = P(*polar(R + 9, a))
        months += f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{th["line"]}" stroke-width="1.4"/>'
        am = ang(dt.date(year, m, 15))
        u, v = polar(R + 30, am)
        x, y = P(u, v)
        front = math.sin(am - TH0 - math.pi / 2) > 0
        if front:
            y += 4 + D * .55 * max(0, math.cos(am - math.radians(45)))
        months += doc.text(dt.date(year, m, 1).strftime("%b"), x, y + 5, 15, "body", fill=th["muted"], anchor="middle")
    body.append(months)

    # ------------------------------------------------------------ this year's towers
    jan1 = dt.date(year, 1, 1)
    peak = max((v for d, v in days.items() if d.year == year), default=1) or 1
    HMAX = 120
    cells = []
    d = jan1
    while d <= today:
        week = ((d - jan1).days + jan1.weekday() + 1) // 7
        wd = (d.weekday() + 1) % 7                         # Sunday first, innermost
        a = TH0 + 2 * math.pi * (week + .5) / 53
        rr = band_in + 6 + wd * row_gap
        u, v = polar(rr, a)
        cells.append((u + v, d, u, v))
        d += dt.timedelta(days=1)
    cells.sort()
    best = max(((v, d) for d, v in days.items() if d.year == year), default=(0, today))
    city = []
    for _, d, u, v in cells:
        n = days.get(d, 0)
        lab = f"{d.strftime('%a')} {d.day} {d.strftime('%b')}: " + (f"{n} contribution{'s' if n != 1 else ''}" if n else "no contributions")
        if n:
            h = 5 + (HMAX - 5) * (n / peak) ** .8
            shape = box(u, v, 9.5, h, th)
        else:
            h = 1.2
            a_ = 4.75
            ps = [P(u - a_, v - a_), P(u + a_, v - a_), P(u + a_, v + a_), P(u - a_, v + a_)]
            shape = f'<polygon class="top" points="{pts(ps)}" fill="{th["tile"]}" opacity=".75"/>'
        tx, ty = P(u, v, h)
        tw = len(lab) * 7.1 + 18
        ly = ty - 16
        city.append(f'<g class="d"><g class="t">{shape}</g>'
                    f'<g class="lb"><rect x="{tx - tw / 2:.1f}" y="{ly - 20:.1f}" width="{tw:.1f}" height="26" rx="6" '
                    f'fill="{th["label_bg"]}" stroke="{th["accent"]}" stroke-width="1.2"/>'
                    f'<text x="{tx:.1f}" y="{ly - 2:.1f}" text-anchor="middle" font-family="{SANS}" font-size="13" '
                    f'font-weight="600" fill="{th["label_ink"]}">{escape(lab)}</text></g></g>')

    # ------------------------------------------------------------ flags (projects)
    flags = []
    for p in projects:
        c = dt.date.fromisoformat(p["created"])
        a = ang(c)
        if c.year == year:
            week = ((c - jan1).days + jan1.weekday() + 1) // 7
            a = TH0 + 2 * math.pi * (week + .5) / 53
            rr = band_in + 6 + ((c.weekday() + 1) % 7) * row_gap
            h0 = 5 + (HMAX - 5) * (days.get(c, 0) / peak) ** .8 if days.get(c, 0) else 1
        else:
            hit = [r_ for r_ in radii if r_[0] == c.year]
            if not hit:
                continue
            _, r0, r1 = hit[0]
            rr, h0 = (r0 + r1) / 2, 0
        u, v = polar(rr, a)
        x, y = P(u, v, h0)
        pole = 46
        name = p["name"]
        fs = 15
        fw = face("strong").width(name, fs) + 18
        cls = " ".join("f-" + s.lower().replace(" ", "-") for s in p["lines"])
        sk = [s for s in p["lines"] if s in skills]
        dots = "".join(f'<circle cx="{x + 10 + 9 * j:.1f}" cy="{y - pole + 3:.1f}" r="3" fill="{SKILL_COLORS.get(s, th["accent"])}"/>'
                       for j, s in enumerate(sk))
        fx = x + 4
        fw2 = fw + 9 * len(sk)
        tag = p.get("tagline", "")
        tagw = len(tag) * 6.9 + 18
        flags.append(f'<g class="flag {cls}"><title>{escape(name)}{": " + escape(tag) if tag else ""}</title>'
                     f'<path d="M{x:.1f} {y:.1f}V{y - pole - 8:.1f}" stroke="{th["ink"]}" stroke-width="2"/>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{th["ink"]}"/>'
                     f'<rect class="fl" x="{fx:.1f}" y="{y - pole - 9:.1f}" width="{fw2:.1f}" height="24" rx="4" '
                     f'fill="{th["box"]}" stroke="{th["ink"]}" stroke-width="1.3"/>{dots}'
                     + doc.text(name, fx + 9 + 9 * len(sk) + (4 if sk else 0), y - pole + 8, fs, "strong", fill=th["ink"])
                     + (f'<g class="tg"><rect x="{fx:.1f}" y="{y - pole + 19:.1f}" width="{tagw:.1f}" height="24" rx="4" '
                        f'fill="{th["label_bg"]}"/><text x="{fx + 9:.1f}" y="{y - pole + 35:.1f}" font-family="{SANS}" '
                        f'font-size="12.5" fill="{th["label_ink"]}">{escape(tag)}</text></g>' if tag else "")
                     + "</g>")

    # ------------------------------------------------------------ callouts
    notes = []
    callout: list[str] = []
    # busiest day, kept clear of the "still growing" label at the seam
    bv, bd = best
    sx, sy = P(*polar(R + 10, TH0))
    seam_box = (sx - 150 - 230, sy - 112, sx - 140, sy - 62)
    for _, d, u, v in cells:
        if d == bd and bv > 0:
            h = 5 + (HMAX - 5) * (bv / peak) ** .8
            x, y = P(u, v, h)
            w2 = max(face("strong").width(f"{bv} contributions", 20), face("body").width("Busiest day, 30 Sep 2026", 16)) + 12
            choice = None
            for dx, dy in ((70, -70), (-70, -70), (70, -130), (-70, -130), (110, -20), (-110, -20)):
                lx, ly = x + dx, y + dy
                bb = (lx, ly - 42, lx + w2, ly + 6) if dx > 0 else (lx - w2, ly - 42, lx, ly + 6)
                inside = bb[0] > 20 and bb[2] < W - 20 and bb[1] > 20
                clear = bb[2] < seam_box[0] or bb[0] > seam_box[2] or bb[3] < seam_box[1] or bb[1] > seam_box[3]
                if inside and clear:
                    choice = (lx, ly)
                    break
            lx, ly = choice or (x + 70, y - 70)
            anc = "start" if lx > x else "end"
            callout.append(f'<circle cx="{x:.1f}" cy="{y - 3:.1f}" r="5" fill="none" stroke="{th["accent"]}" stroke-width="2"/>'
                         f'<path d="M{x + (4 if lx > x else -4):.1f} {y - 7:.1f}L{lx:.1f} {ly + 6:.1f}" stroke="{th["accent"]}" stroke-width="1.5"/>'
                         + doc.text(f"Busiest day, {bd.day} {bd.strftime('%b %Y')}", lx + (6 if anc == 'start' else -6), ly, 16, "body",
                                    fill=th["accent"], anchor=anc)
                         + doc.text(f"{bv} contributions", lx + (6 if anc == 'start' else -6), ly - 22, 20, "strong",
                                    fill=th["accent"], anchor=anc))
    # past years: written on the face, along a radius toward the back-left
    for i, (y, r0, r1) in enumerate(radii):
        a = math.radians(258)
        x, yy = P(*polar((r0 + r1) / 2, a))
        txt = f"{y}: {totals.get(y, 0):,}" if r1 - r0 > 46 else f"{y}"
        w_ = face("strong").width(txt, 14) + 12
        notes.append(f'<rect x="{x - w_ / 2:.1f}" y="{yy - 12:.1f}" width="{w_:.1f}" height="19" rx="9.5" '
                     f'fill="{th["bg"]}" opacity=".78"/>'
                     + doc.text(txt, x, yy + 3, 14, "strong", fill=th["ink"], anchor="middle"))
    # this year's label at the seam
    sx, sy = P(*polar(R + 10, TH0))
    notes.append(doc.text(f"{year}, still growing", sx - 150, sy - 92, 16, "italic", fill=th["ink"], anchor="end"))
    notes.append(doc.text(f"{totals.get(year, 0):,} contributions so far", sx - 150, sy - 72, 15, "body",
                          fill=th["muted"], anchor="end"))
    notes.append(f'<path d="M{sx - 144:.1f} {sy - 84:.1f}L{sx - 4:.1f} {sy - 4:.1f}" stroke="{th["line"]}" stroke-width="1"/>')

    # ------------------------------------------------------------ left column
    left = []
    name = data.get("name") or data["login"]
    ns = fit(name, "display", 60, 400, 36)
    left.append(doc.text(name, 56, 98, ns, "display", fill=th["ink"], tracking=-.6))
    bio = data.get("bio", "").replace(" | ", ", ")
    for k, line in enumerate(wrap(bio, "body", 20, 380, 4)):
        left.append(doc.text(line, 56, 140 + k * 28, 20, "body", fill=th["ink"]))
    yb = 140 + 28 * len(wrap(bio, "body", 20, 380, 4)) + 16
    if data.get("location"):
        left.append(doc.text(data["location"], 56, yb, 16, "italic", fill=th["muted"]))
        yb += 24
    if cfg.get("lately"):
        left.append(doc.text(cfg["lately"], 56, yb, 16, "body", fill=th["muted"]))
        yb += 24
    if cfg.get("status"):
        left.append(f'<circle cx="62" cy="{yb + 9:.1f}" r="5.5" fill="none" stroke="{th["accent"]}" stroke-width="2"/>')
        left.append(doc.text(cfg["status"], 76, yb + 15, 17, "strong", fill=th["accent"]))
        yb += 30
    legend = ("Read from the centre out: one ring per year, wider when busier. The outer ring is this year, "
              "one tower per day. Roots are skills; flags mark where projects began.")
    ly0 = yb + 34
    for k, line in enumerate(wrap(legend, "italic", 15, 330, 5)):
        left.append(doc.text(line, 56, ly0 + k * 21, 15, "italic", fill=th["muted"]))
    # title block
    bx, byy, bw, bh = 56, H - 120, 400, 88
    cellsb = [("Drawn by", f"@{data['login']}"), ("Updated", today.strftime("%-d %b %Y")),
              ("Public repos", f"{data.get('repo_count', len(projects))}"),
              ("All contributions", f"{sum(totals.values()):,}")]
    tb = [f'<rect x="{bx}" y="{byy}" width="{bw}" height="{bh}" fill="{th["box"]}" stroke="{th["box_line"]}" stroke-width="1.5"/>'
          f'<path d="M{bx + bw / 2} {byy}V{byy + bh}M{bx} {byy + bh / 2}H{bx + bw}" stroke="{th["box_line"]}" stroke-width="1.5"/>']
    for i, (k, v) in enumerate(cellsb):
        cx_, cy_ = bx + (i % 2) * bw / 2 + 12, byy + (i // 2) * bh / 2
        tb.append(doc.text(k, cx_, cy_ + 16, 12.5, "body", fill=th["muted"]))
        tb.append(doc.text(v, cx_, cy_ + 37, 18, "strong", fill=th["ink"]))
    left += tb

    css = (".t{transform-box:fill-box;transform-origin:50% 100%;transition:transform .28s ease,opacity .28s ease}"
           ".lb,.tg{opacity:0;transition:opacity .15s;pointer-events:none}"
           ".city:hover .t{transform:scaleY(.14);opacity:.4}"
           ".city .d:hover .t{transform:translateY(-10px);opacity:1}"
           f".city .d:hover .top{{fill:{th['hi_top']}}}.city .d:hover .l{{fill:{th['hi_left']}}}"
           f".city .d:hover .r{{fill:{th['hi_right']}}}"
           ".city .d:hover .lb{opacity:1}.city:hover~.flags,.city:hover~.callout{opacity:.18}"
           ".callout{pointer-events:none;transition:opacity .25s}"
           ".flag,.root,.city{transition:opacity .25s}"
           ".flag:hover .tg{opacity:1}"
           f".flag:hover .fl{{stroke:{th['accent']};stroke-width:2}}"
           ".root{cursor:default}.root:hover .tip{r:7}")
    for s in skills:
        slug = s.lower().replace(" ", "-")
        css += (f".r-{slug}:hover~.flags .flag:not(.f-{slug}){{opacity:.15}}"
                f".r-{slug}:hover~.flags .f-{slug} .fl{{stroke:{SKILL_COLORS.get(s, th['accent'])};stroke-width:2.4}}"
                f".r-{slug}:hover~.city{{opacity:.35}}"
                f".roots-wrap:hover .root{{opacity:.5}}")
    css += ".root:hover{opacity:1!important}"
    title = (f"{name}. {bio}. Skills: " + "; ".join(f"{s} ({t})" for s, t in skills.items())
             + ". Projects: " + "; ".join(p["name"] for p in projects))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{escape(title)}"><title>{escape(title)}</title><style>{css}</style>{doc.defs_block()}'
           + "".join(out) + "".join(left)
           + "".join(root_svg) + "".join(body) + "".join(notes)
           + f'<g class="city"><ellipse cx="{CX}" cy="{CY}" rx="{R}" ry="{R / 2}" fill="transparent"/>' + "".join(city) + "</g>"
           + '<g class="flags">' + "".join(flags) + "</g>"
           + '<g class="callout">' + "".join(callout) + "</g>"
           + "</svg>")
    return svg
