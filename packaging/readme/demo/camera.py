"""The demo in front of a camera: every language, always the same moment, and no waiting for it.

The clock of the page is ours. What takes the app eight seconds takes a moment here, a busy computer changes nothing, and the same
app gives the same picture again. pictures.py and scenes.py say what is done on the page.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import partial
import http.server
import io
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / 'docs'
#: A Tuesday morning. The app shows it beside a server that was checked.
MOMENT = datetime(2027, 1, 5, 10, 0, tzinfo=timezone.utc)
#: The app calls one language in another way than the website.
APP = {'zh-CN': 'zh'}


def languages():
    """The 24 languages of the website. The app on a computer speaks all of them."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from proxy_workbench.workspace.yaml import loads_yaml
    return [item['code'] for item in loads_yaml((ROOT / 'packaging/readme/common.yml').read_bytes())['languages']]


@contextmanager
def site():
    """The address of the demo on this computer."""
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


@contextmanager
def chrome():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome', headless=True)
        try:
            yield browser
        finally:
            browser.close()


def pass_time(page, milliseconds):
    """Let the clock of the page run. Pictures and answers that it has asked for meanwhile arrive in between."""
    while milliseconds > 0:
        page.clock.run_for(min(500, milliseconds))
        milliseconds -= 500


def appears(page, selector, seconds=40):
    """Let the clock run until this is on the page."""
    for _ in range(seconds * 2):
        if page.locator(selector).first.is_visible():
            return
        page.clock.run_for(500)
    raise RuntimeError(f'{selector} did not come')


@contextmanager
def look(browser, home, code, theme, width, height, scale=1):
    """The demo in a language of the website and a theme, without the line that says what it is."""
    page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=scale, color_scheme=theme,
                            locale='en-US', timezone_id='UTC', reduced_motion='reduce')
    page.set_default_timeout(30000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.clock.install(time=MOMENT)
        page.goto(f'{home}?lang={APP.get(code, code)}')
        page.locator('.demo-bar').wait_for(state='attached')
        page.clock.pause_at(MOMENT.replace(minute=1))
        pass_time(page, 1500)
        page.evaluate("document.querySelector('.demo-bar').remove(); document.documentElement.style.setProperty('--demo-bar', '0px')")
        language = page.evaluate('document.documentElement.lang').partition('-')[0]
        if language != APP.get(code, code):
            raise RuntimeError(f'The app speaks {language} and not {code}')
        try:
            yield page
        except Exception as error:
            # A button that never comes is mostly the work of a script that has stopped.
            if errors:
                raise RuntimeError(f'{error}\nErrors of the page: {errors}') from error
            raise
        if errors:
            raise RuntimeError(f'Errors of the page: {errors}')
    finally:
        page.close()


def still(page):
    """Before a picture: no pointer over a button, no frame around it, everything drawn."""
    page.mouse.move(1, 1)
    page.evaluate('document.activeElement?.blur()')
    pass_time(page, 1000)
    page.evaluate('Promise.all([document.fonts.ready, ...[...document.images].filter(image => image.checkVisibility()).map(image => image.decode().catch(() => null))])')


def webp(png, path, width=None, quality=74):
    """Write a picture for the website: as small as it can be while its words stay sharp."""
    from PIL import Image

    with Image.open(io.BytesIO(png) if isinstance(png, bytes) else png) as image:
        image = image.convert('RGBA' if image.has_transparency_data else 'RGB')
        if image.mode == 'RGBA' and image.getextrema()[3][0] == 255:
            image = image.convert('RGB')
        if width and width != image.width:
            image = image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, quality=quality, method=6)
    return path.stat().st_size
