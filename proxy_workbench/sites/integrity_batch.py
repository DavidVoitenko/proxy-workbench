"""Batch integrity check of saved local samples against one reference.

Offline companion of ``integrity report``: every saved response body in one
folder (or each ``--sample`` listed explicitly) is compared with a single
local reference of the user's own service.  Each input gets its own verdict:

* ``matched``   - byte-identical to the reference (after the explicit
  ``--sample-encoding`` decoding, if any);
* ``changed``   - the bytes differ; the basis is the ``integrity.compare`` kind
  (``truncated``, ``bom_only``, ``changed`` ...) with sizes and offsets;
* ``uncertain`` - no conclusion: refused or unreadable input, a symbolic
  link, a duplicate, a limit, a damaged compressed stream.

Inputs are identified only by their number: the position of ``--sample`` on
the command line, or the position in the folder sorted by raw file name bytes.
Contents, file names and paths never appear in the output.  Reading,
decoding and comparison are those of :mod:`proxy_workbench.sites.integrity`; this
module adds enumeration, limits and aggregation.  No network access.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys

from proxy_workbench.base import local_files as corporate_bundle
from . import integrity
from proxy_workbench.base.i18n import tr


EXIT_MATCHED = integrity.EXIT_CONSISTENT
EXIT_CHANGED = integrity.EXIT_DIFFERENCE
EXIT_ERROR = integrity.EXIT_ERROR
EXIT_UNCERTAIN = integrity.EXIT_INSUFFICIENT

DEFAULT_MAX_SAMPLES = 200
MAX_SAMPLES = 1000
DEFAULT_MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
# A compressed body may exceed the decoded body by a small framing overhead.
ENCODED_OVERHEAD = 64 * 1024
# Hard cap on directory entries looked at, hidden ones and subfolders included.
MAX_SCANNED_ENTRIES = 10_000

VERDICTS = ('matched', 'uncertain', 'changed')

_REASONS = {
    'identical': ('побайтно совпадает с эталоном', 'byte-identical to the reference'),
    'empty_sample': ('образец пуст', 'the sample is empty'),
    'bom_only': ('отличается только BOM', 'differs only by a BOM'),
    'newlines_only': ('отличается только переводами строк', 'differs only in newlines'),
    'bom_and_newlines': ('отличается только BOM и переводами строк', 'differs only by a BOM and newlines'),
    'truncated': ('начало эталона: ответ обрезан', 'a prefix of the reference: truncated'),
    'extended': ('в конце добавлены байты', 'bytes appended at the end'),
    'prefixed': ('в начале добавлены байты', 'bytes prepended at the start'),
    'same_length_changed': ('длина та же, содержимое изменено', 'same length, changed content'),
    'changed': ('содержимое изменено', 'content changed'),
    'unavailable': ('файл недоступен', 'file is not available'),
    'not_local_path': ('не локальный путь (URL или недопустимые символы)',
                       'not a local path (URL or invalid characters)'),
    'symlink': ('символическая ссылка отклонена', 'symbolic link refused'),
    'not_regular_file': ('не обычный файл', 'not a regular file'),
    'size_limit': ('файл больше лимита на образец', 'file exceeds the per-sample limit'),
    'total_limit': ('не прочитан: исчерпан лимит суммарного объёма', 'not read: total volume limit reached'),
    'duplicate': ('тот же файл, что и вход', 'the same file as input'),
    'reference_itself': ('это сам файл эталона', 'this is the reference file itself'),
    'unstable_read': ('файл изменился или подменён во время чтения',
                      'the file changed or was replaced during the read'),
    'decode_refused': ('сжатый поток повреждён, неполон, с хвостом или больше лимита после распаковки',
                       'compressed stream is damaged, incomplete, has trailing data or decodes past the limit'),
}


class BatchError(integrity.IntegrityError):
    """A refusal of the whole batch. The message never contains paths or contents."""


def _limit(value, low, high, flag):
    if type(value) is not int or not low <= value <= high:
        raise BatchError(tr(f'{flag}: от {low} до {high}', f'{flag}: {low}..{high}'))
    return value


def _is_local(path):
    text = os.fspath(path)
    if isinstance(text, bytes):
        text = os.fsdecode(text)
    return bool(text) and '\0' not in text and '://' not in text and not text.replace('\\', '/').startswith('//')


def _same_file(a, b):
    return (os.path.samestat(a, b) and stat.S_IFMT(a.st_mode) == stat.S_IFMT(b.st_mode)
            and a.st_size == b.st_size and a.st_mtime_ns == b.st_mtime_ns and a.st_ctime_ns == b.st_ctime_ns)


def _lstat_or_none(path):
    try:
        return os.lstat(path)
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- inputs

def _entry_key(entry):
    return os.fsencode(entry.name), entry.is_dir(follow_symlinks=False), entry.is_symlink()


def _same_directory_entries(directory, expected):
    seen = set()
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                key = _entry_key(entry)
                if key not in expected:
                    return False
                seen.add(key)
    except OSError:
        return False
    return len(seen) == len(expected)


def _scan_directory(directory, max_samples=DEFAULT_MAX_SAMPLES):
    _limit(max_samples, 1, MAX_SAMPLES, '--max-samples')
    if not _is_local(directory):
        raise BatchError(tr('--dir: нужен локальный путь к папке', '--dir: a local folder path is required'))
    before = _lstat_or_none(directory)
    if before is None or not corporate_bundle._real_directory(before):
        raise BatchError(tr('--dir: нужна доступная локальная папка, не ссылка',
                            '--dir: an accessible local folder, not a link, is required'))
    names, entries_seen, skipped, scanned = [], set(), dict(hidden=0, directories=0), 0
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                scanned += 1
                if scanned > MAX_SCANNED_ENTRIES:
                    raise BatchError(tr(f'--dir: в папке больше {MAX_SCANNED_ENTRIES} элементов',
                                        f'--dir: the folder has more than {MAX_SCANNED_ENTRIES} entries'))
                is_dir = entry.is_dir(follow_symlinks=False)
                entries_seen.add((os.fsencode(entry.name), is_dir, entry.is_symlink()))
                if entry.name.startswith('.'):
                    skipped['hidden'] += 1
                    continue
                if is_dir:
                    skipped['directories'] += 1
                    continue
                names.append(entry.name)
                if len(names) > max_samples:
                    raise BatchError(tr(f'в папке больше {max_samples} образцов (--max-samples)',
                                        f'the folder holds more than {max_samples} samples (--max-samples)'))
    except OSError:
        raise BatchError(tr('--dir: папка не читается', '--dir: the folder is not readable')) from None
    names.sort(key=os.fsencode)
    return [os.path.join(directory, name) for name in names], skipped, before, frozenset(entries_seen)


def list_directory(directory, max_samples=DEFAULT_MAX_SAMPLES):
    """Return ``(paths, skipped, dir_stat)`` for one real local folder, non-recursive.

    Hidden entries (names starting with ``.``) and subfolders are skipped and
    only counted.  Everything else, including symbolic links and special
    files, becomes a numbered input so that a refusal is visible.  Order:
    raw file name bytes.
    """
    return _scan_directory(directory, max_samples)[:3]


# --------------------------------------------------------------------------- comparison

def _uncertain(reason, **facts):
    return dict(verdict='uncertain', reason=reason, **facts)


def sample_limit(encoding, max_bytes):
    """Largest saved file read for one sample: the decoded cap plus framing for encoded bodies."""
    return max_bytes if encoding is None else min(integrity.MAX_ENCODED_BYTES, max_bytes + ENCODED_OVERHEAD)


def check_sample(reference, path, *, encoding=None, max_bytes=integrity.DEFAULT_MAX_BYTES, info=None):
    """Compare one local sample; ``info`` is its ``os.lstat`` result (taken if omitted)."""
    if not _is_local(path):
        return _uncertain('not_local_path')
    info = info if info is not None else _lstat_or_none(path)
    if info is None:
        return _uncertain('unavailable')
    if stat.S_ISLNK(info.st_mode):
        return _uncertain('symlink')
    if not stat.S_ISREG(info.st_mode):
        return _uncertain('not_regular_file')
    limit = sample_limit(encoding, max_bytes)
    if info.st_size > limit:
        return _uncertain('size_limit', file_bytes=info.st_size, limit_bytes=limit)
    try:
        data = integrity._read_stable(path, limit)
    except integrity.IntegrityError:
        return _uncertain('unstable_read')
    facts = {}
    if encoding is not None:
        facts.update(encoding=encoding, encoded_bytes=len(data))
        try:
            data = integrity.decode_sample(data, encoding, max_bytes)
        except integrity.IntegrityError:
            return _uncertain('decode_refused', **facts)
    comparison = integrity.compare(reference, data)
    kind = comparison.pop('kind')
    comparison.pop('reference_bytes', None)
    comparison.pop('sample_complete', None)
    facts.update(comparison, sha256=hashlib.sha256(data).hexdigest())
    return dict(verdict='matched' if kind == 'identical' else 'changed', reason=kind, **facts)


def run_batch(reference_path, *, samples=None, directory=None, encoding=None,
              max_bytes=integrity.DEFAULT_MAX_BYTES, max_samples=DEFAULT_MAX_SAMPLES,
              max_total_bytes=DEFAULT_MAX_TOTAL_BYTES):
    """Return the batch report; raise :class:`BatchError` for a whole-batch refusal."""
    if (samples is None) == (directory is None):
        raise BatchError(tr('укажите либо --dir, либо --sample', 'supply either --dir or --sample'))
    if encoding is not None and encoding not in integrity.SAMPLE_ENCODINGS:
        raise BatchError(tr('--sample-encoding: gzip или deflate', '--sample-encoding: gzip or deflate'))
    _limit(max_bytes, 1, integrity.MAX_REFERENCE_BYTES, '--max-bytes')
    _limit(max_samples, 1, MAX_SAMPLES, '--max-samples')
    _limit(max_total_bytes, 1, MAX_TOTAL_BYTES, '--max-total-bytes')

    ref_before = _lstat_or_none(reference_path) if _is_local(reference_path) else None
    try:
        if ref_before is None:
            raise integrity.IntegrityError(tr('файл недоступен', 'file is not available'))
        reference = integrity.read_reference(reference_path, max_bytes, stable=True)
    except integrity.IntegrityError as exc:
        raise BatchError(tr(f'эталон недоступен ({exc}); образцы не сравнивались, вывода о подмене нет',
                            f'reference unavailable ({exc}); samples were not compared, no claim of tampering')) from None

    skipped, dir_before, dir_entries = None, None, None
    if directory is not None:
        paths, skipped, dir_before, dir_entries = _scan_directory(directory, max_samples)
    else:
        paths = list(samples)
        if len(paths) > max_samples:
            raise BatchError(tr(f'образцов больше {max_samples} (--max-samples)',
                                f'more than {max_samples} samples (--max-samples)'))

    inputs, seen, total = [], {}, 0
    for number, path in enumerate(paths, 1):
        info = _lstat_or_none(path) if _is_local(path) else None
        key = (info.st_dev, info.st_ino) if info is not None and stat.S_ISREG(info.st_mode) else None
        if key is not None and os.path.samestat(info, ref_before):
            result = _uncertain('reference_itself')
        elif key is not None and key in seen:
            result = _uncertain('duplicate', duplicate_of=seen[key])
        elif (key is not None and info.st_size <= sample_limit(encoding, max_bytes)
              and total + info.st_size > max_total_bytes):
            result = _uncertain('total_limit', file_bytes=info.st_size)
        else:
            result = check_sample(reference, path, encoding=encoding, max_bytes=max_bytes, info=info)
            if 'sha256' in result or result['reason'] == 'decode_refused':
                total += info.st_size
        if key is not None:
            seen.setdefault(key, number)
        inputs.append(dict(input=number, **result))

    # The verdicts are only meaningful against an unchanged reference and folder.
    ref_after = _lstat_or_none(reference_path)
    if ref_after is None or not _same_file(ref_before, ref_after):
        raise BatchError(tr('эталон изменился во время проверки; итогов нет, повторите',
                            'the reference changed during the check; no verdicts, run again'))
    if dir_before is not None:
        dir_after = _lstat_or_none(directory)
        if (dir_after is None or not corporate_bundle._real_directory(dir_after)
                or not _same_file(dir_before, dir_after)
                or not _same_directory_entries(directory, dir_entries)):
            raise BatchError(tr('папка изменилась во время проверки; итогов нет, повторите',
                                'the folder changed during the check; no verdicts, run again'))

    totals = {verdict: sum(item['verdict'] == verdict for item in inputs) for verdict in VERDICTS}
    variants = {item['sha256'] for item in inputs if item['verdict'] == 'changed'}
    status = ('changed' if totals['changed'] else 'uncertain' if totals['uncertain'] or not inputs
              else 'matched')
    report = dict(reference=integrity.describe(reference), mode='dir' if directory is not None else 'list',
                  encoding=encoding, inputs=inputs, totals=totals, distinct_changed_variants=len(variants),
                  read_bytes=total, status=status)
    if skipped is not None:
        report['skipped'] = skipped
    return report


# --------------------------------------------------------------------------- output

def _line(item):
    label = {'matched': tr('совпало', 'matched'), 'changed': tr('изменено', 'changed'),
             'uncertain': tr('нет уверенности', 'uncertain')}[item['verdict']]
    ru, en = _REASONS.get(item['reason'], (item['reason'], item['reason']))
    if item['reason'] == 'duplicate':
        ru, en = f'{ru} #{item["duplicate_of"]}', f'{en} #{item["duplicate_of"]}'
    extra_ru, extra_en = [], []
    if 'sample_bytes' in item:
        extra_ru.append(f'{item["sample_bytes"]} байт')
        extra_en.append(f'{item["sample_bytes"]} bytes')
    if 'encoded_bytes' in item:
        extra_ru.append(f'{item["encoding"]} {item["encoded_bytes"]} байт')
        extra_en.append(f'{item["encoding"]} {item["encoded_bytes"]} bytes')
    if 'first_difference' in item:
        extra_ru.append(f'первое отличие на смещении {item["first_difference"]}')
        extra_en.append(f'first difference at offset {item["first_difference"]}')
    for key, ru_name, en_name in (('missing_bytes', 'не хватает', 'missing'), ('extra_bytes', 'лишних', 'extra')):
        if key in item:
            extra_ru.append(f'{ru_name} {item[key]} байт')
            extra_en.append(f'{en_name} {item[key]} bytes')
    if 'limit_bytes' in item:
        extra_ru.append(f'{item["file_bytes"]} > {item["limit_bytes"]} байт')
        extra_en.append(f'{item["file_bytes"]} > {item["limit_bytes"]} bytes')
    tail_ru = f' ({", ".join(extra_ru)})' if extra_ru else ''
    tail_en = f' ({", ".join(extra_en)})' if extra_en else ''
    return f'#{item["input"]} {label}: ' + tr(f'{ru}{tail_ru}', f'{en}{tail_en}') + f' [{item["reason"]}]'


def format_batch(report):
    ref = report['reference']
    lines = [tr(f'Эталон: {ref["bytes"]} байт, sha256 {ref["sha256"]}.',
                f'Reference: {ref["bytes"]} bytes, sha256 {ref["sha256"]}.')]
    lines.extend(_line(item) for item in report['inputs'])
    skipped = report.get('skipped')
    if skipped and (skipped['hidden'] or skipped['directories']):
        lines.append(tr(f'Пропущено: скрытых {skipped["hidden"]}, папок {skipped["directories"]}.',
                        f'Skipped: hidden {skipped["hidden"]}, folders {skipped["directories"]}.'))
    totals = report['totals']
    lines.append(tr(f'Всего: совпало {totals["matched"]}, нет уверенности {totals["uncertain"]}, '
                    f'изменено {totals["changed"]} (разных вариантов {report["distinct_changed_variants"]}).',
                    f'Total: matched {totals["matched"]}, uncertain {totals["uncertain"]}, '
                    f'changed {totals["changed"]} ({report["distinct_changed_variants"]} distinct variants).'))
    if totals['changed']:
        lines.append(tr('«Изменено» значит: байты сохранённого образца отличаются от эталона. Это не доказательство '
                        'подмены: сервис или эталон могли измениться.',
                        '"Changed" means the saved bytes differ from the reference. This is no proof of tampering: '
                        'the service or the reference may have changed.'))
    if not report['inputs']:
        lines.append(tr('Образцов нет: вывода нет.', 'No samples: no conclusion.'))
    lines.append(tr('Итог: ', 'Status: ') + {'matched': tr('все совпали', 'all matched'),
                                             'changed': tr('есть изменённые', 'some changed'),
                                             'uncertain': tr('нет уверенности', 'uncertain')}[report['status']])
    return '\n'.join(lines)


# --------------------------------------------------------------------------- CLI

def _parser():
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.integrity_batch', allow_abbrev=False, description=tr(
            'Массовая локальная сверка сохранённых образцов своего сервиса с одним эталоном. Без сети.',
            'Batch local comparison of saved samples of your own service with one reference. No network.'))
    parser.add_argument('--reference', action='append', required=True, metavar='FILE',
                        help=tr('локальный эталонный файл (один)', 'local reference file (exactly one)'))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--dir', action='append', metavar='FOLDER',
                        help=tr('папка с образцами (без вложенных, без скрытых)',
                                'folder of samples (not recursive, hidden entries skipped)'))
    source.add_argument('--sample', action='append', metavar='FILE',
                        help=tr('сохранённый образец; можно повторять', 'saved sample; repeatable'))
    parser.add_argument('--sample-encoding', action='append', metavar='{gzip,deflate}',
                        help=tr('кодировка всех образцов (один поток на файл)',
                                'content coding of every sample (one stream per file)'))
    parser.add_argument('--max-bytes', type=int, default=integrity.DEFAULT_MAX_BYTES,
                        help=tr('лимит эталона и образца после распаковки', 'reference and decoded sample limit'))
    parser.add_argument('--max-samples', type=int, default=DEFAULT_MAX_SAMPLES)
    parser.add_argument('--max-total-bytes', type=int, default=DEFAULT_MAX_TOTAL_BYTES,
                        help=tr('суммарный объём читаемых образцов', 'total volume of samples read'))
    parser.add_argument('--json', action='store_true')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if len(args.reference) != 1:
            raise BatchError(tr('--reference: ровно один эталон', '--reference: exactly one reference'))
        if args.dir is not None and len(args.dir) != 1:
            raise BatchError(tr('--dir: ровно одна папка', '--dir: exactly one folder'))
        encoding = None
        if args.sample_encoding:
            if len(args.sample_encoding) != 1 or args.sample_encoding[0] not in integrity.SAMPLE_ENCODINGS:
                raise BatchError(tr('--sample-encoding: одна кодировка, gzip или deflate',
                                    '--sample-encoding: one encoding, gzip or deflate'))
            encoding = args.sample_encoding[0]
        report = run_batch(args.reference[0], samples=args.sample, directory=args.dir[0] if args.dir else None,
                           encoding=encoding, max_bytes=args.max_bytes, max_samples=args.max_samples,
                           max_total_bytes=args.max_total_bytes)
    except integrity.IntegrityError as exc:
        print(tr('Ошибка: ', 'Error: ') + str(exc), file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_batch(report))
    return {'matched': EXIT_MATCHED, 'changed': EXIT_CHANGED, 'uncertain': EXIT_UNCERTAIN}[report['status']]


if __name__ == '__main__':
    sys.exit(main())
