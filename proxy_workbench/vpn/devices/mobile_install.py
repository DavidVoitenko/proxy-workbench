"""Explicit USB installation of one verified mobile-kit APK. No pairing or app launch."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile

from proxy_workbench.delivery import delivery_signature, offline_delivery, offline_kit
from . import mobile_kit
from .. import distribution as files
from ..exits import VpnError


_SERIAL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,126}')
_PACKAGE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+')
_VERSION = re.compile(r'[0-9]{1,10}')
_FAILURES = {
    'INSTALL_FAILED_VERSION_DOWNGRADE': 'downgrade_refused',
    'INSTALL_FAILED_ALREADY_EXISTS': 'already_installed',
    'INSTALL_FAILED_UPDATE_INCOMPATIBLE': 'incompatible_update',
    'INSTALL_FAILED_INSUFFICIENT_STORAGE': 'insufficient_storage',
    'INSTALL_FAILED_USER_RESTRICTED': 'device_policy_refused',
    'INSTALL_FAILED_INVALID_APK': 'invalid_apk',
    'INSTALL_FAILED_VERIFICATION_FAILURE': 'android_verification_failed',
    'INSTALL_FAILED_ABORTED': 'installation_cancelled',
}


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _tools(folder, sdk, build_tools, java_home):
    if (not sdk.is_absolute() or not java_home.is_absolute()
            or not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}', build_tools)):
        raise VpnError('invalid_tool_location')
    suffix = '.exe' if os.name == 'nt' else ''
    build = sdk / 'build-tools' / build_tools
    paths = dict(adb=sdk / 'platform-tools' / ('adb' + suffix),
                 aapt=build / ('aapt2' + suffix), java=java_home / 'bin' / ('java' + suffix),
                 signer=build / 'lib/apksigner.jar')
    for key, path in paths.items():
        path = delivery_signature._external(folder, path)
        files._safe(path.lstat(), private=False)
        if key != 'signer' and not os.access(path, os.X_OK):
            raise VpnError('android_tools_unavailable')
        paths[key] = path
    return paths


def _tool_stamps(paths):
    return {key: offline_delivery._file_stamp(files._local(path).lstat()) for key, path in paths.items()}


def _server_ready(protocol):
    # Refuse before calling adb if no existing local server answers its
    # read-only smart-socket version query. Never request pairing or startup.
    try:
        with socket.create_connection(('127.0.0.1', 5037), timeout=3) as sock:
            sock.sendall(b'000chost:version')
            with sock.makefile('rb') as reply:
                response = reply.read(12)
                if not re.fullmatch(rb'OKAY0004[0-9a-fA-F]{4}', response):
                    raise VpnError('adb_server_required')
                if int(response[-4:], 16) != protocol:
                    raise VpnError('adb_server_version_mismatch')
    except OSError:
        raise VpnError('adb_server_required') from None


class _Tools:
    def __init__(self, work, paths):
        self.work = work
        self.paths = paths
        self.stamps = _tool_stamps(paths)
        # No inherited serial, server address, vendor keys, Java options, proxy
        # settings or application credentials. Only the pre-existing server
        # owns the device connection.
        self.env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
        self.env.update(HOME=str(work), USERPROFILE=str(work), TMPDIR=str(work), TEMP=str(work),
                        TMP=str(work), LANG='C', LC_ALL='C', ADB_MDNS_AUTO_CONNECT='0',
                        ANDROID_USER_HOME=str(work), ADB_INSTALL_TIMEOUT='2')
        # Refuse a different protocol before adb could restart a mismatched daemon.
        version = re.match(r'Android Debug Bridge version 1\.0\.([0-9]+)\b', self.run('adb', 'version'))
        if not version:
            raise VpnError('unsupported_adb')
        self.protocol = int(version[1])

    def run(self, tool, *args, apk=None):
        if _tool_stamps(self.paths) != self.stamps:
            raise VpnError('android_tools_changed')
        command = [self.paths[tool], *args]
        if tool == 'adb' and args != ('version',):
            _server_ready(self.protocol)
            command[1:1] = ['-H', '127.0.0.1', '-P', '5037']
        try:
            with tempfile.TemporaryFile(dir=self.work) as out, tempfile.TemporaryFile(dir=self.work) as err:
                proc = subprocess.run(command, cwd=self.work, env=self.env, shell=False, close_fds=True,
                                      stdin=apk if apk is not None else subprocess.DEVNULL,
                                      stdout=out, stderr=err, timeout=180 if apk is not None else 30)
                out.seek(0)
                err.seek(0)
                raw, errors = out.read(2**20 + 1), err.read(65537)
        except subprocess.TimeoutExpired:
            raise VpnError('tool_timeout') from None
        except OSError:
            raise VpnError('android_tools_unavailable') from None
        if len(raw) > 2**20 or len(errors) > 65536:
            raise VpnError('unexpected_tool_output')
        if apk is not None:
            failure = re.search(rb'Failure \[([A-Z_]+)(?:[:\]])', raw + b'\n' + errors)
            if failure:
                return _FAILURES.get(failure[1].decode('ascii'), 'android_install_refused')
            if proc.returncode or raw.strip() != b'Success':
                return 'installation_unconfirmed'
            return 'success'
        if proc.returncode:
            raise VpnError({'adb': 'adb_command_failed', 'aapt': 'invalid_package_metadata',
                            'java': 'apk_signature_failed'}[tool])
        return raw.decode('utf-8', errors='replace').strip()

    def target(self, transport, *args, apk=None):
        return self.run('adb', '-t', transport, *args, apk=apk)

    def device(self, serial):
        lines = self.run('adb', 'devices', '-l').splitlines()
        if not lines or lines[0].strip() != 'List of devices attached':
            raise VpnError('unexpected_device_list')
        rows = [line.split() for line in lines[1:] if line.strip()]
        matches = [row for row in rows if row[0] == serial]
        if len(matches) != 1:
            raise VpnError('device_missing_or_ambiguous')
        row = matches[0]
        if len(row) < 3 or row[1] != 'device':
            raise VpnError('device_not_authorized_or_offline')
        ids = [word for word in row if word.startswith('transport_id:')]
        if (len(ids) != 1 or not re.fullmatch('transport_id:[1-9][0-9]{0,18}', ids[0])
                or sum(other.count(ids[0]) for other in rows) != 1):
            raise VpnError('ambiguous_transport')
        transport = ids[0].partition(':')[2]
        usb = self.target(transport, 'get-devpath')
        if not re.fullmatch(r'usb:[A-Za-z0-9./:_-]{1,180}', usb):
            raise VpnError('physical_usb_required')
        if self.target(transport, 'get-serialno') != serial:
            raise VpnError('device_changed')
        if self.target(transport, 'shell', 'am', 'get-current-user') != '0':
            raise VpnError('primary_user_required')
        build = self.target(transport, 'shell', 'getprop', 'ro.build.fingerprint')
        if not build or not build.isprintable() or len(build) > 512:
            raise VpnError('device_identity_unavailable')
        return transport, _hash(json.dumps([serial, usb, transport, build]).encode())

    def package(self, transport, package_id):
        def find(include_retained):
            flags = ['-u'] if include_retained else []
            text = self.target(transport, 'shell', 'pm', 'list', 'packages', '--user', '0',
                               '--show-versioncode', *flags, package_id)
            versions = []
            for line in text.splitlines():
                match = re.fullmatch(r'package:([A-Za-z0-9_.]+)\s+versionCode:([0-9]{1,19})', line.strip())
                if not match:
                    raise VpnError('package_state_unavailable')
                if match[1] == package_id:
                    versions.append(int(match[2]))
            if len(versions) > 1:
                raise VpnError('package_state_unavailable')
            return versions[0] if versions else None

        installed = find(False)
        if find(True) != installed:
            raise VpnError('retained_package_or_state_changed')
        return installed

    def inspect(self, path, package_id, cert):
        output = self.run('java', '-Duser.home=' + str(self.work), '-Djava.io.tmpdir=' + str(self.work),
                          '-Duser.language=en', '-jar', self.paths['signer'], 'verify', '--verbose',
                          '--print-certs', path)
        digests = re.findall(r'^Signer #[0-9]+ certificate SHA-256 digest: ([a-fA-F0-9]{64})\s*$',
                             output, re.MULTILINE)
        if len(digests) != 1 or not hmac.compare_digest(digests[0].lower(), cert):
            raise VpnError('signer_mismatch')
        rows = [line for line in self.run('aapt', 'dump', 'badging', path).splitlines()
                if line.startswith('package: ')]
        if len(rows) != 1 or ' split=' in rows[0] or ' versionCodeMajor=' in rows[0]:
            raise VpnError('single_apk_required')
        match = re.match(r"package: name='([^']+)' versionCode='([^']+)'(?: |$)", rows[0])
        if not match or match[1] != package_id:
            raise VpnError('package_id_mismatch')
        if not _VERSION.fullmatch(match[2]) or not 1 <= int(match[2]) <= 2147483647:
            raise VpnError('invalid_version_code')
        return int(match[2])


def _copy_verified(path, output, digest):
    with files._read(files._local(path), private=False) as (source, info):
        if not 22 <= info.st_size <= mobile_kit.MAX_APK:
            raise VpnError('invalid_apk')
        files._verify(source, info.st_size, digest, 'apk_mismatch', output)
        output.flush()
        return info.st_size


def install(folder, *, serial, package_id, cert_sha256, sdk, build_tools, java_home,
            confirm=None, confirm_serial=None, allow_update=False, **trust):
    if (not _SERIAL.fullmatch(serial) or serial.startswith('emulator-') or '_adb-tls-' in serial
            or len(package_id) > 255 or not _PACKAGE.fullmatch(package_id)):
        raise VpnError('invalid_device_or_package')
    if (confirm is None) != (confirm_serial is None) or (confirm is not None and
            (confirm_serial != serial or not re.fullmatch('[a-f0-9]{64}', confirm))):
        raise VpnError('invalid_confirmation')
    certificate = mobile_kit._digest(cert_sha256)
    verified = mobile_kit.verify(folder, **trust)
    with offline_kit._errors('android_tools_unavailable'), tempfile.TemporaryDirectory(prefix='pwb-install-') as tmp:
        work = Path(tmp).resolve()
        folder = files._local(folder)
        tools = _Tools(work, _tools(folder, sdk, build_tools, java_home))
        local = work / mobile_kit.APK
        with local.open('xb') as output:
            size = _copy_verified(folder / mobile_kit.APK, output, verified['apk_sha256'])
        version = tools.inspect(local, package_id, certificate)
        transport, fingerprint = tools.device(serial)
        current = tools.package(transport, package_id)
        if current is not None:
            if current > version:
                raise VpnError('downgrade_refused')
            if current == version:
                raise VpnError('already_installed')
            if not allow_update:
                raise VpnError('update_consent_required')
        elif allow_update:
            raise VpnError('update_target_missing')
        plan = dict(verified, apk_certificate_verified=True, signer_sha256=certificate,
                    device_fingerprint=fingerprint, package_id=package_id, installed_version_code=current,
                    target_version_code=version, action='install' if current is None else 'update')
        token = _hash(json.dumps(['mobile-kit/usb-install/v1', plan, tools.stamps],
                                 sort_keys=True, separators=(',', ':')).encode())
        if confirm is None:
            return dict(plan, preview=True, install_preview=token, attempted=False)
        if not hmac.compare_digest(confirm, token):
            raise VpnError('preview_changed')

        # The package manager receives a private, independently hashed file
        # descriptor. Neither adb nor Android reopens the caller's pathname.
        with tempfile.TemporaryFile(dir=work) as stream:
            if _copy_verified(local, stream, verified['apk_sha256']) != size:
                raise VpnError('apk_mismatch')
            stream.seek(0)
            if mobile_kit.verify(folder, **trust) != verified:
                raise VpnError('kit_changed')
            if (tools.device(serial) != (transport, fingerprint)
                    or tools.package(transport, package_id) != current
                    or tools.target(transport, 'get-serialno') != serial):
                raise VpnError('preview_changed')
            # -R refuses replacement. Only an explicitly approved higher
            # version may use -r (keep data). No uninstall, -d, -g or launch.
            result = dict(plan, preview=False, attempted=True, ok=False, installed=None,
                          code='installation_unconfirmed')
            try:
                status = tools.target(transport, 'shell', '-T', '-e', 'none', 'cmd', 'package',
                                      'install', '-R' if current is None else '-r',
                                      '--user', '0', '-S', str(size), '-', apk=stream)
                if status != 'success':
                    return dict(result, code=status)
                if (tools.device(serial) != (transport, fingerprint)
                        or tools.package(transport, package_id) != version):
                    return result
            except (OSError, ValueError, KeyboardInterrupt):
                # The device may still finish after a timeout or disconnect.
                return result
        return dict(result, ok=True, installed=True, code='installed' if current is None else 'updated',
                    installed_version_code=version)
