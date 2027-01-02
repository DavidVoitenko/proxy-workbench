"""Update the published Android packages of old versions on an emulator and compare everything a person would miss.

    python packaging/upgrade/phone.py --build BUILD_FOLDER --new NEW.apk --out phone.json SERIAL 4.3.0 4.5.0 4.6.1 4.7.0

Android replaces an app only with one of the same signer, and the key of the releases is not here. So the published package
gets the throw-away signature of the new build. Its contents are compared before and after: nothing else of it changes.

Two rounds for each version. In the first one the phone is connected to a server of our own when the update arrives, and nobody
touches it afterwards. In the second one the app has every setting that the version knows, several keys and a neutral icon.

Only for a fresh emulator of Google without the store: it lets `adb root` read what the app has saved.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging'), str(ROOT / 'native/android-vpn/tests/device'), str(Path(__file__).resolve().parent)]

from computer import Lost, fetched, require, say, wait  # noqa: E402
import person  # noqa: E402
import release_start  # noqa: E402
import remote  # noqa: E402

APP, MAIN = release_start.APP, release_start.MAIN
HOME = f'/data/data/{APP}'
#: The choices of a person in the words of the app, file by file. The names and the kinds come from its own source.
CHOICES = {
    'screen': {'welcome': True, 'country': 'NL', 'countries': 'NAME', 'strangers': False, 'services': 'chatgpt,claude',
               'must': 'forum.example.com', 'language': 'de', 'theme': 'light'},
    'guard': {'level': 'SEALED', 'first': 'PL', 'own_later': False},
    'safety': {'ask_own': True, 'checked_only': True},
    'rotate': {'intervalMinutes': 30},
    'quick': {'recent': 'NL,DE', 'recentHidden': False},
    'autonet': {'wifiStrange': True, 'mobile': True, 'homeAction': 'TURN_OFF_AUTO'},
    'update': {'on': False},
    'phone': {'simple': True, 'road': True, 'saving': True},
    'discreet': {'lock': False, 'delay': '5m'},
}
#: Since when a file exists. Everything else is as old as the oldest version here.
SINCE = {'phone': '4.5.0'}
#: What the app itself writes anew: counters, moments, what it has seen of servers.
PASSING = re.compile(r'(traffic|lists_http|servers|networks|met|reserve)/|service/(seen|exit_seen|crash_new|notice|last|on|recovery)|update/(at|noted|notice_token|version|'
                     r'source|since|ready|ready_sha256|refused)|screen/(permitted|auto_pick)|project/|quick/recent$|safety/(resume|proven|bad)')
OWN = [line for line in person.KEYS.splitlines() if line.startswith(('vless', 'vmess', 'trojan', 'hysteria2'))]
NAMES = ('Home Reality', 'Trojan', 'Hysteria')


class Signer:
    """One throw-away key for the old and the new package."""

    def __init__(self, build, work):
        self.build, self.work = Path(build), Path(work)
        self.apksig = self.build.parent / 'apksig.jar'
        self.password = secrets.token_urlsafe(32)
        self.key = self.work / 'throw-away.p12'
        subprocess.run(['keytool', '-genkeypair', '-alias', 'test', '-keystore', self.key, '-storetype', 'PKCS12', '-storepass:env', 'PWB_KEY',
                        '-dname', 'CN=Workbench update check only', '-validity', '2', '-keyalg', 'RSA', '-keysize', '3072'], check=True,
                       stdin=subprocess.DEVNULL, env={**os.environ, 'PWB_KEY': self.password})
        subprocess.run(['javac', '-cp', self.apksig, '-d', self.work, ROOT / 'native/android-vpn/tests/TestApk.java'], check=True)

    def sign(self, source, name):
        target = self.work / name
        subprocess.run(['java', '-cp', f'{self.apksig}:{self.work}', 'TestApk', source, target, self.key], check=True,
                       input=self.password.encode('ascii'), stdout=subprocess.DEVNULL)
        with zipfile.ZipFile(source) as before, zipfile.ZipFile(target) as after:
            require([(row.filename, row.CRC) for row in before.infolist() if not row.filename.startswith('META-INF/')]
                    == [(row.filename, row.CRC) for row in after.infolist()], f'{name}: another signature has changed the contents')
        return target


class Phone(remote.Device):
    def open(self):
        self.shell('am', 'start', '-W', '-n', f'{APP}/{MAIN}')
        time.sleep(4)

    def stop(self):
        self.shell('am', 'force-stop', APP)
        time.sleep(1)

    def install(self, apk):
        out = self.adb('install', '-r', str(apk), check=False, timeout=240)
        require('Success' in out, f'Android refuses the package: {out[-300:]}')

    def version(self):
        return re.search(r'versionName=(\S+)', self.shell('dumpsys', 'package', APP))[1]

    def allow(self):
        self.shell('appops', 'set', APP, 'ACTIVATE_VPN', 'allow')
        self.shell('pm', 'grant', APP, 'android.permission.POST_NOTIFICATIONS', check=False)

    def saved(self):
        """Every saved value as `file/name`, and the encrypted files by their checksum."""
        found = {}
        for file in self.shell('ls', f'{HOME}/shared_prefs', check=False).split():
            if not file.endswith('.xml'):
                continue
            for row in ET.fromstring(self.shell('cat', f'{HOME}/shared_prefs/{file}')):
                value = row.get('value') if row.tag != 'string' else row.text or ''
                if row.tag == 'set':
                    value = sorted(item.text or '' for item in row)
                found[f'{file[:-4]}/{row.get("name")}'] = [row.tag, value]
        for line in self.shell(f'cd {HOME}/no_backup && sha256sum * 2>/dev/null', check=False).splitlines():
            total, _, name = line.partition('  ')
            if len(total) == 64:
                found['sealed/' + name] = ['file', total]
        return found

    def choose(self, choices):
        """Write the choices into the files of the stopped app, beside what it has written itself."""
        owner = self.shell('stat', '-c', '%U:%G', HOME)
        for name, values in choices.items():
            path = f'{HOME}/shared_prefs/{name}.xml'
            old = self.shell('cat', path, check=False)
            root = ET.fromstring(old) if old.startswith('<?xml') else ET.Element('map')
            for key, value in values.items():
                for row in [row for row in root if row.get('name') == key]:
                    root.remove(row)
                kind = {bool: 'boolean', int: 'int', str: 'string'}[type(value)]
                row = ET.SubElement(root, kind, name=key)
                if kind == 'string':
                    row.text = value
                else:
                    row.set('value', str(value).lower())
            with tempfile.NamedTemporaryFile('w', suffix='.xml', encoding='utf-8') as file:
                file.write("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n" + ET.tostring(root, encoding='unicode'))
                file.flush()
                self.adb('push', file.name, '/data/local/tmp/choice.xml')
            self.shell(f'mkdir -p {HOME}/shared_prefs && cp /data/local/tmp/choice.xml {path} && chown {owner} {HOME}/shared_prefs {path} '
                       f'&& chmod 660 {path} && restorecon -R {HOME}/shared_prefs')

    def give(self, text):
        """Keys from another app, by its button "Share"."""
        self.shell('am', 'start', '-W', '-a', 'android.intent.action.SEND', '-t', 'text/plain', '--es', 'android.intent.extra.TEXT',
                   shlex.quote(text), '-n', f'{APP}/{MAIN}')

    def tap(self, *wanted, seconds=60):
        """The first control with one of these words. A number in them can be any."""
        pattern = re.compile('|'.join(re.sub(r'%(?:\d\\\$)?[sd]', '.{1,12}', re.escape(text)) for text in wanted))

        def there():
            # The place and not the node: a node without children counts as nothing.
            return next((remote.bounds(node) for node in self.nodes() if pattern.fullmatch(node.get('text') or '')
                         or pattern.fullmatch(node.get('content-desc') or '')), None)
        left, top, right, bottom = wait(there, f'the app does not show {wanted[0]!r}: ' + str(self.words())[:600],
                    seconds, 1)
        self.shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
        time.sleep(1.5)

    def words(self):
        return [remote.words_of(node) for node in self.nodes() if remote.words_of(node)]

    def carries(self, own, seconds):
        """Whether the page of our server comes through the VPN of the app, and after how many seconds."""
        ask, began = release_start._request(own.page) + ' 2>/dev/null || true', time.monotonic()
        while own.text not in self.shell(ask):
            require(time.monotonic() - began < seconds, 'no page comes through the VPN of the app')
            time.sleep(1)
        return round(time.monotonic() - began, 1)

    def broken(self):
        return [line[:300] for line in self.adb('logcat', '-d', check=False).splitlines()
                if remote.BROKEN.search(line) and ('proxyworkbench' in line or 'libowned' in line)]

    def launcher(self):
        """The icon that the start screen shows for the app."""
        rows = self.shell('cmd', 'package', 'query-activities', '--brief', '-a', 'android.intent.action.MAIN', '-c',
                          'android.intent.category.LAUNCHER').split()
        return sorted(row.partition('/')[2] for row in rows if row.startswith(APP + '/'))


def texts(name):
    """One text of the app in every language: an old version may not know the chosen one."""
    found = []
    for folder in sorted((ROOT / 'native/android-vpn/res').glob('values*')):
        if text := remote.words(folder.name).get(name):
            found.append(text)
    return tuple(dict.fromkeys(found))


def during_a_connection(device, old, new, report):
    """The update arrives while the VPN is on, and nobody touches the phone afterwards."""
    device.adb('uninstall', APP, check=False)
    device.install(old)
    device.allow()
    with release_start.server() as own:
        device.give('\n'.join([own.key('10.0.2.2'), *OWN[:1]]))
        device.tap(*texts('review_add'), *texts('review_add_all'))
        try:
            report['connects'] = device.carries(own, 150)
        except Lost:
            print('\n'.join(device.words()), flush=True)
            raise
        before = device.saved()
        require(before.get('service/on') == ['boolean', 'true'], f'the old version does not remember the connection: {before.get("service/on")}')
        device.shell('input', 'keyevent', 'KEYCODE_HOME')
        began = time.monotonic()
        device.install(new)
        report['install'] = round(time.monotonic() - began, 1)
        report['again'] = device.carries(own, 120)
        lost = missing(before, device.saved())
        device.open()
        time.sleep(3)
        with suppress(SystemExit):                  # A page with a running clock is not always still enough to be read.
            report['page'] = device.words()[:12]
        report['carries_with_open_page'] = device.carries(own, 30)
        device.shell('am', 'startservice', '-n', f'{APP}/org.proxyworkbench.vpn.TunnelService', '-a', 'vpn.stop')
        wait(lambda: 'InterfaceName: tun' not in device.shell('dumpsys', 'connectivity'), 'the VPN stays after Stop', 40)
    return lost


def missing(before, after):
    lost = []
    for name, value in before.items():
        if PASSING.search(name) or name.startswith('sealed/'):
            # `core-...` holds the last words of a running core for a report, and every start deletes it, see state/Crash.java.
            if name.startswith('sealed/') and not name.startswith('sealed/core-') and name not in after:
                lost.append(f'{name}: gone')
            continue
        if after.get(name) != value:
            lost.append(f'{name}: {value} -> {after.get(name)}')
    return lost


def every_choice(device, old, new, version, report):
    """All settings, several keys and a neutral icon, without a connection."""
    device.adb('uninstall', APP, check=False)
    device.install(old)
    device.allow()
    device.open()
    device.give('\n'.join(OWN))
    device.tap(*texts('review_add'), *texts('review_add_all'))
    time.sleep(6)
    device.shell('am', 'startservice', '-n', f'{APP}/org.proxyworkbench.vpn.TunnelService', '-a', 'vpn.stop')
    time.sleep(4)
    device.stop()
    number = tuple(map(int, version.split('.')))
    device.choose({name: values for name, values in CHOICES.items() if number >= tuple(map(int, SINCE.get(name, '0').split('.')))})
    device.choose({'discreet': {'appearance': 'notes'}})
    device.shell('pm', 'disable', f'{APP}/org.proxyworkbench.vpn.DiscreetDefault')
    device.shell('pm', 'enable', f'{APP}/org.proxyworkbench.vpn.DiscreetNotes')
    device.open()
    device.stop()
    before, icon = device.saved(), device.launcher()
    wanted = {f'{name}/{key}' for name, values in CHOICES.items() for key in values if number >= tuple(map(int, SINCE.get(name, '0').split('.')))}
    report['not_kept_by_the_old_version'] = sorted(key for key in wanted if key not in before)
    report['sealed'] = sorted(name for name in before if name.startswith('sealed/'))
    require(any(name.startswith('sealed/open') for name in report['sealed']), f'the keys are not saved: {report["sealed"]}')
    device.install(new)
    device.open()
    lost = missing(before, device.saved())
    # The sealed list must still open: with another key of Android it would be there and useless.
    device.stop()
    device.shell('am', 'start', '-W', '-n', f'{APP}/{MAIN}')
    time.sleep(4)
    shown = own_servers(device)
    report['shown'] = [name for name in NAMES if any(name in word for word in shown)]
    lost += [f'the server {name} is not in the list: {shown[:30]}' for name in NAMES if not any(name in word for word in shown)]
    if device.launcher() != icon:
        lost.append(f'the icon on the start screen: {icon} -> {device.launcher()}')
    return lost


def own_servers(device):
    """The list of own servers: More, My own server or proxy. Returns the words of its pages."""
    # The simple look has one button, and this row leads to everything else.
    if any(word in texts('phone_full') for word in device.words()):
        device.tap(*texts('phone_full'))
    device.tap(*texts('more'))
    found = []
    for _ in range(8):
        row = next((word for word in device.words() if word.startswith(texts('help_own_server'))), None)
        if row:
            device.tap(row)
            break
        device.shell('input', 'swipe', '400', '1500', '400', '700', '300')
        time.sleep(1)
    device.tap(*texts('own_all'))
    for _ in range(4):
        found += [word for word in device.words() if word not in found]
        device.shell('input', 'swipe', '400', '1500', '400', '700', '300')
        time.sleep(1)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('serial')
    parser.add_argument('versions', nargs='+')
    parser.add_argument('--build', type=Path, required=True, help='the folder in which build.sh has prepared the new package')
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        parser.error('Only for a machine of GitHub')
    device = Phone(args.serial)
    require('1' in (device.shell('getprop', 'ro.boot.qemu'), device.shell('getprop', 'ro.kernel.qemu')), 'Only for an emulator')
    device.adb('root')
    time.sleep(3)
    device.adb('wait-for-device')
    work = Path(tempfile.mkdtemp(prefix='pwb-phone-'))
    signer = Signer(args.build, work)
    new = signer.sign(args.new, 'new.apk')
    say(f'the new package: {hashlib.sha256(new.read_bytes()).hexdigest()[:16]}')
    rows = []
    for version in args.versions:
        name = f'workbench-vpn-{version}-android-x86_64.apk'
        old = signer.sign(fetched(version, name, work / 'files', name + '.sha256'), f'old-{version}.apk')
        for way in ('during a connection', 'every choice'):
            row = dict(version=version, way=way, lost=[])
            device.adb('logcat', '-c', check=False)
            say(f'== {version}, {way}')
            try:
                row['lost'] += (during_a_connection(device, old, new, row) if way == 'during a connection'
                                else every_choice(device, old, new, version, row))
                row['now'] = device.version()
            except (Exception, SystemExit) as exc:
                traceback.print_exc()
                row['lost'].append(f'{type(exc).__name__}: {exc}')
            row['lost'] += device.broken()[:10]
            rows.append(row)
            for line in row['lost']:
                say('LOST ' + line)
            say(json.dumps({key: value for key, value in row.items() if key != 'lost'}, ensure_ascii=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dict(system='android', rows=rows), ensure_ascii=False, indent=1), encoding='utf-8')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as output:
            output.write('### Android\n\n')
            for row in rows:
                output.write(f'- {row["version"]}, {row["way"]}: {"nothing is lost" if not row["lost"] else ""}\n')
                output.writelines(f'  - {line}\n' for line in row['lost'])
    return int(any(row['lost'] for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
