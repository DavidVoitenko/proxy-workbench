"""Read a pinned local community gallery. Never check out or run proposal code."""
from __future__ import annotations

import difflib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .profile_gallery import (
    GalleryError, MAX_FILES, MAX_FILE_BYTES, _ENTRY_ID,
    _dumps, _parse_entry_bytes, validate_entry,
)

_ROOT = Path(__file__).resolve().parents[1]
_COMMIT = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
_PREFIX = 'examples/gallery/'


class RepositoryError(ValueError):
    """The local objects, approval or moderation check could not be verified."""


class RepositoryConflict(RepositoryError):
    """The proposal could shadow a contribution or discard another edit."""


class LocalGallery:
    def __init__(self, path: str, approved: str):
        if path.startswith(('//', '\\\\')) or '://' in path or not path:
            raise RepositoryError('укажите путь к локальному клону галереи')
        self.git_dir = Path(path).absolute() / '.git'
        if self.git_dir.is_symlink() or not self.git_dir.is_dir():
            raise RepositoryError('нужен корень локального клона с каталогом .git')
        self.approved = approved
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        self.env.update(GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1',
                        GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)

    def _git(self, *args: str) -> bytes:
        try:
            return subprocess.check_output(
                ['git', '--git-dir', str(self.git_dir), *args], env=self.env,
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RepositoryError('проверьте Git, локальную main, наличие и родство коммитов') from exc

    def check_main(self):
        if (not _COMMIT.fullmatch(self.approved)
                or self._git('rev-parse', '--verify', 'refs/heads/main^{commit}').strip()
                != self.approved.encode()):
            raise RepositoryError('одобренный полный SHA должен совпадать с локальной main')

    def _blobs(self, commit: str, path: str):
        records = self._git('ls-tree', '-rzl', commit, '--', path).split(b'\0')[:-1]
        if len(records) > MAX_FILES:
            raise RepositoryError('проверьте наличие записи и число профилей в коммите')
        for record in records:
            meta, raw_path = record.split(b'\t', 1)
            mode, kind, oid, size = meta.split()
            name = raw_path.decode('ascii', 'replace').removeprefix(_PREFIX)
            if (not name.endswith('.json') or not _ENTRY_ID.fullmatch(name[:-5])
                    or mode != b'100644' or kind != b'blob' or not size.isdigit()
                    or int(size) > MAX_FILE_BYTES):
                raise RepositoryError('в галерее допустимы только обычные файлы <id>.json до 64 КиБ')
            yield name, self._git('cat-file', 'blob', oid.decode('ascii'))

    def _check_ancestor(self, previous: str) -> None:
        if (not _COMMIT.fullmatch(previous) or len(previous) != len(self.approved)
                or self._git('cat-file', '-t', previous).strip() != b'commit'):
            raise RepositoryError('нужен полный SHA предыдущего коммита')
        self._git('merge-base', '--is-ancestor', previous, self.approved)

    def _previous(self, filename: str, previous: str) -> bytes | None:
        self._check_ancestor(previous)
        return dict(self._blobs(previous, _PREFIX + filename)).get(filename)

    def read_catalog(self, previous: str | None) -> tuple[dict[str, bytes], dict[str, bytes]]:
        """Read only objects, with the same trusted moderation gate as sync."""
        self.check_main()
        old = {}
        if previous is not None:
            self._check_ancestor(previous)
            old = dict(self._blobs(previous, _PREFIX))
        files = dict(self._blobs(self.approved, _PREFIX))
        self._check_catalog(files)
        self.check_main()
        return files, old

    @staticmethod
    def _check_catalog(files: dict[str, bytes]) -> None:
        # Use the trusted source checkout's full canonical PR gate, including
        # policy, assignment conflicts and round trips. Ignore the clone's files.
        checker = _ROOT / 'packaging/check_gallery.py'
        if not checker.is_file():
            raise RepositoryError('нужны исходники Workbench с packaging/check_gallery.py')
        if not 1 <= len(files) <= MAX_FILES:
            raise RepositoryError('проверьте число профилей в каталоге')
        with tempfile.TemporaryDirectory(prefix='pw-gallery-check-') as tmp:
            for name, raw in files.items():
                with (Path(tmp) / name).open('xb') as f:
                    f.write(raw)
            result = subprocess.run(
                [sys.executable, '-I', '-B', '-S', '-X', 'utf8', checker, tmp, '--canonical', '--json'],
                cwd=_ROOT, capture_output=True)
            if result.returncode == 1:
                # A new filename can sort before the existing owner. Report both
                # names, never the untrusted descriptions or error messages.
                try:
                    items = json.loads(result.stdout)['items']
                except (ValueError, KeyError, TypeError) as exc:
                    raise RepositoryError('не удалось прочитать отчёт проверки каталога') from exc
                for item in items:
                    for error in item['errors']:
                        other = error.get('conflict_with')
                        if other in files and item['file'] in files:
                            raise RepositoryConflict(f"конфликт {item['file']} и {other}")
            if result.returncode:
                raise RepositoryError('каталог не прошёл проверку check_gallery.py --canonical')

    def read(self, entry_id: str, previous: str | None) -> tuple[bytes, bytes | None]:
        if not _ENTRY_ID.fullmatch(entry_id):
            raise RepositoryError('укажите ID записи галереи')
        self.check_main()
        filename = entry_id + '.json'
        old = None
        if previous is not None:
            old = self._previous(filename, previous)
            if old is None:
                raise RepositoryError('в предыдущем коммите нет этой записи')
        files = dict(self._blobs(self.approved, _PREFIX))
        if filename not in files:
            raise RepositoryError('нет такой записи в одобренном коммите')
        self._check_catalog(files)
        return files[filename], old

    def propose(self, filename: str, raw: bytes, previous: str, *, replace: bool) -> str:
        """Build a single full-context patch against pinned main, without writing Git."""
        if not filename.endswith('.json') or not _ENTRY_ID.fullmatch(filename[:-5]):
            raise RepositoryError('укажите файл <id>.json')
        self.check_main()
        old = self._previous(filename, previous)
        files = dict(self._blobs(self.approved, _PREFIX))
        if files.get(filename) != old:
            raise RepositoryConflict(f'{filename} изменён в main, сверьте обе версии')
        if (old is not None) != replace:
            reason = 'для правки нужен --replace' if old is not None else 'нет записи для замены'
            raise RepositoryConflict(f'{filename}: {reason}')
        if old == raw:
            raise RepositoryError('нет изменений для подачи заявки')
        files[filename] = raw
        self._check_catalog(files)
        path = _PREFIX + filename
        patch = f'diff --git a/{path} b/{path}\n'
        if old is None:
            patch += 'new file mode 100644\n'
        else:
            try:
                before = validate_entry(_parse_entry_bytes(old, filename))
                after = validate_entry(_parse_entry_bytes(raw, filename))
            except GalleryError as exc:
                raise RepositoryError('проверьте исходную запись в main') from exc
            if old != _dumps(before.as_dict()).encode() or before.entry_id != after.entry_id:
                raise RepositoryError('проверьте исходную запись в main')
            if before.name != after.name or before.entry_class != after.entry_class:
                raise RepositoryConflict('нельзя менять имя или класс существующего профиля')
        # Full context makes git apply reject even distant edits to this profile.
        original = io.StringIO((old or b'').decode()).readlines()
        proposed = io.StringIO(raw.decode()).readlines()
        patch += ''.join(difflib.unified_diff(
            original, proposed, 'a/' + path if old else '/dev/null', 'b/' + path, n=len(original)))
        self.check_main()
        return patch
