"""Text to vector outlines: HarfBuzz shaping + fontTools glyph paths."""
from __future__ import annotations
import re
from pathlib import Path
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

FONTS = Path(__file__).resolve().parent.parent / "fonts"


class Face:
    def __init__(self, style: str):
        self.subs = []
        for sub in ("latin", "latin-ext"):
            path = FONTS / f"newsreader-{style}-{sub}.ttf"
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


