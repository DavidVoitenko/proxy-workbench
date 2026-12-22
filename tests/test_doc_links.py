"""Check relative Markdown links and heading anchors across repository docs."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {Path("packaging/gallery_repository/README.md")}

FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
HTML_ANCHOR_RE = re.compile(r"""<a\s+[^>]*(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
SCHEME_RE = re.compile(r"^(?:https?|mailto|tel|ftp|data):", re.IGNORECASE)
PUNCT_RE = re.compile(r"[^\w\s-]", re.UNICODE)


def _strip_code(text: str) -> str:
    text = FENCE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def _github_slug(heading: str) -> str:
    # Remove inline markdown links inside headings while keeping link text.
    heading = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading)
    heading = re.sub(r"`([^`]+)`", r"\1", heading)
    heading = re.sub(r"<[^>]+>", "", heading)
    heading = heading.strip().lower()
    heading = PUNCT_RE.sub("", heading)
    heading = re.sub(r"\s", "-", heading)
    return heading


def _collect_anchors(md_path: Path) -> set[str]:
    raw = md_path.read_text(encoding="utf-8")
    anchors: set[str] = set()
    for match in HTML_ANCHOR_RE.finditer(raw):
        anchors.add(match.group(1).strip())
    stripped = FENCE_RE.sub("", raw)
    seen: dict[str, int] = {}
    for match in HEADING_RE.finditer(stripped):
        slug = _github_slug(match.group(2))
        if not slug:
            continue
        count = seen.get(slug, 0)
        anchors.add(slug if count == 0 else f"{slug}-{count}")
        seen[slug] = count + 1
    return anchors


def _doc_files() -> list[Path]:
    files = list((ROOT / "docs").rglob("*.md"))
    for name in ("README.md", "README.ru.md", "CONTRIBUTING.md", "CONTRIBUTING.ru.md"):
        candidate = ROOT / name
        if candidate.is_file():
            files.append(candidate)
    result = []
    for path in sorted(set(files)):
        rel = path.relative_to(ROOT)
        if rel in EXCLUDED:
            continue
        result.append(path)
    return result


class DocLinksTest(unittest.TestCase):
    def test_relative_doc_links_and_anchors_exist(self) -> None:
        anchor_cache: dict[Path, set[str]] = {}
        failures: list[str] = []

        for page in _doc_files():
            rel_page = page.relative_to(ROOT).as_posix()
            text = _strip_code(page.read_text(encoding="utf-8"))
            for match in LINK_RE.finditer(text):
                raw_target = match.group(1).strip()
                if not raw_target or SCHEME_RE.match(raw_target):
                    continue
                path_part, sep, anchor_part = raw_target.partition("#")
                path_part = unquote(path_part)
                anchor = unquote(anchor_part) if sep else ""

                target = page if not path_part else (page.parent / path_part).resolve()
                if not target.exists():
                    failures.append(f"{rel_page}: missing target for link ({raw_target})")
                    continue

                if anchor and target.is_file() and target.suffix.lower() == ".md":
                    anchors = anchor_cache.get(target)
                    if anchors is None:
                        anchors = _collect_anchors(target)
                        anchor_cache[target] = anchors
                    if anchor not in anchors:
                        failures.append(
                            f"{rel_page}: missing anchor #{anchor} in link ({raw_target})"
                        )

        self.assertEqual(
            failures,
            [],
            "Broken documentation links found:\n" + "\n".join(failures),
        )


if __name__ == "__main__":
    unittest.main()
