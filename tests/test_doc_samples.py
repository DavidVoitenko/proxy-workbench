"""Parse fenced Python, JSON, and TOML code samples in Markdown docs."""

from __future__ import annotations

import ast
import json
import re
import textwrap
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FENCE_OPEN_RE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?P<lang>[^\s`~]*)[ \t]*$")
SUPPORTED_LANGS = {"python", "json", "toml"}


def _iter_doc_files() -> list[Path]:
    files: list[Path] = []
    for name in ("README.md", "docs/readme/README.ru.md"):
        path = ROOT / name
        if path.is_file():
            files.append(path)
    for folder in ("docs", "integrations"):
        base = ROOT / folder
        if base.is_dir():
            files.extend(sorted(base.rglob("*.md")))
    return files


def _extract_blocks(path: Path) -> list[tuple[int, str, str]]:
    """Return ``(line_number, language, code)`` tuples for supported fenced blocks."""
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[tuple[int, str, str]] = []
    i = 0
    while i < len(lines):
        match = FENCE_OPEN_RE.match(lines[i])
        if not match:
            i += 1
            continue
        indent = match.group("indent")
        fence = match.group("fence")
        lang = match.group("lang").lower()
        start_line = i + 1
        close_re = re.compile(rf"^[ \t]*{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$")
        i += 1
        body: list[str] = []
        while i < len(lines) and not close_re.match(lines[i]):
            body.append(lines[i])
            i += 1
        if i < len(lines):
            i += 1
        if lang not in SUPPORTED_LANGS:
            continue
        if indent:
            trimmed = [
                line[len(indent) :] if line.startswith(indent) else line
                for line in body
            ]
        else:
            trimmed = body
        blocks.append((start_line, lang, textwrap.dedent("\n".join(trimmed))))
    return blocks


class DocSampleTests(unittest.TestCase):
    def test_fenced_python_json_and_toml_samples_parse(self) -> None:
        total = 0
        for path in _iter_doc_files():
            rel = path.relative_to(ROOT).as_posix()
            for line_no, lang, code in _extract_blocks(path):
                total += 1
                with self.subTest(page=rel, line=line_no, lang=lang):
                    if lang == "python":
                        ast.parse(code, filename=f"{rel}:{line_no}")
                    elif lang == "json":
                        json.loads(code)
                    elif lang == "toml":
                        tomllib.loads(code)
        self.assertGreater(total, 0, "Expected at least one python/json/toml code block in docs")
