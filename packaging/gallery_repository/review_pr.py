"""Moderate local Git objects using only the trusted checkout's validator."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import check_gallery  # noqa: E402
from proxy_workbench.integrations.gallery import profiles as gallery  # noqa: E402

PREFIX = b'examples/gallery/'
ACTIONS = {b'A': 'added', b'M': 'modified', b'T': 'modified', b'D': 'deleted'}
HINTS = {
    'E_GALLERY_EMPTY': 'Добавьте или исправьте профиль и повторите проверку.',
    'E_GALLERY_PATH': 'Допустимы только файлы examples/gallery/<id>.json.',
    'E_GALLERY_DELETE': 'Восстановите файл из основной ветки. Удаления и переименования запрещены.',
    'E_GALLERY_MODE': 'Нужен обычный файл Git 100644 без права исполнения.',
    'E_GALLERY_SIZE': 'Проверьте размер файла и число записей в галерее.',
    'E_GALLERY_JSON': 'Проверьте JSON, кодировку UTF-8 и повторяющиеся ключи.',
    'E_GALLERY_SCHEMA': 'Проверьте поля, имя файла и каноническую запись JSON.',
    'E_GALLERY_PROFILE': 'Проверьте конфигурацию и digest профиля.',
    'E_GALLERY_CATALOG': 'Сверьте пресеты и версии с каталогом основной ветки.',
    'E_GALLERY_FORBIDDEN': 'Удалите запрещённые данные, адреса или код.',
    'E_GALLERY_SHADOW': 'Проверьте совпадение ID, имён, настроек и целей.',
    'E_GALLERY_ROUNDTRIP': 'Не прошла проверка импорта и экспорта.',
    'E_GALLERY_IDENTITY': 'Сохраните имя и класс обновляемого профиля или предложите новый файл.',
    'E_GALLERY_IO': 'Не удалось прочитать объекты Git или завершить проверку.',
    'E_GALLERY_PR': 'Сверьте базовую ревизию HEAD, origin/main, номер и SHA заявки. '
                    'Ветка автора должна включать текущую main.',
}


def git(*args):
    # Partial clones must fail locally when an object is missing.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, stderr=subprocess.DEVNULL)


def filename(path):
    if path.startswith(PREFIX):
        name = path[len(PREFIX):].decode('ascii', 'replace')
        if name.endswith('.json') and gallery._ENTRY_ID.fullmatch(name[:-5]):
            return name
    return None


def changes_between(base, head):
    fields = git('diff', '--name-status', '--no-renames', '--no-ext-diff', '--no-textconv',
                 '--ignore-submodules=none', '-z', base, head, '--').split(b'\0')[:-1]
    changes = []
    for status, path in zip(fields[::2], fields[1::2], strict=True):
        name = filename(path)
        errors = []
        if not name or status not in ACTIONS:
            errors.append('E_GALLERY_PATH')
        if status == b'D':
            errors.append('E_GALLERY_DELETE')
        changes.append({'action': ACTIONS.get(status, 'other'), 'file': name, 'errors': errors,
                        'conflicts': [], 'sha256': None})
    return changes


class PullRequestError(ValueError):
    pass


def check_pull_request(number, base, head):
    # The runner fetched these two refs from its configured server. Never
    # resolve branch names supplied by a contributor, or fetch missing objects.
    try:
        for ref, expected in (('HEAD', base), ('refs/remotes/origin/main', base),
                              (f'refs/pull/{number}/head', head)):
            if git('rev-parse', '--verify', ref + '^{commit}').strip() != expected.encode('ascii'):
                raise PullRequestError
        git('merge-base', '--is-ancestor', base, head)
    except subprocess.CalledProcessError as exc:
        raise PullRequestError from exc


def moderate(base, head, changes, directory, errors):
    changed = {item['file']: item for item in changes if item['file']}
    records = git('ls-tree', '-rzl', head, '--', 'examples/gallery').split(b'\0')[:-1]
    if not 1 <= len(records) <= gallery.MAX_FILES:
        errors.append('E_GALLERY_SIZE')
        return False

    paths = []
    for record in records:
        meta, path = record.split(b'\t', 1)
        mode, kind, oid, size = meta.split()
        name = filename(path)
        if not name:
            errors.append('E_GALLERY_PATH')
            continue
        issues = changed[name]['errors'] if name in changed else errors
        if mode != b'100644' or kind != b'blob':
            issues.append('E_GALLERY_MODE')
            continue
        if int(size) > gallery.MAX_FILE_BYTES:
            issues.append('E_GALLERY_SIZE')
            continue
        with (directory / name).open('xb') as output:
            output.write(git('cat-file', 'blob', oid.decode('ascii')))
        paths.append(str(directory / name))

    if not paths:
        return False
    # Unchanged entries claim their names and assignments first. An edit
    # replaces its old version, so it cannot collide with itself.
    paths.sort(key=lambda path: Path(path).name in changed)
    result = check_gallery.review_gallery(paths, canonical=True)
    for item in result['items']:
        name = item['file']
        if name not in changed:
            errors.extend(error['code'] for error in item['errors'])
            continue
        change = changed[name]
        change['sha256'] = item['sha256']
        # Never pass free-form validator diagnostics or PR text into Actions.
        change['errors'].extend(error['code'] for error in item['errors'])
        if change['action'] == 'modified' and not change['errors']:
            # A contributor can skip 'propose'. Keep direct PRs compatible
            # with 'sync --update', which preserves both name and class.
            prior = git('cat-file', 'blob', f'{base}:examples/gallery/{name}')
            before = gallery.validate_entry(gallery._parse_entry_bytes(prior, name))
            after = gallery.validate_entry(gallery.load_entry(directory / name))
            if before.name != after.name or before.entry_class != after.entry_class:
                change['errors'].append('E_GALLERY_IDENTITY')
        for error in item['errors']:
            owner = error.get('conflict_with')
            if owner:
                change['conflicts'].append(owner)
                if owner in changed:
                    changed[owner]['conflicts'].append(name)
                    changed[owner]['errors'].append(gallery.E_GALLERY_SHADOW)
    errors.extend(error['code'] for error in result['errors'])
    return result['passed']


def review(base, head):
    changes = changes_between(base, head)
    errors = [] if changes else ['E_GALLERY_EMPTY']
    with tempfile.TemporaryDirectory() as tmp:
        valid = bool(changes) and moderate(base, head, changes, Path(tmp), errors)
    for item in changes:
        if not item['errors'] and not item['sha256']:
            item['errors'].append('E_GALLERY_IO')
        item['conflicts'] = sorted(set(item['conflicts']))
        item['errors'] = sorted(set(item['errors']))
        item['status'] = 'rejected' if item['errors'] else 'ok'
    counts = Counter(item['action'] for item in changes)
    rejected = sum(item['status'] == 'rejected' for item in changes)
    return {
        'base': base, 'head': head, 'passed': valid and not rejected and not errors,
        'summary': {**{key: counts[key] for key in ('added', 'modified', 'deleted')},
                    'rejected': rejected},
        'changes': changes, 'errors': sorted(set(errors)),
    }


def print_summary(report):
    print('## Галерея — ' + ('проверка пройдена' if report['passed'] else 'заявка отклонена'))
    print(f"\n`{report['base']}` → `{report['head']}`\n")
    print('Добавлено {added}, изменено {modified}, удалено {deleted}, отклонено {rejected}.\n'
          .format(**report['summary']))
    codes = set(report['errors'])
    for item in report['changes']:
        name = item['file'] or 'недопустимый путь'
        line = f"- {item['action']} `{name}` — {item['status']}"
        if item['errors']:
            codes.update(item['errors'])
            line += ' ' + ', '.join(item['errors'])
        if item['conflicts']:
            line += ' • конфликт с ' + ', '.join(item['conflicts'])
        if item['sha256']:
            line += f" • SHA-256 `{item['sha256']}`"
        print(line)
    for code in sorted(codes):
        print(f"\n`{code}` — {HINTS.get(code, 'Проверьте каталог локально через check_gallery.py.')}")
    if report['passed']:
        print('\nМодератору — сверьте обе ревизии, цели и описание перед принятием.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('head')
    parser.add_argument('--pull-request', help='номер PR для сверки с origin/main и refs/pull/N/head')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not all(re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', rev) for rev in (args.base, args.head)):
        parser.error('Укажите полные идентификаторы объектов Git.')
    if args.pull_request is not None and not re.fullmatch('[1-9][0-9]{0,18}', args.pull_request):
        parser.error('Укажите положительный номер заявки.')
    try:
        if args.pull_request:
            check_pull_request(args.pull_request, args.base, args.head)
        report = review(args.base, args.head)
        if args.pull_request:
            check_pull_request(args.pull_request, args.base, args.head)
            report['pull_request'] = int(args.pull_request)
    except PullRequestError:
        print('E_GALLERY_PR — ' + HINTS['E_GALLERY_PR'], file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.CalledProcessError, check_gallery.OfflineViolationError,
            check_gallery.servicecatalog.CatalogError, check_gallery.db.DbError, gallery.GalleryError):
        print('E_GALLERY_IO — ' + HINTS['E_GALLERY_IO'], file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_summary(report)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
