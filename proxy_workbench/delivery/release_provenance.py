"""Verify GitHub release assets without opening or installing their contents."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import update_preflight as files
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.i18n import tr, utf8_output


REPOSITORY = PROJECT_URL.removeprefix('https://github.com/')
WORKFLOW = f'{REPOSITORY}/.github/workflows/release.yml'
PREDICATE = 'https://slsa.dev/provenance/v1'
INDEX = 'SHA256SUMS'
CATALOG = 'updates.json'
TAG = re.compile(r'v[0-9]{1,9}(?:\.[0-9]{1,9}){2}(?:(?:a|b|rc)[0-9]{1,9})?')
COMMIT = re.compile('[0-9a-f]{40}')
MESSAGES = {
    'verified': tr('SHA-256 и происхождение в GitHub Actions подтверждены. Подпись издателя и безопасность файла не проверялись.',
                   'SHA-256 and GitHub Actions origin verified. Publisher signature and file safety remain unchecked.'),
    'invalid_target': tr('Укажите тег vX.Y.Z и, при необходимости, полный хеш коммита.',
                         'Supply a vX.Y.Z tag and, optionally, a full commit hash.'),
    'local_files': tr('Проверьте точные имена и наличие обычных файлов, включая SHA256SUMS. Для --all нужна отдельная папка всего выпуска.',
                      'Check exact filenames and regular files including SHA256SUMS. For --all use a dedicated folder with the full release.'),
    'changed': tr('Во время проверки файл изменился. Остановитесь.',
                  'A file changed during verification. Stop here.'),
    'gh_missing': tr('Нужен установленный GitHub CLI (gh) в PATH.', 'Install GitHub CLI (gh) on PATH.'),
    'github': tr('Нет подтверждения от GitHub. Проверьте тег, соединение и вход в gh.',
                 'GitHub confirmation unavailable. Check the tag, connection and gh authentication.'),
    'wrong_commit': tr('Тег не указывает на ожидаемый коммит. Не запускайте файл.',
                       'Tag does not resolve to the expected commit. Do not run the file.'),
    'incomplete': tr('Состав выпуска или данные GitHub об именах и суммах отличаются от ожидаемых.',
                     'Unexpected release contents or missing GitHub asset names and digests.'),
    'uploader': tr('GitHub не подтверждает загрузку файла от github-actions[bot]. Возможна ручная перезагрузка.',
                   'GitHub does not report github-actions[bot] as uploader. Possible manual replacement.'),
    'mismatch': tr('SHA-256 расходится с выпуском или общим списком. Не запускайте файл.',
                   'SHA-256 differs from the release or its index. Do not run this file.'),
    'attestation': tr('Аттестация не подтверждена. Проверьте версию gh и доступ к GitHub. Не запускайте файл.',
                      'Attestation unverified. Check your gh version and access to GitHub. Do not run this file.'),
}


class VerificationError(Exception):
    def __init__(self, code, name=None):
        super().__init__(code, name)
        self.code = code
        self.name = name


_TAG_VERSION = re.compile(r'v([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})((?:a|b|rc)[0-9]{1,9})?')
ANDROID_PLATFORM = 'android-arm64'
ANDROID_MIN_VERSION = (3, 3, 3)
# Packages for older 32-bit phones and boxes and for Chromebooks joined with 4.0.0.
ANDROID_MORE = ('android-armv7', 'android-x86_64')
ANDROID_MORE_MIN_VERSION = (4, 0, 0)
# The Windows portable kit and both Linux AppImages joined after 3.3.3.
PORTABLE_MIN_VERSION = (3, 3, 4)
LINUX_ARCHES = ('x86_64', 'arm64')
# Programs of its own for Windows on Arm. Before 4.8.0 such a computer ran the x64 ones.
WINDOWS_ARM = 'windows-arm64'
WINDOWS_ARM_MIN_VERSION = (4, 8, 0)
# The same Linux program as a package for Debian, Ubuntu, Mint and Kali and one for Fedora and openSUSE.
LINUX_PACKAGES_MIN_VERSION = (4, 8, 0)
BASE_PLATFORMS = ('windows-x64', 'macos-arm64', 'macos-x86_64', 'linux')
PLATFORMS = (*BASE_PLATFORMS, ANDROID_PLATFORM, *ANDROID_MORE, WINDOWS_ARM)
# A future package may have any plain file name, never a path or an option.
_NEW_ASSET = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._-]{0,199}')
# Since 4.6.0 a person attaches the package for routers after SHA256SUMS is finished, with a checksum of its own. The one
# for OpenWrt 25 has another ending and no word about the processor.
_BY_HAND = re.compile(r'luci-app-proxy-workbench(?:_([0-9.]{5,29})-r[0-9]{1,9}_all\.ipk|-([0-9.]{5,29})-r[0-9]{1,9}\.apk)(?:\.sha256)?')


def _numbers(tag):
    match = _TAG_VERSION.fullmatch(tag)
    if not match:
        raise VerificationError('invalid_target')
    *numbers, prerelease = match.groups()
    return tuple(map(int, numbers)), prerelease


def _stable_since(tag, minimum):
    numbers, prerelease = _numbers(tag)
    return prerelease is None and numbers >= minimum


def includes_android(tag):
    return _stable_since(tag, ANDROID_MIN_VERSION)


def includes_more_android(tag):
    """Stable releases with an APK for armv7 and one for x86_64."""
    return _stable_since(tag, ANDROID_MORE_MIN_VERSION)


def includes_portable(tag):
    """Stable releases with the Windows portable kit and the Linux AppImages."""
    return _stable_since(tag, PORTABLE_MIN_VERSION)


def includes_windows_arm(tag):
    """Stable releases with a setup and a ZIP for Windows on Arm."""
    return _stable_since(tag, WINDOWS_ARM_MIN_VERSION)


def includes_linux_packages(tag):
    """Stable releases with a .deb and an .rpm for each processor."""
    return _stable_since(tag, LINUX_PACKAGES_MIN_VERSION)


def _newer_than_installed(tag):
    try:
        return _numbers(tag)[0] > _numbers('v' + PRODUCT_VERSION)[0]
    except VerificationError:  # a development build with an unusual version
        return False


def _by_hand(tag, name, uploader):
    """The router package of this version that no build of the release has uploaded.

    The index does not name it, so it takes no part in the comparison. It is never selected, fetched or vouched for.
    """
    match = isinstance(name, str) and _BY_HAND.fullmatch(name)
    return bool(match and 'v' + (match[1] or match[2]) == tag
                and not (isinstance(uploader, dict) and uploader.get('login') == 'github-actions[bot]'))


def platforms_for_tag(tag):
    if includes_windows_arm(tag):
        return PLATFORMS
    if includes_more_android(tag):
        return tuple(platform for platform in PLATFORMS if platform != WINDOWS_ARM)
    return (*BASE_PLATFORMS, ANDROID_PLATFORM) if includes_android(tag) else BASE_PLATFORMS


def appimage_name(version, arch):
    if arch not in LINUX_ARCHES:
        raise ValueError(f'unsupported AppImage architecture: {arch}')
    return f'proxy-workbench-{version}-linux-{arch}.AppImage'


def linux_packages(version, arch):
    """The names that these systems expect, made by packaging/linux_packages/build.py."""
    debian, fedora = {'x86_64': ('amd64', 'x86_64'), 'arm64': ('arm64', 'aarch64')}[arch]
    return f'proxy-workbench_{version}_{debian}.deb', f'proxy-workbench-{version}-1.{fedora}.rpm'


def asset_names(tag, platforms=PLATFORMS):
    """Only these build outputs can be selected. Never use remote names as paths."""
    if not TAG.fullmatch(tag):
        raise VerificationError('invalid_target')
    version = tag[1:]
    windows = f'proxy-workbench-{version}-windows-x64'
    names = set()
    if 'linux' in platforms:
        names.update((f'proxy-workbench-{tag}.tar.gz', f'proxy_workbench-{version}-py3-none-any.whl'))
        if includes_portable(tag):
            names.update(appimage_name(version, arch) for arch in LINUX_ARCHES)
        if includes_linux_packages(tag):
            names.update(name for arch in LINUX_ARCHES for name in linux_packages(version, arch))
    if 'windows-x64' in platforms:
        names.update(('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe',
                      f'{windows}-portable.zip', f'{windows}-setup.exe', f'{windows}.manifest.json'))
        if includes_portable(tag):
            names.add(f'{windows}-portable-kit.zip')
    if WINDOWS_ARM in platforms and includes_windows_arm(tag):
        names.update(f'proxy-workbench-{version}-{WINDOWS_ARM}-{kind}' for kind in ('setup.exe', 'portable.zip'))
    if ANDROID_PLATFORM in platforms and includes_android(tag):
        names.add(f'workbench-vpn-{version}-android-arm64.apk')
    if includes_more_android(tag):
        names.update(f'workbench-vpn-{version}-{platform}.apk' for platform in ANDROID_MORE if platform in platforms)
    names |= {f'{name}.sha256' for name in names}
    for arch in ('arm64', 'x86_64'):
        if f'macos-{arch}' in platforms:
            mac = f'proxy-workbench-{version}-macos-{arch}'
            names.update((f'{mac}.zip', f'{mac}.dmg', f'{mac}.manifest.json', f'SHA256SUMS-macos-{arch}'))
    return names


def gh(*args, timeout=60, failure='github', name=None, offline=False):
    # Never implicitly search the download folder for an executable on Windows.
    command = 'gh.exe' if os.name == 'nt' else 'gh'
    executable = next((Path(p) / command for p in os.get_exec_path()
                       if Path(p).is_absolute() and (Path(p) / command).is_file()
                       and os.access(Path(p) / command, os.X_OK)), None)
    if executable is None:
        raise VerificationError('gh_missing')
    env = dict(os.environ, GH_HOST='github.com', GH_PROMPT_DISABLED='1',
               GH_NO_UPDATE_NOTIFIER='1', GH_TELEMETRY='false')
    if offline:
        # A saved attestation must never fall back to a live lookup. Also
        # disable gh's background checks and block accidental HTTP requests
        # in this child process, even if the caller configured NO_PROXY.
        if args[:2] != ('attestation', 'verify') or not {'--bundle', '--custom-trusted-root'} <= set(args):
            raise VerificationError('attestation', name)
        env['GH_NO_EXTENSION_UPDATE_NOTIFIER'] = '1'
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY'):
            env[key] = env[key.lower()] = '' if key == 'NO_PROXY' else 'http://127.0.0.1:0'
    try:
        return subprocess.run([executable, *args], env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        raise VerificationError(failure, name) from None


def verify_tagged_bundle(path, bundle, root, *, repository, workflow, commit, tag):
    """Check one saved bundle. All policy values must come from the trusted caller."""
    gh('attestation', 'verify', str(path.absolute()), '--repo', repository,
       '--signer-workflow', workflow, '--source-digest', commit,
       '--source-ref', f'refs/tags/{tag}', '--predicate-type', PREDICATE,
       '--bundle', str(bundle), '--custom-trusted-root', str(root),
       offline=True, failure='attestation', name=path.name)


def _api(path):
    raw = gh('api', '--hostname', 'github.com', f'repos/{REPOSITORY}/{path}')
    try:
        data = json.loads(raw, object_pairs_hook=files._unique)
    except (ValueError, RecursionError, files.Refusal):
        raise VerificationError('github') from None
    if not isinstance(data, dict):
        raise VerificationError('github')
    return data


def _tag_commit(tag, active=lambda: None):
    # Resolve the exact tag namespace, never a same-named branch. A manual
    # dispatch can create the tag after a build has started on a branch.
    active()
    ref = _api(f'git/ref/tags/{tag}')
    if ref.get('ref') != f'refs/tags/{tag}':
        raise VerificationError('wrong_commit')
    target = ref.get('object')
    for _ in range(5):
        if not isinstance(target, dict) or not COMMIT.fullmatch(str(target.get('sha'))):
            break
        if target.get('type') == 'commit':
            return target['sha']
        if target.get('type') != 'tag':
            break
        active()
        target = _api(f"git/tags/{target['sha']}").get('object')
    raise VerificationError('wrong_commit')


def checksum_bytes(digests):
    return ''.join(f'{digests[name]}  {name}\n' for name in sorted(digests) if name != INDEX).encode('ascii')


def release_info(tag, commit=None, *, preparing=False):
    resolved, digests, _ = release_metadata(tag, commit, preparing=preparing)
    return resolved, digests


def release_metadata(tag, commit=None, *, preparing=False, data=None, active=lambda: None):
    """Keep the publication status and the checked inventory from the same GitHub response."""
    if not TAG.fullmatch(tag) or commit is not None and not COMMIT.fullmatch(commit):
        raise VerificationError('invalid_target')
    resolved = _tag_commit(tag, active)
    if commit is not None and commit != resolved:
        raise VerificationError('wrong_commit')
    active()
    release = _api(f'releases/tags/{tag}')
    if data is not None and release.get('tag_name') == tag:
        # A withdrawal can coincide with removal of one or more assets.
        from . import rollout
        rollout.require_available(data, tag[1:], release=release)
    digests, _ = _release_digests(tag, release, preparing=preparing, for_update=False)
    return resolved, digests, release


def _release_digests(tag, release, *, preparing=False, for_update=True, data=None):
    expected = asset_names(tag)
    # An installed copy must keep recognizing later releases that add packages.
    # Unknown names only take part in the comparison with the attested index.
    # They are never selected, fetched or opened.
    newer = not preparing and _newer_than_installed(tag)
    assets = release.get('assets')
    if (release.get('tag_name') != tag or release.get('draft') is not False
            or not isinstance(assets, list)):
        raise VerificationError('incomplete')
    digests = {}
    for asset in assets:
        if not isinstance(asset, dict):
            raise VerificationError('incomplete')
        name = asset.get('name')
        digest = asset.get('digest')
        uploader = asset.get('uploader')
        if _by_hand(tag, name, uploader):
            continue
        if (not isinstance(name, str) or name in digests
                or name not in expected | {INDEX, CATALOG} and not (newer and _NEW_ASSET.fullmatch(name))
                or asset.get('state') != 'uploaded' or not isinstance(digest, str)
                or not re.fullmatch('sha256:[0-9a-f]{64}', digest)):
            raise VerificationError('incomplete')
        if not isinstance(uploader, dict) or uploader.get('login') != 'github-actions[bot]':
            raise VerificationError('uploader', name)
        digests[name] = digest[7:]
    # The optional signed catalog is produced after the attested index.
    # It cannot contribute to that index or be selected as a build output.
    catalog = digests.pop(CATALOG, None)
    if catalog and (not files.VERSION.fullmatch(tag[1:]) or release.get('prerelease') is not False
                    or not release.get('published_at')):
        raise VerificationError('incomplete')
    if preparing:
        digests.pop(INDEX, None)  # Previous run's index is replaced only after verification.
    else:
        expected.add(INDEX)
    if not expected <= digests.keys() or not newer and digests.keys() != expected:
        raise VerificationError('incomplete')
    if not preparing and hashlib.sha256(checksum_bytes(digests)).hexdigest() != digests[INDEX]:
        raise VerificationError('mismatch', INDEX)
    if for_update and not preparing and catalog:
        from proxy_workbench.desktop.host import compare_versions
        from . import rollout

        # A stable release also supersedes a preview with the same three numbers.
        if (compare_versions(tag[1:], PRODUCT_VERSION) > 0
                and not rollout.allowed(rollout.policy(release), tag[1:], data=data)):
            catalog = None
    return digests, catalog


def verify_files(directory, names, digests, commit, active=lambda: None):
    """Check all local bytes before asking gh to look up any attestation."""
    stamps = {}
    for name in names:
        path = directory / name
        try:
            stamp = files._stamp(path)
            with files._checked_open(path, stamp) as stream:
                digest = files._digest(stream, stamp[2])
        except (OSError, ValueError, files.Refusal):
            raise VerificationError('local_files', name) from None
        if digest != digests[name]:
            raise VerificationError('mismatch', name)
        stamps[path] = stamp

    def unchanged(path):
        try:
            files._require_unchanged(path, stamps[path])
        except files.Refusal:
            raise VerificationError('changed', path.name) from None

    for path in stamps:
        unchanged(path)
        active()
        gh('attestation', 'verify', str(path.absolute()), '--repo', REPOSITORY,
           '--signer-workflow', WORKFLOW, '--source-digest', commit,
           failure='attestation', name=path.name)
    for path in stamps:
        unchanged(path)


def verify_release(tag, target, *, all_assets=False, commit=None):
    report = dict(repository=REPOSITORY, workflow=WORKFLOW, publisher_verified=False,
                  malware_scan_performed=False, ok=False, verified_files=[])
    try:
        expected = asset_names(tag) | {INDEX}
        report['tag'] = tag
        path = Path(target)
        directory = path if all_assets else path.parent
        if str(path).startswith(('//', '\\\\')) or directory.is_symlink() or not directory.is_dir():
            raise VerificationError('local_files')
        if all_assets:
            if {entry.name for entry in directory.iterdir()} != expected:
                raise VerificationError('local_files')
            names = sorted(expected)
        else:
            if path.name not in expected:
                raise VerificationError('local_files')
            names = sorted({INDEX, path.name})
        resolved, digests = release_info(tag, commit)
        report['commit'] = resolved
        verify_files(directory, names, digests, resolved)
        report.update(ok=True, code='verified', verified_files=names)
    except VerificationError as error:
        report.update(code=error.code, failed_file=error.name)
    except (OSError, ValueError):
        report.update(code='local_files')
    report['message'] = MESSAGES[report['code']]
    return report


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    prog = 'proxy-workbench verify-release'
    if argv[:1] == ['inventory']:
        from . import release_inventory
        return release_inventory.main(argv[1:], prog=prog)
    if argv and argv[0] in ('save', 'check'):
        from . import release_proof
        return release_proof.main(argv, prog=prog)
    utf8_output()
    parser = argparse.ArgumentParser(prog=prog, description=tr(
        'Онлайн сверить файл и SHA256SUMS или весь выпуск с GitHub через gh.',
        'Online: check one download and SHA256SUMS or the entire release with GitHub via gh.'),
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=tr(
            '  proxy-workbench verify-release inventory --help   сверить состав 3.1.0 или 3.2.0\n'
            'Для сборки по тегу с известным коммитом (нужен gh):\n'
            '  proxy-workbench verify-release save --help   сохранить доказательства всего выпуска онлайн\n'
            '  proxy-workbench verify-release check --help  проверить офлайн весь выпуск, платформы (--platform) или файлы (--file)',
            '  proxy-workbench verify-release inventory --help   compare the 3.1.0 or 3.2.0 inventory\n'
            'For a tag build with an independently reviewed commit (requires gh):\n'
            '  proxy-workbench verify-release save --help   save evidence for the complete release online\n'
            '  proxy-workbench verify-release check --help  check the release, platforms (--platform) or files (--file) offline'))
    parser.add_argument('tag', metavar='vVERSION')
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('file', nargs='?', metavar='FILE', type=Path, help=tr(
        'файл с исходным именем рядом с SHA256SUMS', 'original filename with SHA256SUMS alongside'))
    target.add_argument('--all', metavar='DIR', type=Path, help=tr(
        'все аттестованные файлы с SHA256SUMS, без updates.json',
        'all attested assets including SHA256SUMS, excluding updates.json'))
    parser.add_argument('--commit', type=str.lower, help=tr(
        'ожидаемый коммит тега (40 символов)', 'expected full tag commit (40 hex characters)'))
    parser.add_argument('--json', action='store_true', help=tr('отчёт JSON', 'print JSON report'))
    args = parser.parse_args(argv)
    report = verify_release(args.tag, args.file or args.all, all_assets=args.all is not None, commit=args.commit)
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(report['message'])
        if report.get('failed_file'):
            print(report['failed_file'])
        if report['ok']:
            print(REPOSITORY, report['tag'], report['commit'])
            print(*report['verified_files'], sep='\n')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
