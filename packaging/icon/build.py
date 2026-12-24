"""Make every picture of the application icon from the files in this folder.

    python packaging/icon/build.py          # on a Mac, with Pillow, NumPy, PyYAML, playwright and Google Chrome

workbench.webp is the icon itself: a glowing glass sphere with a power symbol. Every picture of
64 pixels and more is cut from it. workbench-small.svg is the same sphere
in a few shapes for smaller sizes and for the pages, and workbench-mono.svg has one colour. The
pictures are kept in Git, so a package build needs none of the tools above. The Android vectors in
native/android-vpn/res, the menu bar sign in proxy_workbench/desktop/tray.py and the drawings inside
the pages are copies of the same shapes: change them together with these files.
"""
from __future__ import annotations

import base64
import html
import io
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat
import numpy
from playwright.sync_api import sync_playwright
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
#: The sphere in workbench.webp: its centre and its two radii, in pixels.
SPHERE = 622.5, 612.2, 448, 443.9
BLACK = 0, 2, 7
ROOM = 400      # black around the picture for cuts that are wider than it
WINDOWS = (16, 20, 24, 32, 40, 48, 64, 128, 256)
MACOS = {'16x16': 16, '16x16@2x': 32, '32x32': 32, '32x32@2x': 64, '128x128': 128, '128x128@2x': 256,
         '256x256': 256, '256x256@2x': 512, '512x512': 512, '512x512@2x': 1024}
EXTENSION = (16, 32, 48, 128)
#: The power symbol grows and gets thicker as the picture gets smaller, and the lights in the glass fade.
SMALL = {16: (1.2, 53, .5), 20: (1.2, 50, .55), 24: (1.17, 48, .65), 32: (1.12, 46, .85), 40: (1.08, 45, 1), 48: (1.06, 44, 1)}


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def rounded(size, radius):
    mask = Image.new('L', (size * 8, size * 8))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 8 - 1, size * 8 - 1), round(size * 8 * radius), fill=255)
    return mask.resize((size, size), Image.LANCZOS)


class Drawings:
    def __init__(self, page):
        self.page = page
        self.picture = ImageOps.expand(Image.open(HERE / 'workbench.webp').convert('RGB'), ROOM, BLACK)
        self.svg = (HERE / 'workbench-small.svg').read_text(encoding='utf-8')

    def cut(self, size, share, clear=False):
        """The picture with its sphere in the middle, share of the side wide. The light around it ends before the edge."""
        x, y, rx, ry = SPHERE
        x, y, half = x + ROOM, y + ROOM, rx / share
        whole = self.picture.resize((size * 2, size * 2), Image.LANCZOS, (x - half, y - half, x + half, y + half))
        light = numpy.asarray(whole, float) - BLACK
        line = (numpy.arange(size * 2) + .5 - size) / size
        across, down = numpy.meshgrid(line, line)
        glass = numpy.clip((1 - numpy.hypot(across * half / rx, down * half / ry)) * size * share + .5, 0, 1)
        edge = 1 - numpy.maximum(abs(across), abs(down)) if not clear else 1 - numpy.hypot(across, down)
        fade = numpy.clip(edge / (1 - share) * 1.25, 0, 1)
        light = numpy.clip(light, 0, None) * numpy.maximum(glass, fade * fade * (3 - 2 * fade))[..., None]
        if not clear:
            return Image.fromarray((light + BLACK).clip(0, 255).round().astype('uint8')).resize((size, size), Image.LANCZOS)
        alpha = numpy.maximum(glass, light.max(2) / 255)
        color = (light + numpy.array(BLACK) * glass[..., None]) / numpy.maximum(alpha, 1 / 255)[..., None]
        image = Image.fromarray(numpy.dstack([color, alpha * 255]).clip(0, 255).round().astype('uint8'))
        return image.convert('RGBa').resize((size, size), Image.LANCZOS).convert('RGBA')

    def tile(self, size, radius=.22):
        """The picture on a black tile with round corners."""
        image = self.cut(size, .78)
        image.putalpha(rounded(size, radius))
        return image

    def small(self, size, like=None):
        """The drawing of the sphere alone, with the symbol of the size like."""
        scale, weight, light = SMALL.get(like or size, (1, 42, 1))
        move = 256 * (1 - scale)
        svg = self.svg.replace('stroke-width="42"', f'stroke-width="{weight}" transform="translate({move:.2f} {move:.2f}) scale({scale})"')
        svg = svg.replace('fill="url(#core)"', f'fill="url(#core)" opacity="{light}"')
        svg = svg.replace('fill="url(#floor)"', f'fill="url(#floor)" opacity="{light * .7 + .3:.2f}"')
        # Chrome can return a frame that it had not finished, so two sizes of one drawing must look the same.
        for _ in range(4):
            image, large = self.shot(svg, size), self.shot(svg, 512)
            seen = ImageChops.difference(image.convert('RGBa'), large.convert('RGBa').resize(image.size, Image.LANCZOS))
            if max(ImageStat.Stat(seen).mean) < 14:
                return image
        raise SystemExit(f'workbench-small.svg at {size} pixels differs from the large picture')

    def shot(self, svg, size):
        self.page.set_content(f'<style>*{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{svg}')
        return Image.open(io.BytesIO(self.page.screenshot(
            omit_background=True, clip=dict(x=0, y=0, width=size, height=size)))).convert('RGBA')

    def icon(self, size):
        return self.tile(size) if size >= 64 else self.small(size)

    def mac(self, size):
        """Apple's grid: a tile of 824 in a canvas of 1024, with a soft shadow below it."""
        side = round(size * (824 / 1024 if size >= 64 else 7 / 8))
        side += (size - side) % 2
        edge = (size - side) // 2
        canvas = Image.new('RGBA', (size, size))
        if size >= 64:
            tile = self.tile(side, .2237)
            shadow = Image.new('L', (size, size))
            shadow.paste(tile.getchannel('A').point(lambda v: v * 3 // 10), (edge, edge + size // 100))
            shadow = shadow.filter(ImageFilter.GaussianBlur(size / 100))
            canvas = Image.merge('RGBA', [*Image.new('RGB', (size, size)).split(), shadow])
        else:
            tile = Image.new('RGBA', (side, side), BLACK)
            ball = self.small(side - side // 7, size)
            tile.alpha_composite(ball, ((side - ball.width) // 2,) * 2)
            tile.putalpha(rounded(side, .2237))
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


SOCIAL = """<style>
* { margin: 0; box-sizing: border-box }
body { width: 1280px; height: 640px; overflow: hidden; color: #14201c; background: #ece8e0 radial-gradient(900px 520px at 8% -10%, #fbf9f5, transparent 75%);
  font-family: "SF Pro Display", "Helvetica Neue", Arial, sans-serif }
.text { position: absolute; left: 76px; top: 0; height: 640px; width: 700px; display: flex; flex-direction: column; justify-content: center }
b { font-size: 34px; font-weight: 700; letter-spacing: -.02em; color: #0a6a4a }
h1 { margin: 24px 0 0; font-size: 72px; line-height: 1.02; font-weight: 800; letter-spacing: -.045em }
h1 + h1 { margin-top: 20px; font-size: 48px; font-weight: 500; letter-spacing: -.03em; line-height: 1.12 }
p { margin-top: 38px; font-size: 28px; color: #4b554f }
.light { position: absolute; left: 594px; top: -128px; width: 800px; height: 800px; border-radius: 50%; background: radial-gradient(closest-side, #3ee0a080, #3ee0a026 62%, transparent) }
.sleeve { position: absolute; left: 971px; top: 518px; width: 46px; height: 66px; border-radius: 0 0 9px 9px; background: linear-gradient(90deg, #7d766b, #e9e4db 22%, #c9c2b6 46%, #f4f1ea 64%, #857d71); box-shadow: 0 10px 14px -2px #4a38184d }
.cord { position: absolute; left: 975px; top: 578px; width: 420px; height: 38px; background: url(BRAID) 0 0 / auto 38px repeat-x; transform-origin: 0 0; transform: translate(38px) rotate(90deg); filter: drop-shadow(0 -9px 6px #4a38184d) }
img { position: absolute; left: 756px; top: 52px; width: 476px; border-radius: 50%; box-shadow: 0 4px 4px #4a381826, 0 34px 50px -14px #4a38186b }
</style><div class="light"></div><div class="cord"></div><div class="sleeve"></div><img src="BUTTON">
<div class="text"><b>TITLE</b><h1>LINE1</h1><h1>LINE2</h1><p>NOTE</p></div>"""


def social(page):
    """The picture of a link in a chat: the button of the website with the words of packaging/readme/repository.yml."""
    words = yaml.safe_load((ROOT / 'packaging/readme/repository.yml').read_text(encoding='utf-8'))['social_preview']
    part = lambda name: f'data:image/webp;base64,{base64.b64encode((ROOT / "docs/assets/site" / name).read_bytes()).decode()}'
    values = {'BRAID': part('cable.webp'), 'BUTTON': part('button-on.webp'), **{name.upper(): html.escape(words[name]) for name in ('title', 'line1', 'line2', 'note')}}
    page.set_content(re.sub('BRAID|BUTTON|TITLE|LINE1|LINE2|NOTE', lambda match: values[match[0]], SOCIAL))
    page.wait_for_function('[...document.images].every(image => image.complete)')
    page.wait_for_timeout(300)
    return Image.open(io.BytesIO(page.screenshot())).convert('RGB')


def main():
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as temp:
        browser = playwright.chromium.launch(channel='chrome')
        draw = Drawings(browser.new_page(viewport=dict(width=1024, height=1024)))
        (HERE / 'workbench.ico').write_bytes(ico([draw.icon(size) for size in WINDOWS]))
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
        (ROOT / 'proxy_workbench/tray/tray-icon.png').write_bytes(png(draw.small(64, like=20)))
        (ROOT / 'docs/assets/icon.png').write_bytes(png(draw.tile(256)))
        for size in EXTENSION:
            (ROOT / f'integrations/browser/shared/icon-{size}.png').write_bytes(png(draw.icon(size)))
        # An Android launcher shows a circle of 72 units, and only 66 of the 108 are safe from every shape of it.
        draw.cut(432, 58 / 108, clear=True).save(
            ROOT / 'native/android-vpn/res/drawable-nodpi/launcher_sphere.webp', quality=92, alpha_quality=95, method=6)
        page = browser.new_page(viewport=dict(width=1280, height=640))
        (ROOT / 'docs/assets/social-preview.png').write_bytes(png(social(page)))
        browser.close()


if __name__ == '__main__':
    main()
