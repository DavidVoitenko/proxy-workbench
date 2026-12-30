"""The website gives a phone small copies of its pictures, and what is under the first screen waits for the reader."""
from pathlib import Path
import re
from runpy import run_path
import unittest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
TOOL = run_path(str(ROOT / 'packaging/site/pictures.py'))


def webp_size(path):
    data = path.read_bytes()[:30]
    kind = data[12:16]
    if kind == b'VP8 ':
        return int.from_bytes(data[26:28], 'little') & 0x3fff, int.from_bytes(data[28:30], 'little') & 0x3fff
    if kind == b'VP8L':
        bits = int.from_bytes(data[21:25], 'little')
        return (bits & 0x3fff) + 1, (bits >> 14 & 0x3fff) + 1
    return int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1


class SitePictures(unittest.TestCase):
    def test_every_picture_has_its_current_small_copy(self):
        self.assertEqual(TOOL['main'](['--check']), 0, 'run python packaging/site/pictures.py')
        for path, copy in TOOL['sources']().items():
            with self.subTest(picture=path.name):
                self.assertLess(copy.stat().st_size, path.stat().st_size * .8)
                if copy.suffix == '.webp':
                    full, small = webp_size(path), webp_size(copy)
                    self.assertEqual(small[0], TOOL['width_of'](path, full))
                    self.assertAlmostEqual(small[1], full[1] * small[0] / full[0], delta=1)

    def test_the_pages_name_the_widths_of_the_copies(self):
        widths = TOOL['WIDTHS']
        small = (DOCS / '_includes/small.html').read_text(encoding='utf-8')
        self.assertEqual(tuple(map(int, re.findall(r'assign small_width = (\d+)', small))), widths['screenshots/open/*.webp'])
        home = (DOCS / '_layouts/home.html').read_text(encoding='utf-8')
        self.assertIn(f"'/assets/small/' }}}} {widths['readme/*/screen-off.webp'][0]}w", home)
        for name in ('shot.html', 'img-dims.html'):
            self.assertIn('include small.html', (DOCS / '_includes' / name).read_text(encoding='utf-8'), name)

    def test_the_guides_know_the_size_of_every_screenshot_they_show(self):
        # Without the right size the text jumps when the picture arrives. The list is in _includes/img-dims.html.
        rules = re.findall(r'if (img_src contains .+?) -%\}\s*\{%- assign img_w = (\d+) -%\}\{%- assign img_h = (\d+) -%\}',
                           (DOCS / '_includes/img-dims.html').read_text(encoding='utf-8'))
        self.assertGreater(len(rules), 15)
        shown = set()
        for path in DOCS.rglob('*.md'):
            shown.update(re.findall(r'assets/(screenshots/open/[\w.-]+\.webp)', path.read_text(encoding='utf-8')))
        self.assertGreater(len(shown), 20)
        for name in sorted(shown):
            with self.subTest(picture=name):
                size = next(((int(width), int(height)) for names, width, height in rules
                             if any(part in name for part in re.findall(r'"([^"]+)"', names))), None)
                self.assertEqual(size, webp_size(DOCS / 'assets' / name))

    def test_each_language_has_the_small_phone(self):
        codes = [path.stem for path in (DOCS / '_data/site').glob('*.yml')]
        self.assertEqual(len(codes), 24)
        for code in codes:
            tail = '' if code == 'en' else f'.{code}'
            for name in (f'readme/{code}/screen-off.webp', f'readme/{code}/screen-searching.webp',
                         f'screenshots/readme/android-on{tail}.webp', f'screenshots/readme/android-film{tail}.avif'):
                self.assertTrue((DOCS / 'assets/small' / name).is_file(), name)

    def test_a_frame_that_waits_knows_the_shape_of_its_picture(self):
        css = (DOCS / 'site.css').read_text(encoding='utf-8')
        shapes = {int(width): (int(width), int(height)) for width, height in re.findall(r'\.is-far:has\(> img\[width="\d+"\]\) \{ aspect-ratio: (\d+) / (\d+); \}', css)}
        self.assertEqual(shapes, {520: (520, 792), 880: (880, 1544), 1440: (1440, 900)})
        for layout in ('home', 'proxies'):
            text = (DOCS / f'_layouts/{layout}.html').read_text(encoding='utf-8')
            self.assertEqual(text.count('class="display is-far"'), 2, layout)

    def test_styles_of_one_drawing_are_not_on_every_page(self):
        self.assertNotIn('.ws-', (DOCS / 'site.css').read_text(encoding='utf-8'))
        base = (DOCS / '_layouts/base.html').read_text(encoding='utf-8')
        mark = re.search(r"content contains '(class=\"ws [^']+)'", base)[1]
        self.assertIn('<div ' + mark, (DOCS / '_includes/who-sees.html').read_text(encoding='utf-8'))
        self.assertLess(base.index('/who-sees.css'), base.index('{{ sheet | prepend'))
        signs = {name: set(re.findall(r'id="svc-(\w+)" viewBox', (DOCS / 'assets' / name).read_text(encoding='utf-8'))) for name in ('links.svg', 'services.svg')}
        self.assertFalse(signs['links.svg'] & signs['services.svg'])
        sheet = (DOCS / '_includes/service-sign.html').read_text(encoding='utf-8')
        for name in signs['links.svg']:
            self.assertIn(f'"{name}"', sheet)


if __name__ == '__main__':
    unittest.main()
