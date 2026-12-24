"""Make the large pictures of the README and of the front page of the website: one series, from real screens only.

    python packaging/readme/demo/scenes.py              every language
    python packaging/readme/demo/scenes.py ru de        only these
    python packaging/readme/demo/scenes.py --screens F  keep the raw screens in the folder F and take them from there next time

Written to docs/assets/readme/<language>/:

    hero, hero-narrow   the computer and the phone, connected, in the landscape of the app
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

INK = {'light': '#0a1f1d', 'dark': '#ffffff'}
STYLE = """* { box-sizing: border-box; margin: 0 }
body { background: transparent; font-family: Inter, -apple-system, system-ui, sans-serif }
#stage { position: relative; overflow: hidden }
#stage > * { position: absolute }
.sky { inset: 0; border-radius: 20px; background-size: cover; overflow: hidden }
.sky::after { content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 0 0 1px var(--rim) }
.window img, .card img { display: block; width: 100% }
.window { overflow: hidden; border-radius: 12px; box-shadow: 0 0 0 1px var(--edge), 0 26px 50px -14px var(--shade), 0 6px 16px -6px var(--shade) }
.card { overflow: hidden; border-radius: 22px; box-shadow: 0 16px 26px -14px var(--shade), 0 3px 8px -3px var(--shade) }
.card::after { content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 0 0 1px var(--edge) }
.open { box-shadow: none; mask-image: linear-gradient(#000 78%, transparent) }   /* The panel goes on below: it fades instead of ending in the middle of a line. */
.phone { padding: 5px; border-radius: calc(var(--w) * .13); background: linear-gradient(150deg, #3b4f4c, #0a1213 24%, #0a1213 76%, #32443f);
  box-shadow: 0 0 0 1px rgb(150 225 200 / .28), 0 18px 24px -16px var(--shade), 0 3px 8px -4px var(--shade) }
.phone img { display: block; width: 100%; border-radius: calc(var(--w) * .105) }
.name { display: flex; align-items: center; justify-content: center; left: 0; right: 0; font-weight: 720; letter-spacing: -.025em; color: var(--ink) }
.name span { display: block; flex: none }
.line { height: 2px; border-radius: 2px; background: linear-gradient(90deg, #12a876, #34d399) }
.step { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; background: linear-gradient(180deg, #14b07d, #067a52);
  color: #fff; font-size: 15px; font-weight: 720; box-shadow: 0 0 0 4px rgb(16 185 129 / .18) }"""
SHADE = {'light': ('rgb(8 60 52 / .30)', 'rgb(8 60 52 / .16)', 'rgb(6 80 60 / .12)'),
         'dark': ('rgb(0 0 0 / .78)', 'rgb(150 240 210 / .26)', 'rgb(120 255 210 / .16)')}
SKY = {'light': ('night-light.webp', '50% 34%'), 'dark': ('aurora-dark.webp', '50% 20%')}


def image(path):
    return f'<img src="{path.as_uri()}">'


def box(kind, path, x, y, width, more=''):
    return f'<div class="{kind}" style="left:{x}px;top:{y}px;width:{width}px;--w:{width}px;{more}">{image(path)}</div>'


def sky(theme):
    file, place = SKY[theme]
    dim = 'linear-gradient(rgb(2 8 14 / .12), rgb(2 8 14 / .58)), ' if theme == 'dark' else ''
    return f'<div class="sky" style="background-image:{dim}url({(DOCS / "art" / file).as_uri()});background-position:{place}"></div>'


def name(size, y):
    return (f'<div class="name" style="top:{y}px;font-size:{size}px;gap:{size * .34:.1f}px">'
            f'<span style="width:{size * 1.3:.1f}px;height:{size * 1.3:.1f}px">{MARK}</span>Proxy Workbench</div>')


def three(kind, files, width, gap, top=0, left=0):
    """Three screens of one size from edge to edge, with their numbers above them when there is room."""
    parts, step = [], width + gap
    if top:
        middle = left + width / 2
        parts.append(f'<div class="line" style="left:{middle}px;top:18px;width:{2 * step}px"></div>')
        parts += [f'<div class="step" style="left:{middle + number * step - 15}px;top:4px">{number + 1}</div>' for number in range(3)]
    parts += [box(kind, file, left + number * step, top, width) for number, file in enumerate(files)]
    return ''.join(parts)


def compose(code, folder):
    """The pictures of one language as (file name, width, height, theme, HTML)."""
    def screen(which, theme):
        return folder / f'{which}-{theme}.{code if code in COMPUTER else "en"}.png'

    def phone(state):
        return folder / f'phone-{state}.{code}.png'

    for theme in THEMES:
        # Both devices are 376 high, and the space around them is the same on three sides.
        yield (f'hero-{theme}', 838, 488, theme, sky(theme) + name(27, 24) + box('window', screen('window', theme), 28, 84, 585.4)
               + box('phone', phone('on'), 635.3, 84, 174.7))
        # The phone sinks into the lower edge between two of its cards.
        yield (f'hero-narrow-{theme}', 324, 314, theme, sky(theme) + name(21, 18) + box('phone', phone('on'), 50, 62, 224))
    tall = round(194 * 1333 / 600) + 10
    yield 'vpn', 838, 48 + tall + 28, 'dark', three('phone', [phone(state) for state in ('off', 'searching', 'on')], 202, 107, 48, left=9)
    if code not in COMPUTER:
        return
    high = round(254 * CARD[1] / CARD[0])
    for theme in THEMES:
        yield f'proxies-{theme}', 838, 48 + high + 26, theme, three('card', [screen(which, theme) for which in ('typed', 'found', 'listed')], 254, 38, 48)
        yield f'more-{theme}', 838, high, theme, three('card open', [screen(which, theme) for which in ('speed', 'countries', 'ai')], 254, 38)
        yield f'proxies-narrow-{theme}', 324, round(300 * CARD[1] / CARD[0]) + 26, theme, box('card', screen('listed', theme), 12, 0, 300)
        yield f'more-narrow-{theme}', 324, round(300 * CARD[1] / CARD[0]), theme, box('card open', screen('ai', theme), 12, 0, 300)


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
        page = chrome.new_page(device_scale_factor=2)
        for title, width, height, theme, parts in compose(code, folder):
            shade, edge, rim = SHADE[theme]
            page.set_viewport_size({'width': width, 'height': height})
            sheet = folder / f'sheet-{code}.html'
            sheet.write_text(f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style><div id="stage" style="width:{width}px;height:{height}px;'
                             f'--shade:{shade};--edge:{edge};--rim:{rim};--ink:{INK[theme]}">{parts}</div>', encoding='utf-8')
            page.goto(sheet.as_uri())
            page.evaluate('Promise.all([...document.images].map(image => image.decode()))')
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
