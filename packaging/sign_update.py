"""Prepare a signed desktop update pointer or a catalog of signed pointers.

Maintainer tool. Offline only: it reads local release artifacts, never
downloads, uploads, opens or installs them. Without ``--sign`` it only prints the
fields it would sign and writes nothing.

    python packaging/sign_update.py --artifact dist/proxy-workbench-3.2.0-macos-arm64.dmg \\
        --min-data-schema 18 --max-data-schema 21 --target-data-schema 21 \\
        --public-key "$PUBLIC_KEY_HEX"
    ... --sign --output dist/update.json            # key typed at a hidden prompt
    ... --sign --output dist/update.json --key-stdin  # key piped on stdin

The private key is never accepted as an argument and never printed.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as preflight
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.base.i18n import utf8_output


#: Release filenames ``update_preflight._target`` accepts, by host.
TARGETS = preflight.TARGETS
ARTIFACT_NAME = re.compile(r'proxy-workbench-(?P<version>[0-9.]+)-(?P<target>%s)'
                           % '|'.join(map(re.escape, TARGETS)))
HEX_KEY = re.compile('[a-fA-F0-9]{64}')
PROMPT = 'Ed25519 private key, 64 hexadecimal digits (input hidden): '


class Refusal(Exception):
    pass


def describe(artifact, *, min_data_schema, max_data_schema, target_data_schema, public_key=None):
    """Unsigned fields for one local artifact, checked as the preview will check them."""
    artifact = Path(artifact)
    match = ARTIFACT_NAME.fullmatch(artifact.name)
    if not match or not preflight.VERSION.fullmatch(match['version']):
        raise Refusal('unsupported_artifact_name')
    for value in (min_data_schema, max_data_schema, target_data_schema):
        if type(value) is not int:
            raise Refusal('invalid_schema_contract')
    if not 1 <= min_data_schema <= target_data_schema <= max_data_schema:
        raise Refusal('invalid_schema_contract')
    if public_key is not None and not HEX_KEY.fullmatch(public_key):
        raise Refusal('trusted_public_key_required')
    try:
        before = preflight._stamp(artifact)
        digest = preflight._artifact_digest(artifact, before)
    except preflight.Refusal as exc:
        raise Refusal(str(exc)) from None
    size = before[2]
    version = match['version']
    fields = dict(product='proxy-workbench', channel='stable', version=version,
                  url=f'{PROJECT_URL}/releases/download/v{version}/{artifact.name}',
                  size=size, sha256=digest, min_data_schema=min_data_schema,
                  max_data_schema=max_data_schema, target_data_schema=target_data_schema)
    if public_key is not None:
        fields['key_id'] = hashlib.sha256(bytes.fromhex(public_key)).hexdigest()
    desktop.read_manifest(fields)  # the same field validation the preview applies
    return fields, before


def signing_key(seed_hex, public_key):
    """The key must match the independently published public key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if not isinstance(seed_hex, str) or not HEX_KEY.fullmatch(seed_hex):
        raise Refusal('invalid_private_key')
    seed = bytearray.fromhex(seed_hex)
    try:
        key = Ed25519PrivateKey.from_private_bytes(bytes(seed))
    finally:
        seed[:] = bytes(len(seed))
    if key.public_key().public_bytes_raw().hex() != public_key.lower():
        raise Refusal('private_key_mismatch')
    return key


def sign(fields, seed_hex, public_key):
    """Return the signed payload."""
    key = signing_key(seed_hex, public_key)

    def signed(values, *, envelope=False):
        message = preflight._signed_fields(values, catalog=envelope)
        return dict(values, signature=base64.b64encode(key.sign(message)).decode('ascii'))

    if 'entries' in fields:
        # Recovery receipts retain just the pointer, without its catalog.
        extra = {'transition': fields['transition']} if 'transition' in fields else {}
        entries = {name: signed({**entry, **extra}) for name, entry in fields['entries'].items()}
        return signed(dict(fields, entries=entries), envelope=True)
    return signed(fields)


def encode(payload, public_key, *, catalog=False):
    """Serialize, then re-read the bytes exactly as the preview does before anything is written."""
    raw = (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    if len(raw) > preflight.MAX_MANIFEST:
        raise Refusal('invalid_manifest')
    parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=preflight._unique)
    if parsed != payload:
        raise Refusal('invalid_manifest')
    try:
        if catalog:
            preflight._verify_catalog(parsed, public_key, require_newer=False)
        else:
            preflight._verify_pointer(parsed, public_key, require_newer=False)
    except preflight.Refusal as exc:
        raise Refusal(str(exc)) from None
    return raw


def _check_destination(output):
    if str(output).startswith(('//', '\\\\')):
        raise Refusal('local_file_required')
    if output.is_symlink() or output.exists():
        raise Refusal('output_exists')


def write_new(output, raw):
    """Create ``output`` atomically. Never overwrite and never leave a partial file."""
    output = Path(output)
    _check_destination(output)
    handle, temporary = tempfile.mkstemp(prefix='.update-', suffix='.tmp', dir=output.parent)
    try:
        with os.fdopen(handle, 'w+b') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(0)
            if stream.read(len(raw) + 1) != raw:
                raise Refusal('output_write_failed')
            written = os.fstat(stream.fileno())
        try:
            os.link(temporary, output)  # fails instead of replacing a file created meanwhile
        except FileExistsError:
            raise Refusal('output_exists') from None
    finally:
        os.unlink(temporary)
    # A different writer may already own the destination. Never remove it.
    current = output.lstat()
    if not os.path.samestat(written, current):
        raise Refusal('output_write_failed')
    with preflight._checked_open(output, preflight._file_stamp(current)) as stream:
        if stream.read(len(raw) + 1) != raw:
            raise Refusal('output_write_failed')


def read_private_key(from_stdin):
    if from_stdin:
        line = sys.stdin.readline(129)
        if len(line) > 128:
            raise Refusal('invalid_private_key')
        if not line:
            raise Refusal('private_key_required')
        return line.strip()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            return getpass.getpass(PROMPT, stream=sys.stderr).strip()
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise Refusal('private_key_required') from None


def _release_artifacts(directory):
    preflight._require_release_dir(directory)
    artifacts = []
    versions = set()
    suffixes = tuple('-' + s for s in TARGETS)
    for path in directory.iterdir():
        if path.name.startswith('proxy-workbench-') and path.name.endswith(suffixes):
            match = ARTIFACT_NAME.fullmatch(path.name)
            if not match or not preflight.VERSION.fullmatch(match['version']):
                raise Refusal('unsupported_artifact_name')
            versions.add(match['version'])
            if len(versions) > 1:
                raise Refusal('mixed_release_versions')
            artifacts.append(path)
    if not artifacts:
        raise Refusal('no_desktop_artifacts')
    return sorted(artifacts)


def run(args, *, transition=None):
    result = dict(ok=False, signed=False, written=False)
    try:
        catalog = args.release_dir is not None
        artifacts = _release_artifacts(args.release_dir) if catalog else [args.artifact]
        entries, stamps = {}, {}
        for path in artifacts:
            entries[path.name], stamps[path] = describe(
                path, min_data_schema=args.min_data_schema, max_data_schema=args.max_data_schema,
                target_data_schema=args.target_data_schema, public_key=args.public_key)
        first = entries[artifacts[0].name]
        if catalog:
            fields = dict(format=preflight.CATALOG, version=first['version'], entries=entries)
            if args.public_key:
                fields['key_id'] = first['key_id']
        else:
            fields = first
        if getattr(args, 'transition', None) is not None:
            _, transition = preflight._read_pointer(args.transition)
            if transition is None:
                raise Refusal('invalid_publisher_transition')
        if transition is not None:
            from cryptography.exceptions import InvalidSignature
            from proxy_workbench.delivery import publisher_transition

            if not args.public_key:
                raise Refusal('invalid_publisher_transition')
            public = bytes.fromhex(args.public_key)
            try:
                new = publisher_transition.verify(transition, public, first['version'], allow_successor=True)
            except (ValueError, InvalidSignature):
                raise Refusal('invalid_publisher_transition') from None
            if new != public:
                raise Refusal('invalid_publisher_transition')
            fields['transition'] = transition
        result['fields'] = fields
        if args.sign:
            output = args.output
            _check_destination(output)  # before asking for a secret
            if any(output.absolute() == path.absolute() for path in artifacts):
                raise Refusal('output_exists')
            payload = sign(fields, read_private_key(args.key_stdin), args.public_key)
            raw = encode(payload, args.public_key, catalog=catalog)
            if catalog and artifacts != _release_artifacts(args.release_dir):
                raise Refusal('changed_during_check')
            for path, stamp in stamps.items():
                preflight._require_unchanged(path, stamp)
            write_new(output, raw)
            result.update(signed=True, written=True, fields=payload)
        result.update(ok=True, code='signed' if args.sign else 'dry_run')
    except (Refusal, preflight.Refusal) as exc:
        result['code'] = str(exc)
    except desktop.UpdateError:
        result['code'] = 'invalid_manifest'
    except ImportError:
        result['code'] = 'signature_check_unavailable'
    except (OSError, ValueError):
        result['code'] = 'file_unavailable'
    return result


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--artifact', type=Path,
                        help='local release file named proxy-workbench-VERSION-{%s}' % ','.join(TARGETS))
    source.add_argument('--release-dir', type=Path, help='build a catalog of all desktop targets in one local release')
    parser.add_argument('--min-data-schema', required=True, type=int)
    parser.add_argument('--max-data-schema', required=True, type=int)
    parser.add_argument('--target-data-schema', required=True, type=int)
    parser.add_argument('--public-key', help='published Ed25519 public key, 64 hexadecimal digits')
    parser.add_argument('--transition', type=Path, help='certificate from rotate_update.py for this version')
    parser.add_argument('--sign', action='store_true', help='sign and write --output; prompts for the private key')
    parser.add_argument('--output', type=Path, help='new pointer or catalog file; existing files are never replaced')
    parser.add_argument('--key-stdin', action='store_true',
                        help='read the private key from the first line of standard input instead of a prompt')
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        # Never echo them: a mistyped option may carry a secret.
        parser.error(f'{len(unknown)} unrecognized argument(s); values not shown')
    if args.sign and (args.output is None or args.public_key is None):
        parser.error('--sign requires --output and --public-key')
    if not args.sign and (args.output is not None or args.key_stdin):
        parser.error('--output and --key-stdin are only used with --sign')
    result = run(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
