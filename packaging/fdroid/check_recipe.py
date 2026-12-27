# SPDX-License-Identifier: GPL-3.0-only
"""Validate the local F-Droid metadata recipe and source-only build script."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
FDROID_DIR = Path(__file__).resolve().parent
METADATA_PATH = FDROID_DIR / 'metadata' / 'org.proxyworkbench.vpn.yml'
BUILD_SCRIPT = FDROID_DIR / 'build.sh'
MANIFEST_PATH = ROOT / 'native' / 'android-vpn' / 'AndroidManifest.xml'
RELEASE_PY = ROOT / 'native' / 'android-vpn' / 'release' / 'release.py'

sys.path.insert(0, str(ROOT))
from proxy_workbench.base import branding

MAX_RECIPE_BYTES = 64 << 10
MAX_SUMMARY_LEN = 80
VALID_CATEGORIES = frozenset({
    'Connectivity',
    'Development',
    'Games',
    'Graphics',
    'Internet',
    'Money',
    'Multimedia',
    'Navigation',
    'Phone & SMS',
    'Reading',
    'Science & Education',
    'Security',
    'Sports & Health',
    'System',
    'Theming',
    'Time',
    'Writing',
})
REQUIRED_KEYS = (
    'Categories',
    'License',
    'AuthorName',
    'WebSite',
    'SourceCode',
    'IssueTracker',
    'Changelog',
    'AutoName',
    'Summary',
    'Description',
    'RepoType',
    'Repo',
    'Builds',
    'AutoUpdateMode',
    'UpdateCheckMode',
    'CurrentVersion',
    'CurrentVersionCode',
)
KEY_RE = re.compile(r'^([A-Z][A-Za-z0-9]*):(?:\s*(.*))?$')
FIELD_RE = re.compile(r'^([a-z][A-Za-z0-9]*):(?:\s*(.*))?$')
FORBIDDEN_BUILD_TERMS = (
    'curl',
    'wget',
    'dl.google.com',
    'libtor.so',
    'com.google.android.gms',
    'firebase',
    'apksig',
)


def _load_android_release():
    spec = importlib.util.spec_from_file_location('fdroid_android_release', RELEASE_PY)
    if spec is None or spec.loader is None:
        raise ValueError(f'Cannot load {RELEASE_PY}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_text(path, label):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Missing {label}: {path}')
    raw = path.read_bytes()
    if len(raw) > MAX_RECIPE_BYTES:
        raise ValueError(f'{label} exceeds maximum size')
    if b'\r' in raw:
        raise ValueError(f'{label} must use LF line endings')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError(f'{label} is not valid UTF-8') from error


def _parse_scalar(value):
    if value.isdigit():
        return int(value)
    return value


def _consume_block(lines, start, min_indent):
    items = []
    idx = start
    while idx < len(lines):
        line = lines[idx]
        if not line.strip():
            items.append('')
            idx += 1
            continue
        indent = len(line) - len(line.lstrip(' '))
        if indent < min_indent:
            break
        items.append(line[min_indent:])
        idx += 1
    while items and items[-1] == '':
        items.pop()
    return '\n'.join(items), idx


def parse_metadata(text):
    """Parse the canonical F-Droid YAML metadata subset using only the standard library."""
    if '\r' in text:
        raise ValueError('Metadata must use LF line endings')
    lines = text.split('\n')
    data = {}
    order = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if not line.strip() or line.lstrip().startswith('#'):
            idx += 1
            continue
        if '\t' in line:
            raise ValueError(f'Tab character found on line {idx + 1}')
        if line.startswith(' '):
            raise ValueError(f'Unexpected indentation on line {idx + 1}')
        match = KEY_RE.fullmatch(line)
        if not match:
            raise ValueError(f'Invalid metadata line {idx + 1}: {line!r}')
        key, rest = match.groups()
        if key in data:
            raise ValueError(f'Duplicate metadata key: {key}')
        rest = (rest or '').strip()
        idx += 1
        if rest in ('|', '|-', '>', '>-'):
            block, idx = _consume_block(lines, idx, 2)
            data[key] = block
        elif rest:
            data[key] = _parse_scalar(rest)
        elif key == 'Categories':
            items = []
            while idx < len(lines):
                nxt = lines[idx]
                if not nxt.strip():
                    idx += 1
                    continue
                if '\t' in nxt:
                    raise ValueError(f'Tab character found on line {idx + 1}')
                if not nxt.startswith('  - '):
                    break
                items.append(nxt[4:].strip())
                idx += 1
            data[key] = items
        elif key == 'Builds':
            builds = []
            while idx < len(lines):
                nxt = lines[idx]
                if not nxt.strip():
                    idx += 1
                    continue
                if '\t' in nxt:
                    raise ValueError(f'Tab character found on line {idx + 1}')
                if not nxt.startswith('  - '):
                    break
                entry = {}
                first = FIELD_RE.fullmatch(nxt[4:])
                if not first:
                    raise ValueError(f'Invalid build entry on line {idx + 1}: {nxt!r}')
                fkey, frest = first.groups()
                frest = (frest or '').strip()
                idx += 1
                if frest in ('|', '|-', '>', '>-'):
                    entry[fkey], idx = _consume_block(lines, idx, 6)
                else:
                    entry[fkey] = _parse_scalar(frest)
                while idx < len(lines):
                    sub = lines[idx]
                    if not sub.strip():
                        idx += 1
                        continue
                    if '\t' in sub:
                        raise ValueError(f'Tab character found on line {idx + 1}')
                    if sub.startswith('  - ') or not sub.startswith('    '):
                        break
                    if sub.startswith('      '):
                        raise ValueError(f'Unexpected indentation on line {idx + 1}')
                    fmatch = FIELD_RE.fullmatch(sub[4:])
                    if not fmatch:
                        raise ValueError(f'Invalid build field on line {idx + 1}: {sub!r}')
                    skey, srest = fmatch.groups()
                    if skey in entry:
                        raise ValueError(f'Duplicate build field: {skey}')
                    srest = (srest or '').strip()
                    idx += 1
                    if srest in ('|', '|-', '>', '>-'):
                        entry[skey], idx = _consume_block(lines, idx, 6)
                    else:
                        entry[skey] = _parse_scalar(srest)
                builds.append(entry)
            data[key] = builds
        else:
            raise ValueError(f'Empty metadata field: {key}')
        order.append(key)
    return data, order


def _safe_output_path(value):
    if not isinstance(value, str) or not value.endswith('.apk'):
        raise ValueError(f'Build output must be an .apk path: {value!r}')
    if value.startswith('/') or '\\' in value:
        raise ValueError(f'Build output must be a relative POSIX path: {value!r}')
    parts = PurePosixPath(value).parts
    if not parts or any(part in ('', '.', '..') for part in parts):
        raise ValueError(f'Unsafe build output path: {value!r}')


def check_metadata(metadata_path=METADATA_PATH, *, manifest_path=MANIFEST_PATH, expected_version=branding.PRODUCT_VERSION):
    metadata_path = Path(metadata_path)
    text = _read_text(metadata_path, 'F-Droid metadata')
    data, order = parse_metadata(text)

    manifest_pkg = ET.parse(manifest_path).getroot().get('package')
    if metadata_path.stem != manifest_pkg:
        raise ValueError(f'Metadata filename {metadata_path.stem!r} does not match manifest package {manifest_pkg!r}')

    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError('Missing required metadata keys: ' + ', '.join(missing))

    positions = [order.index(key) for key in REQUIRED_KEYS]
    if positions != sorted(positions):
        raise ValueError('Metadata keys are not in canonical F-Droid order')

    categories = data['Categories']
    if not isinstance(categories, list) or not categories:
        raise ValueError('Categories must be a non-empty list')
    unknown = [cat for cat in categories if cat not in VALID_CATEGORIES]
    if unknown:
        raise ValueError('Unknown F-Droid categories: ' + ', '.join(unknown))

    if data['License'] != 'GPL-3.0-only':
        raise ValueError(f"Expected License GPL-3.0-only, got {data['License']!r}")

    summary = data['Summary']
    if (not isinstance(summary, str) or not summary or '\n' in summary
            or len(summary) > MAX_SUMMARY_LEN or summary.endswith('.')):
        raise ValueError('Summary must be a single line of at most 80 characters without a trailing period')

    if data['RepoType'] != 'git':
        raise ValueError(f"Expected RepoType git, got {data['RepoType']!r}")
    if data['SourceCode'] != branding.PROJECT_URL:
        raise ValueError(f"SourceCode must equal {branding.PROJECT_URL!r}")
    if data['Repo'] != branding.PROJECT_URL + '.git':
        raise ValueError(f"Repo must equal {branding.PROJECT_URL + '.git'!r}")
    for key in ('WebSite', 'IssueTracker', 'Changelog'):
        val = data[key]
        if not isinstance(val, str) or not val.startswith('https://'):
            raise ValueError(f'{key} must use https://')

    builds = data['Builds']
    if not isinstance(builds, list) or not builds:
        raise ValueError('Builds must be a non-empty list')

    android_release = _load_android_release()
    for idx, entry in enumerate(builds):
        vname = entry.get('versionName')
        vcode = entry.get('versionCode')
        commit = entry.get('commit')
        if not isinstance(vname, str) or not vname:
            raise ValueError(f'Build {idx} missing versionName')
        expected_vname, expected_vcode = android_release.version('v' + vname)
        if vname != expected_vname or type(vcode) is not int or vcode != expected_vcode:
            raise ValueError(f'Build {idx} versionCode {vcode!r} does not match {expected_vcode} for {vname}')
        if commit != 'v' + vname:
            raise ValueError(f'Build {idx} commit {commit!r} must equal v{vname!r}')
        _safe_output_path(entry.get('output'))
        prebuild = str(entry.get('prebuild', ''))
        if 'go mod download' not in prebuild or 'go mod verify' not in prebuild:
            raise ValueError(f'Build {idx} prebuild must download and verify Go modules')
        build_cmd = str(entry.get('build', ''))
        if 'packaging/fdroid/build.sh' not in build_cmd or 'WITHOUT_TOR=1' not in build_cmd:
            raise ValueError(f'Build {idx} must invoke packaging/fdroid/build.sh with WITHOUT_TOR=1')
        lowered = build_cmd.lower()
        for term in FORBIDDEN_BUILD_TERMS:
            if term in lowered:
                raise ValueError(f'Build {idx} command contains forbidden term: {term}')

    last = builds[-1]
    if data['CurrentVersion'] != expected_version or data['CurrentVersion'] != last['versionName']:
        raise ValueError(f"CurrentVersion {data['CurrentVersion']!r} must match {expected_version!r} and last build")
    if type(data['CurrentVersionCode']) is not int or data['CurrentVersionCode'] != last['versionCode']:
        raise ValueError(f"CurrentVersionCode {data['CurrentVersionCode']!r} must match last build versionCode")
    return data


def check_build_script(script_path=BUILD_SCRIPT):
    text = _read_text(script_path, 'F-Droid build script')
    for required in ('WITHOUT_TOR', '-mod=readonly', '-buildvcs=false', '-trimpath'):
        if required not in text:
            raise ValueError(f'F-Droid build script missing required guard or flag: {required}')
    lowered = text.lower()
    for term in FORBIDDEN_BUILD_TERMS:
        if term in lowered:
            raise ValueError(f'F-Droid build script contains forbidden term: {term}')
    return text


def run_fdroid_lint(metadata_path=METADATA_PATH, *, runner=None, fdroid_bin=None):
    metadata_path = Path(metadata_path)
    binary = fdroid_bin or shutil.which('fdroid')
    if not binary:
        raise ValueError('fdroid CLI is unavailable')
    run = runner or subprocess.run
    with tempfile.TemporaryDirectory(prefix='pwb-fdroid-') as temp:
        workspace = Path(temp)
        (workspace / 'metadata').mkdir()
        (workspace / 'config.yml').write_text(
            'repo_url: https://example.invalid/repo\n'
            'repo_name: Local lint check\n'
            'repo_description: Local lint check\n',
            encoding='utf-8',
        )
        # An empty repository knows no categories. These two are named in the main F-Droid repository.
        (workspace / 'config').mkdir()
        (workspace / 'config/categories.yml').write_text(
            'Connectivity: {name: Connectivity}\nInternet: {name: Internet}\n', encoding='utf-8')
        shutil.copyfile(metadata_path, workspace / 'metadata' / metadata_path.name)
        try:
            result = run(
                [binary, 'lint', metadata_path.stem],
                cwd=workspace,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ValueError(f'fdroid lint could not run: {error}') from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or '').strip()
            raise ValueError(f'fdroid lint failed ({result.returncode}): {detail}')
        return (result.stdout or '').strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--run-lint', action='store_true', help='Also run `fdroid lint` in a temporary directory')
    args = parser.parse_args(argv)
    try:
        data = check_metadata()
        check_build_script()
        if args.run_lint:
            run_fdroid_lint()
    except ValueError as error:
        print(f'F-Droid recipe check failed: {error}', file=sys.stderr)
        return 1
    suffix = ' and fdroid lint' if args.run_lint else ''
    print(f"F-Droid recipe ok: {METADATA_PATH.stem} {data['CurrentVersion']} ({data['CurrentVersionCode']}){suffix}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
