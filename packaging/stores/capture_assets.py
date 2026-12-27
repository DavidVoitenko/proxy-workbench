"""Capture real desktop/extension screenshots and render store graphics.

Run with a Python environment that has Playwright and Pillow:
    /Users/main/youtube/.venv/bin/python packaging/stores/capture_assets.py

All pages are served from local loopback (127.0.0.1:0). No real VPN, proxy, or
external network requests are made. Every required RGB asset is written as a
24-bit PNG without alpha channel.
"""
from __future__ import annotations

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


def _ext_shim_script(snapshot: dict) -> str:
    snap_json = json.dumps(snapshot, ensure_ascii=False)
    return f"""
(() => {{
  const baseUrl = location.origin + '/';
  const snap = {snap_json};
  const api = {{
    runtime: {{
      getURL: (p) => baseUrl + String(p || '').replace(/^\\/+/, ''),
      sendMessage: async (msg) => {{
        if (!msg || msg.action === 'getState') return JSON.parse(JSON.stringify(snap));
        if (msg.action === 'saveSettings') {{
          snap.settings = {{ ...snap.settings, ...(msg.settings || {{}}) }};
          return JSON.parse(JSON.stringify(snap));
        }}
        if (msg.action === 'changeWebRTC') {{
          snap.settings.protectWebRTC = Boolean(msg.enable);
          snap.state.webrtcProtected = Boolean(msg.enable);
          return JSON.parse(JSON.stringify(snap));
        }}
        return JSON.parse(JSON.stringify(snap));
      }},
      onMessage: {{ addListener: () => {{}} }},
    }},
    i18n: {{
      getUILanguage: () => 'en',
      getMessage: () => '',
    }},
    privacy: {{
      network: {{ webRTCIPHandlingPolicy: {{ get() {{}}, set() {{}}, clear() {{}} }} }},
    }},
    tabs: {{
      query: async () => [{{ id: 7, url: 'https://example.org/' }}],
      onRemoved: {{ addListener: () => {{}} }},
    }},
    permissions: {{
      contains: async () => false,
      request: async () => true,
    }},
    storage: {{
      local: {{
        get: async () => ({{}}),
        set: async () => {{}},
      }},
      onChanged: {{ addListener: () => {{}} }},
    }},
  }};
  globalThis.chrome = api;
}})();
"""


def _compose_ext_slide(browser, popup_png: bytes, title: str, subtitle: str, bullets: list[str], dest: Path) -> None:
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
    padding: 58px 78px;
    gap: 54px;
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
    font-size: 22px; line-height: 1.48; color: #c7d6d4;
    margin-bottom: 30px;
  }}
  ul {{
    list-style: none; display: flex; flex-direction: column; gap: 14px;
  }}
  li {{
    position: relative; padding-left: 26px;
    font-size: 19px; line-height: 1.4; color: #e2ecea;
  }}
  li::before {{
    content: ""; position: absolute; left: 0; top: 9px;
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
    max-height: 676px;
    max-width: 430px;
    width: auto; height: auto;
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


def _capture_extension(browser) -> None:
    EXT_OUT.mkdir(parents=True, exist_ok=True)
    _save_resized_icon(ROOT / 'extensions' / 'browser' / 'icons' / 'icon-128.png', EXT_OUT / 'icon-128.png', (128, 128))
    _save_resized_icon(DOCS / 'assets' / 'icon-512.png', EXT_OUT / 'logo-300.png', (300, 300))

    base_settings = {
        'source': 'free',
        'country': 'auto',
        'mode': 'all',
        'protectWebRTC': True,
        'presets': ['video', 'ai'],
        'customSites': ['example.org'],
        'bypass': ['bank.example'],
        'ownProxy': {'scheme': 'http', 'host': '', 'port': 8080, 'username': '', 'password': ''},
        'gateway': {'scheme': 'http', 'host': '127.0.0.1', 'port': 8899},
        'consentAccepted': True,
        'theme': 'dark',
        'lang': 'en',
    }
    countries = {'DE': 42, 'NL': 31, 'US': 28, 'GB': 19, 'SE': 14, 'JP': 11}

    states = [
        (
            {
                'state': {
                    'status': 'connected',
                    'source': 'free',
                    'isStranger': True,
                    'latencyMs': 84,
                    'currentProxy': {'kind': 'http', 'address': '198.51.100.24:8080', 'country': 'DE'},
                    'webrtcProtected': True,
                    'countryUnverified': False,
                    'listCount': 145,
                    'countries': countries,
                    'route': {'mode': 'all', 'bypass': ['bank.example']},
                },
                'settings': {**base_settings, 'country': 'DE'},
                'supportsAuthPermission': True,
            },
            None,
            'One button in your browser',
            'Connect through checked free proxies, your own proxy, or the local Proxy Workbench gateway.',
            [
                'A warning before you use free proxies',
                'Optional WebRTC limits where supported',
                'No account, settings stay in this browser',
            ],
            'shot-01-connected-1280x800.png',
        ),
        (
            {
                'state': {
                    'status': 'off',
                    'source': 'free',
                    'isStranger': False,
                    'latencyMs': 0,
                    'currentProxy': None,
                    'webrtcProtected': True,
                    'countryUnverified': False,
                    'listCount': 145,
                    'countries': countries,
                    'route': {'mode': 'all', 'bypass': ['bank.example']},
                },
                'settings': {**base_settings, 'country': 'auto'},
                'supportsAuthPermission': True,
            },
            None,
            'Choose a country or use Fastest',
            'If a free proxy stops responding, the extension looks for another one.',
            [
                '24 built-in interface languages',
                'Light, dark, or system theme',
                'Proxy settings apply only to this browser',
            ],
            'shot-02-countries-1280x800.png',
        ),
        (
            {
                'state': {
                    'status': 'off',
                    'source': 'free',
                    'isStranger': False,
                    'latencyMs': 0,
                    'currentProxy': None,
                    'webrtcProtected': True,
                    'countryUnverified': False,
                    'listCount': 145,
                    'countries': countries,
                    'route': {'mode': 'sites', 'bypass': ['bank.example']},
                },
                'settings': {**base_settings, 'mode': 'sites', 'presets': ['video', 'ai']},
                'supportsAuthPermission': True,
            },
            "document.getElementById('settings-details').open = true;"
            "document.getElementById('settings-details').scrollIntoView({block: 'start'});",
            'Route only listed sites',
            'Choose individual sites or groups. Sites you exclude connect directly and can see your IP address.',
            [
                'Quick buttons for Video, AI, and Social media',
                'Choose a country per site with free proxies',
                'SwitchyOmega, ZeroOmega, and AutoProxy import',
            ],
            'shot-03-site-rules-1280x800.png',
        ),
        (
            {
                'state': {
                    'status': 'off',
                    'source': 'gateway',
                    'isStranger': False,
                    'latencyMs': 0,
                    'currentProxy': None,
                    'webrtcProtected': True,
                    'countryUnverified': False,
                    'listCount': 145,
                    'countries': countries,
                    'route': {'mode': 'all', 'bypass': ['bank.example']},
                },
                'settings': {**base_settings, 'source': 'gateway'},
                'supportsAuthPermission': True,
            },
            "document.querySelectorAll('details.card')[1].open = true;"
            "document.getElementById('source-card').scrollIntoView({block: 'start'});",
            'Local gateway & visibility',
            'Pair with Proxy Workbench running on 127.0.0.1:8899 and inspect what sites can see.',
            [
                'Works with your own HTTP or SOCKS5 proxy',
                'Optional proxy login permission on demand',
                'Optional IP check via ipify and local WebRTC check',
            ],
            'shot-04-gateway-privacy-1280x800.png',
        ),
    ]

    with tempfile.TemporaryDirectory() as tmp:
        unpacked = Path(tmp)
        with zipfile.ZipFile(CHROME_STORE_ZIP, 'r') as zf:
            zf.extractall(unpacked)
        with _serve_dir(unpacked) as origin:
            for snap, post_js, title, sub, bullets, out_name in states:
                page = browser.new_page(
                    viewport={'width': 380, 'height': 660},
                    device_scale_factor=2,
                    color_scheme='dark',
                    locale='en-US',
                    timezone_id='UTC',
                    reduced_motion='reduce',
                )
                _block_external(page, origin)
                page.add_init_script(_ext_shim_script(snap))
                page.goto(f'{origin}/shared/popup.html')
                page.locator('#browser-info').filter(has_text='UTC · en-US').wait_for(state='attached')
                if post_js:
                    page.evaluate(post_js)
                    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))")
                popup_png = page.screenshot(type='png', full_page=False)
                page.close()
                _compose_ext_slide(browser, popup_png, title, sub, bullets, EXT_OUT / out_name)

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


def main() -> int:
    if not CHROME_STORE_ZIP.is_file():
        raise SystemExit(f'Missing {CHROME_STORE_ZIP}; run packaging/stores/build.py first.')
    with sync_playwright() as playwright:
        browser = _launch_chrome(playwright)
        try:
            _capture_desktop(browser)
            _capture_extension(browser)
            _capture_android(browser)
        finally:
            browser.close()
    print(json.dumps({'ok': True, 'desktop': str(DESK_OUT), 'extension': str(EXT_OUT), 'fastlane': str(FASTLANE)}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
