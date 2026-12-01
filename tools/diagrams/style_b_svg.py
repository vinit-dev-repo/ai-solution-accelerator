"""Style B primitives for script-drawn SVG diagrams.

Some pictures are fixed grids or step-by-step panels that the flowchart layout engines keep
tearing apart (found 2026-09-28 on Python chapter 04). Those are drawn directly by a script in
the subject's `_assets/src/`, and every such script draws with THIS module so the result carries
the same skin as the mermaid renders: the same palette, font, 3px corners, line colour and
background as `mermaid-config.json`. Never put a raw colour in a diagram script.

A generator script does:

    import sys; from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "_assets_theme"))
    from style_b_svg import Canvas
    c = Canvas("py-ch04-1", width, height)
    ... c.cell(...) / c.tag(...) / c.obj(...) / c.arrow(...) / c.panel(...) / c.label(...)
    c.write(Path(__file__).resolve().parent.parent / "py-ch04-1.svg")

Text is XML-escaped here, so a label may contain `<`, `>` or `&` freely.
"""
from xml.sax.saxutils import escape

BG = "#FBFCFE"
FONT = "Segoe UI, Inter, Arial, sans-serif"
LINE = "#718096"
MUTED = "#475569"
PANEL = ("#F7F9FC", "#C8D2E1")
ROLE = {  # fill, stroke, text - the Style B semantic roles from mermaid-config.json
    "input": ("#EEF2FF", "#8B99CF", "#24324A"),
    "action": ("#E8EDFC", "#8191C4", "#293B73"),
    "data": ("#E4F3EF", "#6FABA0", "#164E46"),
    "result": ("#E4F3EF", "#6FABA0", "#164E46"),
    "decision": ("#FFF4DB", "#C7A465", "#604518"),
    "note": ("#FFF4DB", "#C7A465", "#604518"),
    "error": ("#FBEDED", "#C88D91", "#7A2E2E"),
    "ghost": ("#FBFCFE", "#C8D2E1", "#8A94A6"),
}


class _Arrow(str):
    """The SVG text of an arrow() connector plus the points it was asked for, so svg() can route it
    again once every box is drawn. It is an ordinary string to any script that edits or joins
    parts; an edit (str.replace) returns a plain string, which keeps the first route."""

    def __new__(cls, text, args):
        obj = super().__new__(cls, text)
        obj.args = args
        return obj


class Canvas:
    def __init__(self, slug, width, height):
        self.slug, self.w, self.h = slug, width, height
        self.parts = []
        self.boxes = []  # every rect() drawn, so arrow() can tell which side of a box it touches
        self._mids = []  # middle lines of two-elbow routes, so crossing routes do not share one

    # ---- primitives -------------------------------------------------------------------
    def rect(self, x, y, w, h, role="input", dashed=False, rx=3):
        fill, stroke, _ = ROLE[role]
        self.boxes.append((x, y, w, h))
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
                          f'fill="{fill}" stroke="{stroke}" stroke-width="1.2"{dash}/>')

    def text(self, x, y, s, size=15, fill="#24324A", weight="normal", anchor="middle", family=None):
        fam = family or FONT
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
                          f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>')

    def text_rich(self, x, y, segments, size=15, fill="#24324A", anchor="middle"):
        """One line of text with mixed weights: segments is [(text, bold?), ...]."""
        spans = "".join(f'<tspan font-weight="{"bold" if bold else "normal"}">{escape(s)}</tspan>'
                        for s, bold in segments)
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
                          f'fill="{fill}" text-anchor="{anchor}">{spans}</text>')

    def label(self, x, y, s, size=13, anchor="middle", weight="normal"):
        """Quiet explanatory text in the muted grey."""
        self.text(x, y, s, size, MUTED, weight, anchor)

    def line(self, x1, y1, x2, y2, dashed=False):
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="1.3"{dash}/>')

    def _side(self, x, y):
        """'v' when (x, y) sits on the top or bottom edge of a drawn box, 'h' on its left or right
        edge, None when it touches no box. The smallest touching box wins (a cell inside a frame)."""
        best = None
        for bx, by, bw, bh in self.boxes:
            within_x = bx - 6 <= x <= bx + bw + 6
            within_y = by - 6 <= y <= by + bh + 6
            if within_x and (abs(y - by) <= 6 or abs(y - (by + bh)) <= 6):
                side = "v"
            elif within_y and (abs(x - bx) <= 6 or abs(x - (bx + bw)) <= 6):
                side = "h"
            else:
                continue
            if best is None or bw * bh < best[0]:
                best = (bw * bh, side)
        return best[1] if best else None

    def arrow(self, x1, y1, x2, y2, dashed=False):
        """A connector from (x1, y1) to (x2, y2). House rule (user 2026-10-15): no slanted
        connectors. Points within 10px of lining up are drawn exactly level or upright; otherwise
        the route is right-angled with small curved elbows. It leaves along the side of the box it
        starts on and arrives along the side of the box it ends on: top/bottom edges run
        vertically, left/right edges horizontally; with no box under a point, the longer
        direction decides. Two routes that swap sides (they cross) get different middle lines,
        so they meet at one point instead of sharing a stretch of line. A script may draw the
        boxes after the arrows, so the route is worked out again in svg(), when every box is
        known; until then the part holds a first route (and stays an ordinary string for
        scripts that edit or join parts)."""
        self.parts.append(_Arrow(self._route(x1, y1, x2, y2, dashed), (x1, y1, x2, y2, dashed)))

    def _free_mid(self, kind, a1, a2, b1, b2, mid):
        """A middle line for a two-elbow route that does not lie on the middle line of an earlier
        route it crosses. kind 'v' = down-across-down: a = x ends, b = y ends, mid is a y."""
        lo, hi = min(b1, b2) + 9, max(b1, b2) - 9
        for step in (0, -14, 14, -28, 28, -42, 42):
            cand = round(mid + step, 1)
            if not lo <= cand <= hi:
                continue
            clash = False
            for k, p1, p2, q1, q2, m in self._mids:
                if k != kind or abs(m - cand) > 6:
                    continue
                spans_overlap = min(max(a1, a2), max(p1, p2)) > max(min(a1, a2), min(p1, p2))
                crossing = (a1 - p1) * (a2 - p2) < 0
                if spans_overlap and crossing:
                    clash = True
                    break
            if not clash:
                return cand
        return mid

    def _route(self, x1, y1, x2, y2, dashed):
        if x1 != x2 and y1 != y2:  # off in both directions: snap the short one when it is tiny
            if abs(y2 - y1) <= 10 and abs(x2 - x1) > abs(y2 - y1):
                y2 = y1
            elif abs(x2 - x1) <= 10 and abs(y2 - y1) > abs(x2 - x1):
                x2 = x1
        if x1 == x2 or y1 == y2:
            dash = ' stroke-dasharray="5 4"' if dashed else ""
            return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="1.3"'
                    f'{dash} marker-end="url(#{self.slug}-arrow)"/>')
        longer = "h" if abs(x2 - x1) >= abs(y2 - y1) else "v"
        leave = self._side(x1, y1) or longer
        enter = self._side(x2, y2) or longer
        if leave == "h" and enter == "h":
            xm = self._free_mid("h", y1, y2, x1, x2, round((x1 + x2) / 2, 1))
            self._mids.append(("h", y1, y2, x1, x2, xm))
            pts = [(x1, y1), (xm, y1), (xm, y2), (x2, y2)]
        elif leave == "v" and enter == "v":
            ym = self._free_mid("v", x1, x2, y1, y2, round((y1 + y2) / 2, 1))
            self._mids.append(("v", x1, x2, y1, y2, ym))
            pts = [(x1, y1), (x1, ym), (x2, ym), (x2, y2)]
        elif leave == "h":
            pts = [(x1, y1), (x2, y1), (x2, y2)]
        else:
            pts = [(x1, y1), (x1, y2), (x2, y2)]
        return self._poly(pts, dashed)

    def elbow_arrow(self, x1, y1, x2, y2, dashed=False):
        """Right-angled connector with a small curved elbow: horizontal, then vertical."""
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        r = 8 if abs(y2 - y1) > 16 and abs(x2 - x1) > 16 else 0
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1
        if r:
            d = (f"M{x1} {y1} L{x2 - sx * r} {y1} Q{x2} {y1} {x2} {y1 + sy * r} L{x2} {y2}")
        else:
            d = f"M{x1} {y1} L{x2} {y1} L{x2} {y2}"
        self.parts.append(f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.3"{dash} '
                          f'marker-end="url(#{self.slug}-arrow)"/>')

    def poly_arrow(self, points, dashed=False, radius=8):
        """An orthogonal connector through `points` [(x, y), ...] with small curved elbows
        and an arrowhead at the end. Consecutive points must share an x or a y."""
        self.parts.append(self._poly(points, dashed, radius))

    def _poly(self, points, dashed=False, radius=8):
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        d = [f"M{points[0][0]} {points[0][1]}"]
        for i in range(1, len(points) - 1):
            (px, py), (cx, cy), (nx, ny) = points[i - 1], points[i], points[i + 1]
            r = min(radius, abs(cx - px) / 2 or radius, abs(cy - py) / 2 or radius,
                    abs(nx - cx) / 2 or radius, abs(ny - cy) / 2 or radius)
            ax = cx - r * (1 if cx > px else -1 if cx < px else 0)
            ay = cy - r * (1 if cy > py else -1 if cy < py else 0)
            bx = cx + r * (1 if nx > cx else -1 if nx < cx else 0)
            by = cy + r * (1 if ny > cy else -1 if ny < cy else 0)
            d.append(f"L{ax} {ay} Q{cx} {cy} {bx} {by}")
        d.append(f"L{points[-1][0]} {points[-1][1]}")
        return (f'<path d="{" ".join(d)}" fill="none" stroke="{LINE}" stroke-width="1.3"{dash} '
                f'marker-end="url(#{self.slug}-arrow)"/>')

    def diamond(self, cx, cy, w, h, s, role="decision", size=14):
        fill, stroke, color = ROLE[role]
        pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
        self.parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" stroke-linejoin="round"/>')
        self.text(cx, cy + size * 0.36, s, size, color)

    # ---- composite shapes -------------------------------------------------------------
    def cell(self, x, y, w, h, main, sub=None, role="input", dashed=False, main_size=22):
        """A grid cell: a big value, optionally a small line underneath."""
        self.rect(x, y, w, h, role, dashed)
        color = ROLE[role][2]
        if sub is None:
            self.text(x + w / 2, y + h / 2 + main_size * 0.36, main, main_size, color, "bold")
        else:
            self.text(x + w / 2, y + h / 2 - 2, main, main_size, color, "bold")
            self.text(x + w / 2, y + h - 10, sub, 12, color)

    def tag(self, x, y, name, w=96, h=40, role="input"):
        """A name tag: the variable name in a small rounded box. Returns (right-middle point)."""
        self.rect(x, y, w, h, role)
        self.text(x + w / 2, y + h / 2 + 5, name, 15, ROLE[role][2], "bold", family="Consolas, Menlo, monospace")
        return (x + w, y + h / 2)

    def obj(self, x, y, w, h, value, typ, role="data", dashed=False, note=None):
        """An object box: type name in the corner, the value large. Returns (left-middle point)."""
        self.rect(x, y, w, h, role, dashed)
        color = ROLE[role][2]
        self.text(x + 10, y + 16, typ, 11, color, "normal", "start")
        self.text(x + w / 2, y + h / 2 + 8, value, 18, color, "bold", family="Consolas, Menlo, monospace")
        if note:
            self.text(x + w / 2, y + h - 8, note, 11, color)
        return (x, y + h / 2)

    def panel(self, x, y, w, h, title):
        fill, stroke = PANEL
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" ry="3" '
                          f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
        self.text(x + w / 2, y + 22, title, 14, MUTED, "bold")

    # ---- output -----------------------------------------------------------------------
    def svg(self):
        head = (f'<svg id="{self.slug}" xmlns="http://www.w3.org/2000/svg" width="100%" '
                f'viewBox="0 0 {self.w} {self.h}" style="max-width: {self.w}px; background-color: {BG};" '
                f'role="graphics-document document">'
                f'<defs><marker id="{self.slug}-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
                f'markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{LINE}"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="{BG}"/>')
        # an arrow() part that no script has edited is routed again, now that every box is known
        self._mids = []
        body = "".join(self._route(*p.args) if type(p) is _Arrow else p for p in self.parts)
        return head + body + "</svg>\n"

    def write(self, path):
        import xml.dom.minidom
        s = self.svg()
        xml.dom.minidom.parseString(s)  # refuse to write a file a browser would show as broken
        path.write_text(s, encoding="utf-8")
        print("wrote", path.name, self.w, "x", self.h)
