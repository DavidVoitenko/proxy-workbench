"""Smaller copies of the pictures of the website, for phones and slow networks.

    python packaging/site/pictures.py            write docs/assets/small/ and pictures.json beside this script
    python packaging/site/pictures.py --check    fail when a picture has changed and its small copy has not

A phone shows a screenshot 120 to 350 points wide, the file has up to 1440. The small copy stands under the same path in
docs/assets/small/, and the pages offer both: the browser takes the one that fits its screen. The short film of the phone
app becomes AVIF there, a browser that cannot read it takes the usual file. Writing needs Pillow, checking does not.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / 'docs/assets'
SMALL = ASSETS / 'small'
LIST = Path(__file__).resolve().with_suffix('.json')
#: Which files, and how wide the copy is. Two numbers: of an upright picture and of a wide one.
#: _includes/shot.html and _includes/img-dims.html name the widths of the screenshots, _layouts/home.html those of the phone.
WIDTHS = {
    'site/button-o*.webp': (560, 560),
    'readme/*/screen-off.webp': (360, 360),
    'readme/*/screen-searching.webp': (360, 360),
    'screenshots/readme/android-on*.webp': (360, 360),
    'screenshots/readme/android-film*.webp': (360, 360),
    'screenshots/open/*.webp': (640, 720),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def sources():
    """{picture: its small copy}"""
    return {path: SMALL / path.relative_to(ASSETS).with_suffix('.avif' if 'android-film' in path.name else '.webp')
            for pattern in WIDTHS for path in sorted(ASSETS.glob(pattern))}


def width_of(path, size):
    upright, wide = next(widths for pattern, widths in WIDTHS.items() if path.relative_to(ASSETS).match(pattern))
    return upright if size[1] >= size[0] else wide


def write(path, copy):
    from PIL import Image

    with Image.open(path) as picture:
        width = width_of(path, picture.size)
        size = width, round(picture.height * width / picture.width)
        copy.parent.mkdir(parents=True, exist_ok=True)
        frames, times = [], []
        for number in range(getattr(picture, 'n_frames', 1)):
            picture.seek(number)
            picture.load()
            clear = 'RGBA' if picture.has_transparency_data else 'RGB'
            frames.append(picture.convert(clear).resize(size, Image.LANCZOS))
            times.append(picture.info.get('duration'))
    if len(frames) > 1:
        frames[0].convert('RGB').save(copy, save_all=True, append_images=[frame.convert('RGB') for frame in frames[1:]], duration=times, quality=50, speed=6)
    else:
        frames[0].save(copy, quality=74, method=4)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    known = json.loads(LIST.read_text(encoding='utf-8')) if LIST.is_file() else {}
    wanted = sources()
    now = {path.relative_to(ASSETS).as_posix(): digest(path) for path in wanted}
    old = [path for path, copy in wanted.items() if not copy.is_file() or known.get(path.relative_to(ASSETS).as_posix()) != now[path.relative_to(ASSETS).as_posix()]]
    left = [path for path in sorted(SMALL.rglob('*')) if path.is_file() and path not in wanted.values()]
    if args.check:
        print('\n'.join(str(path.relative_to(ROOT)) for path in old + left) or 'All small pictures are current')
        return 1 if old or left else 0
    done = {name: value for name, value in known.items() if now.get(name) == value}
    with ProcessPoolExecutor() as pool:
        for path, _ in zip(old, pool.map(write, old, [wanted[path] for path in old])):
            name = path.relative_to(ASSETS).as_posix()
            done[name] = now[name]
    LIST.write_text(json.dumps(dict(sorted(done.items())), indent=1) + '\n', encoding='utf-8', newline='\n')
    for path in left:
        path.unlink()
    print(f'Written: {len(old)}, removed: {len(left)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
