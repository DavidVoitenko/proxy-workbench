"""Prepare the signed update pointer read by ``proxy_workbench.update_preflight``.

Maintainer tool. Offline only: it reads one local release artifact, never
downloads, uploads, opens or installs it. Without ``--sign`` it only prints the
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench import desktop
from proxy_workbench import update_preflight as preflight
from proxy_workbench.branding import PROJECT_URL
from proxy_workbench.i18n import utf8_output


#: Release filenames ``update_preflight._target`` accepts, by host.
TARGETS = ('macos-arm64.dmg', 'macos-x86_64.dmg', 'windows-x64-setup.exe')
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
    except preflight.Refusal as exc:
        raise Refusal(str(exc)) from None
    size, digest = before[2], desktop.sha256_file(artifact)
    if not preflight._container(artifact, size):
        raise Refusal('unexpected_container')
    if preflight._stamp(artifact) != before:
        raise Refusal('changed_during_check')
    version = match['version']
    fields = dict(product='proxy-workbench', channel='stable', version=version,
                  url=f'{PROJECT_URL}/releases/download/v{version}/{artifact.name}',
                  size=size, sha256=digest, min_data_schema=min_data_schema,
                  max_data_schema=max_data_schema, target_data_schema=target_data_schema)
    if public_key is not None:
        fields['key_id'] = hashlib.sha256(bytes.fromhex(public_key)).hexdigest()
    desktop.read_manifest(fields)  # the same field validation the preview applies
    return fields, before


def sign(fields, seed_hex, public_key):
    """Return the signed payload. The key must match the independently published public key."""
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
    payload = dict(fields)
    payload['signature'] = base64.b64encode(key.sign(preflight._signed_fields(payload))).decode('ascii')
    return payload


def encode(payload, public_key):
    """Serialize, then re-read the bytes exactly as the preview does before anything is written."""
    raw = (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    if len(raw) > preflight.MAX_MANIFEST:
        raise Refusal('invalid_manifest')
    parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=preflight._unique)
    if parsed != payload or set(parsed) != preflight.FIELDS:
        raise Refusal('invalid_manifest')
    desktop.read_manifest(parsed)
    try:
        preflight._verify_publisher(parsed, public_key)
    except preflight.Refusal as exc:
        raise Refusal(str(exc)) from None
    return raw


def write_new(output, raw):
    """Create ``output`` atomically. Never overwrite and never leave a partial file."""
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise Refusal('output_exists')
    handle, temporary = tempfile.mkstemp(prefix='.update-', suffix='.tmp', dir=output.parent)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, output)  # fails instead of replacing a file created meanwhile
        except FileExistsError:
            raise Refusal('output_exists') from None
    finally:
        os.unlink(temporary)
    if output.read_bytes() != raw:
        output.unlink()
        raise Refusal('output_write_failed')


def read_private_key(from_stdin):
    if from_stdin:
        line = sys.stdin.readline()
        if not line:
            raise Refusal('private_key_required')
        return line.strip()
    try:
        return getpass.getpass(PROMPT, stream=sys.stderr).strip()
    except (EOFError, KeyboardInterrupt):
        raise Refusal('private_key_required') from None


def run(args):
    result = dict(ok=False, signed=False, written=False)
    try:
        fields, stamp = describe(args.artifact, min_data_schema=args.min_data_schema,
                                 max_data_schema=args.max_data_schema,
                                 target_data_schema=args.target_data_schema, public_key=args.public_key)
        result['fields'] = fields
        if args.sign:
            output = args.output.absolute()
            if output == args.artifact.absolute():
                raise Refusal('output_exists')
            if output.exists() or output.is_symlink():
                raise Refusal('output_exists')  # before asking for a secret
            payload = sign(fields, read_private_key(args.key_stdin), args.public_key)
            raw = encode(payload, args.public_key)
            if preflight._stamp(args.artifact) != stamp:
                raise Refusal('changed_during_check')
            write_new(output, raw)
            result.update(signed=True, written=True, fields=payload)
        result.update(ok=True, code='signed' if args.sign else 'dry_run')
    except Refusal as exc:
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
    parser.add_argument('--artifact', required=True, type=Path,
                        help='local release file named proxy-workbench-VERSION-{%s}' % ','.join(TARGETS))
    parser.add_argument('--min-data-schema', required=True, type=int)
    parser.add_argument('--max-data-schema', required=True, type=int)
    parser.add_argument('--target-data-schema', required=True, type=int)
    parser.add_argument('--public-key', help='published Ed25519 public key, 64 hexadecimal digits')
    parser.add_argument('--sign', action='store_true', help='sign and write --output; prompts for the private key')
    parser.add_argument('--output', type=Path, help='new manifest file; an existing file is never replaced')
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
