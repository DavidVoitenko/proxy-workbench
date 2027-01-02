"""CI only. Prepare the spare places: the files of a release in pieces and one signed note about them.

    python packaging/spare_places.py decide --release release.json [--note updates.json]
    python packaging/spare_places.py fetch --tag vX.Y.Z --out release
    python packaging/spare_places.py cut --release release --version X.Y.Z --out files --plan plan.json
    python packaging/spare_places.py confirm --tag vX.Y.Z --plan plan.json
    python packaging/spare_places.py sign --decision decision.json --plan plan.json --commit SHA --fresh fresh.txt --out spare
    python packaging/spare_places.py check --dir spare [--files files]
    python packaging/spare_places.py read --commit SHA

GitHub stays the first place. `decide` reads its newest release and the note that is published now. `cut` keeps every piece
far below the 100 MiB that a branch of GitHub takes. `confirm` compares the plan with the attested SHA256SUMS of the release.
Only `sign` needs the key, reads it from SPARE_SIGNING_KEY and neither prints nor writes it. Nothing here uploads a file.

A version that was taken back stays in the note for good, so a place that is behind cannot bring it back.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.delivery import offline_pack as pack, release_provenance as origin, rollout, spare_note  # noqa: E402
from proxy_workbench.desktop import host as desktop  # noqa: E402

ENDINGS = ('-setup.exe', '-portable.zip', '.dmg', '.AppImage', '.apk')
FRESH, HEAD = 'one/fresh.txt', 'one/head'
SUMS = origin.INDEX
KEY = 'SPARE_SIGNING_KEY'
README = """# Spare places

If GitHub does not open, Proxy Workbench reads `updates.json` from this branch. A person has to switch that on.

The note has a signature of the project. It names the newest version, the versions that were taken back, and the size and
SHA-256 of every file. The files lie in a commit of their own, cut into pieces. `SHA256SUMS` is the same list for people.

To put a file together by hand: `cat NAME.* > NAME`, then compare its SHA-256.

This branch has one commit and is replaced after every release.
"""


class Stop(Exception):
    """The text goes into the log. It never contains a key."""


def _need(valid, text):
    if not valid:
        raise Stop(text)


def names(version):
    """The files that an installed copy or a phone takes for an update, and the installers of the file without internet."""
    return {name for name in origin.asset_names('v' + version) if name.endswith(ENDINGS)}


def _read(path, limit=1 << 20):
    raw = Path(path).read_bytes() if Path(path).is_file() and not Path(path).is_symlink() else b''
    _need(0 < len(raw) <= limit, f'{Path(path).name} is missing or too large')
    return raw


def _json(path):
    return json.loads(_read(path), object_pairs_hook=spare_note._unique)


def _newer(left, right):
    return desktop.compare_versions(left, right) > 0


# What the next note has to say -----------------------------------------------

def decide(release, note, now):
    """`publish`, `withdraw`, `keep` or `wait`, with the version and the versions taken back."""
    tag = release.get('tag_name') if isinstance(release, dict) else None
    _need(rollout._stable(release), 'This is not a published stable release of the project')
    version, gone = tag[1:], list(note.withdrawn) if note else []
    offered = note.version if note else ''

    def answer(action, name, *more):
        return dict(action=action, version=name, withdrawn=(gone + [item for item in more if item not in gone])[-spare_note.MAX_WITHDRAWN:])
    rule = rollout.policy(release)
    if rule and not rule[1]:
        return answer('keep', offered) if version in gone and offered != version else answer('withdraw', '', version)
    if version in gone:                             # The number stays taken back here. The next version brings the repair.
        return answer('keep', offered)
    if rule and rule[1] < 10 and now < rule[2] + rollout.WINDOW:
        return answer('wait', offered)              # A part of the people first. A spare place cannot count them.
    if version == offered:
        return answer('keep', version)
    # Somebody has made an earlier release the latest one: that is how a version is taken back on GitHub.
    return answer('publish', version, *([offered] if offered and _newer(offered, version) else []))


# The files ---------------------------------------------------------------------

def fetch(tag, folder):
    """The files of a published release, each with its attestation."""
    release, digests = _official(tag)
    wanted = sorted(names(tag[1:]) | {SUMS})
    folder.mkdir()
    patterns = [arg for name in wanted for arg in ('--pattern', name)]
    origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY, '--dir', str(folder), *patterns, timeout=1200)
    origin.verify_files(folder, wanted, digests, release)


def _official(tag):
    _need(spare_note._VERSION.fullmatch(tag[1:]) and tag[0] == 'v', 'Give a stable tag vX.Y.Z')
    return origin.release_info(tag)


def _sums(raw):
    found = {}
    for line in raw.decode('ascii').splitlines():
        row = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_][A-Za-z0-9._-]{0,199})', line)
        _need(row and row[2] not in found, 'SHA256SUMS is damaged')
        found[row[2]] = row[1]
    return found


def cut(release, version, out, wanted=None):
    """Write `out/vVERSION/...` and return the rows of the note. A phone takes its file whole."""
    wanted = names(version) if wanted is None else set(wanted)
    sums, rows = _sums(_read(release / SUMS)), {}
    folder = out / f'v{version}'
    folder.mkdir(parents=True)
    for name in sorted(wanted):
        source = release / name
        _need(source.is_file() and not source.is_symlink() and name in sums, f'{name} is missing')
        size = source.stat().st_size
        whole = name.endswith('.apk') or size <= spare_note.PIECE
        _need(size <= (spare_note.WHOLE if whole else spare_note.MAX_FILE), f'{name} is too large for a spare place')
        pieces, digest = [], hashlib.sha256()
        with source.open('rb') as stream:
            while True:
                block = stream.read(size if whole else spare_note.PIECE)
                if not block:
                    break
                digest.update(block)
                pieces.append([len(block), hashlib.sha256(block).hexdigest()])
                (folder / (name if whole else f'{name}.{len(pieces):02d}')).write_bytes(block)
        _need(digest.hexdigest() == sums[name], f'{name} is not the file of the release')
        rows[name] = dict(size=size, sha256=digest.hexdigest(), pieces=pieces)
    (out / 'README.md').write_text(README, encoding='utf-8', newline='\n')
    return dict(version=version, files=rows)


def confirm(tag, plan):
    """The machine with the key asks GitHub itself. It does not take the word of the machine that has cut the files."""
    _, digests = _official(tag)
    _need(plan['version'] == tag[1:] and plan['files'].keys() == names(tag[1:]), 'The plan is for other files')
    for name, row in plan['files'].items():
        _need(digests.get(name) == row['sha256'], f'{name} differs from the release')


# The signature -------------------------------------------------------------------

def _signer():
    import fresh_sign

    try:
        return fresh_sign._load_private_key(os.environ.get(KEY, '')).sign
    except Exception:
        raise Stop(f'{KEY} is not a valid key') from None


def head(note, fresh, sign):
    """The signed beginning of the file without internet. Its installers follow in the order of their names.

    So the 500 MB need no second copy: this line, `fresh.txt` and the installers of the release make the whole file.
    """
    stamp, _ = pack._fresh(fresh)
    allowed = pack.platforms(note.version)
    files = {name: dict(size=item.size, sha256=item.sha256) for name, item in note.files.items() if name in allowed}
    files[pack._FRESH] = dict(size=len(fresh), sha256=hashlib.sha256(fresh).hexdigest())
    # The source on the main branch can already have the number of the next version.
    line, _ = pack._inventory(dict(version=note.version, expires=stamp + pack.signed_list.FRESH, files=files), oldest=note.version)
    return line + sign(pack.DOMAIN + line)


def sign(decision, plan, commit, old, fresh, out, *, now, signer):
    """Write the branch: the note, SHA256SUMS for people and the beginning of the file without internet."""
    action, version = decision['action'], decision['version']
    _need(action in ('publish', 'withdraw', 'keep'), 'There is nothing to sign')
    out.mkdir()
    if action == 'keep':
        _need(old, 'There is no note that could stay')
        note, raw = spare_note.read(old), old
        _need(note.version == version, 'The published note is about another version')
    else:
        files = plan['files'] if action == 'publish' else {}
        _need(action != 'publish' or plan['version'] == version and re.fullmatch('[0-9a-f]{40}', commit or ''),
              'The files of this version were not stored')
        made = now
        if old:
            try:
                prev = spare_note.read(old)
                made = max(made, prev.made + 1)
            except spare_note.Refused:
                pass
        raw = spare_note.write(version=version, made=made, withdrawn=decision['withdrawn'], files=files,
                               places=dict(github_raw=commit) if files else {}, sign=signer)
        # What the programs will do with it. A key that they do not know would show here and not at a person.
        note = spare_note.read(raw)
    (out / spare_note.NAME).write_bytes(raw)
    (out / 'README.md').write_text(README, encoding='utf-8', newline='\n')
    if note.files:
        (out / SUMS).write_bytes(origin.checksum_bytes({name: item.sha256 for name, item in note.files.items()}))
        if fresh:
            (out / 'one').mkdir()
            (out / HEAD).write_bytes(head(note, fresh, signer))
            (out / FRESH).write_bytes(fresh)
    return note


def check(folder, files=None):
    """Read everything as a program does, with the keys that are built into it."""
    note = spare_note.read(_read(folder / spare_note.NAME))
    allowed = {spare_note.NAME, 'README.md', SUMS, HEAD, FRESH} if note.files else {spare_note.NAME, 'README.md'}
    found = {path.relative_to(folder).as_posix() for path in folder.rglob('*') if not path.is_dir() or path.is_symlink()}
    _need(found <= allowed and spare_note.NAME in found, 'Unexpected files in the branch')
    if note.files:
        _need(_sums(_read(folder / SUMS)) == {name: item.sha256 for name, item in note.files.items()}, 'SHA256SUMS differs')
    if HEAD in found:
        raw, fresh = _read(folder / HEAD, 1 << 17), _read(folder / FRESH, 16 << 20)
        pack._signature(pack._keys(None), raw[:-64], raw[-64:])
        row = json.loads(raw[:-64])['files'][pack._FRESH]
        _need((row['size'], row['sha256']) == (len(fresh), hashlib.sha256(fresh).hexdigest()), 'Another list of servers')
    if files is not None and note.files:
        for item in note.files.values():
            digest = hashlib.sha256()
            for piece in item.pieces:
                raw = _read(files / piece.path, spare_note.WHOLE)
                _need((len(raw), hashlib.sha256(raw).hexdigest()) == (piece.size, piece.sha256), f'{piece.path} differs')
                digest.update(raw)
            _need(digest.hexdigest() == item.sha256, f'{item.name} differs')
    return note


def read(commit, base=None):
    """Take the note of this commit and all files from the first spare place, as a program does. Nothing is kept."""
    import httpx
    from proxy_workbench.delivery import fallback_sources

    base = base or fallback_sources.GITHUB_RAW_UPDATES
    with httpx.Client(trust_env=False, timeout=60, headers={'Accept-Encoding': 'identity'}) as client:
        def get(url, limit):
            status = 0
            for wait in (0, 5, 20, 60):
                time.sleep(wait)
                with client.stream('GET', url) as answer:
                    status = answer.status_code
                    if status == 200:
                        _need(answer.headers.get('content-encoding', 'identity').lower() == 'identity', 'Unexpected encoding')
                        raw = bytearray()
                        for chunk in answer.iter_raw():
                            _need(len(raw) + len(chunk) <= limit, 'An answer is too large')
                            raw.extend(chunk)
                        return bytes(raw)
            raise Stop(f'No answer: {status}')
        note = spare_note.read(get(spare_note.folder('github_raw', base, commit) + '/' + spare_note.NAME, spare_note.MAX_NOTE))
        for item in note.files.values():
            digest = hashlib.sha256()
            for piece in item.pieces:
                raw = get(f"{spare_note.folder('github_raw', base, note.places['github_raw'])}/{piece.path}", spare_note.WHOLE)
                _need(hashlib.sha256(raw).hexdigest() == piece.sha256, f'{piece.path} differs')
                digest.update(raw)
            _need(digest.hexdigest() == item.sha256, f'{item.name} differs')
    return note


def _published(path):
    """The note of today. Without a branch there is none. One with a wrong signature needs a person."""
    if path is None or not Path(path).is_file():
        return None
    try:
        return spare_note.read(_read(path))
    except spare_note.Refused:
        raise Stop('The published note has no valid signature. Look at the branch before anything is replaced') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name, options in (('decide', ('release',)), ('fetch', ('tag', 'out')), ('cut', ('release', 'version', 'out', 'plan')),
                          ('confirm', ('tag', 'plan')), ('sign', ('decision', 'out')), ('check', ('dir',)), ('read', ('commit',))):
        sub = commands.add_parser(name, allow_abbrev=False)
        for option in options:
            sub.add_argument('--' + option, required=True, type=str if option in ('tag', 'version', 'commit') else Path)
        for option in dict(decide=('note',), sign=('plan', 'commit', 'note', 'fresh'), check=('files',)).get(name, ()):
            sub.add_argument('--' + option, type=str if option == 'commit' else Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'decide':
            print(json.dumps(decide(_json(args.release), _published(args.note), int(time.time())), sort_keys=True))
        elif args.command == 'fetch':
            fetch(args.tag, args.out)
        elif args.command == 'cut':
            _need(spare_note._VERSION.fullmatch(args.version), 'Give a stable version X.Y.Z')
            args.plan.write_text(json.dumps(cut(args.release, args.version, args.out), sort_keys=True), encoding='utf-8')
        elif args.command == 'confirm':
            confirm(args.tag, _json(args.plan))
        elif args.command == 'sign':
            try:
                note = sign(_json(args.decision), _json(args.plan) if args.plan else None, args.commit,
                            _read(args.note) if args.note and args.note.is_file() else None,
                            _read(args.fresh, 16 << 20) if args.fresh else None, args.out, now=int(time.time()), signer=_signer())
            except BaseException:
                shutil.rmtree(args.out, ignore_errors=True)
                raise
            print(f'Signed: {note.version or "nothing is offered"}, taken back: {", ".join(note.withdrawn) or "none"}')
        else:
            note = check(args.dir, args.files) if args.command == 'check' else read(args.commit)
            print(f'The programs accept it: {note.version or "nothing is offered"}, {len(note.files)} files')
    except (Stop, origin.VerificationError, pack.VpnError, spare_note.Refused) as error:
        print(getattr(error, 'code', None) or error, file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError, TypeError, RecursionError) as error:
        print(f'Unusable input ({type(error).__name__})', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
