"""House rules a linter does not know.

- Every Python file is short and opens with a note on what it does.
- Every setting in config/example.env is read somewhere in the app.

Usage: python scripts/check_layout.py   (exit 1 and one line per problem when a rule is broken)
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 150
EXAMPLE_ENV = "config/example.env"
PACKAGE = "team_assistant"
# NAME=value as dotenv reads it, also when it is commented out
SETTING = re.compile(r"^(?:#\s*)?(?:export\s+)?([A-Za-z_]\w*)\s*=")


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


def settings_read(tree: ast.AST) -> set[str]:
    """Names one file really reads: os.environ.get("X"), os.environ["X"] or os.getenv("X"), not a mention in a text."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and ast.unparse(node.func) in ("os.environ.get", "os.getenv"):
            key = node.args[0]
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) and ast.unparse(node.value) == "os.environ":
            key = node.slice
        else:
            continue
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            names.add(key.value)
    return names


def unread_settings(example: str, sources: list[str]) -> list[str]:
    """Settings the example env file offers that none of the sources reads."""
    offered = [found.group(1) for line in example.splitlines() if (found := SETTING.match(line.strip()))]
    read = set().union(*(settings_read(ast.parse(text)) for text in sources))
    return [name for name in offered if name not in read]


def main() -> int:
    """Check every Python file git knows about, also new ones that are not committed yet."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split("\n")
    paths = [ROOT / name for name in listed if name and (ROOT / name).exists()]
    bad = [f"{p.relative_to(ROOT)}: {why}" for p in paths for why in problems(p)]
    app = [p.read_text(encoding="utf-8") for p in paths if p.relative_to(ROOT).parts[0] == PACKAGE]
    example = (ROOT / EXAMPLE_ENV).read_text(encoding="utf-8")
    bad += [f"{EXAMPLE_ENV}: no code reads {name}" for name in unread_settings(example, app)]
    print("\n".join(bad) if bad else f"layout ok ({len(paths)} files)")
    return 1 if bad or not paths else 0


if __name__ == "__main__":
    sys.exit(main())
