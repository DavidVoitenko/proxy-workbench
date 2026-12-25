"""One sign everywhere: the drawings in packaging/icon and the pictures and copies made of them."""
from pathlib import Path
import re
import struct
import unittest
from urllib.parse import unquote

from proxy_workbench.desktop import platform_tray

ROOT = Path(__file__).resolve().parents[2]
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
        small = shapes((ICON / 'workbench-small.svg').read_text(encoding='utf-8'))
        self.assertEqual(len(small), 2)     # the light on the glass and the power symbol; the sphere is a circle
        self.assertEqual(shapes(text('docs/_includes/mark.html')), small)
        page = text('proxy_workbench/ui/index.html')
        self.assertEqual(shapes(page[page.index('class="brand-icon"'):page.index('<b>Workbench</b>')]), small)
        links = re.findall(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)"', page)
        self.assertEqual([shapes(unquote(link)) for link in links], [small])
        self.assertIn("'/assets/favicon.svg'", text('docs/_layouts/base.html'))
        self.assertEqual(shapes(text('docs/assets/favicon.svg')), small)

    def test_the_phone_has_the_sign_in_three_forms(self):
        paths = lambda name: re.findall(r'android:pathData="([^"]+)"', text(f'native/android-vpn/res/drawable/{name}.xml'))
        logo = text('native/android-vpn/res/drawable/ic_layers.xml')
        self.assertEqual(paths('ic_layers')[-2:], shapes((ICON / 'workbench-small.svg').read_text(encoding='utf-8')))
        # aapt2 would move gradients written inside the drawing into files that the release check refuses.
        self.assertNotIn('aapt:attr', logo)
        drawn = logo + text('native/android-vpn/res/drawable/banner.xml')     # The picture for televisions is the logo with its name.
        self.assertEqual(set(re.findall(r'"@color/(logo_\w+)"', drawn)), {path.stem for path in (RES / 'color').glob('*.xml')})
        mono = shapes((ICON / 'workbench-mono.svg').read_text(encoding='utf-8'))
        self.assertEqual(len(mono), 2)      # the ring and the power symbol
        for name in ('ic_sign', 'launcher_monochrome'):
            self.assertEqual(paths(name), mono, name)
        for version, layers in ((26, ('background', 'sphere')), (33, ('background', 'sphere', 'monochrome'))):
            icon = text(f'native/android-vpn/res/mipmap-anydpi-v{version}/workbench.xml')
            self.assertEqual(re.findall(r'"@drawable/launcher_(\w+)"', icon), list(layers))

    def test_the_phone_shows_the_logo_in_colour_and_the_notification_in_one(self):
        # A notification keeps only the outline of its icon, so the sphere would be a white disc there.
        service = text('native/android-vpn/src/TunnelService.java')
        self.assertIn('DiscreetStore.disguised(context) ? "ic_discreet" : "ic_sign";', service)
        self.assertRegex(service, r'getIdentifier\(name, "drawable"')
        self.assertIn('image("layers", 34, 0)', text('native/android-vpn/src/ui/Ui.java'))

    def test_the_menu_bar_draws_the_lines_of_the_sign_in_one_colour(self):
        mono = (ICON / 'workbench-mono.svg').read_text(encoding='utf-8')
        helper = text('proxy_workbench/desktop/tray.py')
        self.assertEqual(re.findall(r'stroke-width="([\d.]+)"', mono), re.findall(r'\.lineWidth = ([\d.]+)', helper))
        self.assertIn('radius: 5.3, startAngle', helper)
        self.assertIn('A5.3 5.3', mono)

    def test_the_old_drawings_are_gone(self):
        for path in ('docs/_includes/mark.html', 'docs/_layouts/base.html', 'proxy_workbench/ui/index.html',
                     'native/android-vpn/res/drawable/ic_layers.xml'):
            self.assertNotRegex(text(path), r'M12 2 ?L?2 7l10 5|M16 6 6 11l10 5|M2\.4,6\.2 Q1\.2|sign-door|#ffa204')
        self.assertNotIn('systemSymbolName: "network"', text('proxy_workbench/desktop/tray.py'))


if __name__ == '__main__':
    unittest.main()
