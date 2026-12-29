"""Cross-file consistency checks for pinned Mihomo and sing-box versions."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

from proxy_workbench.vpn import controller, distribution
from proxy_workbench.vpn.clients import sing_box_pins
from proxy_workbench.vpn.ssh import host_worker

ROOT = Path(__file__).resolve().parents[2]
with mock.patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import pack_core


class CorePinConsistency(unittest.TestCase):
    def test_installed_mihomo_can_upgrade_without_changing_cpu_build(self):
        # Installation checks active.json before opening the new archive.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for system in ('darwin', 'linux', 'windows'):
                for arch in ('arm64', 'amd64', 'amd64-compatible'):
                    target = f'{system}-{arch}'
                    with self.subTest(target=target):
                        state = dict(platform=target, version='v1.19.35', previous=None)
                        (root / 'active.json').write_text(json.dumps(state), encoding='utf-8')
                        (root / 'active.json').chmod(0o600)
                        pins = distribution._pins(target.removesuffix('-compatible'))
                        selected, prior = distribution._selection(root, pins, strict=True)
                        self.assertEqual((selected.target, selected.version, prior), (target, state['version'], None))
                        latest = next(iter(distribution._pins(selected.target).values()))
                        self.assertEqual((latest.target, latest.version), (target, controller.PINNED_VERSION))
                        self.assertNotEqual(latest.sha256, selected.sha256)

    def test_mihomo_pins_agree_across_manifest_helpers_notices_and_android(self):
        manifest = json.loads((ROOT / 'proxy_workbench/vpn-cores.json').read_text(encoding='utf-8'))
        version = manifest['version']
        bare = version.lstrip('v')

        self.assertEqual(controller.PINNED_VERSION, version)
        self.assertIn(version, pack_core.COMMITS)
        commit = pack_core.COMMITS[version]

        notices_first = (ROOT / 'packaging/licences/mihomo.txt').read_text(encoding='utf-8').splitlines()[0]
        self.assertEqual(notices_first, f'Mihomo {bare}: the parts of other authors inside this program')

        third_party = (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        self.assertIn(f'## Mihomo {bare}', third_party)
        self.assertIn(commit, third_party)

        for doc in ('docs/program/licences.md', 'docs/program/licences.ru.md'):
            text = (ROOT / doc).read_text(encoding='utf-8')
            self.assertIn(f'Mihomo {bare}', text, doc)
            self.assertIn(commit, text, doc)

        go_mod = (ROOT / 'native/android-vpn/engine/go.mod').read_text(encoding='utf-8')
        self.assertIn(f'github.com/metacubex/mihomo {version}\n', go_mod)

        go_sum = (ROOT / 'native/android-vpn/engine/go.sum').read_text(encoding='utf-8')
        sum_match = re.search(rf'^github\.com/metacubex/mihomo {re.escape(version)} (h1:\S+)$', go_sum, re.M)
        self.assertIsNotNone(sum_match)
        for doc in ('docs/program/licences.md', 'docs/program/licences.ru.md'):
            self.assertIn(sum_match.group(1), (ROOT / doc).read_text(encoding='utf-8'), doc)

        helper = (ROOT / 'native/vpn-helper/src/preflight.rs').read_text(encoding='utf-8')
        self.assertIn(f'const VERSION: &str = "{version}";', helper)
        helper_cli = (ROOT / 'native/vpn-helper/tests/local_cli.rs').read_text(encoding='utf-8')
        for key in ('darwin-arm64', 'darwin-amd64', 'linux-arm64', 'linux-amd64'):
            entry = manifest['targets'][key]
            self.assertIn(f"{entry['size']},", helper)
            self.assertIn(f'"{entry["sha256"]}"', helper)
            self.assertIn(str(entry['size']), helper_cli)
        for key in ('darwin-amd64-compatible', 'linux-amd64-compatible'):
            entry = manifest['compatible'][key]
            self.assertIn(f"{entry['size']},", helper)
            self.assertIn(f'"{entry["sha256"]}"', helper)

        win_profile = (ROOT / 'native/windows-tun/profile.go').read_text(encoding='utf-8')
        for short, section, key in (
            ('amd64', 'targets', 'windows-amd64'),
            ('arm64', 'targets', 'windows-arm64'),
            ('amd64-compatible', 'compatible', 'windows-amd64-compatible'),
        ):
            entry = manifest[section][key]
            self.assertIn(f'"{short}":', win_profile)
            self.assertIn(f"{{{entry['size']}, \"{entry['sha256']}\"}}", win_profile)

        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        self.assertIn(f'https://github.com/MetaCubeX/mihomo/releases/download/{version}/mihomo-linux-amd64-{version}.gz', ci)
        self.assertIn(f'https://github.com/MetaCubeX/mihomo/releases/download/{version}/mihomo-linux-${{{{ matrix.arch }}}}-{version}.gz', ci)

        for strings_path in sorted((ROOT / 'native/android-vpn/res').glob('values*/strings.xml')):
            self.assertIn(f'Mihomo {bare}', strings_path.read_text(encoding='utf-8'), str(strings_path))

    def test_texts_name_enough_room_for_the_pinned_mihomo(self):
        """The core grows with its versions. 4.6 brought one of 68 MB, and the guides still asked for 60."""
        manifest = json.loads((ROOT / 'proxy_workbench/vpn-cores.json').read_text(encoding='utf-8'))
        entries = [*manifest['targets'].values(), *manifest['compatible'].values()]
        download = max(entry['archive_size'] for entry in entries) / 1e6
        room = max(entry['archive_size'] + entry['size'] for entry in entries) / 1e6
        for doc, before in (('docs/program/manual.en.md', r'It needs about (\d+) MB in your data folder'),
                            ('docs/program/manual.ru.md', r'Ему нужно около (\d+) МБ в папке данных'),
                            ('docs/development/vpn-distribution.md', r'`disk_full` \| Free about (\d+) MB')):
            named = int(re.search(before, (ROOT / doc).read_text(encoding='utf-8'))[1])
            self.assertTrue(room <= named <= 1.5 * room, f'{doc} names {named} MB, the core needs {room:.0f}')
        texts = {'docs/program/manual.en.md': r'downloads it first, about (\d+) MB',
                 'docs/program/manual.ru.md': r'сначала скачает его, около (\d+) МБ'}
        texts |= {f'packaging/readme/{path.name}': r'(?m)^download\.component: .*\bmihomo\).*?(\d+)\D*$'
                  for path in (ROOT / 'packaging/readme').glob('*.yml') if path.stem not in ('common', 'repository')}
        self.assertGreater(len(texts), 20)
        for doc, before in texts.items():
            named = int(re.search(before, (ROOT / doc).read_text(encoding='utf-8'))[1])
            self.assertLess(abs(named - download), 3, f'{doc} names {named} MB, the download has {download:.0f}')

    def test_sing_box_pins_agree_across_host_worker_guest_ci_and_docs(self):
        version = sing_box_pins.SING_VERSION
        self.assertEqual(host_worker.VERSION, version)
        for arch in ('arm64', 'amd64'):
            pin = sing_box_pins.SING[f'linux-{arch}']
            self.assertEqual(host_worker.ARCHIVES[arch], (pin.archive_size, pin.archive_sha256))

        netsetup = (ROOT / 'native/android-vpn/tests/guest/netsetup.sh').read_text(encoding='utf-8')
        self.assertIn(sing_box_pins.SING['linux-arm64'].sha256, netsetup)

        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        self.assertIn(
            f'https://github.com/SagerNet/sing-box/releases/download/v{version}/sing-box-{version}-linux-amd64.tar.gz',
            ci,
        )

        ssh_doc = (ROOT / 'docs/gateway/ssh-port.md').read_text(encoding='utf-8')
        for arch in ('arm64', 'amd64'):
            pin = sing_box_pins.SING[f'linux-{arch}']
            self.assertIn(f'sing-box-{version}-linux-{arch}.tar.gz', ssh_doc)
            self.assertIn(pin.archive_sha256, ssh_doc)


if __name__ == '__main__':
    unittest.main()
