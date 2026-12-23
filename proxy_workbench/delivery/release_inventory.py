"""Compare GitHub attachment identities with two independent local release records.

The published downloads and their SHA-256 snapshots predate complete
attestation coverage. This check grants no installation or signing trust.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import httpx

from . import release_proof as proof, release_provenance as origin, update_preflight as files
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.web.assets import DEMO_DIR
from proxy_workbench.base.i18n import tr, utf8_output


@dataclass(frozen=True)
class _Release:
    number: int
    commit: str
    uploader: tuple[int, str]
    list_sha256: str
    assets: dict[str, tuple[int, int]]


# Published release snapshots cross-checked against the original records.
# Keep the asset ID separate from its digest: identical reuploads get a new ID.
_RELEASES = {
    'v3.2.0': _Release(
        488241818, 'ec5847672d2bb1ed59c3c23960a39bb72acdd10e', (203544926, 'User'),
        '3607e6485a8acf75c50d7b0a64529186cbc2bb9e81531c2aa431182479ca34b5',
        {
            'Proxy-Workbench-3.2.0-portable-source.zip': (902229978, 27702005),
            'SHA256SUMS': (902232540, 1154),
            'proxy-workbench-3.2.0-macos-arm64.dmg': (902213892, 35233709),
            'proxy-workbench-3.2.0-macos-arm64.manifest.json': (902217334, 2317),
            'proxy-workbench-3.2.0-macos-arm64.zip': (902215967, 30678095),
            'proxy-workbench-3.2.0-source.tar.gz': (902231322, 18399888),
            'proxy-workbench-3.2.0-windows-x64-portable.zip': (902222233, 77229037),
            'proxy-workbench-3.2.0-windows-x64-setup.exe': (902217866, 78886298),
            'proxy-workbench-3.2.0-windows-x64.manifest.json': (902217588, 2867),
            'proxy-workbench-cli.exe': (902225422, 38884680),
            'proxy-workbench-gui.exe': (902227759, 39093921),
            'proxy_workbench-3.2.0-py3-none-any.whl': (902230836, 7357304),
        },
    ),
    'v3.1.0': _Release(
        483094140, '8a6e6359fc4cd026928751fc030486bfb7ded282', (41898282, 'Bot'),
        'a9a80f20fec18ef21b005f730f8c2f1507165c882b147deb96ebaaac63f0c79d',
        {
            'SHA256SUMS-macos-arm64': (884801868, 322),
            'SHA256SUMS-macos-x86_64': (884728719, 325),
            'proxy-workbench-3.1.0-macos-arm64.dmg': (884801872, 16937567),
            'proxy-workbench-3.1.0-macos-arm64.manifest.json': (884801869, 2556),
            'proxy-workbench-3.1.0-macos-arm64.zip': (884801871, 24454434),
            'proxy-workbench-3.1.0-macos-x86_64.dmg': (884728723, 18946549),
            'proxy-workbench-3.1.0-macos-x86_64.manifest.json': (884728718, 2560),
            'proxy-workbench-3.1.0-macos-x86_64.zip': (884728728, 25984435),
            'proxy-workbench-3.1.0-windows-x64-portable.zip': (884726349, 32339700),
            'proxy-workbench-3.1.0-windows-x64-portable.zip.sha256': (884726346, 114),
            'proxy-workbench-3.1.0-windows-x64-setup.exe': (884726341, 34280898),
            'proxy-workbench-3.1.0-windows-x64-setup.exe.sha256': (884726347, 111),
            'proxy-workbench-3.1.0-windows-x64.manifest.json': (884726343, 2721),
            'proxy-workbench-cli.exe': (884726352, 16491144),
            'proxy-workbench-cli.exe.sha256': (884726350, 91),
            'proxy-workbench-gui.exe': (884726356, 16487308),
            'proxy-workbench-gui.exe.sha256': (884726340, 91),
            'proxy-workbench-v3.1.0.tar.gz': (884719796, 7490031),
            'proxy-workbench-v3.1.0.tar.gz.sha256': (884719793, 96),
            'proxy_workbench-3.1.0-py3-none-any.whl': (884721429, 1826501),
        },
    ),
}
_BASE = 'https://api.github.com/repos/' + origin.REPOSITORY


def _checksums(tag, reference):
    with (DEMO_DIR / f'checksums-{tag}.txt').open('rb') as source:
        raw = source.read(8192).replace(b'\r\n', b'\n')
        if source.read(1):
            raise ValueError
    if hashlib.sha256(raw).hexdigest() != reference.list_sha256:
        raise ValueError
    entries = {line[66:]: line[:64] for line in raw.decode('ascii').splitlines()}
    if entries.keys() != reference.assets.keys():
        raise ValueError
    return entries


def _matches_release(doc, tag, ref):
    return (type(doc) is dict and doc.get('draft') is False and doc.get('prerelease') is False
            and doc.get('tag_name') == tag and doc.get('target_commitish') == ref.commit
            and type(doc.get('id')) is int and doc['id'] == ref.number
            and doc.get('url') == f'{_BASE}/releases/{ref.number}'
            and doc.get('html_url') == f'{PROJECT_URL}/releases/tag/{tag}')


def _classify(row, tag, ref, digest):
    name = row['name']
    number, size = ref.assets[name]
    if type(row.get('id')) is not int or row['id'] != number:
        return 'asset_id_changed'
    if (row.get('url') != f'{_BASE}/releases/assets/{number}'
            or row.get('browser_download_url') != f'{PROJECT_URL}/releases/download/{tag}/{name}'
            or row.get('state') != 'uploaded'):
        return 'asset_changed'
    actor = row.get('uploader')
    if (type(actor) is not dict or type(actor.get('id')) is not int
            or (actor['id'], actor.get('type')) != ref.uploader):
        return 'uploader_changed'
    if type(row.get('size')) is not int or row['size'] != size or row.get('digest') != 'sha256:' + digest:
        return 'content_changed'
    return 'match'


def _metadata(path):
    proof.check_folder(path.parent)
    stamp = proof.file_stamp(path)
    if stamp[2] > version_notice.MAX_RESPONSE:
        raise ValueError
    with files._checked_open(path, stamp) as stream:
        raw = stream.read(version_notice.MAX_RESPONSE + 1)
    if len(raw) != stamp[2]:
        raise ValueError
    return json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique), stamp


def compare(tag, *, metadata=None, github=False, folder=None, transport=None):
    """Report only trusted filenames. Do not fetch any asset or honor links in the document."""
    if type(github) is not bool or github == (metadata is not None):
        raise ValueError('choose exactly one metadata source')
    ref = _RELEASES[tag]
    report = dict(ok=False, code='reference_unavailable', tag=tag, source='github' if github else 'file',
                  expected_assets=len(ref.assets), publisher_verified=False, origin_verified=False,
                  downloads='not_checked')
    try:
        hashes = _checksums(tag, ref)
        if metadata is not None:
            report['code'] = 'invalid_metadata'
            document, stamp = _metadata(metadata)
        else:
            report['code'] = 'github_unavailable'
            document = version_notice._latest_release(transport, tag=tag)
        report['code'] = 'release_changed'
        if not _matches_release(document, tag, ref):
            return report
        report['code'] = 'invalid_metadata'
        if type(document.get('assets')) is not list:
            return report
        observed = {}
        extra = 0
        for row in document['assets']:
            if type(row) is not dict or type(row.get('name')) is not str:
                return report
            name = row['name']
            if name not in ref.assets:
                extra += 1
                continue
            if name in observed:
                return report
            observed[name] = _classify(row, tag, ref, hashes[name])
        differences = {name: observed.get(name, 'missing') for name in ref.assets if observed.get(name) != 'match'}
        report.update(matched_assets=len(hashes) - len(differences), differences=differences,
                      unexpected_assets=extra, expected_uploader_type=ref.uploader[1])
        if differences or extra:
            return dict(report, code='inventory_changed')
        if folder is not None:
            report.update(code='local_files', downloads='failed')
            proof.check_folder(folder)
            proof.check_directory(folder, set(hashes), hashes, exact=True)
        if metadata is not None:
            report['code'] = 'changed_during_check'
            proof.check_folder(metadata.parent)
            files._require_unchanged(metadata, stamp)
        return dict(report, ok=True, code='snapshot_match', downloads='match' if folder else 'not_checked')
    except proof.DirectoryError as exc:
        # Never reproduce arbitrary directory entries from a local machine.
        report.update(code='local_files', missing=exc.details['missing_files'],
                      mismatched=exc.details['mismatched_files'], unsafe=exc.details['unsafe_files'],
                      unexpected_files=len(exc.details['extra_files']))
    except (OSError, httpx.HTTPError, ValueError, RecursionError, files.Refusal, origin.VerificationError):
        pass
    return report


def main(argv, *, prog):
    utf8_output()
    parser = argparse.ArgumentParser(prog=prog + ' inventory', allow_abbrev=False, description=tr(
        'Сверить состав выпуска с сохранённым снимком. Происхождение сборки не подтверждается.',
        'Compare published files to the recorded snapshot. Build origin remains unverified.'))
    parser.add_argument('tag', choices=_RELEASES)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--metadata', action=proof._Once, type=Path, metavar='FILE', help=tr(
        'сохранённый JSON выпуска GitHub для сверки офлайн', 'saved GitHub release JSON for offline use'))
    source.add_argument('--github', action='store_true', help=tr(
        'один запрос к публичному API GitHub без ключа', 'one public GitHub API request without a token'))
    parser.add_argument('--all', type=Path, action=proof._Once, metavar='DIR', help=tr(
        'сверить также все файлы в отдельной папке', 'also check every file in a dedicated downloads directory'))
    parser.add_argument('--json', action='store_true', help=tr('вывести JSON', 'print a JSON report'))
    args = parser.parse_args(argv)
    result = compare(args.tag, metadata=args.metadata, github=args.github, folder=args.all)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(args.tag, result['code'])
        print(tr('Совпало вложений', 'Matching attachments'), result.get('matched_assets', 0), '/', result['expected_assets'])
        for name, reason in result.get('differences', {}).items():
            print(name, reason)
        print(tr('Локальные файлы', 'Local files'), result['downloads'])
        print(tr('Подпись издателя и происхождение сборки не проверены.',
                 'Publisher signature and build origin were not verified.'))
    return 0 if result['ok'] else 1
