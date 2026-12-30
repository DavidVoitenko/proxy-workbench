"""Capture real desktop/extension screenshots and render store graphics.

Run with a Python environment that has Playwright and Pillow:
    /Users/main/youtube/.venv/bin/python packaging/stores/capture_assets.py

The desktop pages are served from local loopback (127.0.0.1:0). The extension is the
store package itself, loaded into a throwaway profile of Chrome for Testing where every
address leads nowhere. No real VPN, proxy, or external network requests are made. Every required RGB asset is written as a
24-bit PNG without alpha channel.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
from functools import partial
import html
import http.server
import io
import json
from pathlib import Path
import shutil
import tempfile
import threading
import zipfile

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOCS = ROOT / 'docs'
ASSETS = HERE / 'assets'
EXT_OUT = ASSETS / 'extension'
DESK_OUT = ASSETS / 'desktop'
FASTLANE = HERE / 'fdroid' / 'fastlane' / 'metadata' / 'android'
CHROME_STORE_ZIP = HERE / 'packages' / 'proxy-workbench-extension-chrome-store.zip'

VIEWPORT_DESKTOP = {'width': 1366, 'height': 768}
EXT_SHOT_SIZE = (1280, 800)
POPUP_SIZE = (360, 600)  # Chrome shows a popup no taller than 600
# Words next to the popup: title, sentence, three points. The popup itself speaks 24 languages.
EXT_WORDS = {
    'en': {
        '01-connected': ('One button in your browser',
                         'Checked free proxies, your own proxy or the gateway of Proxy Workbench.',
                         ('A warning before the first free proxy', 'WebRTC limit while connected', 'No account')),
        '02-countries': ('Pick a country',
                         'Fastest is chosen at first. If a free proxy stops answering, the extension looks for another one.',
                         ('24 languages', 'Light and dark theme', 'Changes this browser only')),
        '03-site-rules': ('Only the sites you list',
                          'Everything else opens directly, without the proxy.',
                          ('Buttons for video, AI and social media', 'A country for a single site',
                           'Rules from SwitchyOmega and ZeroOmega')),
        '04-own-proxy': ('Your own proxy',
                         'Paste one line or fill in the fields: HTTP with a login or SOCKS5 without one.',
                         ('The login goes only to your proxy', 'The extra permission is asked only for a login',
                          'Never replaced by a stranger’s proxy')),
        '05-gateway-privacy': ('Gateway and a check',
                               'Use the gateway of Proxy Workbench on this computer and see what sites can see.',
                               ('The IP check runs only when you click', 'The WebRTC check needs no outside server',
                                'Settings stay in this browser')),
    },
    'ru': {
        '01-connected': ('Одна кнопка в браузере',
                         'Проверенные бесплатные прокси, свой прокси или шлюз Proxy Workbench.',
                         ('Предупреждение перед первым бесплатным прокси', 'Ограничение WebRTC при подключении',
                          'Без регистрации')),
        '02-countries': ('Выберите страну',
                         'Сначала стоит самая быстрая. Если бесплатный прокси замолчал, расширение ищет другой.',
                         ('24 языка', 'Светлая и тёмная тема', 'Меняет только этот браузер')),
        '03-site-rules': ('Только сайты из списка',
                          'Всё остальное открывается напрямую, без прокси.',
                          ('Кнопки для видео, нейросетей и соцсетей', 'Своя страна для сайта',
                           'Правила из SwitchyOmega и ZeroOmega')),
        '04-own-proxy': ('Свой прокси',
                         'Вставьте одну строку или заполните поля: HTTP с логином или SOCKS5 без него.',
                         ('Логин уходит только вашему прокси', 'Дополнительное право нужно только для логина',
                          'Чужой прокси его не заменит')),
        '05-gateway-privacy': ('Шлюз и проверка',
                               'Подключите шлюз Proxy Workbench на этом компьютере и узнайте, что видят сайты.',
                               ('Проверка IP только по нажатию', 'Проверка WebRTC без внешних серверов',
                                'Настройки остаются в браузере')),
    },
}


def _save_rgb_png(png_bytes: bytes, dest: Path, expected_size: tuple[int, int] | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgb = im.convert('RGB')
        if expected_size and rgb.size != expected_size:
            rgb = rgb.resize(expected_size, Image.Resampling.LANCZOS)
        rgb.save(dest, format='PNG', optimize=True)


def _save_resized_icon(src: Path, dest: Path, size: tuple[int, int], *, rgb_only: bool = False) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        out = im.convert('RGB' if rgb_only else 'RGBA')
        if out.size != size:
            out = out.resize(size, Image.Resampling.LANCZOS)
        out.save(dest, format='PNG', optimize=True)


def _data_uri(data: bytes, mime: str) -> str:
    return f'data:{mime};base64,{base64.b64encode(data).decode("ascii")}'


@contextmanager
def _serve_dir(directory: Path):
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(directory)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()


def _launch_chrome(playwright):
    chrome_app = Path('/Applications/Google Chrome.app')
    if chrome_app.exists():
        return playwright.chromium.launch(channel='chrome', headless=True)
    return playwright.chromium.launch(headless=True)


def _block_external(page, origin: str) -> None:
    def handle(route):
        url = route.request.url
        if url.startswith(origin) or url.startswith('data:') or url.startswith('about:'):
            route.continue_()
        else:
            route.abort()

    page.route('**/*', handle)


def _capture_desktop(browser) -> None:
    DESK_OUT.mkdir(parents=True, exist_ok=True)
    _save_resized_icon(DOCS / 'assets' / 'icon-512.png', DESK_OUT / 'logo-300.png', (300, 300))

    with _serve_dir(DOCS) as origin:
        def open_demo():
            page = browser.new_page(
                viewport=VIEWPORT_DESKTOP,
                device_scale_factor=1,
                color_scheme='dark',
                locale='en-US',
                reduced_motion='reduce',
            )
            _block_external(page, origin)
            page.set_default_timeout(15000)
            page.goto(f'{origin}/demo.html?lang=en')
            page.wait_for_timeout(1400)
            page.evaluate(
                "document.querySelector('.demo-bar')?.remove();"
                "document.documentElement.style.setProperty('--demo-bar', '0px');"
            )
            return page

        def connect(page):
            page.locator('#ob-connect').click()
            page.locator('#ob-find-agree').click()
            page.locator('#ob-place').wait_for(state='visible', timeout=20000)
            page.wait_for_timeout(5000)

        def find_proxies(page):
            page.locator('.nav[data-tab=scan]').click()
            page.locator('#shell-submit button').first.click()
            page.wait_for_timeout(6500)

        def shot(page, filename: str):
            page.mouse.move(1, 1)
            page.evaluate('document.activeElement?.blur()')
            page.wait_for_timeout(400)
            png = page.screenshot(type='png', full_page=False)
            _save_rgb_png(png, DESK_OUT / filename, (1366, 768))
            page.close()

        # 1. Connected VPN
        p = open_demo()
        connect(p)
        shot(p, 'shot-01-vpn-1366x768.png')

        # 2. Checked proxies list
        p = open_demo()
        find_proxies(p)
        p.locator('.nav[data-tab=results]').click()
        p.wait_for_timeout(2000)
        p.locator('#shell-check-run').click()
        p.locator('#shell-check-run').wait_for(state='visible', timeout=20000)
        p.wait_for_timeout(800)
        shot(p, 'shot-02-proxies-1366x768.png')

        # 3. Countries picker
        p = open_demo()
        connect(p)
        p.locator('#ob-place').click()
        p.wait_for_timeout(1200)
        shot(p, 'shot-03-countries-1366x768.png')

        # 4. Local rotating gateway
        p = open_demo()
        find_proxies(p)
        p.locator('.nav[data-tab=gateway]').click()
        p.wait_for_timeout(2000)
        shot(p, 'shot-04-gateway-1366x768.png')


def _sample_script(snapshot: dict) -> str:
    """Give the real popup sample data. Its own page, code, styles and texts stay as they are in the package."""
    return f"""
(() => {{
  if (location.protocol !== 'chrome-extension:' || !chrome.runtime?.id) return;
  const snap = {json.dumps(snapshot, ensure_ascii=False)};
  const answer = () => JSON.parse(JSON.stringify(snap));
  chrome.runtime.sendMessage = async (msg) => {{
    if (msg?.action === 'saveSettings') snap.settings = {{ ...snap.settings, ...(msg.settings || {{}}) }};
    return answer();
  }};
  chrome.tabs.query = async () => [{{ id: 7, url: 'https://example.org/' }}];
}})();
"""


@contextmanager
def _real_extension(playwright):
    """The store package in a throwaway profile of Chrome for Testing. Every address leads nowhere, so nothing connects."""
    with tempfile.TemporaryDirectory(prefix='pwb-store-') as tmp:
        unpacked, profile = Path(tmp).resolve() / 'extension', Path(tmp).resolve() / 'profile'
        with zipfile.ZipFile(CHROME_STORE_ZIP, 'r') as zf:
            zf.extractall(unpacked)
        context = playwright.chromium.launch_persistent_context(
            profile,
            executable_path=playwright.chromium.executable_path,
            ignore_default_args=['--disable-extensions'],
            chromium_sandbox=True,
            viewport={'width': POPUP_SIZE[0], 'height': POPUP_SIZE[1]},
            device_scale_factor=2,
            color_scheme='dark',
            locale='en-US',
            timezone_id='UTC',
            reduced_motion='reduce',
            args=['--headless=new', '--host-resolver-rules=MAP * ~NOTFOUND', '--no-first-run', '--no-default-browser-check',
                  '--disable-sync', f'--disable-extensions-except={unpacked}', f'--load-extension={unpacked}'],
        )
        try:
            page = context.new_page()
            page.goto('chrome://extensions/')
            card = page.locator('extensions-item').filter(has_text='Proxy Workbench')
            ident = card.get_attribute('id', timeout=20000)
            if card.locator('#errors-button').count() and card.locator('#errors-button').is_visible():
                raise RuntimeError('Chrome reports errors in the package')
            page.close()
            yield context, f'chrome-extension://{ident}/shared/popup.html'
        finally:
            context.close()


def _compose_ext_slide(browser, popup_png: bytes, title: str, subtitle: str, bullets: tuple[str, ...], dest: Path) -> None:
    popup_uri = _data_uri(popup_png, 'image/png')
    icon_uri = _data_uri((DOCS / 'assets' / 'icon-512.png').read_bytes(), 'image/png')
    bullet_html = ''.join(f'<li>{html.escape(b)}</li>' for b in bullets)
    doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1280px; height: 800px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: #f1f5f4;
  }}
  body {{
    background:
      radial-gradient(circle at 18% 22%, rgba(16, 185, 129, 0.24), transparent 52%),
      radial-gradient(circle at 82% 76%, rgba(56, 189, 248, 0.16), transparent 54%),
      linear-gradient(135deg, #071315 0%, #0b1c20 55%, #071117 100%);
  }}
  .canvas {{
    width: 1280px; height: 800px;
    display: flex; align-items: center; justify-content: space-between;
    padding: 30px 62px 30px 72px;
    gap: 48px;
  }}
  .copy {{
    flex: 1; max-width: 580px;
  }}
  .brand {{
    display: inline-flex; align-items: center; gap: 14px;
    margin-bottom: 30px;
    font-size: 20px; font-weight: 600; color: #a7f3d0; letter-spacing: 0.01em;
  }}
  .brand img {{
    width: 44px; height: 44px; border-radius: 11px;
  }}
  h1 {{
    font-size: 54px; line-height: 1.08; font-weight: 700;
    letter-spacing: -0.02em; margin-bottom: 20px;
    color: #ffffff;
  }}
  .sub {{
    font-size: 26px; line-height: 1.42; color: #c7d6d4;
    margin-bottom: 30px;
  }}
  ul {{
    list-style: none; display: flex; flex-direction: column; gap: 14px;
  }}
  li {{
    position: relative; padding-left: 28px;
    font-size: 23px; line-height: 1.35; color: #e2ecea;
  }}
  li::before {{
    content: ""; position: absolute; left: 0; top: 11px;
    width: 10px; height: 10px; border-radius: 50%;
    background: #10b981;
  }}
  .shot-wrap {{
    flex: 0 0 auto;
    display: flex; align-items: center; justify-content: center;
    padding: 10px;
    border-radius: 22px;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .shot-wrap img {{
    display: block;
    width: 432px; height: 720px;
    border-radius: 14px;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="copy">
      <div class="brand"><img src="{icon_uri}" alt="">Proxy Workbench</div>
      <h1>{html.escape(title)}</h1>
      <p class="sub">{html.escape(subtitle)}</p>
      <ul>{bullet_html}</ul>
    </div>
    <div class="shot-wrap">
      <img src="{popup_uri}" alt="">
    </div>
  </div>
</body>
</html>"""
    page = browser.new_page(viewport={'width': 1280, 'height': 800}, device_scale_factor=1)
    page.set_content(doc, wait_until='load')
    page.wait_for_timeout(150)
    png = page.screenshot(type='png', full_page=False)
    page.close()
    _save_rgb_png(png, dest, EXT_SHOT_SIZE)


def _render_html_graphic(browser, html_text: str, size: tuple[int, int], dest: Path) -> None:
    page = browser.new_page(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1)
    page.set_content(html_text, wait_until='load')
    page.wait_for_timeout(150)
    png = page.screenshot(type='png', full_page=False)
    page.close()
    _save_rgb_png(png, dest, size)


def _capture_extension(browser, playwright) -> None:
    EXT_OUT.mkdir(parents=True, exist_ok=True)
    _save_resized_icon(ROOT / 'extensions' / 'browser' / 'icons' / 'icon-128.png', EXT_OUT / 'icon-128.png', (128, 128))
    _save_resized_icon(DOCS / 'assets' / 'icon-512.png', EXT_OUT / 'logo-300.png', (300, 300))

    settings = {
        'source': 'free',
        'country': 'auto',
        'mode': 'all',
        'protectWebRTC': True,
        'disableWebRTC': False,
        'siteCountries': [],
        'presets': [],
        'customSites': [],
        'bypass': [],
        'ownProxy': {'scheme': 'http', 'host': '', 'port': 8080, 'username': '', 'password': ''},
        'gateway': {'scheme': 'http', 'host': '127.0.0.1', 'port': 8899},
        'consentAccepted': True,
        'theme': 'dark',
    }
    off = {
        'status': 'off',
        'source': 'free',
        'isStranger': False,
        'latencyMs': 0,
        'currentProxy': None,
        'webrtcProtected': True,
        'countryUnverified': False,
        'listCount': 145,
        'countries': {'DE': 42, 'NL': 31, 'US': 28, 'GB': 19, 'SE': 14, 'JP': 11},
        'route': {'mode': 'all', 'bypass': []},
    }
    # Name of the shot, what differs in the state, what differs in the settings, what to open and scroll to.
    shots = (
        ('01-connected', {'status': 'connected', 'isStranger': True, 'latencyMs': 84,
                          'currentProxy': {'kind': 'http', 'address': '198.51.100.24:8080', 'country': 'DE'}},
         {'country': 'DE'}, ''),
        ('02-countries', {}, {'theme': 'light'}, ''),
        ('03-site-rules', {'route': {'mode': 'sites', 'bypass': []}},
         {'mode': 'sites', 'presets': ['video', 'ai'], 'customSites': ['example.org', 'example.net']},
         "document.getElementById('settings-details').open = true;"
         "document.getElementById('settings-details').scrollIntoView({block: 'start'});"),
        ('04-own-proxy', {'source': 'own'},
         {'source': 'own', 'ownProxy': {'scheme': 'http', 'host': 'proxy.example.org', 'port': 8080, 'username': 'user',
                                        'password': 'sample'}},
         "document.getElementById('source-card').scrollIntoView({block: 'start'});"),
        ('05-gateway-privacy', {'source': 'gateway'}, {'source': 'gateway'},
         "document.querySelectorAll('details.card')[1].open = true;"
         "document.getElementById('source-card').scrollIntoView({block: 'start'});"),
    )

    with _real_extension(playwright) as (context, popup):
        for lang, words in EXT_WORDS.items():
            folder = EXT_OUT if lang == 'en' else EXT_OUT / lang
            for name, state, chosen, script in shots:
                page = context.new_page()
                failures: list[str] = []
                page.on('pageerror', lambda error: failures.append(str(error)))
                page.add_init_script(_sample_script({
                    'state': {**off, **state}, 'settings': {**settings, 'lang': lang, **chosen}, 'supportsAuthPermission': True,
                }))
                page.goto(popup)
                page.locator('#browser-info').filter(has_text='UTC').wait_for(state='attached')
                if script:
                    page.evaluate(script)
                page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))")
                popup_png = page.screenshot(type='png', full_page=False)
                page.close()
                if failures:
                    raise RuntimeError(f'{name}: ' + '; '.join(failures))
                _compose_ext_slide(browser, popup_png, *words[name], folder / f'shot-{name}-1280x800.png')

    icon_uri = _data_uri((DOCS / 'assets' / 'icon-512.png').read_bytes(), 'image/png')

    small_promo = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 440px; height: 280px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  body {{
    background:
      radial-gradient(circle at 20% 25%, rgba(16, 185, 129, 0.32), transparent 60%),
      linear-gradient(135deg, #071315 0%, #0d2327 100%);
    color: #f4f7f6;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    text-align: center; padding: 24px;
  }}
  img {{ width: 76px; height: 76px; border-radius: 18px; margin-bottom: 16px; }}
  h1 {{ font-size: 29px; font-weight: 700; letter-spacing: -0.02em; margin-bottom: 8px; }}
  p {{ font-size: 15px; line-height: 1.4; color: #c4d6d3; max-width: 340px; }}
</style></head>
<body>
  <img src="{icon_uri}" alt="">
  <h1>Proxy Workbench</h1>
  <p>One button for checked free proxies, your own proxy, or local gateway.</p>
</body></html>"""
    _render_html_graphic(browser, small_promo, (440, 280), EXT_OUT / 'promo-small-440x280.png')

    marquee = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1400px; height: 560px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  body {{
    background:
      radial-gradient(circle at 18% 50%, rgba(16, 185, 129, 0.28), transparent 55%),
      radial-gradient(circle at 82% 30%, rgba(56, 189, 248, 0.16), transparent 55%),
      linear-gradient(135deg, #061113 0%, #0c2125 60%, #071317 100%);
    color: #f4f7f6;
    display: flex; align-items: center; justify-content: center;
    padding: 0 96px; gap: 60px;
  }}
  img {{ width: 176px; height: 176px; border-radius: 40px; flex: 0 0 auto; }}
  .copy {{ max-width: 780px; }}
  .eyebrow {{ font-size: 18px; font-weight: 600; color: #6ee7b7; margin-bottom: 14px; letter-spacing: 0.04em; text-transform: uppercase; }}
  h1 {{ font-size: 64px; font-weight: 700; letter-spacing: -0.025em; line-height: 1.05; margin-bottom: 18px; }}
  p {{ font-size: 25px; line-height: 1.42; color: #c7d9d6; }}
</style></head>
<body>
  <img src="{icon_uri}" alt="">
  <div class="copy">
    <div class="eyebrow">Open-source browser extension</div>
    <h1>Proxy Workbench</h1>
    <p>One button for checked free proxies, your own proxy, or the local gateway. Site rules, optional WebRTC controls and 24 languages.</p>
  </div>
</body></html>"""
    _render_html_graphic(browser, marquee, (1400, 560), EXT_OUT / 'promo-marquee-1400x560.png')


def _fit_android_screenshot(src: Path, dest: Path, canvas_size: tuple[int, int] = (1080, 1920)) -> None:
    """Fit a real Android screenshot (e.g. 1080x2400) inside 1080x1920 RGB with zero cropping."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgb = im.convert('RGB')
        # Sample top-left corner for seamless vertical letterbox background
        bg_color = rgb.getpixel((4, 4))
        cw, ch = canvas_size
        sw, sh = rgb.size
        scale = min(cw / sw, ch / sh)
        nw, nh = round(sw * scale), round(sh * scale)
        resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new('RGB', canvas_size, bg_color)
        canvas.paste(resized, ((cw - nw) // 2, (ch - nh) // 2))
        canvas.save(dest, format='PNG', optimize=True)


def _capture_android(browser) -> None:
    en_images = FASTLANE / 'en-US' / 'images'
    ru_images = FASTLANE / 'ru-RU' / 'images'
    en_images.mkdir(parents=True, exist_ok=True)
    ru_images.mkdir(parents=True, exist_ok=True)

    _save_resized_icon(DOCS / 'assets' / 'icon-512.png', en_images / 'icon.png', (512, 512), rgb_only=False)

    shots = (
        ('android-on', '01-connected.png'),
        ('android-countries', '02-countries.png'),
        ('android-own-proxy', '03-own-proxy.png'),
    )
    open_dir = DOCS / 'assets' / 'screenshots' / 'open'
    for stem, out_name in shots:
        _fit_android_screenshot(open_dir / f'{stem}.webp', en_images / 'phoneScreenshots' / out_name)
        _fit_android_screenshot(open_dir / f'{stem}.ru.webp', ru_images / 'phoneScreenshots' / out_name)

    icon_uri = _data_uri((DOCS / 'assets' / 'icon-512.png').read_bytes(), 'image/png')
    with Image.open(open_dir / 'android-on.webp') as im:
        buf = io.BytesIO()
        im.convert('RGB').save(buf, format='PNG')
        phone_uri = _data_uri(buf.getvalue(), 'image/png')

    feature_html = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1024px; height: 500px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  body {{
    background:
      radial-gradient(circle at 22% 32%, rgba(16, 185, 129, 0.28), transparent 58%),
      radial-gradient(circle at 82% 72%, rgba(56, 189, 248, 0.16), transparent 56%),
      linear-gradient(135deg, #071315 0%, #0d2327 60%, #071216 100%);
    color: #f4f7f6;
    display: flex; align-items: center; justify-content: space-between;
    padding: 40px 72px;
  }}
  .copy {{ max-width: 570px; }}
  .brand {{ display: inline-flex; align-items: center; gap: 14px; margin-bottom: 22px; }}
  .brand img {{ width: 58px; height: 58px; border-radius: 14px; }}
  .brand span {{ font-size: 20px; font-weight: 600; color: #a7f3d0; }}
  h1 {{ font-size: 56px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.06; margin-bottom: 16px; }}
  p {{ font-size: 22px; line-height: 1.42; color: #c7d9d6; }}
  .phone {{
    width: 205px; padding: 7px; border-radius: 26px;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.18);
  }}
  .phone img {{ display: block; width: 100%; height: auto; border-radius: 20px; }}
</style></head>
<body>
  <div class="copy">
    <div class="brand"><img src="{icon_uri}" alt=""><span>Proxy Workbench</span></div>
    <h1>Workbench VPN</h1>
    <p>Free VPN and free proxies in one open-source app. No account needed. 24 languages.</p>
  </div>
  <div class="phone"><img src="{phone_uri}" alt=""></div>
</body></html>"""
    _render_html_graphic(browser, feature_html, (1024, 500), en_images / 'featureGraphic.png')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Take the store pictures from the real programs with sample data.')
    parser.add_argument('--only', choices=('desktop', 'extension', 'android'), action='append')
    only = parser.parse_args(argv).only or ('desktop', 'extension', 'android')
    if not CHROME_STORE_ZIP.is_file():
        raise SystemExit(f'Missing {CHROME_STORE_ZIP}; run packaging/stores/build.py first.')
    with sync_playwright() as playwright:
        browser = _launch_chrome(playwright)
        try:
            if 'desktop' in only:
                _capture_desktop(browser)
            if 'extension' in only:
                _capture_extension(browser, playwright)
            if 'android' in only:
                _capture_android(browser)
        finally:
            browser.close()
    print(json.dumps({'ok': True, 'desktop': str(DESK_OUT), 'extension': str(EXT_OUT), 'fastlane': str(FASTLANE)}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
