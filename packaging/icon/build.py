"""Make every picture of the application icon from the four drawings in this folder.

    python packaging/icon/build.py          # on a Mac, with playwright, Pillow and Google Chrome

workbench.svg is the full drawing, workbench-small.svg has fewer parts for sizes under 48 pixels,
workbench-bare.svg is the sign without its dark tile, and workbench-mono.svg has one colour. The
pictures are kept in Git, so a package build needs none of the tools above. The Android vectors in
native/android-vpn/res, the menu bar sign in proxy_workbench/desktop_tray.py and the drawings inside
the pages are copies of the same shapes: change them together with these files.
"""
from __future__ import annotations

import io
from pathlib import Path
import struct
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SMALL_BELOW = 48
WINDOWS = (16, 20, 24, 32, 40, 48, 64, 128, 256)
MACOS = {'16x16': 16, '16x16@2x': 32, '32x32': 32, '32x32@2x': 64, '128x128': 128, '128x128@2x': 256,
         '256x256': 256, '256x256@2x': 512, '512x512': 512, '512x512@2x': 1024}
EXTENSION = (16, 32, 48, 128)


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


class Drawings:
    def __init__(self, page):
        self.page = page
        self.large = {}

    def draw(self, name, size):
        svg = (HERE / f'{name}.svg').read_text(encoding='utf-8')
        self.page.set_content(f'<style>*{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{svg}')
        image = Image.open(io.BytesIO(self.page.screenshot(
            omit_background=True, clip=dict(x=0, y=0, width=size, height=size)))).convert('RGBA')
        # Chrome can return a frame that it had not finished. Every size must look like the largest one.
        whole = self.large.setdefault(name, image)
        if size >= 48 and image.size != whole.size:
            seen = ImageChops.difference(image.convert('RGBa'), whole.convert('RGBa').resize(image.size, Image.LANCZOS))
            if max(ImageStat.Stat(seen).mean) > 4:
                raise SystemExit(f'{name}.svg at {size} pixels differs from the large picture')
        return image

    def tile(self, size, radius=.22):
        """The drawing on its dark tile with round corners and a faint rim, which shows it on black."""
        image = self.draw('workbench-small' if size < SMALL_BELOW else 'workbench', size)
        side = size * 8
        shape = (0, 0, side - 1, side - 1), round(side * radius)
        mask, rim = Image.new('L', (side, side)), Image.new('L', (side, side))
        ImageDraw.Draw(mask).rounded_rectangle(*shape, fill=255)
        if size >= SMALL_BELOW:
            ImageDraw.Draw(rim).rounded_rectangle(*shape, outline=34, width=max(8, side // 128))
            image.paste('#d1fae5', mask=rim.resize(image.size, Image.LANCZOS))
        image.putalpha(mask.resize(image.size, Image.LANCZOS))
        return image

    def mac(self, size):
        """Apple's grid: a tile of 824 in a canvas of 1024, with a soft shadow below it."""
        side = round(size * 824 / 1024)
        side += (size - side) % 2
        edge = (size - side) // 2
        canvas = Image.new('RGBA', (size, size))
        tile = self.tile(side, .2237)
        if size >= 64:
            shadow = Image.new('L', (size, size))
            shadow.paste(tile.getchannel('A').point(lambda v: v * 3 // 10), (edge, edge + size // 100))
            shadow = shadow.filter(ImageFilter.GaussianBlur(size / 100))
            canvas = Image.merge('RGBA', [*Image.new('RGB', (size, size)).split(), shadow])
        canvas.alpha_composite(tile, (edge, edge))
        return canvas


def ico(images):
    """Every size as PNG, which Windows reads since Vista."""
    parts, offset = [], 6 + 16 * len(images)
    header = struct.pack('<HHH', 0, 1, len(images))
    for image in images:
        data = png(image)
        side = image.width % 256
        header += struct.pack('<BBBBHHII', side, side, 0, 0, 1, 32, len(data), offset)
        parts.append(data)
        offset += len(data)
    return header + b''.join(parts)


def main():
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as temp:
        browser = playwright.chromium.launch(channel='chrome')
        draw = Drawings(browser.new_page(viewport=dict(width=1024, height=1024)))
        for name in ('workbench', 'workbench-small', 'workbench-bare'):
            draw.draw(name, 1024)
        (HERE / 'workbench.ico').write_bytes(ico([draw.tile(size) for size in WINDOWS]))
        folder = Path(temp) / 'workbench.iconset'
        folder.mkdir()
        for name, size in MACOS.items():
            (folder / f'icon_{name}.png').write_bytes(png(draw.mac(size)))
        subprocess.run(['iconutil', '-c', 'icns', '-o', HERE / 'workbench.icns', folder], check=True)
        # Inno Setup shows this one in the upper right corner of every page, on white.
        corner = Image.new('RGB', (138, 138), 'white')
        tile = draw.tile(122)
        corner.paste(tile, (8, 8), tile)
        corner.save(HERE / 'wizard-small.bmp')
        (ROOT / 'proxy_workbench/tray/app-icon.png').write_bytes(png(draw.tile(256)))
        (ROOT / 'proxy_workbench/tray/tray-icon.png').write_bytes(png(draw.draw('workbench-bare', 64)))
        (ROOT / 'docs/assets/icon.png').write_bytes(png(draw.tile(256)))
        for size in EXTENSION:
            (ROOT / f'integrations/browser/shared/icon-{size}.png').write_bytes(png(draw.tile(size)))
        browser.close()


if __name__ == '__main__':
    main()
