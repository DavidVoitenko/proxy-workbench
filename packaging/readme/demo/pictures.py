"""Take the pictures of the guides from the demo. Those of the README and of the front page: scenes.py, of the phone: phone.py.

    python packaging/readme/demo/pictures.py                     write docs/assets/screenshots/open/*.webp in all 24 languages
    python packaging/readme/demo/pictures.py connected speed-check --languages ar ja     only these

It needs Google Chrome, Playwright and Pillow. The demo has to be built first: python packaging/readme/demo/build.py
Every picture shows the pages of the app with the invented data of the demo, without the line that names it.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

import camera
from camera import appears, pass_time

OUT = camera.DOCS / 'assets' / 'screenshots' / 'open'
#: No picture may be heavier than this, in bytes.
LIMIT = 160_000


def connect(page):
    page.locator('#ob-connect').click()
    page.locator('#ob-find-agree').click()
    appears(page, '#ob-place')
    pass_time(page, 6500)     # The speed needs a few answers before its graph is drawn.


def ways(page, section, inner=None):
    """All ways and settings, one of its sections and, inside it, the part that holds the element `inner`."""
    page.locator('#ob-home-ways').click()
    button = page.locator(f'#ob-ways button[data-ob-open="{section}"]').first
    if not button.is_visible():
        page.locator('#ob-experts > summary').click()
    button.click()
    pass_time(page, 700)
    if inner:
        # The panel lists its parts by the titles that they have in the page.
        title = page.locator(f'details.ob-section:has({inner}) > summary > span').first.text_content()
        page.locator('#ob-panel button:visible').filter(has_text=title).first.click()
        pass_time(page, 700)


def tile(page, section):
    # Some of them stand on the main page only when they are needed.
    button = page.locator(f'button.ob-glass[data-ob-open="{section}"]:visible')
    if not button.count():
        return ways(page, section)
    button.first.click()
    pass_time(page, 700)


def own(page, text):
    page.locator('#ob-home-own').click()
    page.locator('#ob-text').fill(text)
    pass_time(page, 600)


def whole(page):
    connect(page)
    page.locator('[data-ob-open=ways]:visible').first.click()
    page.locator('#ob-device-switch').click()
    pass_time(page, 1500)
    if not page.locator('#ob-device-row').is_visible():     # The app goes back to the main page when the way changes.
        page.locator('[data-ob-open=ways]:visible').first.click()
        pass_time(page, 600)


def found(page):
    page.locator('.nav[data-tab=scan]').click()
    page.locator('#shell-submit button').first.click()
    pass_time(page, 8000)
    # In a low window the page moves to the result. The picture begins above the field for the site.
    page.evaluate("""() => {
      const field = document.querySelector('#shell-site');
      if (innerHeight < 800) scrollBy(0, field.getBoundingClientRect().top - 22);
    }""")


def tab(page, name):
    """A page of the menu. Its name glides to its place in the menu first."""
    page.locator(f'.nav[data-tab={name}]').click()
    pass_time(page, 2500)


def proxies(page):
    found(page)
    tab(page, 'results')
    page.locator('#shell-check-run').click()        # The speed and the sign "clean" of every row.
    appears(page, '#shell-check-run')
    pass_time(page, 900)


def details(page):
    proxies(page)
    page.get_by_text('192.0.2.11:8080', exact=False).first.click()
    pass_time(page, 1200)


def countries(page):
    connect(page)
    page.locator('#ob-place').click()
    pass_time(page, 1500)


def speed(page):
    connect(page)
    page.locator('#ob-check-open').click()
    pass_time(page, 500)
    page.locator('#ob-check-again').click()
    pass_time(page, 7500)


def gateway(page):
    found(page)
    tab(page, 'gateway')


def free_proxies(page):
    ways(page, 'free', '#ob-proxies-run')
    page.locator('#ob-proxies-site').fill('example.org')
    page.locator('#ob-proxies-agree').check()
    page.locator('#ob-proxies-run').click()
    pass_time(page, 2800)


def telegram(page):
    ways(page, 'free', '#ob-tg-open')
    page.locator('#ob-tg-open').click()
    pass_time(page, 700)


def ai(page):
    """Asked through a server: without one the page tells what the visitor's own country may not open."""
    connect(page)
    ways(page, 'ai')
    page.locator('#ob-ai-check').click()
    pass_time(page, 2800)


def reason(page):
    tile(page, 'why')
    page.locator('#ob-why-form input').first.fill('example.org')
    page.locator('#ob-why-run').click()
    pass_time(page, 3000)


def allowed(page):
    tile(page, 'why')
    page.locator('#ob-whitelist').click()
    pass_time(page, 3000)


def phone(page):
    own(page, LINK)
    page.locator('#ob-add-run').click()
    appears(page, '#ob-place')
    pass_time(page, 700)
    tile(page, 'phone')
    page.locator('#ob-phone-os-ios').click()
    pass_time(page, 500)
    page.locator('#ob-ios-key').click()
    pass_time(page, 1500)


def sharing(page):
    ways(page, 'help')
    page.locator('#ob-help-preview').click()
    pass_time(page, 500)
    page.locator('#ob-help-agree').check()
    page.locator('#ob-help-start').click()
    pass_time(page, 1200)


def hand_over(page):
    page.locator('#ob-home-ways').click()
    page.locator('#ob-ways [data-gh-open=share]').click()
    page.locator('details:has(#gh-handoff) > summary').click()
    page.locator('#gh-handoff').click()
    pass_time(page, 700)
    page.locator('#ob-handoff-apps input').first.check()
    page.locator('#ob-handoff-wifi').click()
    pass_time(page, 3500)


#: The address of a server that does not exist, from the names reserved for examples.
LINK = 'vless://00000000-0000-0000-0000-000000000000@server.example.org:443?security=tls#Demo'
#: The name of a picture and the way to it.
PICTURES = {
    'connected': connect,
    'quick-start-found': found,
    'whole-computer': whole,
    'proxies': proxies,
    'countries': countries,
    'speed-check': speed,
    'proxy-details': details,
    'gateway': gateway,
    'sources': lambda page: tab(page, 'sources'),
    'own-server-added': lambda page: own(page, LINK),
    'own-proxy-checked': lambda page: own(page, 'IP: 198.51.100.24\nPort: 3128\nLogin: demo\nPassword: demo'),
    'free-proxies': free_proxies,
    'phone-qr': phone,
    'ai-services': ai,
    'telegram-on': telegram,
    'why-result': reason,
    'allowed-check': allowed,
    'help-sharing': sharing,
    'handoff-page': hand_over,
}


#: These show the whole window. All others show one panel at its side: the rest is blurred then, so only the panel is kept.
WINDOWS = ('connected', 'quick-start-found', 'whole-computer', 'proxies', 'gateway', 'sources')
WIDTH, HEIGHT, TALL = 1440, 900, 1500
EDGES = """() => {
  const panel = [...document.querySelectorAll('#ob-panel, #details-dialog')].find(item => item.checkVisibility());
  const box = panel.getBoundingClientRect();
  const low = Math.max(...[...panel.querySelectorAll('*')].filter(item => item.checkVisibility() && item.childElementCount === 0)
    .map(item => item.getBoundingClientRect().bottom));
  return {x: box.x, y: 0, width: box.width, height: Math.min(box.bottom, Math.ceil(low) + 28)};
}"""


def file_of(name, code):
    return OUT / (f'{name}.webp' if code == 'en' else f'{name}.{code}.webp')


def take(browser, home, name, code):
    panel = name not in WINDOWS
    with camera.look(browser, home, code, 'dark', WIDTH, TALL if panel else HEIGHT, 2 if panel else 1) as page:
        PICTURES[name](page)
        camera.still(page)
        size = camera.webp(page.screenshot(clip=page.evaluate(EDGES) if panel else None), file_of(name, code))
    if size > LIMIT:
        raise SystemExit(f'{name} {code}: {size} bytes')
    return size


def language(home, names, code):
    """All pictures of one language, in a browser of their own."""
    total = 0
    with camera.chrome() as browser:
        for name in names:
            for last in (False, False, True):       # A busy computer misses a moment now and then.
                try:
                    total += take(browser, home, name, code)
                    break
                except Exception as error:
                    if last:
                        raise RuntimeError(f'{name} {code}: {error}') from error
    print(code, len(names), 'pictures of the guides,', total // 1024, 'KB', flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('names', nargs='*', help='pictures, all when none is named')
    parser.add_argument('--languages', nargs='+', help='languages of the website, all when none is named')
    parser.add_argument('--jobs', type=int, default=4, help='browsers at the same time')
    args = parser.parse_args(argv)
    known, codes = camera.languages(), args.languages or camera.languages()
    for wrong in [*(set(args.names) - set(PICTURES)), *(set(codes) - set(known))]:
        parser.error(f'unknown: {wrong}')
    with camera.site() as home, ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(lambda code: language(home, args.names or list(PICTURES), code), codes))


if __name__ == '__main__':
    main()
