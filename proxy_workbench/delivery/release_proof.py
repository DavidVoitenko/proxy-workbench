"""Save verified GitHub release evidence or check selected or all assets offline."""
from __future__ import annotations

import argparse
from contextlib import chdir
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory

from . import release_provenance as origin
from . import update_preflight as files
from proxy_workbench.base.i18n import tr, utf8_output

MAX_PROOF = 32 * 1024 * 1024


class InvalidProof(Exception):
    pass


def check_folder(folder):
    folder = folder.absolute()
    if str(folder).startswith(('//', '\\\\')):
        raise origin.VerificationError('local_files')
    # macOS uses system aliases for its temporary directories.
    if sys.platform == 'darwin' and folder.parts[1:2] in (('tmp',), ('var',)):
        folder = Path('/private', *folder.parts[1:])
    for part in (*reversed(folder.parents), folder):
        info = part.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise origin.VerificationError('local_files')


def file_stamp(path):
    info = path.lstat()
    if info.st_nlink != 1:
        raise files.Refusal('local_file_required')
    return files._file_stamp(info)


def inventory(folder, names):
    check_folder(folder)
    entries = {p.name for p in folder.iterdir()}
    if names != entries:
        raise origin.VerificationError('local_files')
    return {folder / name: file_stamp(folder / name) for name in sorted(names)}


class DirectoryError(origin.VerificationError):
    def __init__(self, missing, extra, mismatched, unsafe):
        code = 'local_files' if missing or extra or unsafe else 'mismatch'
        super().__init__(code, next(iter(missing or unsafe or mismatched), None))
        self.details = dict(missing_files=missing, extra_files=extra,
                            mismatched_files=mismatched, unsafe_files=unsafe)


def file_digest(path, stamp):
    with files._checked_open(path, stamp) as stream:
        return files._digest(stream, stamp[2])


def check_directory(folder, names, expected, *, exact, checksums=None, subset_checks=None):
    """Compare every expected local asset before passing any paths to gh."""
    entries = {path.name for path in folder.iterdir()}
    if checksums is not None:
        # An explicit list is authoritative. Never fall back to a sibling,
        # even when it is present and would pass verification.
        check_folder(checksums.parent)
        entries.discard(origin.INDEX)
        if any(entry.name == origin.INDEX for entry in checksums.parent.iterdir()):
            entries.add(origin.INDEX)
    missing, extra = sorted(names - entries), sorted(entries - names) if exact else []
    stamps, mismatched, unsafe = {}, [], []
    # Extra names are diagnostic data only. Never open them or descend into them.
    for name in sorted(names & entries):
        path = checksums if name == origin.INDEX and checksums is not None else folder / name
        try:
            stamp = file_stamp(path)
            digest = file_digest(path, stamp)
        except (OSError, files.Refusal):
            unsafe.append(name)
            continue
        if digest != expected[name]:
            mismatched.append(name)
        stamps[path] = stamp
    if subset_checks is not None:
        for name in sorted(names):
            status = 'not_checked' if name in missing or name in unsafe else (
                'failed' if name in mismatched else 'passed')
            subset_checks[name] = dict(sha256=status, origin='not_checked')
    error = None
    if missing or extra or mismatched or unsafe:
        error = DirectoryError(missing, extra, mismatched, unsafe)
        # Only the opt-in subset mode can continue on a bad payload hash.
        # Structural errors and a bad shared index always block the whole run.
        if subset_checks is None or error.code != 'mismatch' or origin.INDEX in mismatched:
            raise error
    if subset_checks is not None and len(names) == 1:
        raise origin.VerificationError('local_files')
    if exact and inventory(folder, names) != stamps:
        raise origin.VerificationError('changed')
    return stamps, error


def check_index(digests):
    if hashlib.sha256(origin.checksum_bytes(digests)).hexdigest() != digests[origin.INDEX]:
        raise origin.VerificationError('mismatch', origin.INDEX)


def read_proof(path, pin, expected, names):
    stamp = file_stamp(path)
    with files._checked_open(path, stamp) as stream:
        raw = stream.read(MAX_PROOF + 1)
    if len(raw) > MAX_PROOF or hashlib.sha256(raw).hexdigest() != pin:
        raise InvalidProof(tr('SHA-256 доказательства не совпадает или файл слишком велик.',
                              'Proof SHA-256 mismatch or file too large.'))
    proof = json.loads(raw, object_pairs_hook=files._unique)
    if (not isinstance(proof, dict) or proof.keys() != expected.keys() | {'digests', 'root', 'bundles'}
            or any(proof[k] != v for k, v in expected.items())):
        raise InvalidProof(tr('Неверный формат доказательства, выпуск или коммит.',
                              'Wrong proof format, release or commit.'))
    # Even a single-file check requires the complete, canonical release index.
    digests = proof['digests']
    if (not isinstance(digests, dict) or digests.keys() != names
            or not all(isinstance(d, str) and re.fullmatch('[a-f0-9]{64}', d) for d in digests.values())):
        raise InvalidProof(tr('Неверный состав или суммы файлов выпуска.',
                              'Invalid release inventory or digests.'))
    check_index(digests)
    bundles = proof['bundles']
    if (not isinstance(bundles, dict) or bundles.keys() != names
            or not all(isinstance(s, str) and s.strip() for s in [proof['root'], *bundles.values()])):
        raise InvalidProof(tr('Неполный набор корней доверия или аттестаций.',
                              'Incomplete trust root or attestation set.'))
    return proof, stamp


def download_bundle(path, digest, scratch):
    # gh writes a digest-named JSONL in the current directory. Only change
    # directories for this single-threaded CLI call, never into the downloads.
    with TemporaryDirectory(dir=scratch) as dest, chdir(dest):
        origin.gh('attestation', 'download', str(path), '--repo', origin.REPOSITORY,
                  '--predicate-type', origin.PREDICATE, failure='attestation', name=path.name)
        for separator in ('-', ':'):
            bundle = Path(f'sha256{separator}{digest}.jsonl')
            if bundle.is_file():
                with bundle.open('rb') as stream:
                    raw = stream.read(MAX_PROOF + 1)
                if raw.strip() and len(raw) <= MAX_PROOF:
                    return raw.decode('utf-8')
    raise InvalidProof(tr(f'Нет аттестации для {path.name} или она слишком велика.',
                          f'Missing or oversized attestation for {path.name}.'))


def verify(args, *, report=None):
    saving = args.action == 'save'
    subset = getattr(args, 'subset', False)
    if subset and (saving or args.file or args.platform):
        raise origin.VerificationError('local_files')
    rows = {} if subset else None
    failure = None
    checks = dict(release='failed', sha256='not_checked', origin='not_checked')
    if not saving and report is not None:
        report['checks'] = checks
    assets = origin.asset_names(args.tag)
    if not origin.COMMIT.fullmatch(args.commit):
        raise origin.VerificationError('invalid_target')
    checksums = getattr(args, 'checksums', None)
    if checksums is not None:
        if saving or not args.file or checksums.name != origin.INDEX:
            raise origin.VerificationError('local_files')
        checksums = checksums.absolute()
    if args.file:
        folder = args.file[0].parent.absolute()
        selected = {path.name for path in args.file}
        # Never silently replace a requested path with a same-named sibling.
        if (saving or len(selected) != len(args.file) or not selected <= assets
                or any(str(path.parent.absolute()) != str(folder) for path in args.file)):
            raise origin.VerificationError('local_files')
    else:
        folder = args.directory.absolute()
        if args.platform:
            if not set(args.platform) <= set(origin.platforms_for_tag(args.tag)):
                raise origin.VerificationError('local_files')
            selected = origin.asset_names(args.tag, args.platform)
        else:
            selected = assets
    names = selected | {origin.INDEX}
    check_folder(folder)
    check_folder(args.proof.parent)
    if str(args.proof).startswith(('//', '\\\\')) or args.proof.parent.samefile(folder):
        raise InvalidProof(tr('Сохраните доказательство вне папки загрузок.',
                              'Keep the proof outside the downloads.'))
    proof = dict(format='release-attestations-v1', tag=args.tag, commit=args.commit)
    if saving:
        stamps = inventory(folder, names)
        digests = {path.name: file_digest(path, stamp) for path, stamp in stamps.items()}
        check_index(digests)
        if args.proof.exists() or args.proof.is_symlink():
            raise InvalidProof(tr('Укажите новое имя файла доказательства.', 'Use a new proof file.'))
        _, remote = origin.release_info(args.tag, args.commit)
        if remote != digests:
            raise origin.VerificationError('mismatch')
        trusted_root = origin.gh('attestation', 'trusted-root')
        if not trusted_root.strip() or len(trusted_root) > MAX_PROOF:
            raise InvalidProof(tr('Нет корня доверия или он слишком велик.',
                                  'Missing or oversized trust root.'))
        proof.update(digests=digests, root=trusted_root.decode('utf-8'), bundles={})
    else:
        proof, proof_stamp = read_proof(args.proof, args.proof_sha256, proof, assets | {origin.INDEX})
        checks.update(release='passed', sha256='failed')
        if subset:
            # Discover through the trusted allowlist. The exact scan below also
            # rejects unknown names, case variants and additions during hashing.
            names = (assets & {p.name for p in folder.iterdir()}) | {origin.INDEX}
            if report is not None:
                report['file_checks'] = rows
        stamps, failure = check_directory(folder, names, proof['digests'], exact=not args.file,
                                          checksums=checksums, subset_checks=rows)
        checks.update(sha256='failed' if failure else 'passed', origin='failed')

    with TemporaryDirectory() as temp:
        scratch = Path(temp).absolute()
        root = scratch / 'trusted_root.jsonl'
        root.write_bytes(proof['root'].encode('utf-8'))
        bundle = scratch / 'attestation.jsonl'
        for path, stamp in stamps.items():
            if subset and rows[path.name]['sha256'] != 'passed':
                continue
            try:
                files._require_unchanged(path, stamp)
            except files.Refusal:
                checks.update(dict.fromkeys(checks, 'invalidated'))
                raise origin.VerificationError('changed', path.name) from None
            if saving:
                proof['bundles'][path.name] = download_bundle(path, digests[path.name], scratch)
                if sum(map(len, proof['bundles'].values())) > MAX_PROOF:
                    raise InvalidProof(tr('Файл доказательства слишком велик.', 'Proof too large.'))
            bundle.write_bytes(proof['bundles'][path.name].encode('utf-8'))
            if subset:
                rows[path.name]['origin'] = 'failed'
            try:
                origin.verify_tagged_bundle(path, bundle, root, repository=origin.REPOSITORY,
                                            workflow=origin.WORKFLOW, commit=args.commit, tag=args.tag)
            except origin.VerificationError as error:
                if not subset or path.name == origin.INDEX or error.code != 'attestation':
                    raise
                failure = failure or error
            else:
                if subset:
                    rows[path.name]['origin'] = 'passed'

    if saving:
        # Metadata, including the uploader and tag mapping, may have changed.
        if origin.release_info(args.tag, args.commit)[1] != digests:
            raise origin.VerificationError('changed')
    else:
        # Until the last stability check, none of the results can be reused.
        checks.update(dict.fromkeys(checks, 'invalidated'))
        check_folder(args.proof.parent)
        if file_stamp(args.proof) != proof_stamp:
            raise origin.VerificationError('changed')
    if args.file:
        # Unselected entries do not affect this result. Recheck every selected
        # file and the shared index without listing the downloads a second time.
        check_folder(folder)
        if checksums is not None:
            check_folder(checksums.parent)
        for path, stamp in stamps.items():
            if file_stamp(path) != stamp:
                raise origin.VerificationError('changed', path.name)
    elif inventory(folder, names) != stamps:
        raise origin.VerificationError('changed')
    if saving:
        raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_PROOF:
            raise InvalidProof(tr('Файл доказательства слишком велик.', 'Proof too large.'))
        with args.proof.open('xb') as stream:
            stream.write(raw)
        return hashlib.sha256(raw).hexdigest(), sorted(digests)
    if failure:
        checks.update(release='passed', sha256='failed' if isinstance(failure, DirectoryError) else 'passed',
                      origin='failed')
        raise failure
    checks.update(dict.fromkeys(checks, 'passed'))
    if report is not None:
        report['digests'] = {name: proof['digests'][name] for name in sorted(names)}
        if subset:
            report['complete_release'] = names == proof['digests'].keys()
    return args.proof_sha256, sorted(names)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(tr('Повтор параметра ', 'Duplicate option ') + option_string)
        setattr(namespace, self.dest, values)


def main(argv=None, *, prog=None):
    utf8_output()
    parser = argparse.ArgumentParser(prog=prog, allow_abbrev=False, description=tr(
        'Сохранить или проверить доказательства сборки по тегу. Нужен GitHub CLI (gh).',
        'Save or verify evidence for a tag build. Requires GitHub CLI (gh).'))
    actions = parser.add_subparsers(dest='action', required=True)
    for action, description in [
        ('save', tr('Онлайн через авторизованный gh. Сохраните выданный SHA-256 отдельно.',
                    'Online with authenticated gh. Retain the printed SHA-256 independently.')),
        ('check', tr('Офлайн через gh. Проверить весь выпуск или выбранные файлы и SHA256SUMS.',
                     'Offline with gh. Check the entire release or selected files and SHA256SUMS.')),
    ]:
        command = actions.add_parser(action, description=description, help=description, allow_abbrev=False)
        command.add_argument('tag', metavar='vVERSION')
        target = command.add_mutually_exclusive_group(required=True) if action == 'check' else command
        target.add_argument('directory', type=Path, metavar='DIR', nargs='?' if action == 'check' else None, help=tr(
            'все аттестованные файлы с SHA256SUMS, без updates.json и посторонних файлов',
            'all attested files including SHA256SUMS, excluding updates.json and other extras'))
        if action == 'check':
            command.add_argument('--subset', action='store_true', help=tr(
                'проверить все загрузки в DIR по отдельности, нужен SHA256SUMS и хотя бы один файл выпуска',
                'check each download in DIR, requiring SHA256SUMS and at least one release asset'))
            command.add_argument('--platform', action='append', choices=origin.PLATFORMS, help=tr(
                'для DIR требовать только указанные комплекты платформ и SHA256SUMS, можно повторять',
                'for DIR require exactly the selected platform sets and SHA256SUMS, repeat to combine sets'))
            target.add_argument('--file', type=Path, action='append', metavar='FILE', help=tr(
                'повторите для каждого файла выпуска с исходным именем в одной папке',
                'repeat for each release asset with its original name in one folder'))
            command.add_argument('--checksums', type=Path, action=_Once, metavar='PATH', help=tr(
                'для --file указать путь к SHA256SUMS (по умолчанию рядом с загрузкой)',
                'with --file use this path to SHA256SUMS (default: beside the download)'))
        else:
            command.set_defaults(file=None, platform=None, subset=False)
        command.add_argument('--commit', required=True, action=_Once, type=str.lower, help=tr(
            'независимо проверенный коммит (40 шестнадцатеричных цифр)',
            'independently reviewed commit (40 hex digits)'))
        command.add_argument('--proof', required=True, action=_Once, type=Path, metavar='FILE', help=(
            tr('новый файл вне DIR', 'new proof file outside DIR') if action == 'save' else
            tr('полное доказательство вне папки загрузок', 'complete saved proof outside the downloads folder')))
        if action == 'check':
            command.add_argument('--proof-sha256', required=True, action=_Once, type=str.lower, metavar='HASH', help=tr(
                'отдельно сохранённый SHA-256 из save (64 шестнадцатеричные цифры)',
                'independently retained SHA-256 printed by save (64 hex digits)'))
        command.add_argument('--json', action='store_true', help=tr('отчёт JSON', 'print JSON report'))
    args = parser.parse_args(argv)
    if args.action == 'check' and args.checksums and (not args.file or args.checksums.name != origin.INDEX):
        parser.error(tr('Для --checksums укажите путь к SHA256SUMS и используйте --file.',
                        'Use --checksums with --file and a path named SHA256SUMS.'))
    if args.subset and (args.file or args.platform):
        parser.error(tr('Для --subset укажите папку без --file или --platform.',
                        'Use --subset with a directory and without --file or --platform.'))
    if args.platform and (args.file or len(set(args.platform)) != len(args.platform)):
        parser.error(tr('Для --platform укажите папку и разные платформы.',
                        'Use --platform with a directory and distinct platforms.'))
    if args.file and len(set(args.file)) != len(args.file):
        parser.error(tr('Повтор пути в --file', 'Duplicate --file path'))
    if args.action == 'check' and not re.fullmatch('[a-f0-9]{64}', args.proof_sha256):
        parser.error(tr('Укажите SHA-256 из 64 шестнадцатеричных цифр.', 'Supply a 64-digit SHA-256.'))

    report = dict(action=args.action, offline=args.action == 'check', repository=origin.REPOSITORY,
                  workflow=origin.WORKFLOW, publisher_verified=False, malware_scan_performed=False,
                  scope='release' if not args.file else 'file' if len(args.file) == 1 else 'files',
                  ok=False, verified_files=[])
    if args.platform:
        report.update(scope='platforms', platforms=sorted(args.platform))
    if args.subset:
        report.update(scope='subset', complete_release=False)
    try:
        pin, verified = verify(args, report=report)
        report.update(ok=True, code='verified', tag=args.tag, commit=args.commit, proof_sha256=pin,
                      verified_files=verified, message=tr(
                          'Издатель и безопасность файлов не проверялись. Офлайн не видны последующие загрузки.',
                          'Publisher and file safety unchecked. Offline checks cannot detect later uploads.'))
    except origin.VerificationError as error:
        message = origin.MESSAGES[error.code]
        if isinstance(error, DirectoryError):
            report.update(error.details)
        if error.code == 'invalid_target':
            message = tr('Нужны тег vX.Y.Z и полный хеш коммита.', 'Supply a vX.Y.Z tag and full commit hash.')
        elif error.code == 'local_files' and args.file:
            message = tr('Проверьте исходные имена файлов в одной папке и путь к SHA256SUMS.',
                         'Check original filenames in one folder and the path to SHA256SUMS.')
        elif error.code == 'local_files' and args.subset:
            message = tr('Нужны SHA256SUMS и хотя бы один файл выпуска, без ссылок и посторонних файлов.',
                         'Include SHA256SUMS and at least one release asset, with no links or extra files.')
        elif error.code == 'local_files' and args.platform:
            message = tr('Нужны только обычные файлы выбранных платформ и SHA256SUMS, без ссылок.',
                         'Use only regular files for the selected platforms and SHA256SUMS, without links.')
        elif error.code == 'local_files':
            message = tr('Нужна отдельная папка со всеми аттестованными файлами, включая SHA256SUMS.',
                         'Use a dedicated folder with exactly the attested files including SHA256SUMS.')
        elif error.code == 'attestation' and report['offline']:
            message = tr('gh не подтвердил сохранённую аттестацию. Не запускайте файл.',
                         'gh could not verify the saved attestation. Do not run this file.')
        report.update(code=error.code, failed_file=error.name, message=message)
    except InvalidProof as error:
        report.update(code='invalid_proof', message=str(error))
    except (OSError, ValueError, RecursionError, files.Refusal):
        report.update(code='local_files', message=tr(
            'Файл недоступен, повреждён или изменился во время проверки.',
            'File unavailable, malformed or changed during verification.'))
    if args.subset and ('invalidated' in report['checks'].values() or report['code'] == 'changed'):
        report['checks'].update(dict.fromkeys(report['checks'], 'invalidated'))
        for row in report.get('file_checks', {}).values():
            row.update(sha256='invalidated', origin='invalidated')
    if not args.json and report['offline']:
        labels = dict(release=tr('Данные выпуска', 'Release record'), sha256='SHA-256',
                      origin=tr('Источник GitHub Actions', 'GitHub Actions origin'))
        statuses = dict(passed=tr('подтверждено', 'passed'), failed=tr('не подтверждено', 'failed'),
                        not_checked=tr('не проверено', 'not checked'),
                        invalidated=tr('результат недействителен', 'invalidated'))
        print(origin.REPOSITORY, file=sys.stdout if report['ok'] else sys.stderr)
        for key, status in report['checks'].items():
            print(labels[key], statuses[status], sep=' — ', file=sys.stdout if report['ok'] else sys.stderr)
        if args.subset:
            output = sys.stdout if report['ok'] else sys.stderr
            for name, row in report.get('file_checks', {}).items():
                print(name, 'SHA-256', statuses[row['sha256']], labels['origin'], statuses[row['origin']],
                      sep=' | ', file=output)
            if report['ok'] and not report['complete_release']:
                print(tr('Проверены только файлы в папке. Выпуск неполный.',
                         'Only files present in the folder were verified. The release is incomplete.'), file=output)
    if args.json:
        print(json.dumps(report, ensure_ascii='extra_files' in report))
    elif report['ok']:
        if args.action == 'save':
            print('Proof SHA-256', report['proof_sha256'])
        if args.file:
            print(tr('Проверены только {} и SHA256SUMS для {} ({})',
                     'Verified only {} and SHA256SUMS for {} ({})').format(
                         ', '.join(path.name for path in args.file), args.tag, args.commit))
        else:
            print(tr('Проверено файлов: {} для {} ({})', '{} files verified for {} ({})').format(
                len(report['verified_files']), args.tag, args.commit))
            if args.platform:
                print(tr('Только платформы', 'Selected platforms only'), ', '.join(report['platforms']))
        print(report['message'])
    else:
        if 'missing_files' in report:
            print(report['message'], file=sys.stderr)
            for key, label in [('missing_files', tr('Отсутствуют', 'Missing')),
                               ('extra_files', tr('Лишние', 'Extra')),
                               ('mismatched_files', tr('Не совпадает SHA-256', 'SHA-256 mismatch')),
                               ('unsafe_files', tr('Недоступны или небезопасны', 'Unavailable or unsafe'))]:
                if report[key]:
                    print(label, ', '.join(ascii(name) for name in report[key]), file=sys.stderr)
        else:
            print(report['message'], report.get('failed_file') or '', file=sys.stderr)
    return 0 if report['ok'] else 1
