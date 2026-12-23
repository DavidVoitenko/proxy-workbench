"""Offline acceptance of the synthetic Desktop destination download in a NIC-less VZ guest."""
import base64
from datetime import datetime, timezone
import gzip
import io
from ipaddress import ip_address
import json
from pathlib import Path
import secrets
import struct
import subprocess
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.vpn import distribution as vpn_distribution
from . import https_fixture, prepare

HERE = Path(__file__).resolve().parent


def _tls():
    """Distinct disposable identities for the outer proxy and inner origin."""
    ca = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Disposable lab')])
    pem = serialization.Encoding.PEM
    builder = (x509.CertificateBuilder().issuer_name(name)
               .not_valid_before(datetime(1970, 1, 1, tzinfo=timezone.utc))
               .not_valid_after(datetime(2100, 1, 1, tzinfo=timezone.utc)))
    root = (builder.subject_name(name).public_key(ca.public_key()).serial_number(1)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(ca, hashes.SHA256()))
    files = {'lab.pem': root.public_bytes(pem)}
    for label, san in (('exit', x509.IPAddress(ip_address('93.184.214.1'))),
                       ('origin', x509.DNSName('api.example.test'))):
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, label)])
        cert = (builder.subject_name(subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.SubjectAlternativeName([san]), critical=False)
                .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .sign(ca, hashes.SHA256()))
        files[label + '.pem'] = cert.public_bytes(pem)
        files[label + '.key'] = key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return files


def _build(directory, iso):
    libs = https_fixture.build(iso)
    del libs['https-fixture']
    for lib, payload in libs.items():
        (directory / lib).write_bytes(payload)
    for args in (
        ['/usr/bin/clang', '--target=aarch64-linux-musl', '-Os', '-ffreestanding', '-nostdinc',
         '-fno-stack-protector', '-fPIE', '-c', HERE / 'policy-https.c', '-o', 'policy.o'],
        ['/opt/homebrew/bin/ld.lld', '-pie', '--entry=_start',
         '--dynamic-linker=/run/pwb/ld-musl-aarch64.so.1', '-rpath', '/run/pwb',
         '-o', 'policy-https', 'policy.o', 'libssl.so.3', 'libcrypto.so.3', 'libc.musl-aarch64.so.1'],
    ):
        subprocess.run(args, cwd=directory, check=True, timeout=30, stdin=subprocess.DEVNULL,
                       env={'PATH': '/usr/bin:/bin', 'TMPDIR': str(directory)})
    return {**libs, 'policy-https': (directory / 'policy-https').read_bytes()}


def _inputs(iso, archive):
    def extract(name):
        data = subprocess.run(['/usr/bin/bsdtar', '-xOf', iso, 'boot/' + name], check=True,
                              capture_output=True, timeout=30).stdout
        return prepare.verified(data, prepare.PINS[name])

    kernel = extract('vmlinuz-virt')
    start, size = struct.unpack_from('<II', kernel, 8)
    image = prepare.verified(gzip.decompress(kernel[start:start + size]), prepare.PINS['Image'])
    pin = next(iter(vpn_distribution._pins('linux-arm64').values()))
    with vpn_distribution._local_archive(archive, pin) as packed, io.BytesIO() as unpacked:
        vpn_distribution._unpack(packed, pin, unpacked)
        core = unpacked.getvalue()
    return image, extract('initramfs-virt'), dict(core=core, modloop=extract('modloop-virt'))


def _requests(password):
    auth = base64.b64encode(('workbench:' + password).encode()).decode()

    def connect(mode, server='api.example.test:443'):
        return (f'{mode}CONNECT {server} HTTP/1.1\r\nHost: {server}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\n\r\n').encode()

    return dict(foreign=connect('N'), domain=connect('N', 'other.example.test:443'),
                port=connect('N', 'api.example.test:444'), allow=connect('Y'), outage=connect('N'))


def run(iso, archive, download):
    with tempfile.TemporaryDirectory(prefix='pwb-policy-') as name:
        directory = Path(name).resolve()
        launcher = directory / 'IsolatedLinux'
        subprocess.run(['/bin/sh', HERE / 'build.sh', launcher], check=True, timeout=300,
                       stdin=subprocess.DEVNULL, capture_output=True)
        helper = _build(directory, iso)
        image, base, files = _inputs(iso, archive)
        nonce = secrets.token_hex(16).encode()
        files.update(helper)
        files.update(_tls())
        # Start the short-lived approval only after the offline toolchain has finished.
        raw, config, bindings = download()
        files.update(_requests(bindings.password))
        runtime = json.loads(config.to_bytes())
        runtime['log-level'] = 'info'
        files.update({'personal-destination.yaml': raw, 'runtime.json': json.dumps(runtime).encode(),
                      'tag': runtime['proxies'][0]['name'].encode(), 'nonce': nonce,
                      'response': b'HTTP/1.1 200 OK\r\nContent-Length: 32\r\nConnection: close\r\n\r\n' + nonce})
        payload = {'run/pwb/' + key: value for key, value in files.items()}
        payload['init'] = (HERE / 'policy-https').read_bytes()
        (directory / 'Image').write_bytes(image)
        (directory / 'guest.gz').write_bytes(prepare.build(
            base, payload, executable=('init', 'run/pwb/core', 'run/pwb/policy-https', 'run/pwb/ld-musl-aarch64.so.1')))
        config._ensure_current()
        result = subprocess.run([launcher, '--kernel', directory / 'Image', '--initramfs',
                                 directory / 'guest.gz', '--timeout', '45'],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=55)
        config._ensure_current()
        lines = [line for line in result.stdout.splitlines() if line.startswith((b'POLICY-', b'VERIFIED '))]
        expected = [b'POLICY-RESULT ' + stage for stage in (b'foreign', b'domain', b'port', b'allow', b'outage')]
        if result.returncode or lines != expected + [b'VERIFIED ' + nonce]:
            raise AssertionError('policy guest failed')
