# SPDX-License-Identifier: GPL-3.0-only
"""Check the recipe for F-Droid, the source tree that it builds and the package that comes out.

    check_recipe.py                               the recipe, the build script and the files of this tree
    check_recipe.py --run-lint                    also `fdroid lint` in a temporary folder
    check_recipe.py --for-commit SHA              the recipe as F-Droid wants it, with the full commit instead of the tag
    check_recipe.py --engine                      no Go library brings a compiled part into the engine (needs Go)
    check_recipe.py --apk FILE --aapt2 PROGRAM --tag vX.Y.Z     what is inside the finished package
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
FDROID_DIR = Path(__file__).resolve().parent
METADATA_PATH = FDROID_DIR / 'metadata' / 'org.proxyworkbench.vpn.yml'
BUILD_SCRIPT = FDROID_DIR / 'build.sh'
ANDROID = ROOT / 'native' / 'android-vpn'
MANIFEST_PATH = ANDROID / 'AndroidManifest.xml'
RELEASE_PY = ANDROID / 'release' / 'release.py'

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from proxy_workbench.base import branding  # noqa: E402

MAX_RECIPE_BYTES = 64 << 10
#: The exact categories and markings of f-droid.org that fit this app. The wide ones, such as Internet, are being given up there.
VALID_CATEGORIES = frozenset({'VPN & Proxy', 'DNS & Hosts', 'Firewall'})
VALID_MARKS = frozenset({'Ads', 'KnownVuln', 'NonFreeAdd', 'NonFreeAssets', 'NonFreeDep', 'NonFreeNet', 'TetheredNet', 'Tracking'})
#: In the order of F-Droid. Its `rewritemeta` writes them so.
REQUIRED_KEYS = (
    'AntiFeatures', 'Categories', 'License', 'AuthorName', 'AuthorEmail', 'WebSite', 'SourceCode', 'IssueTracker', 'Changelog',
    'AutoName', 'RepoType', 'Repo', 'Builds', 'AutoUpdateMode', 'UpdateCheckMode', 'UpdateCheckData', 'CurrentVersion',
    'CurrentVersionCode',
)
FORBIDDEN_BUILD_TERMS = ('curl', 'wget', 'dl.google.com', 'libtor.so', 'com.google.android.gms', 'firebase', 'apksig')
KEY_RE = re.compile(r'([A-Za-z][\w-]*):(?: (.*)| *)')
#: Files that the scanner of F-Droid refuses in a source tree, whatever is inside.
PREBUILT_NAME = re.compile(r'\.(?:a|aar|apk|class|dex|gz|tgz|zip|jar|wasm|so(?:\..+)?)$')
LOCKS = {'Cargo.toml': ('Cargo.lock',), 'pubspec.yaml': ('pubspec.lock',),
         'package.json': ('package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'bun.lock')}
#: How a compiled or packed file begins.
COMPILED = {b'\x7fELF': 'ELF', b'MZ': 'Windows', b'\x00asm': 'WebAssembly', b'\xcf\xfa\xed\xfe': 'Mach-O', b'\xca\xfe\xba\xbe': 'Java or Mach-O',
            b'!<arch>': 'static library', b'dex\n': 'DEX', b'PK\x03\x04': 'ZIP', b'\x1f\x8b': 'gzip', b'\xfd7zXZ': 'xz',
            b'\x28\xb5\x2f\xfd': 'Zstandard', b'BZh': 'bzip2', b'7z\xbc\xaf': '7-Zip'}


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


# ---- The recipe ------------------------------------------------------------------------------------------------------

def parse_metadata(text):
    """The small part of YAML that F-Droid itself writes: mappings, lists and plain texts that may go on in the next line."""
    if '\r' in text:
        raise ValueError('Metadata must use LF line endings')
    rows = []
    for number, line in enumerate(text.split('\n'), 1):
        if '\t' in line:
            raise ValueError(f'Tab character found on line {number}')
        if line.strip() and not line.lstrip().startswith('#'):
            rows.append((number, len(line) - len(line.lstrip(' ')), line.strip()))
    at = 0

    def scalar(first, deeper):
        nonlocal at
        words = [first] if first else []
        while at < len(rows) and rows[at][1] > deeper:
            words.append(rows[at][2])
            at += 1
        value = ' '.join(words)
        return int(value) if value.isdigit() else value

    def value(rest, indent):
        if rest:
            return scalar(rest, indent)
        if at == len(rows) or rows[at][1] <= indent:
            raise ValueError(f'Empty metadata field on line {rows[at - 1][0]}')
        _, deeper, word = rows[at]
        if word.startswith('- '):
            return sequence(deeper)
        return mapping(deeper) if KEY_RE.fullmatch(word) else scalar('', indent)

    def mapping(indent):
        nonlocal at
        found = {}
        while at < len(rows) and rows[at][1] == indent and not rows[at][2].startswith('- '):
            number, _, word = rows[at]
            match = KEY_RE.fullmatch(word)
            if not match:
                raise ValueError(f'Invalid metadata line {number}: {word!r}')
            if match[1] in found:
                raise ValueError(f'Duplicate metadata key: {match[1]}')
            at += 1
            found[match[1]] = value((match[2] or '').strip(), indent)
        return found

    def sequence(indent):
        nonlocal at
        found = []
        while at < len(rows) and rows[at][1] == indent and rows[at][2].startswith('- '):
            number, _, word = rows[at]
            word = word[2:]
            if indent == 2 and re.match(r'versionName: ', word):    # the only list of mappings is that of the builds
                rows[at] = (number, indent + 2, word)
                found.append(mapping(indent + 2))
            else:
                at += 1
                found.append(scalar(word, indent))
        return found

    data = mapping(0)
    if at < len(rows):
        raise ValueError(f'Unexpected indentation on line {rows[at][0]}')
    return data, list(data)


def _safe_output_path(value):
    if not isinstance(value, str) or not value.endswith('.apk'):
        raise ValueError(f'Build output must be an .apk path: {value!r}')
    if value.startswith('/') or '\\' in value:
        raise ValueError(f'Build output must be a relative POSIX path: {value!r}')
    parts = PurePosixPath(value).parts
    if not parts or any(part in ('', '.', '..') for part in parts):
        raise ValueError(f'Unsafe build output path: {value!r}')


def _commands(entry, field):
    found = entry.get(field, [])
    return found if isinstance(found, list) else [found]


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
    if doubled := {'Summary', 'Description', 'Name'} & set(data):
        raise ValueError(f'F-Droid takes {", ".join(sorted(doubled))} from the fastlane folder in 24 languages. Leave it out of the recipe')

    positions = [order.index(key) for key in REQUIRED_KEYS]
    if positions != sorted(positions):
        raise ValueError('Metadata keys are not in canonical F-Droid order')

    marks = data['AntiFeatures']
    if not isinstance(marks, dict) or not marks:
        raise ValueError('AntiFeatures must name each marking with its reason')
    for name, reason in marks.items():
        if name not in VALID_MARKS:
            raise ValueError(f'Unknown F-Droid marking: {name}')
        if not isinstance(reason, dict) or not str(reason.get('en-US', '')).strip():
            raise ValueError(f'The marking {name} needs a reason in en-US')

    categories = data['Categories']
    if not isinstance(categories, list) or not categories:
        raise ValueError('Categories must be a non-empty list')
    unknown = [cat for cat in categories if cat not in VALID_CATEGORIES]
    if unknown:
        raise ValueError('Unknown F-Droid categories: ' + ', '.join(unknown))

    if data['License'] != 'GPL-3.0-only':
        raise ValueError(f"Expected License GPL-3.0-only, got {data['License']!r}")
    if data['AuthorEmail'] != branding.MAIL_ADDRESS:
        raise ValueError(f'AuthorEmail must be the public address {branding.MAIL_ADDRESS}')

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
    if not isinstance(builds, list) or not builds or not all(isinstance(entry, dict) for entry in builds):
        raise ValueError('Builds must be a non-empty list')
    for idx, entry in enumerate(builds):
        _check_build(idx, entry)

    last = builds[-1]
    if data['CurrentVersion'] != expected_version or data['CurrentVersion'] != last['versionName']:
        raise ValueError(f"CurrentVersion {data['CurrentVersion']!r} must match {expected_version!r} and last build")
    if type(data['CurrentVersionCode']) is not int or data['CurrentVersionCode'] != last['versionCode']:
        raise ValueError(f"CurrentVersionCode {data['CurrentVersionCode']!r} must match last build versionCode")
    _check_updates(data, text)
    return data


def _check_build(idx, entry):
    vname, vcode, commit = (entry.get(key) for key in ('versionName', 'versionCode', 'commit'))
    if not isinstance(vname, str) or not vname:
        raise ValueError(f'Build {idx} missing versionName')
    expected_vname, expected_vcode = _load_android_release().version('v' + vname)
    if vname != expected_vname or type(vcode) is not int or vcode != expected_vcode:
        raise ValueError(f'Build {idx} versionCode {vcode!r} does not match {expected_vcode} for {vname}')
    if commit != 'v' + vname and not re.fullmatch('[0-9a-f]{40}', str(commit)):
        raise ValueError(f'Build {idx} commit {commit!r} must be v{vname} or a full commit')
    _safe_output_path(entry.get('output'))

    # F-Droid looks for the texts in 24 languages and the pictures below the folder of the build.
    texts = ROOT / str(entry.get('subdir', '')) / 'fastlane/metadata/android'
    if not (texts / 'en-US/full_description.txt').is_file():
        raise ValueError(f'Build {idx}: no fastlane texts below subdir')

    go = re.search(r'(?m)^go (\S+)$', _read_text(ANDROID / 'engine/go.mod', 'go.mod'))[1]
    if _commands(entry, 'srclibs') != [f'go@go{go}']:
        raise ValueError(f'Build {idx} must compile Go {go} of engine/go.mod: srclibs go@go{go}')
    tools = re.search(r'build-tools/([\d.]+)"', _read_text(BUILD_SCRIPT, 'F-Droid build script'))
    if not tools or f'"build-tools;{tools[1]}"' not in ' '.join(_commands(entry, 'prebuild')):
        raise ValueError(f'Build {idx} must install the build-tools that build.sh uses')

    steps = _commands(entry, 'build')
    if 'mod download' not in ' '.join(steps) or 'mod verify' not in ' '.join(steps):
        raise ValueError(f'Build {idx} must download and verify Go modules')
    if not any('fdroid/build.sh' in step and 'WITHOUT_TOR=1' in step for step in steps):
        raise ValueError(f'Build {idx} must invoke packaging/fdroid/build.sh with WITHOUT_TOR=1')
    if 'build.sh v$$VERSION$$' not in ' '.join(steps):
        raise ValueError(f'Build {idx} must take its version from $$VERSION$$: F-Droid copies the entry for the next release')
    lowered = ' '.join((*steps, *_commands(entry, 'prebuild'), *_commands(entry, 'sudo'))).lower()
    for term in FORBIDDEN_BUILD_TERMS:
        if term in lowered:
            raise ValueError(f'Build {idx} command contains forbidden term: {term}')


def _check_updates(data, text):
    """F-Droid reads the next version out of this very file in the newest tag. The manifest of the source has none."""
    if data['AutoUpdateMode'] != 'Version' or not re.fullmatch(r'Tags \^v\S+\$', str(data['UpdateCheckMode'])):
        raise ValueError('F-Droid must follow the tags of the releases')
    fields = str(data['UpdateCheckData']).split('|')
    if len(fields) != 4 or fields[0] != METADATA_PATH.relative_to(ROOT).as_posix() or fields[2] != '.':
        raise ValueError('UpdateCheckData must read this recipe')
    code, name = (re.search(pattern, text) for pattern in (fields[1], fields[3]))
    if not code or not name or (int(code[1]), name[1]) != (data['CurrentVersionCode'], data['CurrentVersion']):
        raise ValueError('UpdateCheckData does not find the version of this recipe')


def submission(commit, metadata_path=METADATA_PATH):
    """The recipe for fdroiddata: the last build with the full commit, because a tag can be moved."""
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Expected the full commit, 40 digits')
    data = check_metadata(metadata_path)
    text = _read_text(metadata_path, 'F-Droid metadata')
    old = f"    commit: {data['Builds'][-1]['commit']}\n"
    head, _, tail = text.rpartition(old)
    if not head:
        raise ValueError('No commit in the last build')
    return f'{head}    commit: {commit}\n{tail}'


# ---- The source ------------------------------------------------------------------------------------------------------

def tree_findings(names, removed):
    """What the scanner of F-Droid would refuse in the tree after the recipe has removed its folders."""
    names = [name for name in names if not any(name == gone or name.startswith(gone + '/') for gone in removed)]
    known = set(names)
    found = []
    for name in names:
        path = PurePosixPath(name)
        if PREBUILT_NAME.search(path.name):
            found.append(f'{name}: compiled or packed')
        elif path.name in LOCKS and not any((folder / lock).as_posix() in known for folder in path.parents for lock in LOCKS[path.name]):
            found.append(f'{name}: no lock file')
    return found


def check_tree(data, *, root=ROOT):
    listed = subprocess.run(['git', '-C', str(root), 'ls-files', '-z'], capture_output=True, check=False)
    if listed.returncode != 0:
        raise ValueError('The files of the source tree are known only in a git checkout')
    names = [name for name in listed.stdout.decode('utf-8').split('\0') if name]
    for idx, entry in enumerate(data['Builds'][-1:]):
        removed = _commands(entry, 'rm')
        # `fdroid build` stops at a path that is not there.
        if gone := [path for path in removed if not any(name == path or name.startswith(path + '/') for name in names)]:
            raise ValueError('The recipe removes what the tree does not have: ' + ', '.join(gone))
        if found := tree_findings(names, removed):
            raise ValueError('The scanner of F-Droid would stop at these files. Add their folder to rm if the app does not need it:\n  '
                             + '\n  '.join(found))
    return names


def check_build_script(script_path=BUILD_SCRIPT):
    text = _read_text(script_path, 'F-Droid build script')
    for required in ('WITHOUT_TOR', '-mod=readonly', '-buildvcs=false', '-trimpath', 'release.py" store', "'s/^  tags=//p' ../build.sh"):
        if required not in text:
            raise ValueError(f'F-Droid build script missing required guard or flag: {required}')
    lowered = text.lower()
    for term in FORBIDDEN_BUILD_TERMS:
        if term in lowered:
            raise ValueError(f'F-Droid build script contains forbidden term: {term}')
    return text


def engine_tags():
    """The build tags of the engine, one line for every package of the app."""
    found = re.findall(r'(?m)^  tags=(\S+)$', _read_text(ANDROID / 'build.sh', 'build script of the app'))
    if len(found) != 1:
        raise ValueError('native/android-vpn/build.sh no longer names the tags once')
    return found[0]


def engine_parts(*, runner=subprocess.run):
    """Every file that Go puts into the engine beside the code. A compiled one ends the check: F-Droid builds everything itself."""
    result = runner(['go', 'list', '-mod=readonly', '-deps', '-tags', engine_tags(), '-json=ImportPath,Dir,EmbedFiles,SysoFiles', '.'],
                    cwd=ANDROID / 'engine', env={**os.environ, 'GOOS': 'android', 'GOARCH': 'arm64', 'CGO_ENABLED': '0'},
                    capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ValueError(f'go list failed: {(result.stderr or "").strip()}')
    decoder, text, rows, wrong = json.JSONDecoder(), result.stdout.strip(), [], []
    while text:
        package, end = decoder.raw_decode(text)
        text = text[end:].lstrip()
        wrong += [f"{package['ImportPath']}: {name} (object file)" for name in package.get('SysoFiles') or ()]
        for name in package.get('EmbedFiles') or ():
            path = Path(package['Dir'], name)
            with path.open('rb') as stream:
                head = stream.read(8)
            kind = next((kind for start, kind in COMPILED.items() if head.startswith(start)), 'data')
            rows.append((package['ImportPath'], name, path.stat().st_size, kind))
            # The names behind "Block ads and trackers": the recipe deletes our file and packs the list again from its source.
            if kind != 'data' and (package['ImportPath'], name) != ('workbench.local/personal-vpn', 'ads.gz'):
                wrong.append(f"{package['ImportPath']}: {name} ({kind})")
    if wrong:
        raise ValueError('Compiled or packed parts in the engine:\n  ' + '\n  '.join(wrong))
    return rows


# ---- The package -----------------------------------------------------------------------------------------------------

def check_apk(apk, aapt2, tag, *, runner=subprocess.run):
    """Exactly the files of a release without Tor, and nothing with which the app could install a file."""
    release = _load_android_release()
    name, code = release.version(tag)
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
    expected = release.contents('arm64', tor=False)
    if len(names) != len(set(names)) or set(names) != expected:
        raise ValueError('Unexpected files in the package: ' + ', '.join(sorted(set(names) ^ expected) or ['a doubled name']))

    def dump(*what):
        return runner([str(aapt2), 'dump', *what[:1], str(apk), *what[1:]], capture_output=True, text=True, check=True).stdout

    if f"package: name='{release.PACKAGE}' versionCode='{code}' versionName='{name}'" not in dump('badging'):
        raise ValueError(f'The package is not {name} ({code})')
    tree = dump('xmltree', '--file', 'AndroidManifest.xml')
    if 'android.permission.BIND_VPN_SERVICE' not in tree:
        raise ValueError('The manifest of the package is not that of the app')
    for word in (*sorted(release.SELF_UPDATE), 'android:testOnly', 'android:debuggable'):
        if word in tree:
            raise ValueError(f'The package for F-Droid must not have {word}')
    return len(names)


# ---- The tools of F-Droid --------------------------------------------------------------------------------------------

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
        # An empty repository knows no categories and no markings. These are named in the main F-Droid repository.
        (workspace / 'config').mkdir()
        for name, words in (('categories', VALID_CATEGORIES), ('antiFeatures', VALID_MARKS)):
            (workspace / 'config' / f'{name}.yml').write_text(
                ''.join(f'{word}: {{name: {word}}}\n' for word in sorted(words)), encoding='utf-8')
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
            detail = '\n'.join(filter(None, (result.stdout, result.stderr))).strip()
            raise ValueError(f'fdroid lint failed ({result.returncode}): {detail}')
        return (result.stdout or '').strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run-lint', action='store_true')
    parser.add_argument('--for-commit', metavar='SHA')
    parser.add_argument('--engine', action='store_true')
    parser.add_argument('--apk', type=Path)
    parser.add_argument('--aapt2')
    parser.add_argument('--tag')
    args = parser.parse_args(argv)
    if args.apk and not (args.aapt2 and args.tag):
        parser.error('--apk needs --aapt2 and --tag')
    try:
        if args.for_commit:
            print(submission(args.for_commit), end='')
            return 0
        if args.apk:
            print(f'F-Droid package ok: {check_apk(args.apk, args.aapt2, args.tag)} files, {args.tag}, cannot install anything')
            return 0
        if args.engine:
            for package, name, size, kind in engine_parts():
                print(f'{size:>9}  {kind:<5} {package}: {name}')
            print('Engine ok: no Go library brings a compiled part')
            return 0
        data = check_metadata()
        check_build_script()
        check_tree(data)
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
