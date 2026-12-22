"""Check relative Markdown links and heading anchors across repository docs."""

from __future__ import annotations

import os
import re
import stat
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import mock
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {Path("packaging/gallery_repository/README.md")}

FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
HTML_ANCHOR_RE = re.compile(r"""<a\s+[^>]*(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
SCHEME_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|/|[a-z]:[\\/]|\\\\|\\)", re.IGNORECASE)
PUNCT_RE = re.compile(r"[^\w\s-]", re.UNICODE)


def _is_non_relative(path_text: str) -> bool:
    if SCHEME_RE.match(path_text):
        return True
    if path_text.startswith(("/", "\\")):
        return True
    win = PureWindowsPath(path_text)
    if win.is_absolute() or win.drive or win.root:
        return True
    if PurePosixPath(path_text).is_absolute():
        return True
    return False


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


def _plain_stat(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"{path.name}: symlink or reparse point is not allowed")
    return info


def _walk_local(root: Path, relative: Path) -> tuple[Path, os.stat_result]:
    """Normalize lexically, then check every component without following links."""
    if relative.anchor or any(part == ".." or ":" in part for part in relative.parts):
        raise ValueError("path escapes repository root or contains a drive or stream")
    current = root
    info = _plain_stat(root)
    for part in relative.parts:
        if not stat.S_ISDIR(info.st_mode):
            raise NotADirectoryError(current)
        current /= part
        info = _plain_stat(current)
    return current, info


def _doc_files(root: Path) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    failures: list[str] = []

    def inspect(path: Path) -> os.stat_result | None:
        try:
            # The parent was already checked; do not recurse into a link.
            if path.is_symlink():
                raise ValueError("symlink is not allowed")
            return _plain_stat(path)
        except FileNotFoundError:
            return None
        except ValueError as exc:
            failures.append(f"{path.relative_to(root).as_posix()}: {exc}")
            return None

    def scan_docs(path: Path) -> None:
        info = inspect(path)
        if info is not None and stat.S_ISDIR(info.st_mode):
            for entry in path.iterdir():
                scan_docs(entry)
        elif info is not None and stat.S_ISREG(info.st_mode) and path.suffix == ".md":
            files.append(path)

    scan_docs(root / "docs")
    for candidate in root.iterdir():
        if candidate.name.startswith(("README", "CONTRIBUTING")) and candidate.suffix == ".md":
            info = inspect(candidate)
            if info is not None and stat.S_ISREG(info.st_mode):
                files.append(candidate)
    integrations = root / "integrations"
    info = inspect(integrations)
    if info is not None and stat.S_ISDIR(info.st_mode):
        for folder in integrations.iterdir():
            info = inspect(folder)
            if info is None or not stat.S_ISDIR(info.st_mode):
                continue
            candidate = folder / "README.md"
            info = inspect(candidate)
            if info is not None and stat.S_ISREG(info.st_mode):
                files.append(candidate)
    return sorted(path for path in files if path.relative_to(root) not in EXCLUDED), failures


def check_doc_links(root: Path) -> list[str]:
    # The caller supplies the checkout anchor; reject a symlink at that anchor.
    root = root.absolute()
    try:
        _plain_stat(root)
    except (OSError, ValueError) as exc:
        return [f"invalid repository root: {exc}"]
    anchor_cache: dict[Path, set[str]] = {}
    doc_files, failures = _doc_files(root)

    for page in doc_files:
        rel_page = page.relative_to(root).as_posix()
        try:
            page, _ = _walk_local(root, page.relative_to(root))
        except (OSError, ValueError) as exc:
            failures.append(f"{rel_page}: cannot read source ({exc})")
            continue
        text = _strip_code(page.read_text(encoding="utf-8"))
        for match in LINK_RE.finditer(text):
            raw_target = match.group(1).strip()
            if not raw_target or _is_non_relative(raw_target):
                continue
            path_part, sep, anchor_part = raw_target.partition("#")
            path_part = unquote(path_part)
            anchor = unquote(anchor_part) if sep else ""
            if path_part and _is_non_relative(path_part):
                continue

            candidate = page.parent / path_part if path_part else page
            lexical = Path(os.path.normpath(candidate))
            if not lexical.is_relative_to(root):
                failures.append(
                    f"{rel_page}: link resolves outside repository root ({raw_target})"
                )
                continue
            try:
                resolved_target, info = _walk_local(root, lexical.relative_to(root))
            except (FileNotFoundError, NotADirectoryError):
                failures.append(f"{rel_page}: missing target for link ({raw_target})")
                continue
            except (OSError, ValueError) as exc:
                failures.append(f"{rel_page}: unsafe target for link ({raw_target}): {exc}")
                continue

            if anchor and stat.S_ISREG(info.st_mode) and resolved_target.suffix.lower() == ".md":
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
                "[enc-abs](%2Fabs%2Fpath) "
                "[enc-unc](%5C%5Cserver%5Cshare%5Cdoc.md) "
                "[enc-drive](C%3A%5CWindows%5Cwin.ini) "
                "[escape](../../outside.md)\n",
                encoding="utf-8",
            )
            failures = check_doc_links(repo)
            self.assertEqual(len(failures), 1, failures)
            self.assertIn("outside repository root", failures[0])
            self.assertIn("../../outside.md", failures[0])

    def test_symlinked_docs_and_root_source_are_rejected_without_following(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            docs = repo / "docs"
            readme = repo / "README.md"
            docs.mkdir()
            readme.write_text("# Home\n", encoding="utf-8")
            orig_is_symlink = Path.is_symlink

            def fake_is_symlink(self_path: Path) -> bool:
                if self_path in (docs, readme):
                    return True
                return orig_is_symlink(self_path)

            with mock.patch.object(Path, "is_symlink", fake_is_symlink):
                failures = check_doc_links(repo)
            self.assertTrue(any("docs:" in f and "symlink" in f for f in failures), failures)
            self.assertTrue(any("README.md:" in f and "symlink" in f for f in failures), failures)

    def test_link_does_not_follow_symlinked_ancestor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            docs = repo / "docs"
            docs.mkdir()
            (docs / "index.md").write_text("[link](../elsewhere/target.md#title)\n", encoding="utf-8")
            fake_link = repo / "elsewhere"
            attempted: list[Path] = []
            original_lstat = Path.lstat

            def fake_lstat(path: Path) -> os.stat_result:
                attempted.append(path)
                if path == fake_link:
                    return os.stat_result((stat.S_IFLNK, *(0,) * 9))
                if fake_link in path.parents:
                    self.fail(f"followed symlink ancestor: {path}")
                return original_lstat(path)

            with mock.patch.object(Path, "lstat", fake_lstat):
                failures = check_doc_links(repo)
            self.assertIn(fake_link, attempted)
            self.assertEqual(len(failures), 1, failures)
            self.assertIn("symlink or reparse point", failures[0])

    def test_reparse_ancestor_is_rejected_without_further_probe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            nested = repo / "junction"
            original_lstat = Path.lstat

            def fake_lstat(path: Path) -> os.stat_result:
                if path == nested:
                    info = mock.Mock(spec=os.stat_result)
                    info.st_mode = stat.S_IFDIR
                    info.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
                    return info
                self.assertEqual(path, repo)
                return original_lstat(path)

            with mock.patch.object(Path, "lstat", fake_lstat):
                with self.assertRaisesRegex(ValueError, "reparse point"):
                    _walk_local(repo, Path("junction/child.md"))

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
