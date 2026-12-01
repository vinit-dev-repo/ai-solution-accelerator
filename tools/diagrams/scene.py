"""Layout helpers for the diagrams in this repository.

Every colour, font and corner comes from ``style_b_svg`` (the "Soft Material" house
style), so all pictures read as one hand. A diagram source is a small script under a
package's ``docs/src/`` folder that builds a ``Scene`` or a ``Sequence`` and calls
``finish``. Never hand-edit a generated SVG: change the source and run
``python tools/diagrams/render.py``.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from style_b_svg import BG, LINE, MUTED, ROLE, Canvas  # noqa: E402 (needs the path line above)

INK = ROLE["input"][2]

# Small line icons, drawn in a 32 x 32 box. One icon per kind of thing, so a reader
# can tell a module from a store or a file without reading the label.
ICONS = {
    "module": '<path d="M3 10 L16 3 L29 10 L16 17 Z M3 10 V24 L16 31 L29 24 V10 M16 17 V31"/>',
    "process": ('<path d="M6 6 H26 V26 H6 Z M11 12 H21 M11 18 H21 M1 10 H6 M1 22 H6 M26 10 H31 '
                'M26 22 H31 M10 1 V6 M22 1 V6 M10 26 V31 M22 26 V31"/>'),
    "file": '<path d="M4 1 H21 L29 9 V31 H4 Z M21 1 V9 H29 M9 16 H24 M9 22 H24"/>',
    "person": '<circle cx="16" cy="8" r="6"/><path d="M3 30 C3 13 29 13 29 30 Z"/>',
    "shield": '<path d="M16 2 L28 7 V16 C28 24 22 29 16 31 C10 29 4 24 4 16 V7 Z M10 16 L14 20 L22 11"/>',
    "plug": '<path d="M11 2 V10 M21 2 V10 M7 10 H25 V16 C25 22 21 25 16 25 C11 25 7 22 7 16 Z M16 25 V31"/>',
    "terminal": '<rect x="1" y="2" width="30" height="24" rx="2"/><path d="M6 9 L11 14 L6 19 M15 19 H24"/>',
    "browser": ('<rect x="1" y="2" width="30" height="27" rx="2"/><path d="M1 9 H31 M5 5 H7 M10 5 H12 '
                'M8 15 L4 19 L8 23 M24 15 L28 19 L24 23"/>'),
    "cloud": '<path d="M9 25 H24 C32 25 32 14 24 14 C24 5 11 5 10 13 C2 13 2 25 9 25 Z"/>',
}


class Scene(Canvas):
    """A free-form picture: titled boxes with icons, numbered links, stores and notes."""

    def __init__(self, slug: str, width: int, height: int, title: str) -> None:
        super().__init__(slug, width, height)
        self.title = title
        self.text(20, 42, title, 22, INK, "bold", "start")

    def icon(self, x: float, y: float, kind: str, role: str = "input") -> None:
        self.parts.append(f'<g transform="translate({x},{y})" fill="none" stroke="{ROLE[role][2]}" '
                          f'stroke-width="1.5" stroke-linejoin="round">{ICONS[kind]}</g>')

    def node(self, x, y, w, h, title, lines=(), kind="module", role="input", mono=()):
        """A box with an icon, a bold title and left-aligned lines.

        ``mono`` holds the indexes of lines to set in a monospace face (code or SQL).
        """
        self.rect(x, y, w, h, role, role == "ghost")
        self.icon(x + 12, y + 13, kind, role)
        self.text(x + 54, y + 34, title, 16, ROLE[role][2], "bold", "start")
        for i, line in enumerate(lines):
            family = "Consolas, Menlo, monospace" if i in mono else None
            self.text(x + 16, y + 66 + i * 21, line, 13 if i in mono else 14, ROLE[role][2],
                      anchor="start", family=family)

    def store(self, x, y, w, h, title, lines=()):
        """A database cylinder (a database stays a cylinder in the house style)."""
        fill, stroke, ink = ROLE["data"]
        self.boxes.append((x, y, w, h))
        self.parts.append(
            f'<path d="M{x} {y + 13} C{x} {y - 4} {x + w} {y - 4} {x + w} {y + 13} V{y + h - 13} '
            f'C{x + w} {y + h + 4} {x} {y + h + 4} {x} {y + h - 13} Z" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="1.2"/><path d="M{x} {y + 13} C{x} {y + 30} {x + w} {y + 30} {x + w} {y + 13}" '
            f'fill="none" stroke="{stroke}"/>')
        self.text(x + w / 2, y + 52, title, 16, ink, "bold")
        for i, line in enumerate(lines):
            self.text(x + w / 2, y + 76 + i * 21, line, 14, ink)

    def step(self, x: float, y: float, n: int) -> None:
        """A numbered badge that gives the reading order of a link."""
        fill, stroke, ink = ROLE["result"]
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{fill}" stroke="{stroke}"/>')
        self.text(x, y + 4, str(n), 12, ink, "bold")

    def link(self, points, label="", at=None, n=None, dashed=False):
        """A right-angled arrow through ``points``; ``at`` is where its label sits."""
        self.poly_arrow(points, dashed)
        if label and at:
            self.label(at[0], at[1], label, 13)
        if n and at:
            self.step(at[0], at[1] - 26, n)

    def note(self, x, y, w, h, lines, role="note", title=None):
        self.rect(x, y, w, h, role)
        top = y + 26
        if title:
            self.text(x + 14, top, title, 14, ROLE[role][2], "bold", "start")
            top += 23
        for i, line in enumerate(lines):
            self.text(x + 14, top + i * 21, line, 14, ROLE[role][2], anchor="start")

    def _content_bottom(self) -> float:
        return max((y + h for _x, y, _w, h in self.boxes), default=self.h - 20)

    def _fit_height(self) -> None:
        """Trim an empty band under the last box, leaving the usual 20px margin."""
        self.h = min(self.h, int(self._content_bottom() + 20))

    def finish(self, description: str) -> None:
        """Add the accessible title and description, check the XML, and write the file."""
        self._fit_height()
        svg = self.svg()
        end = svg.index(">") + 1
        svg = (svg[:end] + "<title>" + escape(self.title) + "</title><desc>" + escape(description)
               + "</desc>" + svg[end:])
        ET.fromstring(svg)  # refuse to write a file a browser would show as broken
        out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(sys.argv[0]).resolve().parent.parent / f"{self.slug}.svg"
        out.write_text(svg, encoding="utf-8", newline="\n")
        print("wrote", out.name, self.w, "x", self.h)


class Sequence(Scene):
    """A UML sequence diagram: participants across the top, time running down.

    A solid line with a filled head is a call; a dashed line with an open head is a
    reply. ``participants`` is a list of ``(name, subtitle, role)``.
    """

    HEAD_Y, HEAD_H = 70, 62

    def __init__(self, slug, width, height, title, participants, margin=40, head_w=200, lifeline_end=None):
        super().__init__(slug, width, height, title)
        count = len(participants)
        span = width - 2 * margin - head_w
        self.xs = [margin + head_w / 2 + (span * i / (count - 1) if count > 1 else 0) for i in range(count)]
        self._lifeline_end = lifeline_end
        self._last_y = self.HEAD_Y + self.HEAD_H
        # Lifelines sit under everything else, so their place in the part list is kept
        # here and they are drawn in finish(), once the closing note's position is known.
        self._lifeline_slot = len(self.parts)
        for x, (name, sub, role) in zip(self.xs, participants):
            self.rect(x - head_w / 2, self.HEAD_Y, head_w, self.HEAD_H, role)
            self.text(x, self.HEAD_Y + 27, name, 16, ROLE[role][2], "bold")
            self.text(x, self.HEAD_Y + 48, sub, 13, ROLE[role][2])

    def _head(self, x: float, y: float, direction: int, filled: bool) -> None:
        """An arrowhead whose tip is at (x, y), pointing along ``direction`` (+1 right, -1 left)."""
        back = x - 11 * direction
        if filled:
            self.parts.append(f'<path d="M{back} {y - 5} L{x} {y} L{back} {y + 5} Z" fill="{LINE}"/>')
        else:
            self.parts.append(f'<path d="M{back} {y - 5} L{x} {y} L{back} {y + 5}" fill="none" '
                              f'stroke="{LINE}" stroke-width="1.3"/>')

    def _backing(self, x: float, baseline: float, label: str, mono: bool) -> None:
        """A background-coloured strip behind a label, so a lifeline never runs through text."""
        width = min(len(label) * (7.3 if mono else 7.0) + 10, self.w - 8 - (x - 5))
        self.parts.append(f'<rect x="{x - 5}" y="{baseline - 14}" width="{round(width, 1)}" height="19" fill="{BG}"/>')

    def message(self, src: int, dst: int, y: float, label: str, n: int | None = None,
                reply: bool = False, mono: bool = False) -> None:
        """A call (solid) or a reply (dashed) between two lifelines at height ``y``."""
        x1, x2 = self.xs[src], self.xs[dst]
        self._last_y = max(self._last_y, y)
        direction = 1 if x2 > x1 else -1
        dash = ' stroke-dasharray="6 4"' if reply else ""
        self.parts.append(f'<line x1="{x1}" y1="{y}" x2="{x2 - direction}" y2="{y}" stroke="{LINE}" '
                          f'stroke-width="1.3"{dash}/>')
        self._head(x2, y, direction, filled=not reply)
        left = min(x1, x2)
        text_x = left + 16
        if n:
            self.step(left + 26, y - 17, n)
            text_x = left + 46
        family = "Consolas, Menlo, monospace" if mono else None
        self._backing(text_x, y - 12, label, mono)
        self.text(text_x, y - 12, label, 13 if mono else 14, MUTED if reply else INK, anchor="start",
                  family=family)

    def self_call(self, who: int, y: float, label: str, n: int | None = None) -> None:
        """Work a participant does itself: a small loop out of and back into its lifeline."""
        x = self.xs[who]
        self._last_y = max(self._last_y, y + 22)
        self.parts.append(f'<path d="M{x} {y} H{x + 34} V{y + 22} H{x + 2}" fill="none" stroke="{LINE}" '
                          f'stroke-width="1.3"/>')
        self._head(x, y + 22, -1, filled=True)
        text_x = x + 46
        if n:
            self.step(x + 58, y + 11, n)
            text_x = x + 78
        self._backing(text_x, y + 16, label, False)
        self.text(text_x, y + 16, label, 14, INK, anchor="start")

    def over(self, first: int, last: int, y: float, h: float, lines, role="note", title=None, pad=110):
        """A note box spanning the lifelines ``first`` to ``last``."""
        x = self.xs[first] - pad
        self.note(x, y, self.xs[last] + pad - x, h, lines, role, title)

    def _fit_height(self) -> None:
        """End the lifelines just above the closing note (or below the last message),
        then trim the canvas to the content."""
        closing = [y for _x, y, w, _h in self.boxes if w >= 0.8 * self.w and y > self._last_y]
        limit = min(closing) - 12 if closing else self._last_y + 30
        # An end given by the source is kept only when it stops short of the closing note.
        end = min(self._lifeline_end or limit, limit)
        lines = "".join(f'<line x1="{x}" y1="{self.HEAD_Y + self.HEAD_H}" x2="{x}" y2="{end}" '
                        f'stroke="{LINE}" stroke-width="1" stroke-dasharray="6 5"/>' for x in self.xs)
        self.parts.insert(self._lifeline_slot, lines)
        self.h = min(self.h, int(max(self._content_bottom(), end) + 20))
