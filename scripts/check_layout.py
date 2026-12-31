"""House rules a linter does not know: every Python file is short and opens with a note on what it does.

Usage: python scripts/check_layout.py   (exit 1 and one line per problem when a rule is broken)
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 150


def problems(path: Path) -> list[str]:
    """What is wrong with one file; an empty file (a bare __init__.py) is fine."""
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    found = []
    lines = len(text.splitlines())
    if lines > MAX_LINES:
        found.append(f"{lines} lines, at most {MAX_LINES}")
    if not ast.get_docstring(ast.parse(text)):
        found.append("does not open with a docstring")
    return found


def main() -> int:
    """Check every Python file git knows about, also new ones that are not committed yet."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split("\n")
    paths = [ROOT / name for name in listed if name and (ROOT / name).exists()]
    bad = [f"{p.relative_to(ROOT)}: {why}" for p in paths for why in problems(p)]
    print("\n".join(bad) if bad else f"layout ok ({len(paths)} files)")
    return 1 if bad or not paths else 0


if __name__ == "__main__":
    sys.exit(main())
