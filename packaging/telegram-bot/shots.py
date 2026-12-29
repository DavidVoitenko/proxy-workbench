"""Offline Playwright walkthrough. Serve only the generated app and test fixtures."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

HERE = Path(__file__).resolve().parent
SHOTS = HERE.parents[1] / '.loop/shots'
STATIC = HERE / 'serverless/static'
APP = 'https://bot.invalid/'
VIEWS = ['connect', 'countries', 'proxy', 'check', 'help']
MOCK = """
const opts = new URLSearchParams(location.search);
window.taps = [];
window.opened = [];
window.handlers = {};
window.Telegram = {WebApp: {
  platform: opts.get('device') || 'ios',
  colorScheme: opts.get('theme'), initDataUnsafe: {
    start_param: opts.get('start'), user:{language_code:opts.get('user') || opts.get('lang')}},
  BackButton: {show(){}, hide(){}, onClick: fn => handlers.back=fn},
  openLink: x => {taps.push(x); opened.push(['link', x])}, openTelegramLink: x => {taps.push(x); opened.push(['telegram', x])},
  isVersionAtLeast: () => true, HapticFeedback:{selectionChanged(){}},
  onEvent: (event,fn) => handlers[event]=fn, addToHomeScreen(){taps.push('home')},
  requestFullscreen(){ this.isFullscreen = true; handlers.fullscreenChanged(); },
  exitFullscreen(){ this.isFullscreen = false; handlers.fullscreenChanged(); },
  shareMessage: id => taps.push(id), Serverless:{call: (name, args, fn) => fn(null,{id:'shared'})},
  ready: () => window.ready=performance.now()
}};
"""
STAMP = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
ONLINE = [('telegram', 'https://t.me/ProxyWorkbench'), ('link', 'https://proxyworkbench.com/'),
          ('link', 'https://github.com/DavidVoitenko/proxy-workbench'), ('link', 'https://www.youtube.com/@ProxyWorkbench'),
          ('link', 'https://www.tiktok.com/@proxyworkbench'), ('link', 'https://www.instagram.com/proxyworkbench/')]
ONLINE_ROWS = '.plate.links:has(svg.channel) .row'
CODES = ['NL', 'DE', 'FR', 'PL', 'JP', 'KR', 'AT', 'CH', 'FI', 'PT', 'BR', 'ES', 'GB']
FRESH = dict(checked_at=STAMP, countries={cc: 32 + i * 7 for i, cc in enumerate(CODES)}, published=1100,
             median_ms={cc: i + 10 for i, cc in enumerate(CODES)}, iphone_profiles=dict(countries=CODES, sing_box=40))
PROXIES = dict(schema=1, checked_at=STAMP, proxies=[
    dict(kind='socks5', server=addr, port=1080, latency_ms=ms, first_ms=ms, second_ms=ms - 1)
    for addr, ms in [('8.8.8.8', 42), ('1.1.1.1', 60)]])


def run(browser, quick=False):
    page = browser.new_page(reduced_motion='reduce', is_mobile=True, has_touch=True)
    page.set_default_timeout(4000)
    page.add_init_script(MOCK)
    errors, traces, times = [], [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    mode = 'online'

    def intercept(route):
        url = route.request.url
        path = urlsplit(url).path
        if url.startswith(APP):
            name = path.removeprefix('/') or 'index.html'
            assert name in {'index.html', 'app.js', 'common.js', 'trace.js', 'style.css',
                            'button-off.webp', 'button-off-dark.webp'}
            return route.fulfill(path=STATIC / name)
        if url == 'https://telegram.org/js/telegram-web-app.js':
            return route.fulfill(body='', content_type='text/javascript')
        if mode == 'offline':
            return route.abort()
        headers = {'Access-Control-Allow-Origin': '*'}
        if url == 'https://www.cloudflare.com/cdn-cgi/trace':
            traces.append(url)
            data = 'ip=203.0.113.8\nloc=NL\n' if len(traces) % 2 else 'ip=198.51.100.4\nloc=DE\n'
            return route.fulfill(body=data, headers=headers)
        assert path.endswith(('/fresh.json', '/proxies/telegram.json'))
        return route.fulfill(json=FRESH if path.endswith('/fresh.json') else PROXIES, headers=headers)

    page.route('**/*', intercept)
    SHOTS.mkdir(exist_ok=True, parents=True)

    def visit(code, theme, view='connect', device='ios'):
        page.goto(f'{APP}?theme={theme}&lang={code}&view={view}&device={device}')
        page.wait_for_function('window.ready > 0')
        times.append(page.evaluate('ready'))
        assert page.locator('html').get_attribute('lang') == code
        assert page.locator('html').get_attribute('dir') == ('rtl' if code in ('ar', 'fa', 'ur') else 'ltr')

    def check(view):
        page.locator(['.orb img', '.country', '.address', '.measure', '.tip'][VIEWS.index(view)]).first.wait_for()
        page.evaluate('() => Promise.all(Array.from(document.images, img=>img.decode()))')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), view
        assert not page.evaluate("""() => [...document.querySelectorAll('button,input')].filter(e =>
          e.offsetHeight < 44 || e.offsetWidth < 44 || e.scrollWidth > e.clientWidth+1).map(e=>e.innerText)"""), view
        assert not errors, errors
        if view == 'help':
            # One group on every language, the same six rows, each with its own icon.
            assert page.locator(ONLINE_ROWS).count() == 6, view
            icons = page.locator(ONLINE_ROWS).evaluate_all('rows => rows.map(r => r.firstElementChild.getAttribute("class"))')
            assert icons == ['channel', 'site', 'github', 'youtube', 'tiktok', 'instagram'], icons
        assert page.evaluate('''() => {
          const css = getComputedStyle(document.documentElement);
          const light = value => {
            const hex = value.startsWith('--') ? css.getPropertyValue(value).trim() : value;
            return hex.slice(1).match(/../g).reduce((sum, c, i) => {
              const x = parseInt(c, 16) / 255;
              return sum + [0.2126,0.7152,0.0722][i] * (x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
            }, .05);
          };
          const contrast = (a,b) => Math.max(light(a)/light(b),light(b)/light(a));
          return ['--ink','--muted','--green'].every(fg => ['--bg','--plate'].every(bg =>
            contrast(fg,bg)>=4.5)) && contrast('--green','--mint')>=4.5 && contrast('#ffffff','#0f7551')>=4.5;
        }''')
        assert not page.evaluate('''() => [...document.querySelectorAll('button')].some(b =>
          !b.innerText.trim() && !b.getAttribute('aria-label'))''')
        assert page.evaluate('''() => [...document.querySelectorAll('nav span')].every(e =>
          e.offsetHeight <= parseFloat(getComputedStyle(e).lineHeight)*2 + 1)''')

    for w, h in [(360, 640), (390, 844)]:
        page.set_viewport_size(dict(width=w, height=h))
        for lang in ['ru', 'en', 'de', 'ar']:
            for theme in ['light', 'dark']:
                visit(lang, theme)
                for i, screen in enumerate(VIEWS):
                    if i:
                        page.locator('nav button').nth(i).click()
                    check(screen)
                    page.screenshot(path=SHOTS / f'{lang}-{w}x{h}-{theme}-{screen}.png')
                if quick:
                    print('Preview OK')
                    return
    assert not traces
    for device, index, url in [('android', 1, 'download.ru.html#android'), ('tdesktop', 2, 'download.ru.html')]:
        visit('ru', 'dark', device=device)
        assert page.locator('.devices button').nth(index).get_attribute('aria-pressed') == 'true'
        page.locator('.orb').click()
        assert page.evaluate('taps.at(-1)').endswith(url)
        page.screenshot(path=SHOTS / f'ru-390x844-dark-{device}.png')
    visit('ru', 'light')
    page.locator('.orb').click()
    assert page.evaluate('taps.at(-1)').startswith('https://apps.apple.com/')
    page.locator('.mark').first.click()
    page.locator('.orb').click()
    assert page.evaluate('taps.at(-1)').endswith('step=open&app=sing-box&country=ALL')
    page.locator('.pick').click()
    page.locator('input').fill('Нидер')
    page.locator('.country .fav').click()
    page.locator('.tools .fav').click()
    assert page.locator('.country').count() == 1
    page.locator('.country .row').click()
    page.locator('.orb').click()
    assert page.evaluate('taps.at(-1)').endswith('country=NL')
    page.locator('.pick').click()
    page.locator('.country .fav').first.click()
    assert page.evaluate('localStorage.length') == 0
    page.evaluate('handlers.back()')
    assert page.locator('.orb').is_visible()
    page.locator('nav button').nth(2).click()
    page.locator('.next').click()
    page.locator('.primary').click()
    assert page.evaluate('taps.at(-1)') == 'https://t.me/socks?server=1.1.1.1&port=1080'
    page.locator('nav button').nth(3).click()
    assert not traces
    for _ in range(2):
        page.locator('.measure').click()
        page.locator('.measure:enabled').wait_for()
    assert len(traces) == 2 and page.locator('.result bdi').count() == 2
    page.screenshot(path=SHOTS / 'ru-390x844-light-comparison.png')
    page.locator('header button').last.click()
    assert page.evaluate('taps.at(-1)') == 'shared'
    page.locator('nav button').nth(4).click()
    rows = page.locator(ONLINE_ROWS)
    rows.last.scroll_into_view_if_needed()
    page.screenshot(path=SHOTS / 'ru-390x844-light-online.png')
    for i, (kind, url) in enumerate(ONLINE):
        before = page.evaluate('opened.length')
        rows.nth(i).click()
        assert page.evaluate('opened.slice(%d)' % before) == [[kind, url]], (kind, url)
    page.evaluate('scrollTo(0, 0)')
    for expected in [True, False]:
        page.locator('button:has(.expand)').click()
        assert page.evaluate('Telegram.WebApp.isFullscreen') is expected
    page.evaluate('''() => {
      Telegram.WebApp.colorScheme='dark';
      Telegram.WebApp.safeAreaInset={top:28, bottom:9};
      handlers.themeChanged();
    }''')
    assert page.evaluate('document.documentElement.dataset.theme') == 'dark'
    assert page.locator('header').bounding_box()['y'] >= 28
    # The language chosen in the chat goes before the language of Telegram, in both forms of the link.
    for query, code, tab in [('user=ru&lang=de&view=check', 'de', 3), ('user=ru&start=proxy-ar', 'ar', 2),
                             ('user=ru&start=uk', 'uk', 0), ('user=ru&start=help', 'ru', 4), ('user=ru&lang=xx', 'ru', 0)]:
        page.goto(f'{APP}?theme=light&{query}')
        page.wait_for_function('window.ready > 0')
        assert page.locator('html').get_attribute('lang') == code, query
        assert page.locator('nav button').nth(tab).get_attribute('aria-current') == 'page', query
    mode = 'offline'
    visit('en', 'dark', 'countries')
    page.locator('.primary').wait_for()
    mode = 'online'
    page.locator('.primary').click()
    check('countries')
    for lang in 'az bn es fa fr hi id it ja kk ko my pl pt tr uk ur uz vi zh'.split():
        page.set_viewport_size(dict(width=360, height=640))
        visit(lang, 'dark')
        for i, screen in enumerate(VIEWS):
            if i:
                page.locator('nav button').nth(i).click()
            check(screen)
    print(f'{len(times)} loads, slowest local ready {max(times):.0f} ms, 83 screenshots, interactions OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quick', action='store_true')
    args = parser.parse_args()
    with sync_playwright() as pw:
        try:
            instance = pw.chromium.launch(channel='chrome')
        except Error:
            instance = pw.chromium.launch(args=['--single-process', '--no-zygote', '--in-process-gpu', '--disable-gpu'])
        with instance:
            print('Browser', instance.version)
            run(instance, args.quick)
