"""Save verified GitHub release evidence or check selected or all assets offline."""
from __future__ import annotations

import argparse
from contextlib import chdir
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from . import release_provenance as origin
from . import update_preflight as files
from .i18n import tr, utf8_output

MAX_PROOF = 32 * 1024 * 1024


class InvalidProof(Exception):
    pass


def check_folder(folder):
    if (str(folder).startswith(('//', '\\\\')) or folder.is_symlink() or not folder.is_dir()
            or getattr(folder, 'is_junction', lambda: False)()):
        raise origin.VerificationError('local_files')


def inventory(folder, names, *, exact):
    check_folder(folder)
    entries = {p.name for p in folder.iterdir()}
    if not names <= entries or (exact and names != entries):
        raise origin.VerificationError('local_files')
    return {folder / name: files._stamp(folder / name) for name in sorted(names)}


def digest_assets(stamps):
    digests = {}
    for path, stamp in stamps.items():
        with files._checked_open(path, stamp) as stream:
            digests[path.name] = files._digest(stream, stamp[2])
    return digests


def check_index(digests):
    if hashlib.sha256(origin.checksum_bytes(digests)).hexdigest() != digests[origin.INDEX]:
        raise origin.VerificationError('mismatch', origin.INDEX)


def read_proof(path, pin, expected, names):
    stamp = files._stamp(path)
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


def verify(args):
    assets = origin.asset_names(args.tag)
    if not origin.COMMIT.fullmatch(args.commit):
        raise origin.VerificationError('invalid_target')
    saving = args.action == 'save'
    if args.file:
        folder = args.file[0].parent.absolute()
        selected = {path.name for path in args.file}
        # Never silently replace a requested path with a same-named sibling.
        if (saving or len(selected) != len(args.file) or not selected <= assets
                or any(str(path.parent.absolute()) != str(folder) for path in args.file)):
            raise origin.VerificationError('local_files')
    else:
        folder = args.directory.absolute()
        selected = assets
    names = selected | {origin.INDEX}
    stamps = inventory(folder, names, exact=not args.file)
    if str(args.proof).startswith(('//', '\\\\')) or args.proof.parent.samefile(folder):
        raise InvalidProof(tr('Сохраните доказательство вне папки загрузок.',
                              'Keep the proof outside the downloads.'))
    digests = digest_assets(stamps)
    proof = dict(format='release-attestations-v1', tag=args.tag, commit=args.commit)
    if saving:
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
        for name, digest in digests.items():
            if digest != proof['digests'][name]:
                raise origin.VerificationError('mismatch', name)

    with TemporaryDirectory() as temp:
        scratch = Path(temp).absolute()
        root = scratch / 'trusted_root.jsonl'
        root.write_bytes(proof['root'].encode('utf-8'))
        bundle = scratch / 'attestation.jsonl'
        for path, stamp in stamps.items():
            files._require_unchanged(path, stamp)
            if saving:
                proof['bundles'][path.name] = download_bundle(path, digests[path.name], scratch)
                if sum(map(len, proof['bundles'].values())) > MAX_PROOF:
                    raise InvalidProof(tr('Файл доказательства слишком велик.', 'Proof too large.'))
            bundle.write_bytes(proof['bundles'][path.name].encode('utf-8'))
            origin.verify_tagged_bundle(path, bundle, root, repository=origin.REPOSITORY,
                                        workflow=origin.WORKFLOW, commit=args.commit, tag=args.tag)

    if saving:
        # Metadata, including the uploader and tag mapping, may have changed.
        if origin.release_info(args.tag, args.commit)[1] != digests:
            raise origin.VerificationError('changed')
    else:
        files._require_unchanged(args.proof, proof_stamp)
    if args.file:
        # Unselected entries do not affect this result. Recheck every selected
        # file and the shared index without listing the downloads a second time.
        check_folder(folder)
        for path, stamp in stamps.items():
            files._require_unchanged(path, stamp)
    elif inventory(folder, names, exact=True) != stamps:
        raise origin.VerificationError('changed')
    if saving:
        raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_PROOF:
            raise InvalidProof(tr('Файл доказательства слишком велик.', 'Proof too large.'))
        with args.proof.open('xb') as stream:
            stream.write(raw)
        return hashlib.sha256(raw).hexdigest(), sorted(digests)
    return args.proof_sha256, sorted(digests)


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
            target.add_argument('--file', type=Path, action='append', metavar='FILE', help=tr(
                'повторите для каждого файла выпуска с исходным именем в одной папке с SHA256SUMS',
                'repeat for each release asset with its original name in the same folder as SHA256SUMS'))
        else:
            command.set_defaults(file=None)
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
    if args.file and len(set(args.file)) != len(args.file):
        parser.error(tr('Повтор пути в --file', 'Duplicate --file path'))
    if args.action == 'check' and not re.fullmatch('[a-f0-9]{64}', args.proof_sha256):
        parser.error(tr('Укажите SHA-256 из 64 шестнадцатеричных цифр.', 'Supply a 64-digit SHA-256.'))

    report = dict(action=args.action, offline=args.action == 'check', repository=origin.REPOSITORY,
                  workflow=origin.WORKFLOW, publisher_verified=False, malware_scan_performed=False,
                  scope='release' if not args.file else 'file' if len(args.file) == 1 else 'files',
                  ok=False, verified_files=[])
    try:
        pin, verified = verify(args)
        report.update(ok=True, code='verified', tag=args.tag, commit=args.commit, proof_sha256=pin,
                      verified_files=verified, message=tr(
                          'Издатель и безопасность файлов не проверялись. Офлайн не видны последующие загрузки.',
                          'Publisher and file safety unchecked. Offline checks cannot detect later uploads.'))
    except origin.VerificationError as error:
        message = origin.MESSAGES[error.code]
        if error.code == 'invalid_target':
            message = tr('Нужны тег vX.Y.Z и полный хеш коммита.', 'Supply a vX.Y.Z tag and full commit hash.')
        elif error.code == 'local_files' and args.file:
            message = tr('Укажите разные файлы одного выпуска с исходными именами в одной папке с SHA256SUMS.',
                         'Use distinct original filenames from one release in the same folder as SHA256SUMS.')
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
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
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
        print(report['message'])
    else:
        print(report['message'], report.get('failed_file') or '', file=sys.stderr)
    return 0 if report['ok'] else 1
