"""Prepare disposable Linux QA inputs from a pinned, unpacked Alpine Virt ISO."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import secrets
import struct
import tempfile

if __package__:
    from .initramfs import build
    from .render import render_lab, wrong_password
else:
    from initramfs import build
    from render import render_lab, wrong_password

HERE = Path(__file__).resolve().parent
PINS = {
    'vmlinuz-virt': '76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a',
    'initramfs-virt': 'ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5',
    'modloop-virt': '6d7a213d43840d95379fc57b8ff9eb23ad054029776cc3f95c9cae10e76aa3e9',
    'Image': '9704c5270982d8e4fabf85a9aa3a0457c130c582be47ec1b8396e784486a779a',
}


def verified(raw, digest):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('input digest mismatch')
    return raw


def local(path, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 64 * 1024**2:
        raise ValueError('expected a local boot file')
    return verified(path.read_bytes(), digest)


def probe_payloads():
    """Fixed guest-only probes. No DNS resolution, keys or QUIC handshake."""
    # One A question for pwb.invalid. TCP DNS includes a two-byte size.
    query = struct.pack('!6H', 0x5057, 0x0100, 1, 0, 0, 0) + b'\x03pwb\x07invalid\0\0\x01\0\x01'
    # Long header with a reserved QUIC version and two synthetic connection IDs.
    header = b'\xc0\x0a\x0a\x0a\x0a\x08pwb-test\x08vm-probe'
    return {'udp_dns': query, 'tcp_dns': struct.pack('!H', len(query)) + query,
            'udp_443': header.ljust(1200, b'\0')}


def socks_frames(password):
    """Exact RFC 1929 frames as hex so the guest shell never stores binary data."""
    prefix = b'\x01\x07fixture\x20'
    return {name: (prefix + value.encode('ascii')).hex().encode('ascii')
            for name, value in [('auth-good', password), ('auth-bad', wrong_password(password))]}


def prepare(boot, archive, parent):
    kernel, base, modules = [local(boot / n, PINS[n]) for n in ('vmlinuz-virt', 'initramfs-virt', 'modloop-virt')]
    start, size = struct.unpack_from('<II', kernel, 8)
    image = verified(gzip.decompress(kernel[start:start + size]), PINS['Image'])
    pin = json.loads((HERE.parents[1] / 'proxy_workbench/vpn-cores.json').read_text())['targets']['linux-arm64']
    packed = local(archive, pin['archive_sha256'])
    core = verified(gzip.decompress(packed), pin['sha256'])
    if len(packed) != pin['archive_size'] or len(core) != pin['size']:
        raise ValueError('unexpected core size')
    nonce, token = secrets.token_hex(16), secrets.token_hex(16)
    password = secrets.token_hex(16)
    payload = render_lab(token, password)
    payload.update(probe_payloads())
    payload.update(socks_frames(password))
    payload['basic'] = base64.b64encode(('fixture:' + password).encode())
    payload.update(nonce=nonce.encode(), token=token.encode(), core=core, modloop=modules)
    files = {'run/pwb/' + name: raw for name, raw in payload.items()}
    files['init'] = (HERE / 'guest-init').read_bytes()
    blob = build(base, files)
    folder = Path(tempfile.mkdtemp(prefix='guest-', dir=parent))
    for name, raw in [('Image', image), ('tests.cpio.gz', blob), ('nonce', nonce.encode())]:
        with (folder / name).open('xb') as f:
            f.write(raw)
    return folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('boot', 'archive', 'parent'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.boot, args.archive, args.parent))
