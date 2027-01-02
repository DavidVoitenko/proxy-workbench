"""Tests for the personal strongSwan IKEv2 server: plan, certs, rendering, simulated SSH install and CLI."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import ExtendedKeyUsageOID

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import ikev2, ikev2_install
from proxy_workbench.unblock.service import service as unblock_service
from tests.unblock import test_unblock_cli as terminal


HOST_KEY = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl'
DOMAIN = 'vpn.example.org'


def make_plan(**options):
    return ikev2.create_plan(options.pop('address', '203.0.113.10'), **{'now': 1_797_000_000, **options})


def secrets_of(plan):
    found = [item.password for item in plan.devices] + [item.username for item in plan.devices]
    if plan.ca_key:
        found.append(plan.ca_key)
    if plan.server_key:
        found.append(plan.server_key)
    return found


class PlanTests(unittest.TestCase):
    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_create_plan_ca_and_letsencrypt(self):
        ca_plan = make_plan(devices=(('iPhone', 'iphone'), ('Mac', 'mac')))
        self.assertEqual(ca_plan.cert_mode, 'ca')
        self.assertEqual(ca_plan.remote_address, '203.0.113.10')
        self.assertEqual([d.name for d in ca_plan.devices], ['iPhone', 'Mac'])
        self.assertEqual([d.platform for d in ca_plan.devices], ['iphone', 'mac'])
        self.assertIsNotNone(ca_plan.ca_fingerprint)
        self.assertEqual(len(ca_plan.ca_fingerprint), 64)

        le_plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt', devices=('iPad',))
        self.assertEqual(le_plan.cert_mode, 'letsencrypt')
        self.assertEqual(le_plan.remote_address, DOMAIN)
        self.assertEqual(le_plan.remote_id, DOMAIN)
        self.assertIsNone(le_plan.ca_certificate)
        self.assertIsNone(le_plan.ca_key)
        self.assertIsNone(le_plan.ca_fingerprint)
        self.assertEqual(ikev2.ports(le_plan), [('udp', 500), ('udp', 4500), ('tcp', 80)])

    def test_certificates_follow_apple_requirements(self):
        plan = make_plan(domain=DOMAIN)
        ca = x509.load_pem_x509_certificate(plan.ca_certificate.encode('ascii'))
        leaf = x509.load_pem_x509_certificate(plan.server_certificate.encode('ascii'))

        ca_bc = ca.extensions.get_extension_for_class(x509.BasicConstraints).value
        self.assertTrue(ca_bc.ca)
        self.assertEqual(ca_bc.path_length, 0)

        leaf_bc = leaf.extensions.get_extension_for_class(x509.BasicConstraints).value
        self.assertFalse(leaf_bc.ca)
        eku = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        self.assertIn(ExtendedKeyUsageOID.SERVER_AUTH, list(eku))

        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        dns_names = san.get_values_for_type(x509.DNSName)
        ips = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)]
        self.assertIn(DOMAIN, dns_names)
        self.assertIn('203.0.113.10', ips)

        lifetime = (leaf.not_valid_after_utc - leaf.not_valid_before_utc).days
        self.assertLessEqual(lifetime, 825)
        self.assertEqual(leaf.issuer, ca.subject)

        # CA private key must never appear in server files.
        rendered = b''.join(ikev2.render_server(plan).values()).decode('utf-8')
        self.assertNotIn(plan.ca_key, rendered)
        self.assertIn(plan.server_key, rendered)
        self.assertIn(plan.ca_certificate, rendered)

    def test_validation_and_secret_hiding(self):
        for code, options in (
            ('invalid_server', dict(address='bad host')),
            ('invalid_cert_mode', dict(cert_mode='magic')),
            ('domain_required', dict(cert_mode='letsencrypt')),
            ('invalid_domain', dict(domain='1.2.3.4')),
            ('invalid_pool', dict(pool='203.0.113.0/24')),
            ('invalid_pool', dict(pool='10.66.0.0/28')),
            ('invalid_dns', dict(dns=('127.0.0.1',))),
            ('invalid_device', dict(devices=('a\n' * 20,))),
            ('invalid_platform', dict(devices=(('tv', 'windows'),))),
            ('device_exists', dict(devices=('iPhone', 'iPhone'))),
            ('too_many_devices', dict(devices=tuple(f'd{i}' for i in range(65)))),
        ):
            with self.subTest(options=options):
                self.refused(code, make_plan, **options)

        plan = make_plan(devices=('iPhone', 'iPad'))
        shown = repr(plan) + str(plan) + repr(plan.devices[0]) + json.dumps(plan.public())
        for secret in secrets_of(plan):
            self.assertNotIn(secret, shown)

    def test_storage_atomic_and_validated(self):
        plan = make_plan(domain=DOMAIN, devices=(('iPhone', 'iphone'), ('Mac', 'mac')))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, 'ikev2', 'plan.json')
            ikev2.save_plan(path, plan)
            with patch.object(ikev2.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
                ikev2.save_plan(path, make_plan())
            self.assertEqual(ikev2.load_plan(path), plan)
            self.assertEqual(os.listdir(path.parent), ['plan.json'])
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.refused('plan_not_found', ikev2.load_plan, Path(temp, 'missing.json'))

            stored = plan.to_dict()
            for change in (
                dict(schema=2),
                dict(cert_mode='letsencrypt', domain=None),
                dict(pool='8.8.8.0/24'),
                dict(extra=1),
                dict(ca_key='not-a-key'),
                dict(devices=[dict(stored['devices'][0], username='bad user')]),
            ):
                path.write_text(json.dumps(dict(stored, **change)))
                with self.subTest(change=change):
                    self.refused('invalid_plan', ikev2.load_plan, path)

    def test_add_revoke_and_rotate(self):
        plan = make_plan(devices=('iPhone',))
        plan = ikev2.add_device(plan, 'iPad', platform='ipad')
        self.assertEqual([d.name for d in plan.devices], ['iPhone', 'iPad'])
        self.refused('device_exists', ikev2.add_device, plan, 'iPad')

        updated, removed = ikev2.revoke_device(plan, 'iPhone')
        self.assertEqual(removed.name, 'iPhone')
        self.assertEqual([d.name for d in updated.devices], ['iPad'])
        swanctl = ikev2.render_swanctl(updated).decode('utf-8')
        self.assertNotIn(removed.username, swanctl)
        self.assertNotIn(removed.password, swanctl)
        self.assertIn(updated.devices[0].username, swanctl)

        # Sole device can be revoked too.
        empty, last = ikev2.revoke_device(updated, 'iPad')
        self.assertEqual(last.name, 'iPad')
        self.assertEqual(empty.devices, ())
        self.refused('device_not_found', ikev2.revoke_device, empty, 'iPad')

        rotated = ikev2.rotate(plan)
        self.assertEqual(rotated.rotation, 1)
        self.assertNotEqual(rotated.devices[0].password, plan.devices[0].password)
        self.assertNotEqual(rotated.server_key, plan.server_key)
        self.assertEqual(rotated.ca_certificate, plan.ca_certificate)

    def test_render_outputs(self):
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt', devices=('iPhone',))
        files = ikev2.render_server(plan)
        swan = files['swanctl.conf'].decode('utf-8')
        self.assertIn('version = 2', swan)
        self.assertEqual([row.strip() for row in swan.splitlines() if 'proposals =' in row], [
            'proposals = aes256gcm16-prfsha384-ecp384-curve25519',
            'esp_proposals = aes256gcm16-ecp384-curve25519',
        ])
        self.assertIn('auth = eap-mschapv2', swan)
        self.assertIn(f'id = "{DOMAIN}"', swan)
        self.assertEqual(files['sysctl.conf'], b'net.ipv4.ip_forward = 1\n')
        hook = files['le-hook'].decode('ascii')
        self.assertIn(f'/etc/letsencrypt/live/{DOMAIN}', hook)
        self.assertIn('swanctl --load-creds', hook)
        fw = json.loads(files['firewall.json'])
        self.assertEqual(fw['ufw'], ['allow 500/udp', 'allow 4500/udp', 'allow 80/tcp'])
        self.assertIn('masquerade', fw['table'])

    def test_existing_plan_preserves_installed_suite(self):
        stored = make_plan(domain=DOMAIN, cert_mode='letsencrypt').to_dict()
        stored.pop('modern', None)
        legacy = ikev2.Ikev2Plan.from_dict(stored)
        swan = ikev2.render_swanctl(legacy).decode()
        self.assertIn('aes256gcm16-prfsha256-ecp256', swan)
        self.assertIn('esp_proposals = aes256gcm16-ecp256\n', swan)
        self.assertEqual(ikev2.Ikev2Plan.from_dict(legacy.to_dict()), legacy)
        self.refused('invalid_plan', ikev2.Ikev2Plan.from_dict, dict(stored, modern='false'))

    def test_renew_only_leaf_and_bound_it_to_ca(self):
        plan = make_plan()
        ca = x509.load_pem_x509_certificate(plan.ca_certificate.encode())
        leaf = x509.load_pem_x509_certificate(plan.server_certificate.encode())
        renewed = ikev2.renew_certificate(plan, now=int(leaf.not_valid_after_utc.timestamp()) - 86400)
        new = x509.load_pem_x509_certificate(renewed.server_certificate.encode())
        for cert in (ca, leaf, new):
            self.assertEqual(cert.signature_hash_algorithm.name, 'sha384')
            self.assertEqual(cert.public_key().key_size, 384)
        new.verify_directly_issued_by(ca)
        self.assertGreater(new.not_valid_after_utc, leaf.not_valid_after_utc)
        self.assertNotEqual(new.serial_number, leaf.serial_number)
        self.assertTrue(renewed.server_key != plan.server_key)
        self.assertEqual(renewed.ca_fingerprint, plan.ca_fingerprint)
        self.assertEqual(renewed.devices, plan.devices)
        end = int(ca.not_valid_after_utc.timestamp())
        last = ikev2.renew_certificate(plan, now=end - 86400)
        last_cert = x509.load_pem_x509_certificate(last.server_certificate.encode())
        self.assertEqual(last_cert.not_valid_after_utc, ca.not_valid_after_utc)
        self.refused('invalid_plan', ikev2.renew_certificate, plan, now=end)
        self.refused('invalid_cert_mode', ikev2.renew_certificate,
                     make_plan(domain=DOMAIN, cert_mode='letsencrypt'))


TOOLS = {
    'dpkg-query': r'''
pkg="$3"
grep -qxF "$pkg" "$C/pkgs" 2>/dev/null && { echo "install ok installed"; exit 0; }
exit 1''',
    'apt-get': r'''
case "$1" in
update) exit 0;;
install)
  shift
  while [ $# -gt 0 ]; do
    case "$1" in -*) shift;; *) echo "$1" >> "$C/pkgs"; shift;; esac
  done
  sort -u -o "$C/pkgs" "$C/pkgs"
  exit 0;;
remove)
  shift
  while [ $# -gt 0 ]; do
    case "$1" in -*) shift;; *)
      [ -f "$C/pkgs" ] && { grep -vxF "$1" "$C/pkgs" > "$C/pkgs.new" || true; mv "$C/pkgs.new" "$C/pkgs"; }
      shift;;
    esac
  done
  exit 0;;
esac''',
    'certbot': r'''
domain=""
while [ $# -gt 0 ]; do
  if [ "$1" = "-d" ]; then domain="$2"; shift 2; else shift; fi
done
[ -f "$C/fail_certbot" ] && exit 1
[ ! -f "$C/ufw" ] || grep -q '^allow 80/tcp' "$C/ufw" || exit 1
mkdir -p "$R/etc/letsencrypt/live/$domain"
echo "LE-FULLCHAIN" > "$R/etc/letsencrypt/live/$domain/fullchain.pem"
echo "LE-PRIVKEY" > "$R/etc/letsencrypt/live/$domain/privkey.pem"
echo "LE-CHAIN" > "$R/etc/letsencrypt/live/$domain/chain.pem"
exit 0''',
    'sysctl': r'''
if [ "$1" = "-p" ]; then
  val=$(awk -F= '/ip_forward/{gsub(/[^0-9]/,"",$2); print $2}' "$2")
  [ -n "$val" ] && echo "$val" > "$R/proc/sys/net/ipv4/ip_forward"
elif [ "$1" = "-w" ]; then
  val="${2#*=}"
  echo "$val" > "$R/proc/sys/net/ipv4/ip_forward"
fi
exit 0''',
    'swanctl': r'''
case "$1" in
--load-all)
  [ -s "$C/reject_cfg" ] && grep -qFe "$(cat "$C/reject_cfg")" "$R/etc/swanctl/conf.d/proxy-workbench-ikev2.conf" 2>/dev/null && exit 1
  exit 0;;
--list-sas)
  [ -f "$C/sas" ] && cat "$C/sas"
  exit 0;;
--terminate)
  echo "$*" >> "$C/terminated"
  exit 0;;
esac''',
    'ufw': r'''
[ "$1" = status ] && { [ -f "$C/ufw" ] && echo "Status: active" || echo "Status: inactive"; exit; }
[ "$1" = show ] && { sed 's/^/ufw /' "$C/ufw"; exit; }
if [ "$2" = delete ]; then shift 2
  grep -vxF "$* comment 'proxy-workbench-ikev2'" "$C/ufw" > "$C/ufw.new" || true; mv "$C/ufw.new" "$C/ufw"
else echo "$*" | sed "s/ comment \(.*\)/ comment '\1'/" >> "$C/ufw"; fi''',
    'nft': r'''
[ -f "$C/nft" ] || exit 1
case "$*" in
"-j list ruleset") cat "$C/nft";;
"-f -")
  body=$(cat)
  if echo "$body" | grep -q "table inet proxy_workbench_ikev2 {"; then
    mark=$(echo "$body" | sed -n 's/.*comment "\([^"]*\)".*/\1/p' | head -n 1)
    printf '{"nftables": [{"table": {"name": "proxy_workbench_ikev2"}}, {"table": {"name": "proxy_workbench_ikev2_nat"}}, {"rule": {"family": "inet", "table": "proxy_workbench_ikev2", "chain": "forward", "comment": "%s"}}, {"rule": {"family": "ip", "table": "proxy_workbench_ikev2_nat", "chain": "postrouting", "comment": "%s"}}]}' "$mark" "$mark" > "$C/nft"
  else
    printf '{"nftables": []}' > "$C/nft"
  fi;;
esac''',
    'iptables': r'''
case "$*" in
"-w -t filter -S") cat "$C/chains" 2>/dev/null || true;;
*) exit 1;;
esac''',
    'iptables-restore': r'''
body=$(cat)
if echo "$body" | grep -q '^-N '; then echo "$body" | grep -E '^-(N|A|I) ' | sed 's/^-I /-A /' > "$C/chains"
else rm -f "$C/chains"; fi''',
    'systemctl': r'''
idle() { rm -rf "$R/proc/4242"; cp "$C/tcp" "$C/udp" "$R/proc/net/"
  printf 'MainPID=0\nActiveState=%s\n' "$1" > "$C/show"; }
case "$*" in
"enable proxy-workbench-ikev2") touch "$C/boot"; exit 0;;
"disable --now proxy-workbench-ikev2"|"disable proxy-workbench-ikev2") rm -f "$C/boot"; exit 0;;
esac
case "$1" in
list-unit-files)
  if [ -f "$C/units" ]; then cat "$C/units"; else echo "strongswan-swanctl.service disabled"; fi;;
show) cat "$C/show"; [ -f "$C/enabled" ] && echo UnitFileState=enabled; echo NRestarts=0;;
enable) touch "$C/enabled";;
disable) rm -f "$C/enabled"; idle inactive;;
stop) idle inactive;;
restart) idle activating
  [ -f "$C/fail_start" ] && exit 0
  mkdir -p "$R/proc/4242/fd"
  for port in 500 4500; do
    printf '1: 00000000:%04X 00000000:0000 07 0:0 00:0 0 0 0 9%s 1\n' $port $port >> "$R/proc/net/udp"
    ln -s "socket:[9$port]" "$R/proc/4242/fd/udp$port"
  done
  printf 'MainPID=4242\nActiveState=active\n' > "$C/show";;
daemon-reload) exit 0;;
esac''',
}


def _write_script(path, body):
    text = (
        '#!/bin/sh\n'
        'R="${0%/bin/*}"; C="$R/control"; N="${0##*/}"\n'
        'echo "$N $*" >> "$C/log"\n'
        f'{body}\n'
    )
    path.write_text(text)
    path.chmod(0o755)


@unittest.skipUnless(os.name == 'posix', 'POSIX shell simulation')
class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        for name, body in TOOLS.items():
            _write_script(cls.shared / name, body)
        ssh = cls.shared / 'ssh'
        ssh.write_text(
            f'#!/bin/sh\nR="${{0%/bin/*}}"; PYTHON="{sys.executable}"\n'
            'printf "%s\\0" "$0" "$@" >> "$R/argv"\n'
            'env > "$R/environment"\n'
            'for last; do :; done\n'
            'command=$(printf %s "$last" | sed "s#/usr/bin/python3#$PYTHON#")\n'
            'PATH="$R/bin:/usr/bin:/bin" exec sh -c "$command"\n'
        )
        ssh.chmod(0o755)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.control = self.root / 'control'
        (self.root / 'bin').symlink_to(self.shared)
        for rel in (
            'control', 'etc/systemd/system', 'etc/swanctl/conf.d', 'etc/swanctl/x509ca',
            'etc/swanctl/x509', 'etc/swanctl/private', 'etc/sysctl.d',
            'etc/letsencrypt/renewal-hooks/deploy', 'usr/local/lib',
            'proc/net', 'proc/sys/net/ipv4', 'run/systemd/system',
        ):
            (self.root / rel).mkdir(parents=True)
        (self.root / 'etc/os-release').write_text('ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n')
        (self.root / 'proc/sys/net/ipv4/ip_forward').write_text('0\n')
        for name in ('tcp', 'udp'):
            (self.control / name).write_text('sl local rem st\n')
            shutil.copy(self.control / name, self.root / 'proc/net' / name)
        (self.control / 'show').write_text('MainPID=0\nActiveState=inactive\n')
        (self.control / 'pkgs').write_text('')
        (self.control / 'nft').write_text('{"nftables": []}')
        self.enterContext(patch.dict(ikev2_install._REMOTE, dict(
            ROOT=str(self.root), PATH=f'{self.root}/bin:/usr/bin:/bin',
            PLATFORM=sys.platform, UID=os.getuid(), START_SECONDS=0.5,
        )))
        self.enterContext(patch.object(ikev2_install.base_install, '_binary', lambda name: str(self.root / 'bin' / name)))
        self.identity = self.root / 'identity'
        self.identity.write_bytes(Ed25519PrivateKey.generate().private_bytes(
            Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
        self.identity.chmod(0o600)
        self.access = ikev2_install.Access('203.0.113.10', 'root', str(self.identity), HOST_KEY)
        self.plan = make_plan(devices=(('iPhone', 'iphone'), ('iPad', 'ipad')))

    def log(self):
        path = self.control / 'log'
        return path.read_text().splitlines() if path.exists() else []

    def tree(self):
        found = {}
        for base in ('etc', 'usr'):
            for path in sorted((self.root / base).rglob('*')):
                info = path.lstat()
                found[str(path.relative_to(self.root))] = (stat.S_IMODE(info.st_mode), path.read_bytes() if path.is_file() else None)
        return found

    def preview(self, plan=None):
        return asyncio.run(ikev2_install.preview(self.access, plan or self.plan))

    def install(self, plan=None, review=None):
        plan = plan or self.plan
        async def work():
            found = review or await ikev2_install.preview(self.access, plan)
            with patch.object(ikev2_install, 'preview', AsyncMock(return_value=found)):
                return await ikev2_install.install(self.access, plan, confirm=found.confirm)
        return asyncio.run(work())

    def test_preview_is_read_only(self):
        before = self.tree()
        review = self.preview()
        actions = [row['action'] for row in review.changes]
        self.assertIn('install_packages', actions)
        self.assertIn('enable_forwarding', actions)
        self.assertIn('start_service', actions)
        self.assertEqual(self.tree(), before)
        self.assertIn('ca_profile_required', review.warnings)

    def test_minimal_debian_without_sysctl_binary(self):
        # A minimal server has the kernel setting but no procps package.
        tools = self.root / 'minimal'
        tools.mkdir()
        (tools / 'sysctl').write_text('#!/bin/sh\nexit 127\n')
        (tools / 'sysctl').chmod(0o755)
        path = self.root / 'proc/sys/net/ipv4/ip_forward'
        with patch.dict(ikev2_install._REMOTE, PATH=f"{tools}:{ikev2_install._REMOTE['PATH']}"):
            self.install()
            self.assertEqual(path.read_text().strip(), '1')
            asyncio.run(ikev2_install.uninstall(self.access))
            self.assertEqual(path.read_text().strip(), '0')

    def test_enable_uses_real_unit_not_a_systemd_alias(self):
        (self.control / 'units').write_text(
            'strongswan-swanctl.service  alias    -\n'
            'strongswan.service          disabled enabled\n'
        )
        self.install()
        self.assertIn('systemctl enable strongswan', self.log())
        self.assertIn('systemctl restart strongswan', self.log())
        self.assertEqual(asyncio.run(ikev2_install.status(self.access))['unit'], 'strongswan')

    def test_existing_strongswan_missing_only_the_password_plugin(self):
        plugin = 'libcharon-extauth-plugins'
        installed = sorted(set(ikev2.PACKAGES) - {plugin})
        packages = self.control / 'pkgs'
        packages.write_text(''.join(f'{name}\n' for name in installed))
        (self.control / 'enabled').touch()
        (self.control / 'show').write_text('MainPID=4242\nActiveState=active\n')
        review = self.preview()
        self.assertEqual(review.packages, (plugin,))
        self.assertEqual(packages.read_text().splitlines(), installed)
        self.install(review=review)
        self.assertIn(plugin, packages.read_text().splitlines())
        self.assertEqual(self.preview().changes, ())
        asyncio.run(ikev2_install.uninstall(self.access))
        self.assertEqual(packages.read_text().splitlines(), installed)
        status = asyncio.run(ikev2_install.status(self.access))
        self.assertTrue(status['enabled'] and status['active'])

    def test_preinstalled_inactive_daemon_and_forwarding_restored_after_sync(self):
        packages = self.control / 'pkgs'
        packages.write_text(''.join(f'{name}\n' for name in ikev2.PACKAGES))
        forwarding = self.root / 'proc/sys/net/ipv4/ip_forward'
        forwarding.write_text('1\n')
        self.install()
        asyncio.run(ikev2_install.sync(self.access, ikev2.add_device(self.plan, 'Mac')))
        asyncio.run(ikev2_install.uninstall(self.access))
        status = asyncio.run(ikev2_install.status(self.access))
        self.assertFalse(status['enabled'] or status['active'])
        self.assertEqual(forwarding.read_text().strip(), '1')
        self.assertEqual(packages.read_text().splitlines(), list(ikev2.PACKAGES))

    def test_revoke_on_existing_server_does_not_provision_it_again(self):
        self.install()
        packages = self.control / 'pkgs'
        packages.write_text(''.join(f'{name}\n' for name in ikev2.PACKAGES if name != 'libcharon-extauth-plugins'))
        forwarding = self.root / 'proc/sys/net/ipv4/ip_forward'
        forwarding.write_text('0\n')
        (self.control / 'enabled').unlink()
        before = len(self.log())
        plan, removed = ikev2.revoke_device(self.plan, 'iPhone')
        (self.control / 'sas').write_text(f"{ikev2.SERVICE}: #11, ESTABLISHED\n  remote-eap-id: '{removed.username}'\n")
        result = asyncio.run(ikev2_install.sync(self.access, plan, terminate=(removed.username,)))
        self.assertEqual(result['terminated'], ['11'])
        self.assertFalse(any(line.startswith(('apt-get ', 'systemctl enable', 'systemctl restart'))
                             for line in self.log()[before:]))
        self.assertFalse((self.control / 'enabled').exists())
        self.assertEqual(forwarding.read_text().strip(), '0')
        self.assertEqual(self.preview(plan).packages, ('libcharon-extauth-plugins',))

    def test_sync_cannot_install_an_absent_server(self):
        before = self.tree()
        with self.assertRaisesRegex(UnblockError, 'review_required'):
            asyncio.run(ikev2_install.sync(self.access, self.plan))
        self.assertEqual(self.tree(), before)

    def test_sync_updates_credentials_without_starting_a_stopped_service(self):
        self.install()
        (self.control / 'show').write_text('MainPID=0\nActiveState=inactive\n')
        shutil.copy(self.control / 'udp', self.root / 'proc/net/udp')
        before = len(self.log())
        plan = ikev2.add_device(self.plan, 'Tablet')
        asyncio.run(ikev2_install.sync(self.access, plan))
        status = asyncio.run(ikev2_install.status(self.access, plan))
        self.assertTrue(status['current'])
        self.assertFalse(status['active'])
        self.assertFalse(any(line.startswith(('swanctl ', 'systemctl restart')) for line in self.log()[before:]))

    def test_package_set_cannot_expand_after_review(self):
        packages = self.control / 'pkgs'
        packages.write_text('libcharon-extauth-plugins\n')
        review = self.preview()
        packages.write_text('')
        with self.assertRaisesRegex(UnblockError, 'review_changed'):
            self.install(review=review)
        self.assertFalse(any(line.startswith('apt-get ') for line in self.log()))

    def test_disappearing_certificate_cannot_trigger_unreviewed_issuance(self):
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt')
        live = self.root / 'etc/letsencrypt/live' / DOMAIN
        live.mkdir(parents=True)
        leaf = live / 'fullchain.pem'
        leaf.write_bytes(b'existing')
        review = self.preview(plan)
        leaf.unlink()
        with self.assertRaisesRegex(UnblockError, 'review_changed'):
            self.install(plan, review)
        self.assertFalse(any(line.startswith(('apt-get ', 'certbot ')) for line in self.log()))

    def test_install_idempotent_status_and_no_secret_leaks(self):
        (self.control / 'ufw').write_text('allow 22/tcp\n')
        done = self.install()
        self.assertEqual(done['state'], 'installed')
        self.assertEqual((self.root / 'proc/sys/net/ipv4/ip_forward').read_text().strip(), '1')

        tree = self.tree()
        self.assertEqual(tree['etc/swanctl/conf.d/proxy-workbench-ikev2.conf'][0], 0o600)
        self.assertEqual(tree['etc/swanctl/private/proxy-workbench-ikev2-server.key'][0], 0o600)
        self.assertEqual(tree['etc/swanctl/x509ca/proxy-workbench-ikev2-ca.pem'][0], 0o644)
        self.assertIn("allow 500/udp comment 'proxy-workbench-ikev2'", (self.control / 'ufw').read_text())
        self.assertIn("allow 4500/udp comment 'proxy-workbench-ikev2'", (self.control / 'ufw').read_text())

        # Re-running does nothing.
        review2 = self.preview()
        self.assertEqual(review2.changes, ())
        self.assertEqual(self.install(review=review2)['state'], 'unchanged')

        st = asyncio.run(ikev2_install.status(self.access, self.plan))
        self.assertTrue(st['installed'])
        self.assertTrue(st['active'])
        self.assertTrue(st['current'])
        self.assertTrue(st['listening'])
        self.assertTrue(st['firewall'])

        # No secrets in argv, env or logs.
        seen = (self.root / 'argv').read_text() + '\n'.join(self.log())
        for secret in secrets_of(self.plan):
            self.assertNotIn(secret, seen)

    def test_install_letsencrypt_issues_and_copies_certs(self):
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt', devices=('iPhone',))
        done = self.install(plan)
        self.assertEqual(done['state'], 'installed')
        self.assertEqual((self.root / 'etc/swanctl/x509/proxy-workbench-ikev2-server.pem').read_text().strip(), 'LE-FULLCHAIN')
        self.assertEqual((self.root / 'etc/swanctl/private/proxy-workbench-ikev2-server.key').read_text().strip(), 'LE-PRIVKEY')
        self.assertEqual((self.root / 'etc/swanctl/x509ca/proxy-workbench-ikev2-ca.pem').read_text().strip(), 'LE-CHAIN')
        hook = self.root / 'etc/letsencrypt/renewal-hooks/deploy/proxy-workbench-ikev2'
        self.assertTrue(hook.exists())
        self.assertEqual(stat.S_IMODE(hook.stat().st_mode), 0o755)

    def test_status_distinguishes_pending_and_installed_renewal(self):
        self.install()
        renewed = ikev2.renew_certificate(self.plan, now=self.plan.created + 800 * 86400)
        self.assertFalse(asyncio.run(ikev2_install.status(self.access, renewed))['current'])
        self.assertTrue(asyncio.run(ikev2_install.status(self.access, self.plan))['current'])
        asyncio.run(ikev2_install.sync(self.access, renewed))
        self.assertTrue(asyncio.run(ikev2_install.status(self.access, renewed))['current'])
        self.assertFalse(asyncio.run(ikev2_install.status(self.access, self.plan))['current'])
        self.assertEqual(self.preview(renewed).changes, ())

    def test_certbot_archive_and_renewal_hook(self):
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt')
        live = self.root / 'etc/letsencrypt/live' / DOMAIN
        archive = self.root / 'etc/letsencrypt/archive' / DOMAIN
        live.mkdir(parents=True)
        archive.mkdir(parents=True)

        def issue(number):
            for kind in ('fullchain', 'privkey', 'chain'):
                filename = f'{kind}{number}.pem'
                (archive / filename).write_text(f'{kind}-{number}')
                path = live / f'{kind}.pem'
                path.unlink(missing_ok=True)
                path.symlink_to(f'../../archive/{DOMAIN}/{filename}')

        issue(1)
        review = self.preview(plan)
        self.assertNotIn('issue_certificate', [row['action'] for row in review.changes])
        self.install(plan, review)
        self.assertFalse(any(line.startswith('certbot ') for line in self.log()))
        leaf = self.root / ikev2.SERVER_CERT.lstrip('/')
        self.assertEqual(leaf.read_text(), 'fullchain-1')
        issue(2)
        # Run the installed hook entirely in the simulated server tree.
        hook = self.root / ikev2.LE_HOOK.lstrip('/')
        script = hook.read_text().replace('"/etc/', f'"{self.root}/etc/')
        for lineage, expected in ((live.parent / 'other.example.org', 1), (live, 2)):
            subprocess.run(['/bin/sh'], input=script, text=True, check=True, timeout=10,
                           env=dict(PATH=ikev2_install._REMOTE['PATH'], RENEWED_LINEAGE=str(lineage)))
            self.assertEqual(leaf.read_text(), f'fullchain-{expected}')
        self.assertEqual(self.log()[-2:], ['swanctl --load-creds', 'swanctl --load-conns'])
        self.assertEqual(self.preview(plan).changes, ())

    def test_certbot_rejects_other_lineages_and_wrong_file_types(self):
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt')
        live = self.root / 'etc/letsencrypt/live' / DOMAIN
        live.mkdir(parents=True)
        for relative in ('other.example.org/fullchain1.pem', f'{DOMAIN}/privkey1.pem'):
            target = self.root / 'etc/letsencrypt/archive' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'wrong')
            link = live / 'fullchain.pem'
            link.symlink_to(target)
            with self.subTest(target=relative), self.assertRaisesRegex(UnblockError, 'unsafe_path'):
                self.preview(plan)
            link.unlink()

    def test_rules_come_back_after_a_restart_of_the_server(self):
        self.install()
        unit = (self.root / ikev2.UNIT.lstrip('/')).read_text()
        program = f'{ikev2.PROGRAMS}/firewall.py'
        self.assertIn(f'ExecStart=/usr/bin/python3 -I {program} up\n', unit)
        self.assertTrue((self.control / 'boot').exists())
        # A restart empties the tables of the kernel. The service runs the same program that stands on the server.
        (self.control / 'nft').write_text('{"nftables": []}')
        self.assertFalse(asyncio.run(ikev2_install.status(self.access, self.plan))['firewall'])
        subprocess.run([sys.executable, '-I', str(self.root / program.lstrip('/')), 'up'], check=True, timeout=30)
        self.assertTrue(asyncio.run(ikev2_install.status(self.access, self.plan))['firewall'])

        asyncio.run(ikev2_install.uninstall(self.access))
        self.assertFalse((self.control / 'boot').exists())
        self.assertFalse((self.root / ikev2.UNIT.lstrip('/')).exists())

    def test_an_earlier_server_gets_the_service_with_the_next_installation(self):
        self.install()
        (self.root / ikev2.UNIT.lstrip('/')).unlink()
        (self.control / 'boot').unlink()
        review = self.preview()
        self.assertEqual([(row['action'], row.get('path') or row.get('name')) for row in review.changes][:2],
                         [('create', ikev2.UNIT), ('enable_service', ikev2.SERVICE)])
        (self.control / 'fail_start').write_text('1')
        (self.control / 'pkgs').write_text('')
        with self.assertRaises(UnblockError) as caught:
            self.install()
        self.assertEqual(caught.exception.code, 'start_failed')
        self.assertFalse((self.control / 'boot').exists() or (self.root / ikev2.UNIT.lstrip('/')).exists())

    def test_a_rule_stands_in_the_chain_where_ufw_and_docker_refuse_to_forward(self):
        self.install()
        chains = (self.control / 'chains').read_text()
        self.assertRegex(chains, r'-A FORWARD -s 10\.66\.0\.0/24 -j pwb-ikev2-[0-9a-f]{12}-fwd')
        self.assertRegex(chains, r'-A pwb-ikev2-[0-9a-f]{12}-fwd -s 10\.66\.0\.0/24 -d 192\.168\.0\.0/16 -j DROP\n')
        self.assertRegex(chains, r'-fwd -s 10\.66\.0\.0/24 -p udp -m udp --dport 53 -j ACCEPT\n')
        self.assertNotIn('RETURN', chains)
        self.assertEqual(self.preview().changes, ())
        asyncio.run(ikev2_install.uninstall(self.access))
        self.assertFalse((self.control / 'chains').exists())

    def test_nft_filter_that_refuses_to_forward_gets_an_exception(self):
        program = (ikev2_install._constants(('ROOT', 'PATH', 'MARK', 'TABLE', 'NAT_TABLE', 'FIREWALL'))
                   + ikev2.FIREWALL_PROGRAM)
        scope = {}
        exec(compile(program, 'firewall', 'exec'), scope)
        wanted = ikev2.render_firewall(self.plan)
        chain = dict(family='inet', table='filter', name='forward', handle=2, type='filter', hook='forward', prio=0)
        for policy, count in (('drop', 2), ('accept', 0)):
            listing = json.dumps(dict(nftables=[dict(chain=dict(chain, policy=policy))]))
            (self.control / 'nft').write_text(listing)
            (_, text), = scope['nft_commands'](wanted['nft'], wanted['table'])
            self.assertEqual(text.count('insert rule inet filter forward ip '), count)

    def test_port_80_is_open_before_the_certificate_is_asked_for(self):
        (self.control / 'ufw').write_text('allow 22/tcp\n')
        plan = make_plan(domain=DOMAIN, cert_mode='letsencrypt', devices=('iPhone',))
        (self.control / 'fail_certbot').write_text('1')
        with self.assertRaisesRegex(UnblockError, 'letsencrypt_failed'):
            self.install(plan)
        self.assertEqual((self.control / 'ufw').read_text(), 'allow 22/tcp\n')
        (self.control / 'fail_certbot').unlink()
        self.assertEqual(self.install(plan)['state'], 'installed')

    def test_change_of_the_certificate_keeps_or_clears_the_previous_one(self):
        self.install()
        before = self.tree()
        other = make_plan(domain=DOMAIN, cert_mode='letsencrypt', devices=('iPhone',))
        (self.control / 'fail_start').write_text('1')
        with self.assertRaises(UnblockError) as caught:
            self.install(other)
        self.assertEqual(caught.exception.code, 'start_failed')
        for path in (ikev2.CA_CERT, ikev2.SERVER_CERT, ikev2.SERVER_KEY, ikev2.CONFIG):
            self.assertEqual(self.tree()[path.lstrip('/')], before[path.lstrip('/')], path)
        (self.control / 'fail_start').unlink()
        self.install(other)
        self.assertIn(ikev2.LE_HOOK.lstrip('/'), self.tree())
        self.install()
        self.assertNotIn(ikev2.LE_HOOK.lstrip('/'), self.tree())

    def test_packages_wait_for_the_updates_of_a_new_server(self):
        self.install()
        line, = [line for line in self.log() if line.startswith('apt-get install')]
        self.assertIn(' -oDPkg::Lock::Timeout=180 ', line)
        self.assertGreater(ikev2_install._REMOTE['APT_SECONDS'], 300)

    def test_add_and_revoke_terminates_only_revoked_session(self):
        self.install()
        dev1, dev2 = self.plan.devices
        (self.control / 'sas').write_text(
            f"proxy-workbench-ikev2: #11, ESTABLISHED\n"
            f"  remote '{dev1.username}'\n"
            f"  remote-eap-id: '{dev1.username}'\n"
            f"proxy-workbench-ikev2: #22, ESTABLISHED\n"
            f"  remote '{dev2.username}'\n"
            f"  remote-eap-id: '{dev2.username}'\n"
        )
        updated, removed = ikev2.revoke_device(self.plan, 'iPhone')
        done = asyncio.run(ikev2_install.sync(self.access, updated, terminate=(removed.username,)))
        self.assertEqual(done['terminated'], ['11'])
        term_log = (self.control / 'terminated').read_text()
        self.assertIn('--terminate --force --ike-id 11', term_log)
        self.assertNotIn('--ike-id 22', term_log)
        backups = list((self.root / 'etc/proxy-workbench-ikev2/backup').glob('*Z/*'))
        self.assertTrue(backups)

    def test_revoke_matches_actual_eap_identity_and_our_connection_only(self):
        self.install()
        removed, other = self.plan.devices
        (self.control / 'sas').write_text(
            f"{ikev2.SERVICE}: #31, ESTABLISHED, IKEv2\n"
            f"  remote 'phone' @ 192.0.2.3[4500] EAP: '{removed.username}' [10.66.0.1]\n"
            f"{ikev2.SERVICE}: #32, ESTABLISHED, IKEv2\n"
            f"  remote '{removed.username}' @ 192.0.2.4[4500] EAP: '{other.username}' [10.66.0.2]\n"
            f"another: #33, ESTABLISHED, IKEv2\n"
            f"  remote '{removed.username}' @ 192.0.2.5[4500]\n"
        )
        updated, _ = ikev2.revoke_device(self.plan, removed.name)
        done = asyncio.run(ikev2_install.sync(self.access, updated, terminate=(removed.username,)))
        self.assertEqual(done['terminated'], ['31'])

    def test_rollback_on_fresh_and_update_failure(self):
        before = self.tree()
        (self.control / 'fail_start').write_text('1')
        with self.assertRaises(UnblockError) as caught:
            self.install()
        self.assertEqual(caught.exception.code, 'start_failed')
        self.assertEqual(caught.exception.detail, 'removed')
        self.assertEqual(self.tree(), before)
        self.assertEqual((self.root / 'proc/sys/net/ipv4/ip_forward').read_text().strip(), '0')

        (self.control / 'fail_start').unlink()
        self.install()
        updated = ikev2.add_device(self.plan, 'Mac', platform='mac')
        (self.control / 'reject_cfg').write_text(updated.devices[-1].username)
        with self.assertRaises(UnblockError) as caught:
            asyncio.run(ikev2_install.sync(self.access, updated))
        self.assertEqual(caught.exception.code, 'config_rejected')
        self.assertEqual(caught.exception.detail, 'restored')
        cfg = (self.root / 'etc/swanctl/conf.d/proxy-workbench-ikev2.conf').read_text()
        self.assertNotIn(updated.devices[-1].username, cfg)

    def test_uninstall_restores_state_and_keeps_foreign_files(self):
        (self.control / 'ufw').write_text('allow 22/tcp\n')
        (self.control / 'pkgs').write_text('curl\n')
        self.install()
        foreign = self.root / 'etc/proxy-workbench-ikev2/custom.txt'
        foreign.write_text('keep')
        done = asyncio.run(ikev2_install.uninstall(self.access))
        self.assertEqual(done['state'], 'removed')
        self.assertIn('/etc/proxy-workbench-ikev2', done['left'])
        self.assertEqual(foreign.read_text(), 'keep')
        self.assertEqual((self.root / 'proc/sys/net/ipv4/ip_forward').read_text().strip(), '0')
        self.assertEqual((self.control / 'ufw').read_text(), 'allow 22/tcp\n')
        self.assertEqual((self.control / 'pkgs').read_text().strip(), 'curl')
        shutil.rmtree(foreign.parent)
        self.assertEqual(asyncio.run(ikev2_install.uninstall(self.access))['state'], 'absent')

    def test_refusals(self):
        review = self.preview()
        with self.assertRaisesRegex(UnblockError, 'review_changed'):
            asyncio.run(ikev2_install.install(self.access, self.plan, confirm='0' * 64))

        (self.root / 'proc/net/udp').write_text(
            'sl local rem st\n1: 00000000:01F4 00000000:0000 07 0:0 00:0 0 0 0 777 1\n'
        )
        with self.assertRaisesRegex(UnblockError, 'port_busy'):
            self.preview()

        (self.root / 'etc/os-release').write_text('ID=alpine\n')
        with self.assertRaisesRegex(UnblockError, 'debian_or_ubuntu_required'):
            self.preview()

        (self.root / 'etc/os-release').write_text('ID=ubuntu\nID_LIKE=debian\n')
        (self.root / 'proc/net/udp').write_text('sl local rem st\n')
        program = ikev2_install._program()
        code = f'import sys;exec(sys.stdin.buffer.read({len(program)}))'
        import fcntl
        with open(self.root / 'run/proxy-workbench-ikev2.lock', 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            res = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, timeout=10,
                                 input=program + json.dumps(dict(action='remove')).encode() + b'\n')
        self.assertEqual(json.loads(res.stdout), dict(error='busy', detail=None))


class CliIntegrationTests(terminal.Case):
    def test_cli_end_to_end(self):
        key_file = self.data / 'id_ed25519'
        key_file.write_bytes(Ed25519PrivateKey.generate().private_bytes(
            Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
        key_file.chmod(0o600)
        profile_out = self.data / 'iphone.mobileconfig'
        ipad_out = self.data / 'ipad.mobileconfig'

        fake_review = ikev2_install.Review(
            changes=(dict(action='install_packages', packages=list(ikev2.PACKAGES)),),
            warnings=('ca_profile_required',),
            system=dict(id='ubuntu', version='24.04'),
            host_fingerprint='SHA256:test',
            packages=ikev2.PACKAGES,
            confirm='abc123',
            before={},
        )
        with (
            patch.object(ikev2_install, 'preview', AsyncMock(return_value=fake_review)),
            patch.object(ikev2_install, 'install', AsyncMock(return_value=dict(state='installed', changes=1, warnings=[], terminated=[]))),
            patch.object(ikev2_install, 'sync', AsyncMock(return_value=dict(state='installed', changes=1, warnings=[], terminated=['11']))),
            patch.object(ikev2_install, 'status', AsyncMock(return_value=dict(installed=True, active=True, listening=True, current=True))),
            patch.object(ikev2_install, 'uninstall', AsyncMock(return_value=dict(state='removed', left=[]))),
        ):
            base_args = ('--host', '203.0.113.10', '--identity', str(key_file), '--host-key', HOST_KEY)
            preview = self.json('ikev2', 'preview', *base_args)
            self.assertEqual(preview['packages'], list(ikev2.PACKAGES))

            # Refuses without --yes.
            self.assertEqual(self.json('ikev2', 'install', *base_args, code=1)['code'], 'confirm_required')

            installed = self.json('ikev2', 'install', *base_args, '--yes', '--output', str(profile_out))
            self.assertEqual(installed['state'], 'installed')
            self.assertTrue(profile_out.is_file())
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(profile_out.stat().st_mode), 0o600)

            st = self.json('ikev2', 'status')
            self.assertTrue(st['listening'])
            self.assertIn('The IKEv2 server works.', self.run_cli('ikev2', 'status')[0])
            ikev2_install.status.return_value = dict(installed=True, active=True, listening=True, firewall=False)
            self.assertIn('firewall rules are missing', self.run_cli('ikev2', 'status')[0])

            # Two years later: the next installation makes a new certificate for the same profiles.
            place, later = self.data / 'unblock/ikev2.json', time.time() + 760 * 86400
            old = ikev2.load_plan(place)
            ikev2_install.status.return_value = dict(installed=True, active=True, listening=True, firewall=True)
            with patch.object(ikev2, 'time', SimpleNamespace(time=lambda: later)):
                self.assertIn('certificate ends: 5', self.run_cli('ikev2', 'status')[0])
                self.json('ikev2', 'install', *base_args, '--yes')
                self.assertIn('The IKEv2 server works.\n', self.run_cli('ikev2', 'status')[0])
            new = ikev2.load_plan(place)
            self.assertEqual((new.ca_certificate, new.devices), (old.ca_certificate, old.devices))
            self.assertEqual(ikev2.days_left(new, now=later), 818)

            added = self.json('ikev2', 'add', 'iPad', '--platform', 'ipad', '--output', str(ipad_out))
            self.assertEqual(added['device']['name'], 'iPad')
            self.assertTrue(ipad_out.is_file())

            devices = self.json('ikev2', 'devices')
            self.assertEqual([d['name'] for d in devices['devices']], ['iPhone', 'iPad'])

            self.assertEqual(self.json('ikev2', 'revoke', 'iPad', code=1)['code'], 'confirm_required')
            revoked = self.json('ikev2', 'revoke', 'iPad', '--yes')
            self.assertEqual(revoked['revoked'], 'iPad')
            self.assertEqual(revoked['terminated'], ['11'])

            self.assertEqual(self.json('ikev2', 'remove', code=1)['code'], 'confirm_required')
            removed = self.json('ikev2', 'remove', '--yes')
            self.assertEqual(removed['state'], 'removed')


if __name__ == '__main__':
    unittest.main()
