"""Make the large pictures of the README and of the front page of the website: one series, from real screens only.

    python packaging/readme/demo/scenes.py              every language
    python packaging/readme/demo/scenes.py ru de        only these
    python packaging/readme/demo/scenes.py --screens F  keep the raw screens in the folder F and take them from there next time

Written to docs/assets/readme/<language>/:

    hero, hero-narrow   the instrument of the website: the glass button, the computer and the phone, connected by the cable
    vpn                 one press on the button in three screens of the phone (a page on a phone shows the film instead)
    proxies, -narrow    free proxies in three screens: the site, the search, the list to copy
    more, -narrow       speed, countries, AI services

    screen-...          single screens for the front page of the website: off and searching of the phone, six of the computer, and
                        idle, wait, done for the display of the instrument, light and dark

-light and -dark follow the theme of the reader. The computer has 12 languages: a page in another language shows the English
pictures, so only hero and vpn exist for it. It needs Google Chrome, Playwright and Pillow, and the demo of build.py.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
import sys
import tempfile

from PIL import Image
from playwright.sync_api import Error, sync_playwright

import pictures

DOCS = pictures.DOCS
sys.path.insert(0, str(DOCS.parent))
from proxy_workbench.workspace.yaml import loads_yaml

OUT = DOCS / 'assets' / 'readme'
PHONE = DOCS / 'assets' / 'screenshots' / 'readme'
MARK = (DOCS / '_includes' / 'mark.html').read_text(encoding='utf-8').replace('width="32" height="32"', 'width="100%" height="100%"')
#: The languages of the app on a computer.
COMPUTER = ('en', 'ru', 'uk', 'pl', 'de', 'fr', 'es', 'pt', 'it', 'tr', 'ja', 'zh-CN')
THEMES = ('light', 'dark')
WINDOW, CARD, DISPLAY = (1040, 668), (420, 640), (900, 600)

# ---- the raw screens


def typed(page):
    page.locator('.nav[data-tab=scan]').first.click()
    page.wait_for_timeout(600)
    page.locator('#shell-site input').first.fill('example.org')


def search(page):
    typed(page)
    page.locator('#shell-submit button').first.click()
    page.wait_for_timeout(8000)


def wait(page):
    page.locator('#ob-connect').click()
    page.locator('#ob-find-agree').click()
    page.wait_for_timeout(300)


def solid_head(page):
    """The head of the page lets the lines behind it shine through. In a still picture that only looks like dirt."""
    page.evaluate("""() => {
      const head = [...document.querySelectorAll('header')].find(item => item.checkVisibility());
      const color = getComputedStyle(document.body).backgroundColor;
      head.style.setProperty('background', color, 'important');
      head.style.setProperty('box-shadow', `-20px 0 ${color}, 20px 0 ${color}`, 'important');
    }""")


def found(page):
    """The result at the upper edge, so that nobody takes this screen for the one before."""
    search(page)
    page.evaluate("""() => {
      const button = document.querySelector('#shell-submit button').getBoundingClientRect();
      const head = [...document.querySelectorAll('header')].find(item => item.checkVisibility()).getBoundingClientRect();
      scrollBy(0, button.top - head.bottom - 14);
    }""")
    solid_head(page)


def listed(page):
    search(page)
    page.locator('.nav[data-tab=results]').first.click()
    page.wait_for_timeout(2500)
    solid_head(page)
    # The button lies over the list. An address ends where its place begins, and the button above the list stays whole.
    page.evaluate("""() => {
      const wide = item => item.offsetWidth > 300 ? item : wide(item.parentElement);
      const rows = [...document.querySelectorAll('main *')].filter(item => !item.childElementCount && /^[\\d.]+:\\d+$/.test(item.textContent.trim()) && item.checkVisibility());
      const bar = document.querySelector('#shell-copy-bar').getBoundingClientRect().top;
      const room = document.querySelector('#shell-check-run').getBoundingClientRect().top - 70;
      scrollBy(0, Math.max(0, ...rows.map(item => wide(item).getBoundingClientRect().bottom - bar).filter(way => way <= room)));
    }""")
    page.wait_for_timeout(300)


#: The name of a screen: its window and the way to it.
SCREENS = {
    'window': (WINDOW, pictures.connect),
    'typed': (CARD, typed),
    'found': (CARD, found),
    'listed': (CARD, listed),
    'speed': (CARD, pictures.PICTURES['speed-check']),
    'countries': (CARD, pictures.PICTURES['countries']),
    'ai': (CARD, pictures.PICTURES['ai-services']),
    'idle': (DISPLAY, lambda page: None),
    'wait': (DISPLAY, wait),
    'done': (DISPLAY, pictures.connect),
}
#: What the display of the website shows, in both themes.
SHOWN = ('idle', 'wait', 'done')


def take(job):
    """One screen of the demo in one language and theme."""
    home, folder, name, code, theme = job
    file = folder / f'{name}-{theme}.{code}.png'
    if file.is_file():
        return
    (width, height), way = SCREENS[name]
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel='chrome', headless=True)
        for last in (False, False, True):       # A busy computer misses a moment now and then.
            page = chrome.new_page(viewport={'width': width, 'height': height}, device_scale_factor=2, color_scheme=theme,
                                   locale='en-US', reduced_motion='reduce')
            page.set_default_timeout(20000)
            try:
                page.goto(f'{home}?lang={code}')
                page.locator('.demo-bar').wait_for(state='attached')
                page.wait_for_timeout(700)
                page.evaluate("document.querySelector('.demo-bar').remove(); document.documentElement.style.setProperty('--demo-bar', '0px')")
                way(page)
                page.mouse.move(1, 1)
                page.evaluate('document.activeElement?.blur()')
                page.wait_for_timeout(700)
                file.write_bytes(page.screenshot())
                break
            except Error:
                if last:
                    raise
            finally:
                page.close()
        chrome.close()


def phone_states(folder, code):
    """Off, searching and connected: the first two are frames of the film, the third is its own picture."""
    def own(name):
        path = PHONE / f'{name}.{code}.webp'
        return path if path.is_file() else PHONE / f'{name}.webp'

    film, frames, clock = Image.open(own('android-film')), [], 0
    for number in range(film.n_frames):
        film.seek(number)
        film.load()
        frames.append((clock, film.convert('RGBA')))
        clock += film.info.get('duration') or 80
    # The search is on the screen about two and a half seconds after the start.
    middle = min(frames, key=lambda item: abs(item[0] - 2700))[1]
    for name, image in (('off', frames[0][1]), ('searching', middle), ('on', Image.open(own('android-on')).convert('RGBA'))):
        image.save(folder / f'phone-{name}.{code}.png')


# ---- the pictures

INK = {'light': '#14201c', 'dark': '#f3f1ea'}
SITE = DOCS / 'assets' / 'site'
#: The materials and the cable come from the website itself: site.css and site.js.
STYLE = """* { box-sizing: border-box; margin: 0 }
body { background: transparent; font-family: Inter, -apple-system, system-ui, sans-serif }
#stage { position: relative; isolation: isolate; overflow: hidden }
#stage > * { position: absolute }
#stage > .cable { z-index: 0 }
.face { inset: 0; z-index: -1; border-radius: 24px; background: var(--pw-bg) radial-gradient(90% 120% at 12% -20%, var(--gleam), transparent 70%); box-shadow: inset 0 0 0 1.5px var(--joint), inset 0 2px 0 var(--edge) }
.round { z-index: 1; border-radius: 50%; box-shadow: 0 2px 2px var(--shade-soft), 0 18px 26px -8px var(--shade) }
.round img { display: block; width: 100%; border-radius: 50% }
.glow { border-radius: 50%; background: radial-gradient(closest-side, rgb(62 224 160 / .5), rgb(62 224 160 / .15) 62%, transparent) }
.sleeve { width: 19px; height: 30px; border-radius: 0 0 4px 4px; background: linear-gradient(90deg, #7d766b, #e9e4db 22%, #c9c2b6 46%, #f4f1ea 64%, #857d71); box-shadow: 0 4px 6px -1px var(--shade); z-index: 1 }
.clamp { width: 30px; height: 26px; border-radius: 5px; background: linear-gradient(#8b8478, #f1ede5 30%, #a49c8f); box-shadow: 0 4px 6px -1px var(--shade); z-index: 1 }
.card, .window { z-index: 1; overflow: hidden; padding: 7px; border-radius: 22px; background: #121715; box-shadow: 0 0 0 1px var(--rim), 0 16px 24px -14px var(--shade) }
.card img, .window img { display: block; width: 100%; border-radius: 15px }
.cradle { border-radius: 30px; background: var(--pw-sunken); box-shadow: inset 0 3px 8px var(--shade-soft), inset 0 0 0 1px var(--joint), 0 1px 0 var(--edge) }
.phone { z-index: 1; padding: 5px; border-radius: calc(var(--w) * .13); background: linear-gradient(140deg, #5b6460, #101513 18%, #0b0f0e 80%, #48514d); box-shadow: 0 0 0 1px var(--rim), 0 16px 22px -14px var(--shade), 0 3px 6px var(--shade-soft) }
.phone img { display: block; width: 100%; border-radius: calc(var(--w) * .105) }
.name { z-index: 1; display: flex; align-items: center; font-weight: 800; letter-spacing: -.045em; color: var(--ink) }
.name span { display: block; flex: none }
.lamps { z-index: 1; display: flex; gap: 18px }
.lamps i { width: 11px; height: 11px; border-radius: 50%; background: var(--lamp-on); box-shadow: 0 0 0 2.5px var(--pw-sunken), 0 0 10px 1px rgb(52 211 153 / .6) }
.line { height: 14px; background: url(BRAID) 0 0 / auto 14px repeat-x; filter: drop-shadow(0 3px 2px var(--shade)) }
.step { z-index: 1; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; background: linear-gradient(#17875f, #0a6547); color: #fff; font-size: 16px; font-weight: 780; box-shadow: inset 0 1px 0 rgb(255 255 255 / .35), 0 0 0 1px #06402d, 0 5px 8px -2px var(--shade) }
[data-cable] { width: 0; height: 0 }""".replace('BRAID', (SITE / 'cable.webp').as_uri())


def image(path):
    return f'<img src="{path.as_uri()}">'


def box(kind, path, x, y, width, more=''):
    return f'<div class="{kind}" style="left:{x}px;top:{y}px;width:{width}px;--w:{width}px;{more}">{image(path)}</div>'


def name(size, x, y):
    return (f'<div class="name" style="left:{x}px;top:{y}px;font-size:{size}px;gap:{size * .3:.1f}px">'
            f'<span style="width:{size * 1.2:.1f}px;height:{size * 1.2:.1f}px">{MARK}</span>Proxy Workbench</div>')


def button(theme, x, y, size):
    """The lit button of the website with its light and the sleeve that holds the cable."""
    file = SITE / ('button-on-dark.webp' if theme == 'dark' else 'button-on.webp')
    return (f'<div class="glow" style="left:{x - size * .3}px;top:{y - size * .3}px;width:{size * 1.6}px;height:{size * 1.6}px"></div>'
            f'<div class="round" style="left:{x}px;top:{y}px;width:{size}px;height:{size}px">{image(file)}</div>'
            f'<div class="sleeve" style="left:{x + size / 2 - 9.5}px;top:{y + size - 4}px"></div>')


def cable(*places):
    """The places that the cable of site.js passes, each as (x, y, way)."""
    return ''.join(f'<i data-cable="{way}" style="left:{x}px;top:{y}px"></i>' for x, y, way in places)


def three(kind, files, width, gap, top=0, left=0):
    """Three screens of one size from edge to edge. When there is room above them, the cable leads through their numbers."""
    parts, step = [], width + gap
    if top:
        middle = left + width / 2
        parts.append(f'<div class="line" style="left:{middle}px;top:14px;width:{2 * step}px"></div>')
        parts += [f'<div class="step" style="left:{middle + number * step - 17}px;top:4px">{number + 1}</div>' for number in range(3)]
    parts += [box(kind, file, left + number * step, top, width) for number, file in enumerate(files)]
    return ''.join(parts)


def compose(code, folder):
    """The pictures of one language as (file name, width, height, theme, HTML)."""
    def screen(which, theme):
        return folder / f'{which}-{theme}.{code if code in COMPUTER else "en"}.png'

    def phone(state):
        return folder / f'phone-{state}.{code}.png'

    for theme in THEMES:
        yield (f'hero-{theme}', 838, 488, theme, '<div class="face"></div>' + name(43, 38, 34) + button(theme, 42, 134, 226)
               + box('window', screen('done', theme), 304, 138, 318) + '<div class="lamps" style="left:412px;top:384px"><i></i><i></i><i></i><i></i></div>'
               + '<div class="cradle" style="left:656px;top:38px;width:150px;height:324px"></div>' + box('phone', phone('on'), 669, 52, 124)
               + '<div class="sleeve" style="left:721.5px;top:320px;height:26px;border-radius:4px 4px 0 0"></div><div class="clamp" style="left:440px;top:425px"></div>'
               + cable((155, 384, 'down 40'), (232, 438, 'right 60'), (650, 438, 'right 60'), (731, 340, 'up 60')))
        yield (f'hero-narrow-{theme}', 324, 344, theme, '<div class="face"></div>' + name(27, 22, 22) + button(theme, 20, 96, 168)
               + box('phone', phone('on'), 206, 74, 100) + cable((104, 278, 'down 22'), (140, 316, 'right 26'), (220, 316, 'right 26'), (256, 290, 'up 22')))
    # The phones stand free, so their edge is the same on both themes of the page.
    tall = round(192 * 1333 / 600) + 10
    yield 'vpn', 838, 56 + tall + 24, 'dark', three('phone', [phone(state) for state in ('off', 'searching', 'on')], 202, 107, 56, left=9)
    if code not in COMPUTER:
        return
    ratio = CARD[1] / CARD[0]
    high, narrow = round((254 - 14) * ratio) + 14, round((300 - 14) * ratio) + 14
    for theme in THEMES:
        yield f'proxies-{theme}', 838, 56 + high + 22, theme, three('card', [screen(which, theme) for which in ('typed', 'found', 'listed')], 254, 37, 56, left=1)
        yield f'more-{theme}', 838, high + 22, theme, three('card', [screen(which, theme) for which in ('speed', 'countries', 'ai')], 254, 37, left=1)
        yield f'proxies-narrow-{theme}', 324, narrow + 24, theme, box('card', screen('listed', theme), 12, 2, 300)
        yield f'more-narrow-{theme}', 324, narrow + 24, theme, box('card', screen('ai', theme), 12, 2, 300)


def single(code, folder):
    """The website moves the screens itself, so it takes them one by one."""
    names = {'off': f'phone-off.{code}', 'searching': f'phone-searching.{code}'}
    if code in COMPUTER:
        names |= {name: f'{name}-dark.{code}' for name in SCREENS if name != 'window' and name not in SHOWN}
        names |= {f'{name}-{theme}': f'{name}-{theme}.{code}' for name in SHOWN for theme in THEMES}
    for name, file in names.items():
        screen, width = Image.open(folder / f'{file}.png').convert('RGBA'), 960 if name.partition('-')[0] in SHOWN else 520
        screen = screen.resize((width, round(screen.height * width / screen.width)), Image.LANCZOS)
        screen.save(OUT / code / f'screen-{name}.webp', quality=78, method=6)


def steady(page):
    """A busy computer now and then gives a picture made of repeated pieces. Two equal ones in a row are right."""
    last = None
    for _ in range(8):
        shot = page.screenshot(omit_background=True)
        if shot == last:
            return shot
        last = shot
    raise RuntimeError('The picture is a different one each time.')


def draw(code, folder):
    (OUT / code).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel='chrome', headless=True)
        page = chrome.new_page(device_scale_factor=2, reduced_motion='reduce')
        for title, width, height, theme, parts in compose(code, folder):
            page.emulate_media(color_scheme=theme, reduced_motion='reduce')
            page.set_viewport_size({'width': width, 'height': height})
            sheet = folder / f'sheet-{code}.html'
            sheet.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><link rel="stylesheet" href="{(DOCS / "site.css").as_uri()}"><style>{STYLE}</style>'
                             f'<div id="stage" data-cable-home style="width:{width}px;height:{height}px;--ink:{INK[theme]};--gleam:rgb(255 255 255 / {".75" if theme == "light" else ".07"});'
                             f'--rim:{"#000" if theme == "light" else "rgb(150 200 180 / .3)"}">{parts}</div><script src="{(DOCS / "site.js").as_uri()}"></script>', encoding='utf-8')
            page.goto(sheet.as_uri())
            page.evaluate('Promise.all([...document.images].map(image => image.decode()))')
            page.wait_for_timeout(250)      # the cable is laid when its braid has come
            shot = Image.open(io.BytesIO(steady(page)))
            shot.save(OUT / code / f'{title}.webp', quality=80, alpha_quality=80, method=6)
        chrome.close()
    single(code, folder)
    print(code, sum(file.stat().st_size for file in (OUT / code).glob('*.webp')) // 1024, 'KB', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('codes', nargs='*', help='languages, all when none is named')
    parser.add_argument('--screens', type=Path, help='a folder for the raw screens')
    args = parser.parse_args()
    common = loads_yaml((DOCS.parent / 'packaging/readme/common.yml').read_bytes())
    codes = args.codes or [item['code'] for item in common['languages']]
    with tempfile.TemporaryDirectory() as temporary, pictures.site() as home, ThreadPoolExecutor(4) as pool:
        folder = (args.screens or Path(temporary)).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        own = {code if code in COMPUTER else 'en' for code in codes}
        list(pool.map(take, [(home, folder, which, code, theme) for code in sorted(own) for theme in THEMES for which in SCREENS]))
        for code in codes:
            phone_states(folder, code)
        list(pool.map(lambda code: draw(code, folder), codes))


if __name__ == '__main__':
    main()
