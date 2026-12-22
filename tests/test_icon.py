"""One sign everywhere: the drawings in packaging/icon and the pictures and copies made of them."""
from pathlib import Path
import re
import struct
import unittest
from urllib.parse import unquote

from proxy_workbench import platform_tray

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / 'packaging/icon'
RES = ROOT / 'native/android-vpn/res'


def text(path):
    return (ROOT / path).read_text(encoding='utf-8')


def shapes(svg):
    return re.findall(r'''<path[^>]*\bd=["']([^"']+)''', svg)


def png_size(data):
    assert data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR'
    return struct.unpack('>II', data[16:24])


class Icon(unittest.TestCase):
    def test_the_windows_icon_has_every_size_of_the_taskbar_and_the_desktop(self):
        data = (ICON / 'workbench.ico').read_bytes()
        self.assertEqual(struct.unpack_from('<HHH', data), (0, 1, 9))
        sizes = []
        for index in range(9):
            width, height, _, _, planes, bits, length, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16 * index)
            self.assertEqual((width, planes, bits), (height, 1, 32))
            sizes.append(width or 256)
            self.assertEqual(png_size(data[offset:offset + length]), (sizes[-1], sizes[-1]))
        self.assertEqual(sizes, [16, 20, 24, 32, 40, 48, 64, 128, 256])

    def test_the_mac_icon_is_whole(self):
        data = (ICON / 'workbench.icns').read_bytes()
        self.assertEqual((data[:4], int.from_bytes(data[4:8], 'big')), (b'icns', len(data)))
        kinds, offset = set(), 8
        while offset < len(data):
            kinds.add(data[offset:offset + 4])
            offset += int.from_bytes(data[offset + 4:offset + 8], 'big')
        self.assertEqual(offset, len(data))
        self.assertLessEqual({b'ic07', b'ic08', b'ic09', b'ic10', b'ic11', b'ic12', b'ic13', b'ic14'}, kinds)

    def test_pictures_are_square_and_have_their_size(self):
        for path, size in (('proxy_workbench/tray/app-icon.png', 256), ('proxy_workbench/tray/tray-icon.png', 64),
                           ('docs/assets/icon.png', 256),
                           *((f'integrations/browser/shared/icon-{size}.png', size) for size in (16, 32, 48, 128))):
            with self.subTest(path=path):
                self.assertEqual(png_size((ROOT / path).read_bytes()), (size, size))
        self.assertEqual(platform_tray.resolve_icon(), ROOT / 'proxy_workbench/tray/tray-icon.png')

    def test_every_program_and_installer_names_the_icon(self):
        for name in ('gui', 'cli'):
            self.assertIn("'icon' / 'workbench.ico'", text(f'packaging/proxy-workbench-windows-{name}.spec'))
        self.assertIn("'icon' / 'workbench.icns'", text('packaging/proxy-workbench-macos.spec'))
        installer = text('packaging/windows-installer.iss')
        for line in ('SetupIconFile=icon\\workbench.ico', 'WizardSmallImageFile=icon\\wizard-small.bmp'):
            self.assertIn(line, installer)
        self.assertEqual((ICON / 'wizard-small.bmp').read_bytes()[:2], b'BM')

    def test_pages_have_the_drawing_of_the_sign(self):
        sign = shapes((ICON / 'workbench-bare.svg').read_text(encoding='utf-8'))
        self.assertEqual(len(sign), 2)
        self.assertEqual(shapes(text('docs/_includes/mark.html')), sign)
        page = text('proxy_workbench/ui/index.html')
        self.assertEqual(shapes(page[page.index('class="brand-icon"'):page.index('<b>Workbench</b>')]), sign)
        small = shapes((ICON / 'workbench-small.svg').read_text(encoding='utf-8'))
        for path in ('docs/_layouts/base.html', 'proxy_workbench/ui/index.html'):
            links = re.findall(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)"', text(path))
            self.assertEqual([shapes(unquote(link)) for link in links], [small], path)

    def test_the_phone_has_the_sign_in_three_forms(self):
        mono = shapes((ICON / 'workbench-mono.svg').read_text(encoding='utf-8'))
        drawn = lambda name: re.findall(r'android:pathData="([^"]+)"', (RES / f'drawable/{name}.xml').read_text(encoding='utf-8'))
        self.assertEqual(drawn('ic_layers'), mono)
        self.assertEqual(len(drawn('launcher_monochrome')), 2)
        launcher = (RES / 'drawable/launcher_foreground.xml').read_text(encoding='utf-8')
        # aapt2 would move gradients written inside the drawing into files that the release check refuses.
        self.assertNotIn('aapt:attr', launcher)
        used = set(re.findall(r'"@color/(launcher_\w+)"', launcher))
        self.assertEqual(used, {path.stem for path in (RES / 'color').glob('launcher_*.xml')})
        self.assertIn('<monochrome android:drawable="@drawable/launcher_monochrome"/>',
                      (RES / 'mipmap-anydpi-v33/workbench.xml').read_text(encoding='utf-8'))

    def test_the_old_drawing_is_gone(self):
        for path in ('docs/_includes/mark.html', 'docs/_layouts/base.html', 'proxy_workbench/ui/index.html',
                     'native/android-vpn/res/drawable/ic_layers.xml', 'native/android-vpn/res/drawable/launcher_foreground.xml'):
            self.assertNotRegex(text(path), r'M12 2 ?L?2 7l10 5|M16 6 6 11l10 5|M2\.4,6\.2 Q1\.2')
        self.assertNotIn('systemSymbolName: "network"', text('proxy_workbench/desktop_tray.py'))


if __name__ == '__main__':
    unittest.main()
