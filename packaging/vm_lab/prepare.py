"""Prepare disposable Linux QA inputs from a pinned, unpacked Alpine Virt ISO."""
import argparse
import base64
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import subprocess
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

# Alpine v3.25 aarch64. The optional firewall experiment accepts only these
# extracted files, materialized as regular files under their loader names.
FIREWALL_PINS = {
    'lib/ld-musl-aarch64.so.1': '4723e4caefd84b40d4164d62762360d3e7ab0b968eae16ea4aa6781e6d59141e',
    'lib/libc.musl-aarch64.so.1': '4723e4caefd84b40d4164d62762360d3e7ab0b968eae16ea4aa6781e6d59141e',
    'usr/sbin/nft': 'f146e671cc003693b59d406f2b1a8d314a29f91dea0b90384fc4ca054e5250db',
    'usr/lib/libgmp.so.10': 'f21ee50a87bd04fe5f78c3298ad155f07100b217dae92162533a8fe2f47c5fd9',
    'usr/lib/libjansson.so.4': 'b2175a6e529926259d0b14d8d5da842df58ebdc90080fa495b0f024f024901dc',
    'usr/lib/libmnl.so.0': '5ef247ecc2ceb439fbaa595b163589670db47304f946e0b169473782a30d8687',
    'usr/lib/libncursesw.so.6': '6cf4249b5aadaf217330119a4b7d83c99d65c4fb0c69fbe77d082e136780db17',
    'usr/lib/libnftables.so.1': 'baff3be46416286d9a411b225a2da7cb220989581d8070e0701d1bf0db3e2c07',
    'usr/lib/libnftnl.so.11': 'bd42212a4254e80376120fcdbc60a4baa44506f0ab0b7940f85cf340f47e3810',
    'usr/lib/libreadline.so.8': '1ac28f01d2c02db9c4e10678605ba44ea67618cf3ff3cefb1738aa9a54d2c5e4',
}

TRANSFER_BODY_BYTES = 262144
TRANSFER_CUTOFF_BYTES = 16384
TRANSFER_DEADLINE_MS = 15000
TRANSFER_FULL_SHA256 = 'e51ff5a5321de02e242a706325ed91d0b549e3d8a7c348c8620785fc17af4c50'
TRANSFER_CUTOFF_SHA256 = 'e46a48c883ca02358177b2e5bbe6cec63913b492ca2397790fe9976b8eee1a4f'
TRANSFER_CORRUPT_SHA256 = '9152d01bcafbd7460c67d4992c3703f0e2298cb4dffbcb4382bee03ca8e2e12e'
LIFECYCLE_CYCLES = 3
LIFECYCLE_MARKER_BYTES = 16
LIFECYCLE_STUB_PORT = 19886
AUTH_STUB_PORT = 19887
AUTH_MARKER_BYTES = 16
AUTH_FIXTURE_USERNAME = 'fixture'
AUTH_FIXTURE_ALLOW_PASSWORD = 'synthetic-allow-fixture-00000001'
AUTH_FIXTURE_DENY_PASSWORD = 'synthetic-deny--fixture-00000002'
AUTH_MARKER_BEFORE = b'pwbauthallow0001'
AUTH_MARKER_RESTORE = b'pwbauthrestor002'
DNS_TARGET_IP = '192.0.2.53'
DNS_STUB_PORT = 19888
DNS_PLACEHOLDER_PROXY_PORT = 19889
DNS_EXPECTED_BEFORE_IP = '198.51.100.53'
DNS_WRONG_IP = '198.51.100.99'
DNS_EXPECTED_RESTORE_IP = '198.51.100.54'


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


def firewall_files(root):
    # Read only fixed paths, without following a supplied tree's links or
    # blocking on a FIFO. Never execute these guest binaries on the host.
    flags = os.O_RDONLY | os.O_NOFOLLOW
    files = {}
    with ExitStack() as stack:
        root_fd = os.open(root, flags | os.O_DIRECTORY)
        stack.callback(os.close, root_fd)
        for path, digest in FIREWALL_PINS.items():
            *dirs, name = Path(path).parts
            parent = root_fd
            for part in dirs:
                parent = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
                stack.callback(os.close, parent)
            fd = os.open(name, flags | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 2 * 1024**2:
                    raise ValueError('invalid firewall input')
                files[name] = verified(stream.read(info.st_size + 1), digest)
    files['firewall-lab'] = (HERE / 'firewall-lab').read_bytes()
    return files


def udp_marker(musl):
    return _musl_helper(musl, 'udp-marker')


def _musl_helper(musl, program):
    """Cross-build only. Neither the guest loader nor the probe runs here."""
    with tempfile.TemporaryDirectory(prefix='guest-musl-') as name:
        directory = Path(name)
        libc = 'libc.musl-aarch64.so.1'
        (directory / libc).write_bytes(verified(musl, FIREWALL_PINS['lib/' + libc]))
        for args in (
            ['/usr/bin/clang', '--target=aarch64-linux-musl', '-Os', '-ffreestanding', '-nostdinc',
             '-fno-stack-protector', '-fPIE', '-c', str(HERE / (program + '.c')), '-o', 'guest.o'],
            ['/opt/homebrew/bin/ld.lld', '-pie', '--entry=_start',
             '--dynamic-linker=/run/pwb/ld-musl-aarch64.so.1', '-rpath', '/run/pwb',
             '-o', program, 'guest.o', libc],
        ):
            subprocess.run(args, cwd=directory, check=True, timeout=30, stdin=subprocess.DEVNULL,
                           env={'PATH': '/usr/bin:/bin', 'TMPDIR': name})
        return (directory / program).read_bytes()


def udp_check_files(token: str, password: str) -> dict[str, bytes]:
    """Private guest files for the separate --udp-check experiment only."""
    if any(type(value) is not str or not re.fullmatch('[0-9a-f]{32}', value) for value in (token, password)):
        raise ValueError('invalid_lab_credentials')

    def encode(document):
        return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')

    def socks(name, udp_enabled):
        return encode({'proxies': [{
            'name': name, 'type': 'socks5', 'server': '127.0.0.1', 'port': 19884,
            'username': 'fixture', 'password': password, 'udp': udp_enabled,
        }]})

    tags = []
    while len(tags) < 4:
        candidate = secrets.token_hex(10).encode('ascii')
        if candidate not in tags:
            tags.append(candidate)

    destination = '192.0.2.1/32'
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'external-controller': '127.0.0.1:0', 'secret': token,
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'ipv6': True, 'dns': {'enable': False}, 'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [destination, '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            f'IP-CIDR,{destination},Personal,no-resolve',
            'MATCH,REJECT',
        ],
    }
    return {
        'config.json': encode(config),
        'provider-udp-disabled.json': socks('lab-udp-disabled', False),
        'provider-udp-refuse.json': socks('lab-udp-refuse', True),
        'provider-udp-ok.json': socks('lab-udp-ok', True),
        'auth-good-bin': b'\x01\x07fixture\x20' + password.encode('ascii'),
        'udp-tag-disabled': tags[0],
        'udp-tag-refuse': tags[1],
        'udp-tag-req': tags[2],
        'udp-tag-rsp': tags[3],
        'udp-check-lab': (HERE / 'udp-check-lab').read_bytes(),
    }


def _cross_build_static_aarch64(source_name: str, output_name: str, tmp_prefix: str) -> bytes:
    """Cross-build only. Never execute the guest binary on the host."""
    with tempfile.TemporaryDirectory(prefix=tmp_prefix) as name:
        directory = Path(name)
        obj_name = output_name + '.o'
        for args in (
            ['/usr/bin/clang', '--target=aarch64-linux-musl', '-Os', '-ffreestanding', '-nostdinc',
             '-fno-stack-protector', '-fno-builtin', '-fno-asynchronous-unwind-tables',
             '-c', str(HERE / source_name), '-o', obj_name],
            ['/opt/homebrew/bin/ld.lld', '-static', '--entry=_start',
             '-o', output_name, obj_name],
        ):
            subprocess.run(args, cwd=directory, check=True, timeout=30, stdin=subprocess.DEVNULL,
                           env={'PATH': '/usr/bin:/bin', 'TMPDIR': name})
        return (directory / output_name).read_bytes()


def udp_check_helper():
    """Cross-build only. Never execute the guest binary on the host."""
    return _cross_build_static_aarch64('udp-check-helper.c', 'udp-check-helper', 'guest-udp-check-')


def transfer_payload_bytes(size: int = TRANSFER_BODY_BYTES, *, corrupt_last_byte: bool = False) -> bytes:
    """Return the deterministic guest transfer payload matching transfer-check-helper.c."""
    if type(size) is not int or not (0 <= size <= TRANSFER_BODY_BYTES):
        raise ValueError('invalid transfer payload size')
    state = 0x50574231
    out = bytearray(size)
    for idx in range(size):
        state = (state ^ ((state << 13) & 0xffffffff)) & 0xffffffff
        state = (state ^ (state >> 17)) & 0xffffffff
        state = (state ^ ((state << 5) & 0xffffffff)) & 0xffffffff
        out[idx] = (state >> 24) & 0xff
    if corrupt_last_byte and size > 0:
        out[-1] ^= 0x01
    return bytes(out)


def transfer_check_files(token: str, password: str) -> dict[str, bytes]:
    """Private guest files for the separate --transfer-check experiment only."""
    if any(type(value) is not str or not re.fullmatch('[0-9a-f]{32}', value) for value in (token, password)):
        raise ValueError('invalid_lab_credentials')

    def encode(document):
        return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')

    destination = '192.0.2.1/32'
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'external-controller': '127.0.0.1:0', 'secret': token,
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'ipv6': True, 'dns': {'enable': False}, 'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [destination, '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'NETWORK,UDP,REJECT',
            'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            f'IP-CIDR,{destination},Personal,no-resolve',
            'MATCH,REJECT',
        ],
    }
    provider = {
        'proxies': [{
            'name': 'lab-transfer', 'type': 'http', 'server': '127.0.0.1', 'port': 19885,
            'username': 'fixture', 'password': password, 'tls': False,
        }]
    }
    return {
        'config.json': encode(config),
        'provider-transfer.json': encode(provider),
        'basic': base64.b64encode(('fixture:' + password).encode('ascii')),
        'transfer-expected-sha256': TRANSFER_FULL_SHA256.encode('ascii'),
        'transfer-check-lab': (HERE / 'transfer-check-lab').read_bytes(),
    }


def transfer_check_helper() -> bytes:
    """Cross-build only. Never execute the guest binary on the host."""
    return _cross_build_static_aarch64(
        'transfer-check-helper.c', 'transfer-check-helper', 'guest-transfer-check-',
    )


def lifecycle_check_files(token: str, password: str) -> dict[str, bytes]:
    """Private guest files for the separate --lifecycle-check experiment only."""
    if any(type(value) is not str or not re.fullmatch('[0-9a-f]{32}', value) for value in (token, password)):
        raise ValueError('invalid_lab_credentials')

    def encode(document):
        return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')

    markers = []
    while len(markers) < LIFECYCLE_CYCLES:
        candidate = secrets.token_hex(LIFECYCLE_MARKER_BYTES // 2).encode('ascii')
        if candidate not in markers:
            markers.append(candidate)

    destination = '192.0.2.1/32'
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'external-controller': '127.0.0.1:0', 'secret': token,
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'ipv6': True, 'dns': {'enable': False}, 'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [destination, '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'NETWORK,UDP,REJECT',
            'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            f'IP-CIDR,{destination},Personal,no-resolve',
            'MATCH,REJECT',
        ],
    }
    provider = {
        'proxies': [{
            'name': 'lab-lifecycle', 'type': 'http', 'server': '127.0.0.1',
            'port': LIFECYCLE_STUB_PORT, 'username': 'fixture', 'password': password, 'tls': False,
        }]
    }
    files = {
        'config.json': encode(config),
        'provider-lifecycle.json': encode(provider),
        'basic': base64.b64encode(('fixture:' + password).encode('ascii')),
        'lifecycle-lab': (HERE / 'lifecycle-lab').read_bytes(),
    }
    for idx, marker in enumerate(markers, 1):
        files[f'marker-{idx}'] = marker
    return files


def auth_check_files(token: str) -> dict[str, bytes]:
    """Private guest files for the separate --auth-check experiment only."""
    if type(token) is not str or not re.fullmatch('[0-9a-f]{32}', token):
        raise ValueError('invalid_lab_credentials')

    def encode(document):
        return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')

    def socks(name, credential):
        return encode({'proxies': [{
            'name': name, 'type': 'socks5', 'server': '127.0.0.1',
            'port': AUTH_STUB_PORT, 'username': AUTH_FIXTURE_USERNAME,
            'password': credential, 'udp': False,
        }]})

    def rfc1929_hex(credential):
        prefix = bytes([1, len(AUTH_FIXTURE_USERNAME)]) + AUTH_FIXTURE_USERNAME.encode('ascii') + bytes([len(credential)])
        return (prefix + credential.encode('ascii')).hex().encode('ascii')

    destination = '192.0.2.1/32'
    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'external-controller': '127.0.0.1:0', 'secret': token,
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'ipv6': True, 'dns': {'enable': False}, 'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [destination, '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'NETWORK,UDP,REJECT',
            'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            f'IP-CIDR,{destination},Personal,no-resolve',
            'MATCH,REJECT',
        ],
    }
    return {
        'config.json': encode(config),
        'provider-auth-allow.json': socks('lab-auth-allow', AUTH_FIXTURE_ALLOW_PASSWORD),
        'provider-auth-deny.json': socks('lab-auth-deny', AUTH_FIXTURE_DENY_PASSWORD),
        'auth-allow': rfc1929_hex(AUTH_FIXTURE_ALLOW_PASSWORD),
        'auth-deny': rfc1929_hex(AUTH_FIXTURE_DENY_PASSWORD),
        'marker-before': AUTH_MARKER_BEFORE,
        'marker-restore': AUTH_MARKER_RESTORE,
        'auth-check-lab': (HERE / 'auth-check-lab').read_bytes(),
    }


def dns_check_files(token: str) -> dict[str, bytes]:
    """Private guest files for the separate --dns-check experiment only."""
    if type(token) is not str or not re.fullmatch('[0-9a-f]{32}', token):
        raise ValueError('invalid_lab_credentials')

    def encode(document):
        return (json.dumps(document, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')

    config = {
        'mode': 'rule', 'allow-lan': False, 'bind-address': '127.0.0.1',
        'external-controller': '127.0.0.1:0', 'secret': token,
        'log-level': 'info', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'ipv6': True,
        'dns': {
            'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
            'use-hosts': False, 'use-system-hosts': False,
            'nameserver': [f'udp://127.0.0.1:{DNS_STUB_PORT}'],
        },
        'sniffer': {'enable': False},
        'tun': {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': [f'{DNS_TARGET_IP}/32', '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False,
            'dns-hijack': [f'udp://{DNS_TARGET_IP}:53'],
        },
        'proxy-providers': {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        },
        'proxy-groups': [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}],
        'rules': [
            'NETWORK,UDP,REJECT',
            'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
            'MATCH,REJECT',
        ],
    }
    provider = {
        'proxies': [{
            'name': 'lab-dns', 'type': 'socks5', 'server': '127.0.0.1',
            'port': DNS_PLACEHOLDER_PROXY_PORT, 'udp': False,
        }]
    }
    return {
        'config.json': encode(config),
        'provider-dns.json': encode(provider),
        'dns-check-lab': (HERE / 'dns-check-lab').read_bytes(),
    }


def dns_check_helper() -> bytes:
    """Cross-build only. Never execute the guest binary on the host."""
    return _cross_build_static_aarch64(
        'dns-check-helper.c', 'dns-check-helper', 'guest-dns-check-',
    )


def pool_check_files(token, password, *, live=False):
    if __package__:
        from .pool_plan import plan
    else:
        from pool_plan import plan

    return {
        'config.json': render_lab(token, password)['config.json'],
        'pool-support': (HERE / 'auth-check-lab').read_bytes(),
        'pool-check-lab': (HERE / 'pool-check-lab').read_bytes(),
        **plan(password, live=live),
        **({'pool-observer': (HERE / 'pool-observer').read_bytes()} if live else {}),
    }


def _socks_connect(target):
    frame = bytes((5, 1, 0, 3, len(target))) + target.encode('ascii') + struct.pack('!H', 80)
    return frame.hex().encode('ascii')


def socks_check_files(token, password):
    """Use the application provider as-is. The fixture never forwards a CONNECT."""
    from proxy_workbench.vpn.core import render_provider
    from proxy_workbench.vpn.exits import Source, parse_exit

    config = json.loads(render_lab(token, password)['config.json'])
    server = 'exit.pwb.invalid'
    target = 'before.dns.pwb.invalid'
    exit_ = parse_exit(f'socks5h://fixture:{password}@{server}:19887', source=Source.OWNER_APPROVED)
    config['hosts'] = {server: '127.0.0.1'}
    config['dns'] = {
        'enable': True, 'ipv6': False, 'use-hosts': True, 'use-system-hosts': False,
        'enhanced-mode': 'fake-ip', 'fake-ip-range': '198.19.0.1/16', 'fake-ip-filter': [],
        'nameserver': ['udp://127.0.0.1:19888'], 'default-nameserver': ['127.0.0.1:19888'],
    }
    config['tun']['dns-hijack'] = ['udp://192.0.2.53:53']
    config['tun']['route-address'] = ['192.0.2.53/32', '198.19.0.0/16', '2001:db8::1/128']
    config['rules'] = [
        'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT', 'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
        f'AND,((DOMAIN,{target}),(DST-PORT,80)),Personal', 'MATCH,REJECT',
    ]
    return {
        'config.json': json.dumps(config).encode('ascii'),
        'provider-socks.json': render_provider([exit_]).to_bytes(),
        'socks-name': ('exit-' + exit_.id).encode('ascii'),
        'socks-connect': _socks_connect(target),
        'auth-good': socks_frames(password)['auth-good'],
        'socks-support': (HERE / 'auth-check-lab').read_bytes(),
        'socks-check-lab': (HERE / 'socks-check-lab').read_bytes(),
    }


def _guest_runtime(profile, runtime):
    for key in ('hosts', 'dns', 'tun', 'sniffer', 'external-controller', 'secret', 'log-level',
                'geo-auto-update', 'profile', 'bind-address'):
        if key in profile:
            raise ValueError('guest setting overlaps device profile')
        profile[key] = runtime[key]
    return profile


def policy_check_files(token, password, *, reload=False):
    """Use all device profile fields unchanged, adding guest-only I/O settings."""
    from proxy_workbench.vpn.clients import devices as vpn_devices
    from proxy_workbench.vpn.exits import Source, parse_exit

    files = socks_check_files(token, password)
    runtime = json.loads(files.pop('config.json'))
    files.pop('provider-socks.json')
    server, = runtime['hosts']
    owner = parse_exit(f'socks5h://fixture:{password}@{server}:19887', source=Source.OWNER_APPROVED)
    def profile_for(allowed, denied):
        policy = dict(schema=1, rules=[dict(match=allowed, action='allow'), dict(match=denied, action='block')])
        profile = json.loads(vpn_devices.render_clash(
            [owner], include_credentials=True, confirm=True, destination_policy=policy).to_bytes())
        if profile['rules'] != ['NETWORK,UDP,REJECT', f'DOMAIN,{allowed},Personal',
                                f'DOMAIN,{denied},REJECT', 'MATCH,REJECT']:
            raise ValueError('unexpected device policy')
        return _guest_runtime(profile, runtime)

    first, second = 'before.dns.pwb.invalid', 'down.dns.pwb.invalid'
    original = profile_for(first, second)
    files['config.json'] = json.dumps(original).encode('ascii')
    if reload:
        reverse = profile_for(second, first)
        if dict(reverse, rules=original['rules']) != original:
            raise ValueError('device changed during policy reversal')
        files['reverse.json'] = json.dumps(reverse).encode('ascii')
        files['socks-connect-reverse'] = _socks_connect(second)
    files['policy-check-lab'] = (HERE / 'policy-check-lab').read_bytes()
    return files


def country_check_files(token, password):
    """Two symbolic country labels. Both responders terminate on guest loopback."""
    from proxy_workbench.vpn import country_routes as vpn_country_routes
    from proxy_workbench.vpn.exits import Source, parse_exit

    files = socks_check_files(token, password)
    runtime = json.loads(files.pop('config.json'))
    files.pop('provider-socks.json')
    runtime['hosts'] = {'de.exit.pwb.invalid': '127.0.0.1', 'fr.exit.pwb.invalid': '127.0.0.1'}
    other = secrets.token_hex(16)
    de = parse_exit(f'socks5h://de-user:{password}@de.exit.pwb.invalid:19887', source=Source.OWNER_APPROVED)
    fr = parse_exit(f'socks5h://fr-user:{other}@fr.exit.pwb.invalid:19889', source=Source.OWNER_APPROVED)
    routes = [('before.dns.pwb.invalid', de.id), ('down.dns.pwb.invalid', fr.id)]
    profile = json.loads(vpn_country_routes.render(
        'clash', [fr, de], routes, include_credentials=True, confirm=True).to_bytes())
    expected = [f'DOMAIN,{domain},exit-{identity}' for domain, identity in routes]
    if profile['rules'] != ['NETWORK,UDP,REJECT', *expected, 'MATCH,REJECT'] or 'proxy-groups' in profile:
        raise ValueError('unexpected country policy')
    files['config.json'] = json.dumps(_guest_runtime(profile, runtime)).encode('ascii')
    files['socks-name'] = ('exit-' + de.id).encode('ascii')
    files['socks-name-fr'] = ('exit-' + fr.id).encode('ascii')
    files['socks-connect-fr'] = _socks_connect(routes[1][0])
    for key, login, secret in (('auth-good', b'de-user', password), ('auth-fr', b'fr-user', other)):
        files[key] = (b'\x01\x07' + login + b'\x20' + secret.encode('ascii')).hex().encode('ascii')
    files['policy-check-lab'] = (HERE / 'policy-check-lab').read_bytes()
    files['country-check-lab'] = (HERE / 'country-check-lab').read_bytes()
    return files


def process_check_files(token, password):
    """Two policy exports, the same approved HTTP exit and identical guest clients."""
    from proxy_workbench.vpn.clients import app_routes as vpn_app_routes
    from proxy_workbench.vpn.exits import Source, parse_exit

    runtime = json.loads(render_lab(token, password)['config.json'])
    runtime['hosts'] = {}
    runtime['log-level'] = 'debug'
    owner = parse_exit(f'http://fixture:{password}@127.0.0.1:19881', source=Source.OWNER_APPROVED)
    files = {'process-support': (HERE / 'auth-check-lab').read_bytes(),
             'process-check-lab': (HERE / 'process-check-lab').read_bytes(),
             'exit-name': ('exit-' + owner.id).encode('ascii'),
             'basic': base64.b64encode(('fixture:' + password).encode())}
    for app, filename in (('pwb-alpha', 'config.json'), ('pwb-beta', 'switched.json')):
        raw = vpn_app_routes.render([owner], [app], include_credentials=True, confirm=True).to_bytes()
        if not vpn_app_routes.verify(raw, [owner], [app], include_credentials=True):
            raise ValueError('invalid process profile')
        files[filename] = json.dumps(_guest_runtime(json.loads(raw), runtime)).encode('ascii')
    return files


def service_files(token, password, core):
    """Only these two private profiles can be selected in the guest."""
    source = render_lab(token, password)
    files = {'service-support': (HERE / 'auth-check-lab').read_bytes(),
             'service-lab': (HERE / 'service-lab').read_bytes(),
             'basic': base64.b64encode(('fixture:' + password).encode())}
    revisions = []
    for label, name in (('a', 'config.json'), ('b', 'switched.json')):
        cfg = json.loads(source['config.json'])
        del cfg['proxy-providers']
        cfg['proxies'] = json.loads(source[f'provider-{label}.json'])['proxies']
        cfg['proxy-groups'] = [dict(name='Personal', type='select', proxies=['lab-' + label])]
        files[name] = json.dumps(cfg, sort_keys=True, separators=(',', ':')).encode('ascii')
        revisions.append(hashlib.sha256(files[name]).hexdigest())
    files['profile-revisions'] = ''.join(revisions).encode('ascii')
    protected = {'core': core, **files}
    files['service-pins'] = ''.join(f'{hashlib.sha256(raw).hexdigest()}  {name}\n'
                                    for name, raw in protected.items()).encode('ascii')
    return files


def prepare(boot, archive, parent, *, firewall=None, recovery=None, udp_check=False,
            transfer_check=False, lifecycle_check=False, auth_check=False, dns_check=False, pool_check=False,
            https_check=None, socks_check=False, link_check=None, link_supervisor=None, policy_check=False,
            policy_reload=False, country_check=False, pool_loss=False, process_check=False, service_check=False,
            service_disconnect=False, service_apply=False, service_interactive=False, home_check=None, dot_check=None,
            dot6_check=None):
    if type(udp_check) is not bool:
        raise ValueError('udp_check must be a bool')
    if type(transfer_check) is not bool:
        raise ValueError('transfer_check must be a bool')
    if type(lifecycle_check) is not bool:
        raise ValueError('lifecycle_check must be a bool')
    if type(auth_check) is not bool:
        raise ValueError('auth_check must be a bool')
    if type(dns_check) is not bool:
        raise ValueError('dns_check must be a bool')
    if type(service_interactive) is not bool:
        raise ValueError('service_interactive must be a bool')
    if type(service_apply) is not bool:
        raise ValueError('service_apply must be a bool')
    if type(service_disconnect) is not bool:
        raise ValueError('service_disconnect must be a bool')
    if type(service_check) is not bool:
        raise ValueError('service_check must be a bool')
    if type(process_check) is not bool:
        raise ValueError('process_check must be a bool')
    if type(pool_loss) is not bool:
        raise ValueError('pool_loss must be a bool')
    if type(pool_check) is not bool:
        raise ValueError('pool_check must be a bool')
    if type(country_check) is not bool:
        raise ValueError('country_check must be a bool')
    if type(policy_reload) is not bool:
        raise ValueError('policy_reload must be a bool')
    if type(policy_check) is not bool:
        raise ValueError('policy_check must be a bool')
    if type(socks_check) is not bool:
        raise ValueError('socks_check must be a bool')
    if sum((dot6_check is not None, dot_check is not None, home_check is not None, firewall is not None, recovery is not None,
            link_check is not None, link_supervisor is not None,
            udp_check, transfer_check, policy_check, policy_reload, country_check, pool_loss, process_check, service_check,
            service_disconnect, service_apply, service_interactive,
            lifecycle_check, auth_check, dns_check, pool_check, https_check is not None, socks_check)) > 1:
        raise ValueError(
            'firewall, recovery, link-check, link-supervisor, udp-check, transfer-check, lifecycle-check, auth-check, '
            'dns-check, dot-check, dot6-check, pool-check, https-check, socks-check, policy-check, policy-reload, '
            'country-check, pool-loss, process-check, service-check, service-disconnect, '
            'service-apply, service-interactive and home-check experiments are mutually exclusive'
        )
    kernel, base, modules = [local(boot / n, PINS[n]) for n in ('vmlinuz-virt', 'initramfs-virt', 'modloop-virt')]
    start, size = struct.unpack_from('<II', kernel, 8)
    image = verified(gzip.decompress(kernel[start:start + size]), PINS['Image'])
    pin = json.loads((HERE.parents[1] / 'proxy_workbench/vpn-cores.json').read_text())['targets']['linux-arm64']
    packed = local(archive, pin['archive_sha256'])
    core = verified(gzip.decompress(packed), pin['sha256'])
    if len(packed) != pin['archive_size'] or len(core) != pin['size']:
        raise ValueError('unexpected core size')
    nonce, token = secrets.token_hex(16), secrets.token_hex(16)
    programs = ['init', 'run/pwb/core']
    if auth_check:
        payload = auth_check_files(token)
    elif dns_check:
        payload = dns_check_files(token)
        payload['dns-check-helper'] = dns_check_helper()
        programs.append('run/pwb/dns-check-helper')
    else:
        password = secrets.token_hex(16)
        if service_check or service_disconnect or service_apply or service_interactive:
            payload = service_files(token, password, core)
            if service_interactive:
                payload['service-interactive'] = (HERE / 'service-interactive').read_bytes()
            if service_apply:
                payload['service-apply-lab'] = (HERE / 'service-apply-lab').read_bytes()
                payload['drop-apply'] = b'once'
            if service_disconnect:
                payload['drop-client'] = b'once'
            payload['service-gate'] = _cross_build_static_aarch64('service-gate.c', 'service-gate', 'guest-service-')
            programs.append('run/pwb/service-gate')
        elif process_check:
            payload = process_check_files(token, password)
            client = _cross_build_static_aarch64('process-client.c', 'process-client', 'guest-process-')
            for name in ('pwb-alpha', 'pwb-beta'):
                payload[name] = client
                programs.append('run/pwb/' + name)
        elif socks_check or policy_check or policy_reload or country_check:
            if country_check:
                payload = country_check_files(token, password)
            elif socks_check:
                payload = socks_check_files(token, password)
            else:
                payload = policy_check_files(token, password, reload=policy_reload)
            payload['dns-check-helper'] = dns_check_helper()
            programs.append('run/pwb/dns-check-helper')
        elif dot_check is not None or dot6_check is not None:
            if __package__:
                from . import https_fixture
            else:
                import https_fixture
            iso, nft_root = dot_check if dot6_check is None else dot6_check
            payload = firewall_files(nft_root)
            payload.update(https_fixture.build(iso, dot=True))
            payload.update(https_fixture.dot_documents(password, ipv6=dot6_check is not None))
            token = json.loads(payload['config.json'])['secret']
            payload['dns-check-helper'] = dns_check_helper()
            programs.extend(('run/pwb/ld-musl-aarch64.so.1', 'run/pwb/https-fixture',
                             'run/pwb/nft', 'run/pwb/dns-check-helper'))
        elif https_check is not None:
            if __package__:
                from . import https_fixture
            else:
                import https_fixture
            payload = https_fixture.documents(render_lab(token, password)['config.json'], password)
            payload.update(https_fixture.build(https_check))
            programs.extend(('run/pwb/ld-musl-aarch64.so.1', 'run/pwb/https-fixture'))
        elif pool_check or pool_loss:
            payload = pool_check_files(token, password, live=pool_loss)
            if pool_loss:
                payload['pool-probe'] = _cross_build_static_aarch64('pool-probe.c', 'pool-probe', 'guest-pool-')
                programs.append('run/pwb/pool-probe')
        elif udp_check:
            payload = udp_check_files(token, password)
            payload['udp-check-helper'] = udp_check_helper()
            programs.append('run/pwb/udp-check-helper')
        elif transfer_check:
            payload = transfer_check_files(token, password)
            payload['transfer-check-helper'] = transfer_check_helper()
            programs.append('run/pwb/transfer-check-helper')
        elif lifecycle_check:
            payload = lifecycle_check_files(token, password)
        else:
            payload = render_lab(token, password)
            payload.update(probe_payloads())
            payload.update(socks_frames(password))
            payload['basic'] = base64.b64encode(('fixture:' + password).encode())
            guard_root = recovery if recovery is not None else firewall
            if link_check is not None or link_supervisor is not None:
                guard_root = link_check if link_check is not None else link_supervisor
                payload['link-check-lab'] = (HERE / 'link-check-lab').read_bytes()
                if link_check is not None:
                    payload['link-repair-lab'] = (HERE / 'link-repair-lab').read_bytes()
            if home_check is not None:
                guard_root = home_check
            if guard_root is not None:
                payload.update(firewall_files(guard_root))
                programs.extend(('run/pwb/ld-musl-aarch64.so.1', 'run/pwb/nft'))
                if home_check is not None:
                    payload['home-link'] = _musl_helper(payload['libc.musl-aarch64.so.1'], 'home-link')
                    programs.append('run/pwb/home-link')
                    payload['home-check-lab'] = (HERE / 'home-check-lab').read_bytes()
                    payload['home-support'] = (HERE / 'auth-check-lab').read_bytes()
                    payload['home-recovery'] = (HERE / 'recovery-lab').read_bytes()
                else:
                    payload['udp-marker'] = udp_marker(payload['libc.musl-aarch64.so.1'])
                    programs.append('run/pwb/udp-marker')
                if link_supervisor is not None:
                    payload['link-supervisor'] = (HERE / 'link-supervisor').read_bytes()
                    payload['link-events'] = _musl_helper(payload['libc.musl-aarch64.so.1'], 'link-events')
                    programs.append('run/pwb/link-events')
                    checked = {'core': core, 'config.json': payload['config.json'],
                               'approved.json': payload['provider-a.json']}
                    payload['supervisor-pins'] = b''.join(
                        f'{hashlib.sha256(data).hexdigest()}  {name}\n'.encode() for name, data in checked.items())
                if recovery is not None or link_check is not None or link_supervisor is not None:
                    payload['recovery-lab'] = (HERE / 'recovery-lab').read_bytes()
    payload.update(nonce=nonce.encode(), token=token.encode(), core=core, modloop=modules)
    files = {'run/pwb/' + name: raw for name, raw in payload.items()}
    files['init'] = (HERE / 'guest-init').read_bytes()
    blob = build(base, files, executable=programs)
    folder = Path(tempfile.mkdtemp(prefix='guest-', dir=parent))
    for name, raw in [('Image', image), ('tests.cpio.gz', blob), ('nonce', nonce.encode())]:
        with (folder / name).open('xb') as f:
            f.write(raw)
    return folder


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('boot', 'archive', 'parent'):
        parser.add_argument('--' + name, type=Path, required=True)
    experiments = parser.add_mutually_exclusive_group()
    experiments.add_argument('--firewall', type=Path, metavar='ALPINE_ROOT',
                             help='prepare the separate guest crash test with pinned local nftables tools')
    experiments.add_argument('--link-supervisor', type=Path, metavar='ALPINE_ROOT',
                             help='observe guest rtnetlink events and restart the pinned core on route loss')
    experiments.add_argument('--link-check', type=Path, metavar='ALPINE_ROOT',
                             help='exercise a guest TUN link outage with the core still running')
    experiments.add_argument('--recovery', type=Path, metavar='ALPINE_ROOT',
                             help='prepare the separate guest TUN crash-recovery test with pinned local nftables tools')
    experiments.add_argument('--udp-check', action='store_true',
                             help='prepare the separate guest TUN UDP capability test')
    experiments.add_argument('--transfer-check', action='store_true',
                             help='prepare the separate guest TUN 256 KiB transfer test')
    experiments.add_argument('--lifecycle-check', action='store_true',
                             help='prepare the separate guest TUN repeated start/stop lifecycle test')
    experiments.add_argument('--auth-check', action='store_true',
                             help='prepare the separate guest TUN SOCKS5 exit authorization allow/deny/restore test')
    experiments.add_argument('--dot-check', type=Path, nargs=2, metavar=('ALPINE_ISO', 'ALPINE_ROOT'),
                             help='exercise a personal split TUN with DNS over TLS and observe cleartext fallback')
    experiments.add_argument('--dot6-check', type=Path, nargs=2, metavar=('ALPINE_ISO', 'ALPINE_ROOT'),
                             help='exercise a single IPv6 DNS destination through the guest TUN and a TLS upstream')
    experiments.add_argument('--dns-check', action='store_true',
                             help='prepare the separate guest TUN DNS hijack positive/failure/restore test')
    experiments.add_argument('--pool-check', action='store_true',
                             help='replay synthetic admission expiry and stop in the TUN guest')
    experiments.add_argument('--https-check', type=Path, metavar='ALPINE_ISO',
                             help='check HTTPS exit trust with the pinned local Alpine ISO')
    experiments.add_argument('--socks-check', action='store_true',
                             help='check domain-name SOCKS5h CONNECT over the guest TUN')
    experiments.add_argument('--policy-check', action='store_true',
                             help='exercise exported device destination rules through guest TUN')
    experiments.add_argument('--policy-reload', action='store_true',
                             help='reload a second, reversed device policy on the same core')
    experiments.add_argument('--country-check', action='store_true',
                             help='exercise two independent guest-only exits with exact destination assignments')
    experiments.add_argument('--pool-loss', action='store_true',
                             help='narrow a supervised guest pool only after a real TCP refusal')
    experiments.add_argument('--process-check', action='store_true',
                             help='check Linux process name rules on two persistent TUN clients')
    experiments.add_argument('--service-check', action='store_true',
                             help='exercise the confined guest command gate and core worker')
    experiments.add_argument('--service-disconnect', action='store_true',
                             help='exercise owner SIGKILL, automatic guest shutdown and clean re-admission')
    experiments.add_argument('--service-apply', action='store_true',
                             help='exercise a lost client during apply, a refused revision and re-admission')
    experiments.add_argument('--service-interactive', action='store_true',
                             help='control the guest service with four fixed hvc0 commands')
    experiments.add_argument('--home-check', type=Path, metavar='ALPINE_ROOT',
                             help='exercise a second guest network namespace through the isolated TUN')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    print(prepare(args.boot, args.archive, args.parent, firewall=args.firewall, recovery=args.recovery,
                  udp_check=args.udp_check, transfer_check=args.transfer_check,
                  lifecycle_check=args.lifecycle_check, auth_check=args.auth_check,
                  dns_check=args.dns_check, pool_check=args.pool_check, https_check=args.https_check,
                  socks_check=args.socks_check, link_check=args.link_check, link_supervisor=args.link_supervisor,
                  policy_check=args.policy_check, policy_reload=args.policy_reload, country_check=args.country_check,
                  pool_loss=args.pool_loss, process_check=args.process_check, service_check=args.service_check,
                  service_disconnect=args.service_disconnect, service_apply=args.service_apply,
                  service_interactive=args.service_interactive, home_check=args.home_check,
                  dot_check=args.dot_check, dot6_check=args.dot6_check))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
