# SPDX-License-Identifier: GPL-3.0-only
"""Standard-library unit tests for native/android-vpn/release/release.py."""
import contextlib, hashlib, importlib.util, os, re, tempfile, unittest, warnings, zipfile
from pathlib import Path
from unittest import mock
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('android_vpn_release', ROOT / 'native/android-vpn/release/release.py')
assert SPEC is not None and SPEC.loader is not None
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)
ENTRIES = {'AndroidManifest.xml': b'manifest-payload-data', 'classes.dex': b'classes-dex-payload-data',
           'lib/arm64-v8a/libowned.so': b'native-lib-payload-data', 'lib/arm64-v8a/libtor.so': b'tor-payload-data',
           'assets/licenses-tor.txt': b'tor-license-payload-data', 'resources.arsc': b'resources-arsc-payload-data',
           'assets/LICENSE': b'license-payload-data', 'assets/public_sources.json': b'{"sources":[]}', 'assets/service_sets.json': b'{"presets":[]}',
           'assets/whitelist_data.json': b'{"sources":[1]}', 'assets/seed_servers.json': b'{"schema":1,"open":[{"type":"ss"}]}',
           'assets/proxy_lists.json': b'{"schema":1}', 'assets/direct_sites.json': b'{"schema":1}', 'assets/contacts.json': b'{"mail":""}',
           'assets/help_tree.json': b'{"tree":[]}'}
ENTRIES['assets/THIRD_PARTY_NOTICES.txt'] = b'notices'
PICTURE = b'\x03\x00\x08\x00compiled-picture-payload'
SOURCE = ROOT / 'native/android-vpn/res'
ENTRIES.update({name: PICTURE if path.suffix == '.xml' else path.read_bytes() for name, path in release.PICTURES.items()})
ART = 'res/drawable-nodpi-v4/art_server.webp'
ENV = {'PWB_ANDROID_KEYSTORE_BASE64': 'not-decoded', 'PWB_ANDROID_STORE_PASSWORD': 'not-used'}
DEBUG = 'A: android:debuggable(0x0101000f)=(type 0x12)0xffffffff'

def write_apk(path, entries, *, duplicate=None, corrupt=False):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
        if duplicate is not None:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                archive.writestr(duplicate, entries[duplicate])
    if corrupt:
        raw = bytearray(path.read_bytes())
        raw[raw.index(next(iter(entries.values())))] ^= 0xFF
        path.write_bytes(raw)

def make_badging(name='3.3.3', code=3_003_003, package=release.PACKAGE, activity=None, native_code='arm64-v8a', min_sdk='26', target_sdk='35'):
    act = f'{package}.DiscreetDefault' if activity is None else activity
    return '\n'.join((f"package: name='{package}' versionCode='{code}' versionName='{name}'", f"minSdkVersion:'{min_sdk}'",
                      f"targetSdkVersion:'{target_sdk}'", f"launchable-activity: name='{act}' label='Workbench VPN'", f"native-code: '{native_code}'"))

def make_xmltree(extra='', permission='android.permission.BIND_VPN_SERVICE', alias='.DiscreetDefault', target=None):
    target_name = f'{release.PACKAGE}.MainActivity' if target is None else target
    lines = ['E: manifest', '  E: application', '    A: android:allowBackup(0x01010280)=false',
             '    A: android:dataExtractionRules(0x0101063e)=@0x7f080000'] + ([f'    {extra}'] if extra else [])
    lines += ['    E: activity-alias', f'      A: android:name="{alias}"', f'      A: android:targetActivity="{target_name}"']
    return '\n'.join(lines + (['    E: service', f'      A: android:permission="{permission}"'] if permission else []))

def make_aapt(badging, tree, expected_apk=None):
    def check_output(cmd, text=True):
        apk = Path(cmd[3])
        if expected_apk is not None and apk != expected_apk: raise AssertionError(f'Unexpected APK path passed to aapt: {apk}')
        if not apk.exists(): raise FileNotFoundError(apk)
        if cmd[2] in ('badging', 'xmltree'): return badging if cmd[2] == 'badging' else tree
        raise AssertionError(f'Unexpected aapt command: {cmd}')
    return check_output
#: The illustrations of the phone and their width in pixels, or the height of one that is taller than wide.
ILLUSTRATIONS = {'launcher_sphere': 432, 'aurora': 1080, 'night': 1080, 'art_welcome': 960, 'art_heart': 220,
                 **dict.fromkeys(('art_blocked', 'art_empty', 'art_gift', 'art_open', 'art_server', 'art_share', 'art_trouble'), 640)}
#: By day the main page has the light of all other pages behind it, so this scene has one form. The icon has one too.
ONE_FORM = {('drawable-night-nodpi', 'launcher_sphere')}

def webp(data):
    """The chunks of a WebP file."""
    at = 12
    while at < len(data):
        size = int.from_bytes(data[at + 4:at + 8], 'little')
        yield data[at:at + 4], data[at + 8:at + 8 + size]
        at += 8 + size + size % 2

def swap_entry(old, new): return {new if k == old else k: v for k, v in ENTRIES.items()}
class VersionTests(unittest.TestCase):
    def test_valid_tags_and_boundaries(self):
        cases = (('v1.0.0', ('1.0.0', 1_000_000)), ('v3.3.3', ('3.3.3', 3_003_003)), ('v1.999.999', ('1.999.999', 1_999_999)),
                 ('v2099.999.999', ('2099.999.999', 2_099_999_999)), ('v2100.0.0', ('2100.0.0', 2_100_000_000)))
        for tag, expected in cases:
            with self.subTest(tag=tag):
                self.assertEqual(release.version(tag), expected)
    def test_rejects_invalid_and_dangerous_tags(self):
        bad = ('', '1.0.0', 'V1.0.0', 'v0.0.1', 'v0.1.0', 'v01.0.0', 'v1.00.0', 'v1.0.01', 'v1.0', 'v1.0.0.0', 'v1.1000.0',
               'v1.0.1000', 'v10000.0.0', 'v-1.0.0', 'v1.0.0-alpha.1', 'v1.0.0-rc1', 'v1.0.0+build', ' v1.0.0',
               'v1.0.0 ', 'v1.0.0\n', 'v1.0.0/../x', '../v1.0.0', 'v1.0.0;id', 'v1.0.0$(id)', 'v\u0661.0.0')
        for tag in bad:
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, 'stable vMAJOR.MINOR.PATCH'):
                release.version(tag)
    def test_rejects_version_code_over_limit(self):
        for tag in ('v2100.0.1', 'v2101.0.0', 'v9999.999.999'):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, 'versionCode limit'): release.version(tag)
class ManifestTests(unittest.TestCase):
    def test_generates_versioned_manifest_without_test_or_debug_flags(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / 'AndroidManifest.xml'
            release.manifest('v3.3.3', target)
            text = target.read_text(encoding='utf-8')
        root, ns = ET.fromstring(text), f'{{{release.NS}}}'
        app, sdk = root.find('application'), root.find('uses-sdk')
        service = app.find('service') if app is not None else None
        self.assertTrue(text.startswith('<?xml ') and app is not None and sdk is not None and service is not None)
        self.assertTrue(all(s in text for s in ('android:versionName="3.3.3"', 'android:versionCode="3003003"')) and
                        all(s not in text for s in ('android:testOnly', 'android:debuggable')))
        self.assertEqual((root.get('package'), root.get(f'{ns}versionName'), root.get(f'{ns}versionCode'),
                          app.get(f'{ns}testOnly'), app.get(f'{ns}debuggable'), sdk.get(f'{ns}minSdkVersion'),
                          sdk.get(f'{ns}targetSdkVersion'), service.get(f'{ns}permission')),
                         (release.PACKAGE, '3.3.3', '3003003', None, None, '26', '35', 'android.permission.BIND_VPN_SERVICE'))
    def test_rejects_test_only_and_wrong_package_manifest(self):
        src = (release.HERE.parent / 'AndroidManifest.xml').read_text(encoding='utf-8')
        cases = (('testOnly-true', '<application ', '<application android:testOnly="true" '),
                 ('testOnly-false', '<application ', '<application android:testOnly="false" '),
                 ('wrong-package', f'package="{release.PACKAGE}"', 'package="org.example.vpn"'))
        for label, old, new in cases:
            mutated = src.replace(old, new, 1)
            with self.subTest(case=label), tempfile.TemporaryDirectory() as work:
                self.assertNotEqual(mutated, src)
                release_dir, target = Path(work) / 'release', Path(work) / 'out' / 'AndroidManifest.xml'
                release_dir.mkdir()
                (Path(work) / 'AndroidManifest.xml').write_text(mutated, encoding='utf-8')
                with mock.patch.object(release, 'HERE', release_dir), \
                        self.assertRaisesRegex(ValueError, 'Refusing to release a test app'):
                    release.manifest('v3.3.3', target)
                self.assertFalse(target.exists())
    def test_rejects_invalid_tag_without_writing_target(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / 'AndroidManifest.xml'
            with self.assertRaisesRegex(ValueError, 'stable vMAJOR.MINOR.PATCH'): release.manifest('v1.0.0-rc1', target)
            self.assertFalse(target.exists())
class InspectAndSignTests(unittest.TestCase):
    def _inspect(self, apk, badging, tree):
        with mock.patch.object(release.subprocess, 'check_output', side_effect=make_aapt(badging, tree, apk)):
            return release.inspect(apk, apk.parent / 'aapt2', 'v3.3.3')
    def test_a_package_without_servers_for_the_first_press_is_refused(self):
        for data in (b'{"schema":1,"open":[],"limited":{}}', b'{"schema":1}', b'{"schema":1,"nodes":[]}', b'{"schema":1,"nodes":[{"limited":true}]}'):
            with tempfile.TemporaryDirectory() as work:
                apk = Path(work, 'app.apk')
                write_apk(apk, dict(ENTRIES, **{'assets/seed_servers.json': data}))
                with self.assertRaisesRegex(ValueError, 'no servers for the first press'):
                    self._inspect(apk, make_badging(), make_xmltree())
        release.seeded(b'{"schema":1,"nodes":[{"limited":true},{"limited":false}]}')   # the servers of the computer count too
        build = (ROOT / 'native/android-vpn/build.sh').read_text(encoding='utf-8')
        # Before the engine is built, or the mistake would be told after a quarter of an hour.
        self.assertLess(build.index('release/release.py seeds "$tag" "$out"'), build.index('set -- build -mod=readonly'))

    def test_inspect_accepts_valid_apk_and_returns_entry_hashes(self):
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / 'release-input.apk'
            write_apk(apk, ENTRIES)
            self.assertEqual(self._inspect(apk, make_badging(), make_xmltree()),
                             {k: hashlib.sha256(v).digest() for k, v in ENTRIES.items()})

    def test_backup_policy_must_survive_manifest_compilation_before_signing(self):
        for tree in (make_xmltree().replace('=false', '=true'), make_xmltree().replace('dataExtractionRules', 'unrelated')):
            with self.subTest(tree=tree):
                self._assert_sign_blocked('v3.3.3', ValueError, 'Unexpected Android manifest', tree=tree)

    def test_release_refuses_lists_the_phone_cannot_read(self):
        for data in (b'{"schema":true,"open":[{}]}', b'{"schema":2,"open":[{}]}',
                     b'{"schema":1,"open":"text"}', b'{"schema":1,"open":[false]}',
                     b'{"schema":1,"open":[{}],"nodes":[]}', b'{"schema":1,"nodes":[{"limited":"false"}]}',
                     b'{"schema":1,"open":[],"open":[{}]}', b'{"schema":1,"open":[{}]}' + b' ' * (2 << 20)):
            with self.subTest(size=len(data), prefix=data[:54]), self.assertRaises(ValueError):
                release.seeded(data)
    def test_inspect_rejects_unsafe_manifest_output(self):
        cases = (('testOnly-true', {}, {'extra': 'A: android:testOnly(0x01010272)=(type 0x12)0xffffffff'}),
                 ('testOnly-false', {}, {'extra': 'A: android:testOnly(0x01010272)=(type 0x12)0x0'}),
                 ('debuggable-true', {}, {'extra': DEBUG}),
                 ('debuggable-false', {}, {'extra': 'A: android:debuggable(0x0101000f)=(type 0x12)0x0'}),
                 ('missing-vpn-permission', {}, {'permission': ''}), ('wrong-package', {'package': 'org.example.vpn'}, {}),
                 ('wrong-version-code', {'code': 3_003_002}, {}), ('wrong-version-name', {'name': '3.3.2'}, {}),
                 ('wrong-activity', {}, {'alias': '.DebugActivity'}),
                 ('wrong-abi', {'native_code': 'armeabi-v7a'}, {}), ('wrong-min-sdk', {'min_sdk': '29'}, {}), ('wrong-target-sdk', {'target_sdk': '34'}, {}))
        with tempfile.TemporaryDirectory() as work:
            apk = Path(work) / 'release-input.apk'
            write_apk(apk, ENTRIES)
            for label, b_kw, t_kw in cases:
                with self.subTest(case=label), self.assertRaisesRegex(ValueError, 'Unexpected Android manifest'):
                    self._inspect(apk, make_badging(**b_kw), make_xmltree(**t_kw))
    def test_each_processor_has_a_package_of_its_own(self):
        with tempfile.TemporaryDirectory() as work:
            build = Path(work)
            for kind, abi in release.ABIS.items():
                apk = build / f'release-input-{kind}.apk'
                entries = swap_entry('lib/arm64-v8a/libowned.so', f'lib/{abi}/libowned.so')
                if kind != 'arm64':         # the program tor was tried on this one only
                    entries = {name: data for name, data in entries.items() if name not in ('lib/arm64-v8a/libtor.so', 'assets/licenses-tor.txt')}
                write_apk(apk, entries)
                for other, native in release.ABIS.items():
                    with self.subTest(kind=kind, other=other), \
                            mock.patch.object(release.subprocess, 'check_output', side_effect=make_aapt(make_badging(native_code=native), make_xmltree(), apk)):
                        if other == kind:
                            self.assertEqual(set(release.inspect(apk, build / 'aapt2', 'v3.3.3', kind)), release.contents(kind))
                        else:
                            with self.assertRaisesRegex(ValueError, 'Unexpected'): release.inspect(apk, build / 'aapt2', 'v3.3.3', kind)
            both = make_badging(native_code="arm64-v8a' 'armeabi-v7a")
            with mock.patch.object(release.subprocess, 'check_output', side_effect=make_aapt(both, make_xmltree())), \
                    self.assertRaisesRegex(ValueError, 'Unexpected Android manifest'):
                release.inspect(build / 'release-input-arm64.apk', build / 'aapt2', 'v3.3.3')
            (build / 'release-input-arm64.apk').rename(build / 'release-input.apk')
            self.assertEqual(release.inputs(build), {'arm64': build / 'release-input.apk', 'armv7': build / 'release-input-armv7.apk',
                                                     'x86_64': build / 'release-input-x86_64.apk'})
            (build / 'release-input-armv7.apk').unlink()
            self.assertEqual(set(release.inputs(build)), {'arm64', 'x86_64'})

    def test_the_app_and_the_release_use_the_same_names(self):
        code = (ROOT / 'native/android-vpn/src/update/Updates.java').read_text(encoding='utf-8')
        folders = dict(re.findall(r'folder\.equals\("(\w+)"\) \? "(\w+)"', code))
        self.assertEqual(folders, {'arm': 'armv7', 'x86_64': 'x86_64'})     # the names that Android gives the folders of a core
        self.assertEqual({'arm64', *folders.values()}, set(release.ABIS))
        self.assertIn('"workbench-vpn-" + version + "-android-" + kind + ".apk"', code)

    def test_televisions_can_install_and_start_it(self):
        ns = f'{{{release.NS}}}'
        root = ET.parse(release.HERE.parent / 'AndroidManifest.xml').getroot()
        features = {row.get(ns + 'name'): row.get(ns + 'required') for row in root.findall('uses-feature')}
        for name in ('hardware.touchscreen', 'hardware.faketouch', 'hardware.camera', 'hardware.camera.autofocus', 'software.leanback'):
            self.assertEqual(features['android.' + name], 'false')
        self.assertEqual(root.find('application').get(ns + 'banner'), '@drawable/banner')
        aliases = root.findall('application/activity-alias')
        self.assertEqual(len(aliases), 5)
        enabled = [row.get(ns + 'name') for row in aliases if row.get(ns + 'enabled') == 'true']
        self.assertEqual(enabled, ['.DiscreetDefault'])
        for alias in aliases:
            start = alias.find('intent-filter')
            self.assertIsNotNone(start)
            self.assertEqual({row.get(ns + 'name').rsplit('.', 1)[1] for row in start.findall('category')}, {'LAUNCHER', 'LEANBACK_LAUNCHER'})
            banner_name = alias.get(ns + 'banner').split('/', 1)[1]
            banner = ET.parse(SOURCE / f'drawable/{banner_name}.xml').getroot()
            self.assertEqual((banner.get(ns + 'width'), banner.get(ns + 'height')), ('160dp', '90dp'))

    def test_pictures_are_those_of_the_source(self):
        self.assertIn('res/drawable/ic_layers.xml', release.PAYLOAD)
        self.assertFalse([name for name in release.PAYLOAD if name.startswith('res/values')])
        self.assertIn(ART, release.PAYLOAD)
        self.assertIn('res/drawable-night-nodpi-v8/art_server.webp', release.PAYLOAD)
        self.assertEqual({re.sub(r'-v[48]/', '/', name) for name in release.PAYLOAD if name.startswith('res/') and '/$' not in name},
                         {f'res/{path.relative_to(SOURCE).as_posix()}' for path in SOURCE.rglob('*.*')
                          if not path.parent.name.startswith('values') and not path.name.startswith('.')})
        # aapt2 makes a file of its own of every gradient inside a picture.
        inside = sum(path.read_text('utf-8').count('<aapt:attr ') for path in SOURCE.rglob('*.xml') if not path.parent.name.startswith('values'))
        self.assertGreater(inside, 0)
        self.assertEqual(sum('/$' in name for name in release.PAYLOAD), inside)
        self.assertIn('res/drawable/$site_instagram__0.xml', release.PAYLOAD)
        self.assertEqual({path.suffix for path in release.PICTURES.values()}, {'.xml', '.webp'})

    def test_illustrations_are_known_small_and_say_nothing_about_their_making(self):
        # Every illustration has a form for the dark page and one for the light one. Vectors draw everything else.
        found = {(path.parent.name, path.stem): path.read_bytes() for path in SOURCE.rglob('*.webp')}
        self.assertEqual(set(found), {(folder, name) for folder in ('drawable-nodpi', 'drawable-night-nodpi') for name in ILLUSTRATIONS} - ONE_FORM)
        self.assertLess(sum(map(len, found.values())), 2_500_000)
        for (folder, name), data in found.items():
            with self.subTest(folder=folder, name=name):
                self.assertLess(len(data), 350_000)
                self.assertEqual((data[:4], data[8:12], int.from_bytes(data[4:8], 'little') + 8), (b'RIFF', b'WEBP', len(data)))
                chunks = dict(webp(data))
                self.assertLessEqual(set(chunks), {b'VP8X', b'ALPH', b'VP8 ', b'VP8L'})     # no EXIF, XMP or colour profile
                extended = chunks.get(b'VP8X')
                if extended is None:
                    self.assertEqual(chunks[b'VP8 '][3:6], b'\x9d\x01\x2a')
                    width, height = (int.from_bytes(chunks[b'VP8 '][at:at + 2], 'little') & 0x3fff for at in (6, 8))
                else:
                    self.assertEqual(extended[0], 0x10)     # transparency and nothing else
                    width, height = (1 + int.from_bytes(extended[at:at + 3], 'little') for at in (4, 7))
                self.assertLessEqual(width, ILLUSTRATIONS[name])
                self.assertGreaterEqual(max(width, height), ILLUSTRATIONS[name])        # sharp also when it is upright
                self.assertLessEqual(height, 2 * width)

    def test_inspect_rejects_tampered_apk_entries(self):
        cases = (('missing-entry', {k: v for k, v in ENTRIES.items() if k != 'assets/LICENSE'}, None, False),
                 ('extra-entry', {**ENTRIES, 'assets/extra.bin': b'extra'}, None, False),
                 ('renamed-entry', swap_entry('lib/arm64-v8a/libowned.so', 'lib/arm64-v8a/libevil.so'), None, False),
                 ('traversal-entry', swap_entry('assets/LICENSE', '../assets/LICENSE'), None, False),
                 ('unknown-picture', {**ENTRIES, 'res/drawable/ic_evil.xml': PICTURE}, None, False),
                 ('file-of-another-kind', {**ENTRIES, 'res/raw/ic_layers.xml': PICTURE}, None, False),
                 ('text-of-the-source', {**ENTRIES, 'res/values/strings.xml': PICTURE}, None, False),
                 ('missing-picture', {k: v for k, v in ENTRIES.items() if k != 'res/drawable/ic_layers.xml'}, None, False),
                 ('another-illustration', {**ENTRIES, ART: b'RIFF----WEBP'}, None, False),
                 ('picture-that-nobody-compiled', {**ENTRIES, 'res/drawable/ic_layers.xml': b'<vector/>'}, None, False),
                 ('duplicate-entry', ENTRIES, 'classes.dex', False), ('corrupt-crc', ENTRIES, None, True))
        for label, entries, duplicate, corrupt in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as work:
                apk = Path(work) / 'release-input.apk'
                write_apk(apk, entries, duplicate=duplicate, corrupt=corrupt)
                with self.assertRaisesRegex(ValueError, 'Unexpected release APK contents'): self._inspect(apk, make_badging(), make_xmltree())
    def _assert_sign_blocked(self, tag, exc, regex, *, apk_name='release-input.apk', entries=ENTRIES,
                             duplicate=None, env=ENV, missing_here=False, trust_jar=True, tree=None):
        with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as stack:
            root = Path(work)
            release_dir, build, dest = root / 'release', root / 'build', root / 'dest'
            for d in (release_dir, build): d.mkdir()
            (release_dir / 'certificate.sha256').write_text('a' * 64 + '\n', encoding='ascii')
            (root / 'apksig.jar').write_bytes(b'synthetic-apksig-jar')
            write_apk(build / apk_name, entries, duplicate=duplicate)
            stack.enter_context(mock.patch.object(release, 'HERE', root / 'missing' if missing_here else release_dir))
            stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
            if trust_jar:
                stack.enter_context(mock.patch.object(release, 'APKSIG', hashlib.sha256(b'synthetic-apksig-jar').hexdigest()))
            if trust_jar and not missing_here:
                aapt = make_aapt(make_badging(), make_xmltree() if tree is None else tree, build / 'release-input.apk')
                stack.enter_context(mock.patch.object(release.subprocess, 'check_output', side_effect=aapt))
            dec = stack.enter_context(mock.patch.object(release.base64, 'b64decode', side_effect=AssertionError('key decoded')))
            run = stack.enter_context(mock.patch.object(release.subprocess, 'run', side_effect=AssertionError('signer called')))
            with (self.assertRaises(exc) if regex is None else self.assertRaisesRegex(exc, regex)): release.sign(tag, build, dest)
            self.assertFalse(dest.exists())
            dec.assert_not_called(); run.assert_not_called()
    def test_sign_rejects_substituted_apk_name_before_using_keys(self):
        self._assert_sign_blocked('v3.3.3', FileNotFoundError, None, apk_name='workbench-vpn-3.3.3-android-arm64.apk')
    def test_sign_rejects_substituted_apk_entry_before_using_keys(self):
        cases = (('renamed-entry', swap_entry('lib/arm64-v8a/libowned.so', 'lib/arm64-v8a/libevil.so'), None),
                 ('extra-entry', {**ENTRIES, 'META-INF/evil.bin': b'evil'}, None), ('duplicate-entry', ENTRIES, 'classes.dex'))
        for mode, env in (('env-base64', ENV), ('no-file-env', {})):
            for label, entries, duplicate in cases:
                with self.subTest(mode=mode, case=label):
                    self._assert_sign_blocked('v3.3.3', ValueError, 'Unexpected release APK contents', entries=entries, duplicate=duplicate, env=env)
    def test_sign_rejects_bad_tag_apksig_and_debuggable_manifest_before_keys(self):
        cases = (('dangerous-tag', 'v3.3.3/../evil', 'stable vMAJOR.MINOR.PATCH', {'missing_here': True, 'trust_jar': False}),
                 ('untrusted-apksig', 'v3.3.3', 'Untrusted apksig.jar', {'trust_jar': False}),
                 ('debuggable-manifest', 'v3.3.3', 'Unexpected Android manifest', {'tree': make_xmltree(DEBUG)}))
        for label, tag, regex, kw in cases:
            with self.subTest(case=label): self._assert_sign_blocked(tag, ValueError, regex, **kw)
if __name__ == '__main__': unittest.main()
