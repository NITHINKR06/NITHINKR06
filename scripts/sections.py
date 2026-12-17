"""The sections under the stump, drawn without a card so they sit straight on GitHub's page.
Each comes in a dark and a light file; the README picks one with <picture>.

techstack_bare  each skill is a stack of blocks: its language at the base (thicker when more of the
                code is in it), the tools on top
contact_bare    the "Get in touch" heading
contact_link    one contact entry: label, value, coral underline and arrow (wrapped in <a> in the README)
"""
from __future__ import annotations

from html import escape

from typeset import Doc, face, fit
from stump import THEMES, SKILL_COLORS

TH = THEMES["blueprint"]
W = 1200


def pts(ps) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)


def _shade(hexcol: str, f: float) -> str:
    c = [int(hexcol[i:i + 2], 16) for i in (1, 3, 5)]
    c = [max(0, min(255, int(v * f))) for v in c]
    return "#" + "".join(f"{v:02x}" for v in c)

MODES = {
    "dark": dict(ink="#e6edf3", muted="#9198a1", faint="#6e7681", edge="#ffffff", edge_op=".8", rule="#30363d"),
    "light": dict(ink="#1f2328", muted="#59636e", faint="#818b98", edge="#1c4a96", edge_op=".9", rule="#d1d9e0"),
}


def _bare(w, h, inner, doc, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            + (f"<style>{css}</style>" if css else "") + doc.defs_block() + inner + "</svg>")


def bare_heading(doc, title, caption, m, x=0, y=52):
    return (doc.text(title, x, y, 40, "display", fill=m["ink"], tracking=-.4)
            + doc.text(caption, x, y + 34, 18, "italic", fill=m["muted"]))


def techstack_bare(languages, stacks, mode="dark"):
    m = MODES[mode]
    doc = Doc()
    total = sum(b for _, b in languages) or 1
    share = {n.lower(): b / total for n, b in languages}
    K, s, bh = .7071, 150, 32
    n = len(stacks)

    def base_h(name):
        return 24 + 70 * share[name.lower()] if name.lower() in share else 36
    tallest = max(base_h(v["base"]) + bh * len(v["tools"]) for v in stacks.values())
    cy_all = 120 + 84 + s * K / 2 + tallest
    base_y = cy_all + s * K / 2
    h = int(base_y + 20)
    out = [bare_heading(doc, "Tech stack", "Each skill is a stack: its language at the base, thicker when more of my "
                                         "code is in it, and the tools I build with on top.", m)]
    gap_x = W / n

    def P(cx, cy, u, v, z):
        return cx + (u - v) * K, cy + (u + v) * K * .5 - z
    blocks_svg = []
    for i, (skill, spec) in enumerate(stacks.items()):
        col = SKILL_COLORS.get(skill, TH["accent"])
        cx, cy, a = gap_x * (i + .5), cy_all, s / 2
        z = 0
        for name, hh, is_base in [(spec["base"], base_h(spec["base"]), True)] + [(t, bh, False) for t in spec["tools"]]:
            top = [P(cx, cy, -a, -a, z + hh), P(cx, cy, a, -a, z + hh), P(cx, cy, a, a, z + hh), P(cx, cy, -a, a, z + hh)]
            left = [P(cx, cy, -a, a, z + hh), P(cx, cy, a, a, z + hh), P(cx, cy, a, a, z), P(cx, cy, -a, a, z)]
            right = [P(cx, cy, a, -a, z + hh), P(cx, cy, a, a, z + hh), P(cx, cy, a, a, z), P(cx, cy, a, -a, z)]
            if is_base:
                fl, fr, ft, ink = col, _shade(col, .78), _shade(col, 1.12), "#ffffff" if mode == "dark" else "#1b1f24"
            else:
                fl, fr, ft, ink = TH["t_left"], TH["t_right"], TH["t_top"], "#10284f"
            e = f'stroke="{m["edge"]}" stroke-opacity="{m["edge_op"]}" stroke-width="1.1" stroke-linejoin="round"'
            lx, ly = P(cx, cy, -a, a, z)
            fs = fit(name, "strong", 16 if is_base else 15, s * .79 * 1.118 - 22, 11)
            text = (f'<g transform="matrix(0.894 0.447 0 1 {lx:.1f} {ly:.1f}) translate(12 {-(hh / 2 + fs * .36):.1f})">'
                    + doc.text(name, 0, 0, fs, "strong", fill=ink) + "</g>")
            extra = ""
            pct = share.get(name.lower(), 0) if is_base else 0
            if pct:
                rx, ry = P(cx, cy, a, a, z)
                extra = (f'<g transform="matrix(0.894 -0.447 0 1 {rx:.1f} {ry:.1f}) translate(10 {-hh / 2 + 4.5:.1f})">'
                         + doc.text(f"{pct * 100:.0f}% of my code", 0, 0, 13, "body", fill=ink, opacity=.9) + "</g>")
            blocks_svg.append(f'<g class="blk"><title>{escape(skill)}: {escape(name)}</title>'
                              f'<polygon points="{pts(left)}" fill="{fl}" {e}/><polygon points="{pts(right)}" fill="{fr}" {e}/>'
                              f'<polygon points="{pts(top)}" fill="{ft}" {e}/>{text}{extra}</g>')
            z += hh
        tx, ty = P(cx, cy, 0, 0, z)
        back = ty - s * K / 2
        blocks_svg.append(f'<path d="M{tx:.1f} {ty:.1f}V{back - 8:.1f}" stroke="{col}" stroke-width="1.5" stroke-dasharray="3 4"/>'
                          f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3" fill="{col}"/>'
                          + doc.text(skill, tx, back - 16, 24, "strong", fill=_shade(col, .8) if mode == "light" else col,
                                     anchor="middle")
                          + doc.text(f"{len(spec['tools'])} tool{'s' if len(spec['tools']) != 1 else ''}", tx, back - 44, 14, "italic", fill=m["faint"], anchor="middle"))
    css = (".blk{transition:transform .25s ease,opacity .25s ease}.stacks:hover .blk{opacity:.45}"
           ".stacks .blk:hover{opacity:1;transform:translateY(-12px)}")
    return _bare(W, h, out[0] + '<g class="stacks">' + "".join(blocks_svg) + "</g>", doc, css)


def contact_bare(mode="dark", title="Get in touch", caption=""):
    m = MODES[mode]
    doc = Doc()
    return _bare(W, 104 if caption else 70, bare_heading(doc, title, caption, m), doc)


def contact_link(label, value, mode="dark", w=280):
    """One contact entry with no box: small label, the value, and a coral arrow. Wrapped in <a> in the README."""
    m = MODES[mode]
    doc = Doc()
    vs = fit(value, "strong", 20, w - 40, 14)
    vw = face("strong").width(value, vs)
    acc = TH["accent"] if mode == "dark" else "#d9542c"
    inner = (doc.text(label, 0, 18, 14, "body", fill=m["muted"])
             + doc.text(value, 0, 46, vs, "strong", fill=m["ink"])
             + f'<path d="M0 58H{vw:.1f}" stroke="{acc}" stroke-width="2"/>'
             + f'<path d="M{vw + 10:.1f} 40l7-7m0 0h-6m6 0v6" stroke="{acc}" stroke-width="2" fill="none" stroke-linecap="round"/>')
    return _bare(w, 64, inner, doc)
