"""Rebuild every diagram in the repository from its source script.

A diagram source is ``<folder>/docs/src/<slug>.py``; its picture is written beside
the ``src`` folder as ``<folder>/docs/<slug>.svg``. Run from the repository root:

    python tools/diagrams/render.py            # rebuild all
    python tools/diagrams/render.py k03        # rebuild the sources whose path contains "k03"
    python tools/diagrams/render.py --check    # fail if a committed SVG differs from its source

Sources whose file name starts with an underscore are helpers, not pictures.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def sources(pattern: str | None) -> list[Path]:
    found = [p for p in sorted(ROOT.glob("**/docs/src/*.py"))
             if not p.name.startswith("_") and "node_modules" not in p.parts and ".venv" not in p.parts]
    return [p for p in found if pattern is None or pattern in p.as_posix()]


def render(source: Path, target: Path) -> None:
    # The source imports ``scene`` from this folder; nothing else is put on the path.
    env = dict(os.environ, PYTHONPATH=str(HERE), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, str(source), str(target)], check=True, env=env,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def main(argv: list[str]) -> int:
    check = "--check" in argv
    names = [a for a in argv if not a.startswith("--")]
    todo = sources(names[0] if names else None)
    stale = []
    for source in todo:
        target = source.parent.parent / f"{source.stem}.svg"
        if not check:
            render(source, target)
            print("rendered", target.relative_to(ROOT).as_posix())
            continue
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / target.name
            render(source, fresh)
            if not target.exists() or fresh.read_bytes() != target.read_bytes():
                stale.append(target.relative_to(ROOT).as_posix())
    if check:
        for name in stale:
            print("stale:", name)
        print(f"{len(todo)} diagram(s) checked, {len(stale)} stale")
        return 1 if stale else 0
    print(f"{len(todo)} diagram(s) rendered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
