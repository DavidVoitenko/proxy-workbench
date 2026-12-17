"""Save verified GitHub release evidence online or repeat the full check offline."""
from __future__ import annotations

import argparse
from contextlib import chdir
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench import release_provenance as origin
from proxy_workbench import update_preflight as files

MAX_PROOF = 32 * 1024 * 1024
PREDICATE = 'https://slsa.dev/provenance/v1'


class InvalidProof(Exception):
    pass


def inventory(folder, names):
    if (str(folder).startswith(('//', '\\\\')) or folder.is_symlink() or not folder.is_dir()
            or getattr(folder, 'is_junction', lambda: False)()
            or {p.name for p in folder.iterdir()} != names):
        raise origin.VerificationError('local_files')
    return {folder / name: files._stamp(folder / name) for name in sorted(names)}


def digest_assets(stamps):
    digests = {}
    for path, stamp in stamps.items():
        with files._checked_open(path, stamp) as stream:
            digests[path.name] = files._digest(stream, stamp[2])
    if hashlib.sha256(origin.checksum_bytes(digests)).hexdigest() != digests[origin.INDEX]:
        raise origin.VerificationError('mismatch', origin.INDEX)
    return digests


def read_proof(path, pin, expected):
    stamp = files._stamp(path)
    with files._checked_open(path, stamp) as stream:
        raw = stream.read(MAX_PROOF + 1)
    if len(raw) > MAX_PROOF or hashlib.sha256(raw).hexdigest() != pin:
        raise InvalidProof('Proof SHA-256 mismatch or file too large.')
    proof = json.loads(raw, object_pairs_hook=files._unique)
    if (not isinstance(proof, dict) or proof.keys() != expected.keys() | {'root', 'bundles'}
            or any(proof[k] != v for k, v in expected.items())):
        raise InvalidProof('Wrong proof format, release, commit or SHA256SUMS.')
    bundles = proof['bundles']
    if (not isinstance(bundles, dict) or bundles.keys() != expected['digests'].keys()
            or not all(isinstance(s, str) and s.strip() for s in [proof['root'], *bundles.values()])):
        raise InvalidProof('Incomplete trust root or attestation set.')
    return proof, stamp


def download_bundle(path, digest, scratch):
    # gh writes a digest-named JSONL in the current directory. Only change
    # directories for this single-threaded CLI call, never into the downloads.
    with TemporaryDirectory(dir=scratch) as dest, chdir(dest):
        origin.gh('attestation', 'download', str(path), '--repo', origin.REPOSITORY,
                  '--predicate-type', PREDICATE, failure='attestation', name=path.name)
        for separator in ('-', ':'):
            bundle = Path(f'sha256{separator}{digest}.jsonl')
            if bundle.is_file():
                with bundle.open('rb') as stream:
                    raw = stream.read(MAX_PROOF + 1)
                if raw.strip() and len(raw) <= MAX_PROOF:
                    return raw.decode('utf-8')
    raise InvalidProof(f'Missing or oversized attestation for {path.name}.')


def verify(args):
    names = origin.asset_names(args.tag) | {origin.INDEX}
    if not origin.COMMIT.fullmatch(args.commit):
        raise origin.VerificationError('invalid_target')
    folder = args.directory.absolute()
    saving = args.action == 'save'
    stamps = inventory(folder, names)
    if str(args.proof).startswith(('//', '\\\\')) or args.proof.parent.samefile(folder):
        raise InvalidProof('Keep the proof outside the downloads.')
    digests = digest_assets(stamps)
    proof = dict(format='release-attestations-v1', tag=args.tag, commit=args.commit, digests=digests)
    if saving:
        if args.proof.exists() or args.proof.is_symlink():
            raise InvalidProof('Use a new proof file.')
        _, remote = origin.release_info(args.tag, args.commit)
        if remote != digests:
            raise origin.VerificationError('mismatch')
        trusted_root = origin.gh('attestation', 'trusted-root')
        if not trusted_root.strip() or len(trusted_root) > MAX_PROOF:
            raise InvalidProof('Missing or oversized trust root.')
        proof.update(root=trusted_root.decode('utf-8'), bundles={})
    else:
        proof, proof_stamp = read_proof(args.proof, args.proof_sha256, proof)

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
                    raise InvalidProof('Proof too large.')
            bundle.write_bytes(proof['bundles'][path.name].encode('utf-8'))
            origin.gh('attestation', 'verify', str(path), '--repo', origin.REPOSITORY,
                      '--signer-workflow', origin.WORKFLOW, '--source-digest', args.commit,
                      '--source-ref', f'refs/tags/{args.tag}', '--predicate-type', PREDICATE,
                      '--bundle', str(bundle), '--custom-trusted-root', str(root),
                      failure='attestation', name=path.name)

    if saving:
        # Metadata, including the uploader and tag mapping, may have changed.
        if origin.release_info(args.tag, args.commit)[1] != digests:
            raise origin.VerificationError('changed')
    else:
        files._require_unchanged(args.proof, proof_stamp)
    if inventory(folder, names) != stamps:
        raise origin.VerificationError('changed')
    if saving:
        raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_PROOF:
            raise InvalidProof('Proof too large.')
        with args.proof.open('xb') as stream:
            stream.write(raw)
        print('Proof SHA-256', hashlib.sha256(raw).hexdigest())
    print(f'{len(names)} files verified for {args.tag} ({args.commit})')
    print('Publisher and file safety unchecked. Offline checks cannot detect later uploads.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    for action, description in [('save', 'Online, create a new proof'), ('check', 'Offline, verify a saved proof')]:
        command = actions.add_parser(action, help=description, allow_abbrev=False)
        command.add_argument('tag', metavar='vVERSION')
        command.add_argument('directory', type=Path, help='all attested release files including SHA256SUMS')
        command.add_argument('--commit', required=True, type=str.lower, help='independently reviewed commit')
        command.add_argument('--proof', required=True, type=Path)
        if action == 'check':
            command.add_argument('--proof-sha256', required=True, type=str.lower,
                                 help='independently retained hash printed by save')
    args = parser.parse_args(argv)
    if args.action == 'check' and not re.fullmatch('[a-f0-9]{64}', args.proof_sha256):
        parser.error('Supply a 64-digit SHA-256.')
    try:
        verify(args)
    except origin.VerificationError as error:
        print(origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    except InvalidProof as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError, files.Refusal):
        print('File unavailable, malformed or changed during verification.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
