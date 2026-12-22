"""Check relative Markdown links and heading anchors across repository docs."""

from __future__ import annotations

import re
import tempfile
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
SCHEME_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|/|[a-z]:[\\/])", re.IGNORECASE)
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
    no_code = _strip_code(raw)
    anchors: set[str] = set()
    for match in HTML_ANCHOR_RE.finditer(no_code):
        anchors.add(match.group(1).strip())
    no_fences = FENCE_RE.sub("", raw)
    used: set[str] = set()
    counts: dict[str, int] = {}
    for match in HEADING_RE.finditer(no_fences):
        slug = _github_slug(match.group(2))
        if not slug:
            continue
        if slug not in used:
            candidate = slug
        else:
            n = counts.get(slug, 1)
            while f"{slug}-{n}" in used:
                n += 1
            candidate = f"{slug}-{n}"
            counts[slug] = n + 1
        used.add(candidate)
        anchors.add(candidate)
    return anchors


def _doc_files(root: Path) -> list[Path]:
    files: list[Path] = []
    docs_dir = root / "docs"
    if docs_dir.is_dir():
        files.extend(docs_dir.rglob("*.md"))
    for name in ("README.md", "README.ru.md", "CONTRIBUTING.md", "CONTRIBUTING.ru.md"):
        candidate = root / name
        if candidate.is_file() or candidate.is_symlink():
            files.append(candidate)
    result = []
    for path in sorted(set(files)):
        rel = path.relative_to(root)
        if rel in EXCLUDED:
            continue
        result.append(path)
    return result


def check_doc_links(root: Path) -> list[str]:
    root_resolved = root.resolve()
    anchor_cache: dict[Path, set[str]] = {}
    failures: list[str] = []

    for page in _doc_files(root):
        rel_page = page.relative_to(root).as_posix()
        resolved_page = page.resolve()
        if not resolved_page.is_relative_to(root_resolved):
            failures.append(f"{rel_page}: source file resolves outside repository root")
            continue

        text = _strip_code(resolved_page.read_text(encoding="utf-8"))
        for match in LINK_RE.finditer(text):
            raw_target = match.group(1).strip()
            if not raw_target or SCHEME_RE.match(raw_target):
                continue
            path_part, sep, anchor_part = raw_target.partition("#")
            path_part = unquote(path_part)
            anchor = unquote(anchor_part) if sep else ""

            candidate = resolved_page if not path_part else (page.parent / path_part)
            resolved_target = candidate.resolve()
            if not resolved_target.is_relative_to(root_resolved):
                failures.append(
                    f"{rel_page}: link resolves outside repository root ({raw_target})"
                )
                continue

            if not resolved_target.exists():
                failures.append(f"{rel_page}: missing target for link ({raw_target})")
                continue

            if anchor and resolved_target.is_file() and resolved_target.suffix.lower() == ".md":
                anchors = anchor_cache.get(resolved_target)
                if anchors is None:
                    anchors = _collect_anchors(resolved_target)
                    anchor_cache[resolved_target] = anchors
                if anchor not in anchors:
                    failures.append(
                        f"{rel_page}: missing anchor #{anchor} in link ({raw_target})"
                    )
    return failures


class DocLinksTest(unittest.TestCase):
    def test_relative_doc_links_and_anchors_exist(self) -> None:
        failures = check_doc_links(ROOT)
        self.assertEqual(
            failures,
            [],
            "Broken documentation links found:\n" + "\n".join(failures),
        )

    def test_repo_local_containment_and_non_relative_ignores(self) -> None:
        with tempfile.TemporaryDirectory() as outer:
            outer_path = Path(outer)
            outside = outer_path / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            repo = outer_path / "repo"
            docs = repo / "docs"
            docs.mkdir(parents=True)
            (docs / "index.md").write_text(
                "[ext](https://example.com) "
                "[proto](//example.com/a) "
                "[abs](/abs/path) "
                "[escape](../../outside.md)\n",
                encoding="utf-8",
            )
            failures = check_doc_links(repo)
            self.assertEqual(len(failures), 1, failures)
            self.assertIn("outside repository root", failures[0])
            self.assertIn("../../outside.md", failures[0])

            sym_target = docs / "sym_outside.md"
            try:
                sym_target.symlink_to(outside)
            except OSError:
                return
            failures_sym = check_doc_links(repo)
            self.assertTrue(
                any("sym_outside.md" in f and "outside repository root" in f for f in failures_sym),
                failures_sym,
            )

    def test_code_html_anchors_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            docs = repo / "docs"
            docs.mkdir()
            (docs / "target.md").write_text(
                '```html\n<a id="fenced-fake"></a>\n```\n'
                'Example `<a id="inline-fake"></a>` here.\n'
                '<a id="real-anchor"></a>\n',
                encoding="utf-8",
            )
            (docs / "index.md").write_text(
                "[ok](target.md#real-anchor) "
                "[bad1](target.md#fenced-fake) "
                "[bad2](target.md#inline-fake)\n",
                encoding="utf-8",
            )
            failures = check_doc_links(repo)
            self.assertEqual(len(failures), 2, failures)
            self.assertTrue(any("#fenced-fake" in f for f in failures), failures)
            self.assertTrue(any("#inline-fake" in f for f in failures), failures)

    def test_colliding_numbered_heading_ids_stay_unique(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            docs = repo / "docs"
            docs.mkdir()
            (docs / "a.md").write_text("# Foo\n# Foo-1\n# Foo\n", encoding="utf-8")
            (docs / "b.md").write_text("# Foo\n# Foo\n# Foo-1\n", encoding="utf-8")
            (docs / "index.md").write_text(
                "[a0](a.md#foo) [a1](a.md#foo-1) [a2](a.md#foo-2) "
                "[b0](b.md#foo) [b1](b.md#foo-1) [b2](b.md#foo-1-1)\n",
                encoding="utf-8",
            )
            self.assertEqual(check_doc_links(repo), [])


if __name__ == "__main__":
    unittest.main()
