"""Cross-check exported profiles with Apple's published payloads and macOS IPsec trust policy."""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time

from cryptography import x509

from proxy_workbench.unblock.servers import ikev2
from proxy_workbench.unblock.sharing import ikev2_profile


COMMON = {'PayloadDisplayName', 'PayloadIdentifier', 'PayloadType', 'PayloadUUID', 'PayloadVersion'}
TYPES = {'<string>': str, '<integer>': int, '<dictionary>': dict, '<array>': list,
         '<data>': bytes, '<boolean>': bool}


def check_field(field, value, path):
    if type(value) is not TYPES[field['type']]:
        raise ValueError(f'Wrong type for {path}')
    if 'rangelist' in field and value not in field['rangelist']:
        raise ValueError(f'Unsupported value for {path}')
    if (('rangemin' in field and value < field['rangemin'])
            or ('rangemax' in field and value > field['rangemax'])):
        raise ValueError(f'Outside allowed range for {path}')
    ios = field.get('supportedOS', {}).get('iOS', {})
    introduced = ios.get('introduced', '0')
    if (introduced == 'n/a' or int(str(introduced).split('.')[0]) > 17
            or int(str(ios.get('removed', '99')).split('.')[0]) <= 27):
        raise ValueError(f'Unavailable on the target iOS versions at {path}')
    if type(value) is dict:
        fields = {child['key']: child for child in field['subkeys']}
        for key, child in fields.items():
            if child.get('presence') == 'required' and key not in value:
                raise ValueError(f'Missing {path}.{key}')
        for key, item in value.items():
            check_field(fields[key], item, f'{path}.{key}')
    elif type(value) is list:
        child, = field['subkeys']
        for item in value:
            check_field(child, item, path + '[]')


def check_payload(payload, schemas):
    schema = schemas[payload['PayloadType']]
    data = {k: v for k, v in payload.items() if k not in COMMON}
    field = dict(type='<dictionary>', subkeys=schema['payloadkeys'], supportedOS=schema['payload']['supportedOS'])
    check_field(field, data, payload['PayloadType'])


def check_trust(folder, plan, body):
    # Use only the CA exported in the profile. Never import it into a keychain.
    root, vpn = plistlib.loads(body)['PayloadContent']
    ca = folder / 'root.der'
    ca.write_bytes(root['PayloadContent'])
    name = vpn['IKEv2']['RemoteIdentifier']
    renewed = ikev2.renew_certificate(plan)
    old = x509.load_pem_x509_certificate(plan.server_certificate.encode())
    after = (old.not_valid_after_utc + timedelta(days=1)).strftime('%Y-%m-%d-%H:%M:%S')
    leaf = folder / 'server.pem'
    for cert, date, valid in ((plan, None, True), (plan, after, False), (renewed, after, True)):
        leaf.write_text(cert.server_certificate, encoding='ascii')
        cmd = ['security', 'verify-cert', '-L', '-N', '-q', '-p', 'IPSec', '-n', name,
               '-c', str(leaf), '-r', str(ca)]
        if date:
            cmd.extend(['-d', date])
        result = subprocess.run(cmd, capture_output=True, timeout=15)
        if (result.returncode == 0) != valid:
            raise ValueError(f'IPSec trust check failed for {name} with expected validity {valid}')
    print(f'macOS IPSec policy for {name}: valid, expired, renewed under the same CA')


def main():
    raw = sys.stdin.buffer.read(2 ** 20 + 1)
    if len(raw) > 2 ** 20:
        raise ValueError('Apple schema too large')
    schemas = {row['payload']['payloadtype']: row for row in json.loads(raw)}
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for domain, mode in ((None, 'ca'), ('vpn.example.org', 'ca'), ('vpn.example.org', 'letsencrypt')):
            plan = ikev2.create_plan('192.0.2.10', domain=domain, cert_mode=mode, now=int(time.time()) - 800 * 86400)
            for always in (False, True):
                body = ikev2_profile.build_profile(plan, 'iPhone', always=always,
                                                    except_wifi=['Home'] if always else [])
                ikev2_profile.validate_profile(body)
                subprocess.run(['plutil', '-lint', '-'], input=body, check=True, timeout=10)
                for payload in plistlib.loads(body)['PayloadContent']:
                    check_payload(payload, schemas)
            if mode == 'ca':
                check_trust(folder, plan, body)
    print('Apple VPN and root certificate schemas and plutil accepted all six profiles')


if __name__ == '__main__':
    main()
