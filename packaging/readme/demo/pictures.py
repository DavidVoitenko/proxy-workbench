"""Take the pictures of the README, the website and the guides from the demo.

    python packaging/readme/demo/pictures.py            write docs/assets/screenshots/open/*.webp, in English and Russian
    python packaging/readme/demo/pictures.py connected  only the named ones
    python packaging/readme/demo/pictures.py --readme   write docs/assets/screenshots/readme/*.webp: a smaller window,
                                                        round corners, both themes, every language. Add codes for a few only.

It needs Google Chrome and Playwright. The demo has to be built first: python packaging/readme/demo/build.py
Every picture shows the pages of the app with the invented data of the demo, without the line that names it.
"""
from contextlib import contextmanager
import base64
from functools import partial
import http.server
from pathlib import Path
import sys
import threading

DOCS = Path(__file__).resolve().parents[3] / 'docs'
sys.path.insert(0, str(DOCS.parent))
from proxy_workbench.workspace.yaml import loads_yaml

OUT = DOCS / 'assets' / 'screenshots' / 'open'
LIMIT = 300_000
README = OUT.parent / 'readme'
WINDOW = {'width': 1040, 'height': 668}
#: GitHub removes every style, so the round corners and the thin edge are part of the picture.
EDGE = {'dark': '#30363d', 'light': '#d1d9e0'}
CARD = """async ([source, width, radius, line, edge]) => {
  const image = new Image();
  image.src = source;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = Math.round(width * image.height / image.width);
  const ink = canvas.getContext('2d');
  ink.imageSmoothingQuality = 'high';
  ink.roundRect(0, 0, canvas.width, canvas.height, radius);
  ink.clip();
  ink.drawImage(image, 0, 0, canvas.width, canvas.height);
  ink.beginPath();
  ink.roundRect(line / 2, line / 2, canvas.width - line, canvas.height - line, radius - line / 2);
  ink.lineWidth = line;
  ink.strokeStyle = edge;
  ink.stroke();
  return canvas.toDataURL('image/webp', .84).split(',')[1];
}"""


def connect(page):
    page.locator('#ob-connect').click()
    page.locator('#ob-find-agree').click()
    page.locator('#ob-place').wait_for(state='visible', timeout=20000)
    page.wait_for_timeout(6500)     # The speed needs a few answers before its graph is drawn.


def ways(page, section, inner=None):
    """All ways and settings, one of its sections and, inside it, the part that holds the element `inner`."""
    page.locator('#ob-home-ways').click()
    button = page.locator(f'#ob-ways button[data-ob-open="{section}"]').first
    if not button.is_visible():
        page.locator('#ob-experts > summary').click()
    button.click()
    page.wait_for_timeout(700)
    if inner:
        # The panel lists its parts by the titles that they have in the page.
        title = page.locator(f'details.ob-section:has({inner}) > summary > span').first.text_content()
        page.locator('#ob-panel button:visible').filter(has_text=title).first.click()
        page.wait_for_timeout(700)


def tile(page, section):
    # Some of them stand on the main page only when they are needed.
    button = page.locator(f'button.ob-glass[data-ob-open="{section}"]:visible')
    if not button.count():
        return ways(page, section)
    button.first.click()
    page.wait_for_timeout(700)


def own(page, text):
    page.locator('#ob-home-own').click()
    page.locator('#ob-text').fill(text)
    page.wait_for_timeout(600)


def whole(page):
    connect(page)
    page.locator('[data-ob-open=ways]:visible').first.click()
    page.locator('#ob-device-switch').click()
    page.wait_for_timeout(1500)
    if not page.locator('#ob-device-row').is_visible():     # The app goes back to the main page when the way changes.
        page.locator('[data-ob-open=ways]:visible').first.click()
        page.wait_for_timeout(600)


def found(page):
    page.locator('.nav[data-tab=scan]').click()
    page.locator('#shell-submit button').first.click()
    page.wait_for_timeout(8000)
    # In a low window the page moves to the result. The picture begins above the field for the site.
    page.evaluate("""() => {
      const field = document.querySelector('#shell-site');
      if (innerHeight < 800) scrollBy(0, field.getBoundingClientRect().top - 22);
    }""")


def tab(page, name):
    """A page of the menu. Its name glides to its place in the menu first."""
    page.locator(f'.nav[data-tab={name}]').click()
    page.wait_for_timeout(2500)


def proxies(page):
    found(page)
    tab(page, 'results')
    page.locator('#shell-check-run').click()        # The speed and the sign "clean" of every row.
    page.locator('#shell-check-run').wait_for(state='visible', timeout=20000)
    page.wait_for_timeout(900)


def details(page):
    proxies(page)
    page.get_by_text('192.0.2.11:8080', exact=False).first.click()
    page.wait_for_timeout(1200)


def countries(page):
    connect(page)
    page.locator('#ob-place').click()
    page.wait_for_timeout(1500)


def speed(page):
    connect(page)
    page.locator('#ob-check-open').click()
    page.wait_for_timeout(500)
    page.locator('#ob-check-again').click()
    page.wait_for_timeout(7500)


def gateway(page):
    found(page)
    tab(page, 'gateway')


def free_proxies(page):
    ways(page, 'free', '#ob-proxies-run')
    page.locator('#ob-proxies-site').fill('example.org')
    page.locator('#ob-proxies-agree').check()
    page.locator('#ob-proxies-run').click()
    page.wait_for_timeout(2800)


def telegram(page):
    ways(page, 'free', '#ob-tg-open')
    page.locator('#ob-tg-open').click()
    page.wait_for_timeout(700)


def ai(page):
    ways(page, 'ai')
    page.locator('#ob-ai-check').click()
    page.wait_for_timeout(2800)


def reason(page):
    tile(page, 'why')
    page.locator('#ob-why-form input').first.fill('example.org')
    page.locator('#ob-why-run').click()
    page.wait_for_timeout(3000)


def allowed(page):
    tile(page, 'why')
    page.locator('#ob-whitelist').click()
    page.wait_for_timeout(3000)


def phone(page):
    own(page, LINK)
    page.locator('#ob-add-run').click()
    page.locator('#ob-place').wait_for(state='visible', timeout=20000)
    page.wait_for_timeout(700)
    tile(page, 'phone')
    page.locator('#ob-phone-os-ios').click()
    page.wait_for_timeout(500)
    page.locator('#ob-ios-key').click()
    page.wait_for_timeout(1500)


def sharing(page):
    ways(page, 'help')
    page.locator('#ob-help-preview').click()
    page.wait_for_timeout(500)
    page.locator('#ob-help-agree').check()
    page.locator('#ob-help-start').click()
    page.wait_for_timeout(1200)


def hand_over(page):
    page.locator('#ob-home-ways').click()
    page.locator('#ob-ways [data-gh-open=share]').click()
    page.locator('details:has(#gh-handoff) > summary').click()
    page.locator('#gh-handoff').click()
    page.wait_for_timeout(700)
    page.locator('#ob-handoff-apps input').first.check()
    page.locator('#ob-handoff-wifi').click()
    page.wait_for_timeout(3500)


#: The address of a server that does not exist, from the names reserved for examples.
LINK = 'vless://00000000-0000-0000-0000-000000000000@server.example.org:443?security=tls#Demo'
#: The name of a picture and the way to it.
PICTURES = {
    'connect': lambda page: None,
    'connected': connect,
    'quick-start-found': found,
    'whole-computer': whole,
    'proxies': proxies,
    'countries': countries,
    'speed-check': speed,
    'tools': lambda page: tab(page, 'tools'),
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


#: These show one panel at the side of the window. The rest of the window is blurred, so only the panel is kept.
PANELS = set(PICTURES) - {'connect', 'connected', 'quick-start-found', 'whole-computer', 'proxies', 'gateway', 'sources', 'tools'}
EDGES = """() => {
  const panel = [...document.querySelectorAll('#ob-panel, #details-dialog')].find(item => item.checkVisibility());
  const box = panel.getBoundingClientRect();
  const low = Math.max(...[...panel.querySelectorAll('*')].filter(item => item.checkVisibility() && item.childElementCount === 0)
    .map(item => item.getBoundingClientRect().bottom));
  return {x: box.x, y: 0, width: box.width, height: Math.min(box.bottom, Math.ceil(low) + 28)};
}"""


@contextmanager
def site():
    class Files(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), partial(Files, directory=str(DOCS)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/demo.html'
    finally:
        server.shutdown()
        server.server_close()


def write(folder, name, code, content):
    if len(content) > LIMIT:
        raise SystemExit(f'{name} {code}: {len(content)} bytes')
    (folder / (f'{name}.webp' if code == 'en' else f'{name}.{code}.webp')).write_bytes(content)
    print(name, code, len(content), flush=True)


def readme(codes):
    """The pictures of the README. The three of the phone are the large ones of the website, smaller."""
    from playwright.sync_api import sync_playwright

    README.mkdir(parents=True, exist_ok=True)
    with site() as home, sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel='chrome', headless=True)
        table = chrome.new_page()

        def card(kind, content, *shape):
            return base64.b64decode(table.evaluate(CARD, [f'data:image/{kind};base64,{base64.b64encode(content).decode()}', *shape]))

        def shoot(page, name, code, theme):
            page.mouse.move(1, 1)
            page.evaluate('document.activeElement?.blur()')
            page.wait_for_timeout(700)
            write(README, f'{name}-{theme}', code, card('png', page.screenshot(), 1560, 32, 4, EDGE[theme]))

        languages = [item['code'] for item in loads_yaml((DOCS.parent / 'packaging/readme/common.yml').read_bytes())['languages']]
        for code in codes or languages:
            for theme in EDGE:
                for name, way in (('connected', connect), ('quick-start-found', found)):
                    page = chrome.new_page(viewport=WINDOW, device_scale_factor=1.5, color_scheme=theme, locale='en-US', reduced_motion='reduce')
                    page.set_default_timeout(20000)
                    page.goto(f'{home}?lang={code}')
                    page.wait_for_timeout(1200)
                    page.evaluate("document.querySelector('.demo-bar').remove(); document.documentElement.style.setProperty('--demo-bar', '0px')")
                    way(page)
                    shoot(page, name, code, theme)
                    if way is found:
                        proxies(page)
                        shoot(page, 'proxies', code, theme)
                    page.close()
            for name in ('android-on', 'android-countries', 'android-own-proxy'):
                large = OUT / (f'{name}.webp' if code == 'en' else f'{name}.{code}.webp')
                if large.is_file():
                    write(README, name, code, card('webp', large.read_bytes(), 600, 44, 3, EDGE['dark']))
        chrome.close()


def main(names):
    if names[:1] == ['--readme']:
        return readme(names[1:])
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    with site() as home, sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel='chrome', headless=True)
        for name in names or PICTURES:
            for code in ('en', 'ru'):
                panel = name in PANELS
                page = chrome.new_page(viewport={'width': 1440, 'height': 1500 if panel else 900}, color_scheme='dark',
                                       locale='en-US', reduced_motion='reduce')
                page.set_default_timeout(8000)
                page.goto(f'{home}?lang={code}')
                page.wait_for_timeout(1200)
                page.evaluate("document.querySelector('.demo-bar').remove(); document.documentElement.style.setProperty('--demo-bar', '0px')")
                PICTURES[name](page)
                page.mouse.move(1, 1)
                page.evaluate('document.activeElement?.blur()')
                page.wait_for_timeout(600)
                # Its own session of the browser does not know the size of the page yet.
                session = page.context.new_cdp_session(page)
                session.send('Emulation.setDeviceMetricsOverride',
                             {'width': 1440, 'height': 1500 if panel else 900, 'deviceScaleFactor': 1, 'mobile': False})
                page.wait_for_timeout(500)
                clip = page.evaluate(EDGES) | {'scale': 2} if panel else {'x': 0, 'y': 0, 'width': 1440, 'height': 900, 'scale': 1}
                shot = session.send('Page.captureScreenshot', {'format': 'webp', 'quality': 84, 'clip': clip})
                content = base64.b64decode(shot['data'])
                write(OUT, name, code, content)
                page.close()
        chrome.close()


if __name__ == '__main__':
    main(sys.argv[1:])
