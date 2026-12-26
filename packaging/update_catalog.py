"""CI only. Verify a stable release, then sign offline in a separate step."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sign_update
from proxy_workbench.base import branding
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as check


def fetch(directory, tag, commit, names):
    release = origin._api(f'releases/tags/{tag}')
    if release.get('prerelease') is not False or not release.get('published_at'):
        raise origin.VerificationError('incomplete')
    _, digests = origin.release_info(tag, commit)
    inputs = sorted(names | {origin.INDEX})
    directory.mkdir()
    patterns = [arg for name in inputs for arg in ('--pattern', name)]
    origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY,
              '--dir', str(directory), *patterns, timeout=600)
    origin.verify_files(directory, inputs, digests, commit)
    # Pass only verified, locally derived names and GitHub's validated hex digests.
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print('digests=' + json.dumps({name: digests[name] for name in sorted(names)}), file=output)


def sign(directory, names, minimum):
    check._require_release_dir(directory)
    expected = json.loads(os.environ['VERIFIED_DIGESTS'], object_pairs_hook=check._unique)
    if (not isinstance(expected, dict) or expected.keys() != names
            or {p.name for p in directory.iterdir()} != names | {origin.INDEX}):
        raise check.Refusal('incomplete')
    stamps = {}
    for name in sorted(names):
        path = directory / name
        stamps[path] = check._stamp(path)
        if check._artifact_digest(path, stamps[path]) != expected[name]:
            raise check.Refusal('artifact_mismatch')

    output = directory / 'updates.json'
    public = os.environ['UPDATE_PUBLIC_KEY']
    schema = db.SCHEMA_VERSION
    change = os.environ.get('UPDATE_TRANSITION', '')
    fingerprint = os.environ.get('UPDATE_PREVIOUS_SHA256', '')
    document = None
    if change or fingerprint:
        if not change or len(change) > 2048 or len(fingerprint) != 64:
            raise check.Refusal('invalid_publisher_transition')
        document = json.loads(change, object_pairs_hook=check._unique)
        if (not isinstance(document, dict) or not isinstance(document.get('predecessor'), str)
                or hashlib.sha256(bytes.fromhex(document['predecessor'])).hexdigest() != fingerprint):
            raise check.Refusal('invalid_publisher_transition')
    result = sign_update.run(argparse.Namespace(
        release_dir=directory, min_data_schema=minimum, max_data_schema=schema,
        target_data_schema=schema, public_key=public, sign=True, key_stdin=True, output=output), transition=document)
    if not result['ok']:
        raise check.Refusal(result['code'])

    # Independently re-open the file that the next step will upload.
    stamp = check._stamp(output)
    if stamp[2] > check.MAX_MANIFEST:
        raise check.Refusal('invalid_catalog')
    with check._checked_open(output, stamp) as stream:
        payload = json.loads(stream.read().decode('utf-8'), object_pairs_hook=check._unique)
    entries = check._verify_catalog(payload, public, require_newer=False)
    if entries.keys() != names or payload.get('transition') != document:
        raise check.Refusal('incomplete')
    for path, before in stamps.items():
        check._require_unchanged(path, before)
        entry = entries[path.name]
        if (entry.sha256 != expected[path.name] or entry.size != before[2]
                or entry.min_data_schema != minimum or entry.max_data_schema != schema
                or entry.extra['target_data_schema'] != schema):
            raise check.Refusal('artifact_mismatch')
    check._require_unchanged(output, stamp)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('fetch', 'sign'))
    stage = parser.parse_args(argv).stage
    try:
        version = branding.PRODUCT_VERSION
        tag = os.environ['RELEASE_TAG']
        commit = os.environ['GITHUB_SHA']
        minimum = int(os.environ['MIN_DATA_SCHEMA'])
        if (os.environ['GITHUB_REPOSITORY'].casefold() != origin.REPOSITORY.casefold()
                or os.environ['GITHUB_EVENT_NAME'] != 'workflow_dispatch'
                or os.environ['GITHUB_REF'] != 'refs/heads/' + os.environ['DEFAULT_BRANCH']
                or not origin.COMMIT.fullmatch(commit) or not check.VERSION.fullmatch(version)
                or tag != 'v' + version or not 1 <= minimum <= db.SCHEMA_VERSION):
            raise check.Refusal('invalid_target')
        directory = Path(os.environ['RUNNER_TEMP']) / 'desktop-update'
        names = {f'proxy-workbench-{version}-{suffix}' for suffix in check.TARGETS}
        if stage == 'fetch':
            fetch(directory, tag, commit, names)
        else:
            sign(directory, names, minimum)
    except origin.VerificationError as error:
        print(origin.MESSAGES[error.code], file=sys.stderr)
        return 1
    except check.Refusal as error:
        print(f'Update catalog refused ({error})', file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError, RecursionError, desktop.UpdateError):
        print('Invalid catalog inputs or unavailable files', file=sys.stderr)
        return 1
    print(f'{stage} verified for {tag} ({commit})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
