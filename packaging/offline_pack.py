"""Preview or sign a pack from a verified release folder and a current signed fresh.txt."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.base import local_files
from proxy_workbench.delivery import delivery_signature, offline_delivery, offline_kit as kit, offline_pack as pack
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery.pipx_update import _require, _sha
from proxy_workbench.unblock.nodes import public_nodes, signed_list
from proxy_workbench.vpn import distribution as dist


def _sums(folder, pin):
    raw = offline_delivery._read_bounded(folder / origin.INDEX, 256 << 10, 'invalid_checksums')
    _require(_sha(raw) == pin, 'checksums_mismatch')
    result = {}
    for line in raw.decode('ascii').splitlines():
        row = re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_][A-Za-z0-9._-]{0,199})', line)
        _require(row and row[2] not in result, 'invalid_checksums')
        result[row[2]] = row[1]
    _require(origin.checksum_bytes(result) == raw, 'invalid_checksums')
    return result


def _plan(folder, version, pin):
    allowed = pack.platforms(version)
    sums = _sums(folder, pin)
    raw = offline_delivery._read_bounded(folder / 'fresh.txt', public_nodes.MAX_BYTES, 'invalid_list')
    stamp, nodes = pack._fresh(raw)
    files = {'fresh.txt': dict(size=len(raw), sha256=_sha(raw))}
    for name in sorted(allowed):
        path = folder / name
        if not os.path.lexists(path):
            continue
        _require(name in sums, 'unlisted_app')
        with dist._read(dist._local(path), private=False) as (stream, info):
            _require(0 < info.st_size <= pack.MAX_APP, 'invalid_app_size')
            suffix = '.zip' if path.suffix == '.apk' else path.suffix.lower()
            offline_delivery._check_app_container(stream, suffix, info.st_size)
            stream.seek(0)
            dist._verify(stream, info.st_size, sums[name], 'app_mismatch')
            files[name] = dict(size=info.st_size, sha256=sums[name])
    document = dict(version=version, expires=stamp + signed_list.FRESH, files=files)
    line, size = pack._inventory(document)
    return dict(document, bytes=size, servers=len(nodes)), line


def _create(folder, report, line, target, public):
    target = local_files.local_path(target)
    _require(not os.path.lexists(target), 'destination_exists')
    signature = delivery_signature.sign_from_stdin(pack.DOMAIN + line, public)
    pack._signature(public, line, signature)
    with ExitStack() as stack:
        parent = target.parent
        fd = stack.enter_context(local_files._directory(parent))
        stage = kit._Stage(parent, kit._folder(parent), fd, stack)
        tmp = parent / ('.pwb-pack-' + os.urandom(16).hex())
        try:
            with stage.write(tmp) as stream:
                _require(stream.write(line + signature) == len(line) + 64, 'storage_error')
                for name in (pack._FRESH, *sorted(report['files'].keys() - {pack._FRESH})):
                    row = report['files'][name]
                    with dist._read(dist._local(folder / name), private=False) as (source, info):
                        _require(info.st_size == row['size'], 'changed_file')
                        dist._verify(source, row['size'], row['sha256'], 'changed_file', stream)
                _require(stream.tell() == report['bytes'], 'changed_file')
            stage.check()
            _require(pack._now() < report['expires'], 'expired_list')
            local_files._publish(fd, tmp if fd is None else tmp.name, target if fd is None else target.name)
        except BaseException:
            stage.cleanup()
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--release', type=Path, required=True, help='installers, SHA256SUMS and fresh.txt')
    parser.add_argument('--version', required=True, help='stable release, without v')
    parser.add_argument('--sums-sha256', required=True, help='independently trusted SHA-256 of SHA256SUMS')
    parser.add_argument('--output', type=Path, help='new .pwpack file. Omit to see the exact size first')
    parser.add_argument('--public-key-file', type=Path, help='trusted publisher public key in hex')
    parser.add_argument('--key-stdin', action='store_true', help='sign with the Ed25519 seed from redirected stdin')
    args = parser.parse_args(argv)
    if bool(args.output) != args.key_stdin:
        parser.error('Use --output and --key-stdin together.')

    def run():
        folder = dist._local(args.release)
        report, line = _plan(folder, args.version, args.sums_sha256)
        if args.output:
            _create(folder, report, line, args.output, pack._publisher(args.public_key_file))
        return dict(report, ok=True, written=bool(args.output))

    return pack.result(run)


if __name__ == '__main__':
    raise SystemExit(main())
