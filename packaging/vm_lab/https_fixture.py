"""Cross-build a private fixture from the same verified Alpine ISO. No host listener."""
import base64
from datetime import datetime, timezone
import hashlib
from ipaddress import ip_address
import json
from pathlib import Path
import subprocess
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

HERE = Path(__file__).resolve().parent
ISO_SHA = 'cf1d3e11b10a910f56c09f5c72209f895ad568cc1bf05518958c3d1675bd4ebd'
LIBS = (
    ('musl-1.2.6-r7', 'lib/ld-musl-aarch64.so.1', '4723e4caefd84b40d4164d62762360d3e7ab0b968eae16ea4aa6781e6d59141e'),
    ('libssl3-3.5.10-r0', 'usr/lib/libssl.so.3', '57dd4c130e3b490ecb8c282beda1e45acc1ad07e7fa831a0823dc7a4f2b546a6'),
    ('libcrypto3-3.5.10-r0', 'usr/lib/libcrypto.so.3', 'a18d32e9fd18f1c557a4537773f23e06e7e8c1a3abd8ef58148a10810b72b7f0'),
)


def certificates():
    # Keep both CA keys in memory. Change only the issuer of the server identity.
    leaf = ec.generate_private_key(ec.SECP256R1())
    pem = serialization.Encoding.PEM
    files = {'leaf.key': leaf.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())}
    for stage in ('valid', 'foreign'):
        key = ec.generate_private_key(ec.SECP256R1())
        issuer = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Disposable ' + stage)])
        base = (x509.CertificateBuilder().issuer_name(issuer)
                .not_valid_before(datetime(1970, 1, 1, tzinfo=timezone.utc))
                .not_valid_after(datetime(2100, 1, 1, tzinfo=timezone.utc)))
        if stage == 'valid':
            root = (base.subject_name(issuer).serial_number(1).public_key(key.public_key())
                    .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                    .sign(key, hashes.SHA256()))
            files['test-ca.pem'] = root.public_bytes(pem)
        server = (base.subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'fixture.invalid')]))
                  .serial_number(2).public_key(leaf.public_key())
                  .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                  .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address('127.0.0.1'))]), critical=False)
                  .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                  .sign(key, hashes.SHA256()))
        files[stage + '.pem'] = server.public_bytes(pem)
    return files


def build(iso, *, dot=False):
    if iso.is_symlink() or not iso.is_file() or iso.stat().st_size != 106985472:
        raise ValueError('invalid guest ISO')
    raw = iso.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ISO_SHA:
        raise ValueError('unexpected guest ISO digest')
    files = {}
    for package, path, digest in LIBS:
        apk = subprocess.run(['/usr/bin/bsdtar', '-xOf', str(iso), 'apks/aarch64/' + package + '.apk'],
                             check=True, stdout=subprocess.PIPE, timeout=30).stdout
        content = subprocess.run(['/usr/bin/bsdtar', '-xOf', '-', path], input=apk,
                                 check=True, stdout=subprocess.PIPE, timeout=30).stdout
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError('unexpected guest TLS library')
        files[Path(path).name] = content
    files['libc.musl-aarch64.so.1'] = files['ld-musl-aarch64.so.1']
    with tempfile.TemporaryDirectory(prefix='guest-https-') as name:
        for lib, payload in files.items():
            (Path(name) / lib).write_bytes(payload)
        for args in (
            ['/usr/bin/clang', '--target=aarch64-linux-musl', '-Os', '-ffreestanding', '-nostdinc',
             '-fno-stack-protector', '-fPIE', *(['-DDOT_FIXTURE'] if dot else []), '-c', str(HERE / 'https-fixture.c'), '-o', 'https.o'],
            ['/opt/homebrew/bin/ld.lld', '-pie', '--entry=_start',
             '--dynamic-linker=/run/pwb/ld-musl-aarch64.so.1', '-rpath', '/run/pwb',
             '-o', 'https-fixture', 'https.o', 'libssl.so.3', 'libcrypto.so.3', 'libc.musl-aarch64.so.1'],
        ):
            subprocess.run(args, cwd=name, check=True, timeout=30, stdin=subprocess.DEVNULL,
                           env={'PATH': '/usr/bin:/bin', 'TMPDIR': name})
        files['https-fixture'] = (Path(name) / 'https-fixture').read_bytes()
    return files


def documents(config, password):
    from proxy_workbench.vpn_core import render_provider
    from proxy_workbench.vpn_exits import Source, parse_exit
    entry = parse_exit(f'https://fixture:{password}@127.0.0.1:19890', source=Source.OWNER_APPROVED)
    files = certificates()
    # The spelling is the actual YAML/JSON field in the pinned guest core.
    document = json.loads(config)
    document['certificate'] = {'custom-certifactes': [files['test-ca.pem'].decode('ascii')]}
    files.update({'config.json': json.dumps(document).encode(),
                  'provider-https.json': render_provider([entry]).to_bytes(),
                  'https-name': ('exit-' + entry.id).encode(),
                  'basic': base64.b64encode(('fixture:' + password).encode()),
                  'https-support': (HERE / 'auth-check-lab').read_bytes(),
                  'https-check-lab': (HERE / 'https-check-lab').read_bytes()})
    return files


def dot_documents(password, *, ipv6=False):
    from proxy_workbench.vpn_core import Bindings, TunDns, render_supervised
    from proxy_workbench.vpn_exits import Source, parse_exit
    entry = parse_exit(f'http://fixture:{password}@127.0.0.1:19881', source=Source.OWNER_APPROVED)
    profile = TunDns('127.0.0.1', '2001:db8::53' if ipv6 else '192.0.2.53', ('192.0.2.1',))
    config, provider = render_supervised([entry], Bindings(19885, 19886), tun_dns=profile)
    document = json.loads(config.to_bytes())
    # The guest's counters and cleanup checks use the same device name in every mode.
    document['tun']['device'] = 'pwbtest0'
    files = certificates()
    if ipv6:
        files['dot6-target'] = b'2001:db8::53\n'
    files.update({'config.json': json.dumps(document).encode(),
                  'provider-dns.json': provider.to_bytes(),
                  'basic': base64.b64encode(('fixture:' + password).encode()),
                  'dns-check-lab': (HERE / 'dns-check-lab').read_bytes(),
                  'dot-check-lab': (HERE / 'dot-check-lab').read_bytes()})
    return files
