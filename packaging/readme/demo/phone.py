"""Make the pictures of the phone app for the website and the README from raw screens of an emulator.

    python packaging/readme/demo/phone.py FOLDER            every language that the folder has
    python packaging/readme/demo/phone.py FOLDER ar ja      only these

FOLDER/<language>/<state>.png come from native/android-vpn/tests/pictures/take.py, which runs on a machine of GitHub: see
.github/workflows/pictures.yml. Written are, for each language:

    docs/assets/screenshots/readme/android-on, android-film      the connected app, and one press on the button as a short film
    docs/assets/screenshots/open/android-on, -countries, -own-proxy      for the guides
    docs/assets/readme/<language>/screen-off, screen-searching   for the front page, scenes.py takes them too

It needs Pillow. The film is made of still screens: a screen that waits costs nothing, and a phone with a slow line gets it sooner.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw

import camera

SHOTS = camera.DOCS / 'assets' / 'screenshots'
SCENES = camera.DOCS / 'assets' / 'readme'
#: The edge of the phone around a screen that stands on a page by itself, and how round its corners are, as a part of the width.
EDGE, EDGE_WIDTH, ROUND = '#39434a', .0065, .088
FILM_WIDTH, FILM_QUALITY = 480, 58
#: The film: a state, or two that flow into each other, and how long it stays, in milliseconds.
FILM = (('off', 1200), ('off search-1', 90), ('search-1', 420), ('search-2', 620), ('search-3', 620), ('search-4', 480), ('search-4 on-1', 90),
        ('on-1', 900), ('on', 2000), ('on countries', 90), ('countries', 1700))


def without_sign(image):
    """Android shows a satellite beside the battery when a phone has no SIM card, as no phone of a reader does. The sky of the app
    behind it goes on from the left, where the bar of the system is empty."""
    left, top, right, bottom = (round(image.width * part) for part in (.838, .036, .892, .086))
    image.paste(image.crop((2 * left - right, top, left, bottom)), (left, top))
    return image


def framed(image, width):
    """The screen with round corners and the thin edge of a phone."""
    height, sharp = round(image.height * width / image.width), 4
    screen = image.convert('RGB').resize((width, height), Image.LANCZOS)
    size, line, curve = (width * sharp, height * sharp), round(width * sharp * EDGE_WIDTH), round(width * sharp * ROUND)
    shape, rim = Image.new('L', size), Image.new('L', size)
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), curve, fill=255)
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), curve, outline=255, width=line)
    shape, rim = (mask.resize((width, height), Image.LANCZOS) for mask in (shape, rim))
    screen.paste(Image.new('RGB', screen.size, EDGE), mask=rim)
    # What nobody can see weighs nothing when it has one colour.
    screen = Image.composite(screen, Image.new('RGB', screen.size, EDGE), shape.point(lambda value: 255 if value else 0))
    screen.putalpha(shape)
    return screen


def named(folder, name, code, ending='.webp'):
    return folder / (f'{name}{ending}' if code == 'en' else f'{name}.{code}{ending}')


def save(image, path, quality):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, quality=quality, alpha_quality=70, method=6)
    return path.stat().st_size


def language(folder, code):
    raw = {}

    def screen(state):
        if state not in raw:
            with Image.open(folder / code / f'{state}.png') as image:
                raw[state] = without_sign(image.convert('RGB'))
            if max(high for _, high in raw[state].getextrema()) < 40:
                raise SystemExit(f'{code}: the screen {state} is black. The window of the app was still protected.')
        return raw[state]

    if ImageChops.difference(screen('off'), screen('on')).getbbox() is None:
        raise SystemExit(f'{code}: off and on are the same picture')
    size = save(framed(screen('on'), 600), named(SHOTS / 'readme', 'android-on', code), 76)
    size += save(framed(screen('off'), 520), SCENES / code / 'screen-off.webp', 76)
    size += save(framed(screen('search-2'), 520), SCENES / code / 'screen-searching.webp', 76)
    for name, state in (('android-on', 'on'), ('android-countries', 'countries'), ('android-own-proxy', 'own-proxy')):
        size += save(screen(state), named(SHOTS / 'open', name, code), 70)       # whole, the stores take them too
    frames = []
    for states, _ in FILM:
        first, _, second = states.partition(' ')
        frames.append(framed(Image.blend(screen(first), screen(second), .5) if second else screen(first), FILM_WIDTH))
    film = named(SHOTS / 'readme', 'android-film', code)
    frames[0].save(film, save_all=True, append_images=frames[1:], duration=[time for _, time in FILM], loop=0, quality=FILM_QUALITY, alpha_quality=60,
                   method=6, minimize_size=True)
    return f'{code}: pictures of the phone, {(size + film.stat().st_size) // 1024} KB, the film {film.stat().st_size // 1024} KB'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path)
    parser.add_argument('languages', nargs='*')
    args = parser.parse_args(argv)
    codes = args.languages or [code for code in camera.languages() if (args.folder / code).is_dir()]
    if not codes:
        parser.error(f'no screens in {args.folder}')
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(partial(language, args.folder), codes):
            print(line, flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
