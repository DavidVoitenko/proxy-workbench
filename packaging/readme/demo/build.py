"""Build the demo in docs/ from the pages, the style, the scripts and the dictionaries of the app.

    python packaging/readme/demo/build.py               write docs/demo.html, demo.css, demo.js, i18n/ and art/
    python packaging/readme/demo/build.py --check       fail when the demo is not what this app would give
    python packaging/readme/demo/build.py --app FOLDER  take the app from another working copy

Nothing here is written by hand except service.js, which answers the requests of the pages with invented
data, and the line that says so. The app shows docs/demo.html too: there i18n/ and art/ are its own folders.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
#: Panels of the advanced pages. The demo shows the simple ones, so these scripts stay out.
LEFT_OUT = {'personal', 'personal-ca-panel', 'tray-settings', 'blocklist-panel', 'providers', 'profile-gallery', 'antidetect', 'ipv6-prefix',
            'exit-rotation', 'appsec-tools', 'dns-gateway', 'corporate-pac', 'connection-review', 'local-failures', 'desktop-updates',
            'version-notice', 'issue-report', 'developer-export', 'region-options', 'group-ports', 'allowlist-from-usage', 'attempt-report',
            'provider-comparison', 'provider-trial', 'region-report', 'redirect-review', 'owner-archive', 'eco', 'quality-report', 'share-report',
            'quality-changes', 'quality', 'compare', 'encrypted-views', 'alerts', 'collection-find', 'desktop-batch', 'scrapoxy-import',
            'archive-panel', 'workspace-panel', 'outage-retry', 'renewal-panel', 'purchase-claim'}
#: Countries that the page offers besides the ones with a sample server.
PLACES = ('GB', 'FR', 'IT', 'ES', 'SE', 'CH', 'CA', 'KR', 'SG', 'AU', 'IN', 'ZA')
NOTE = {
    'en': 'This is a demo: there is no real connection, and all data is made up.',
    'ru': 'Это демонстрация: настоящего подключения нет, а данные вымышлены.',
    'uk': 'Це демонстрація: справжнього підключення немає, а дані вигадані.',
    'pl': 'To wersja pokazowa: nie ma prawdziwego połączenia, a dane są zmyślone.',
    'de': 'Das ist eine Demo: Es gibt keine echte Verbindung, und die Daten sind erfunden.',
    'fr': 'Ceci est une démo : il n’y a pas de vraie connexion et les données sont inventées.',
    'es': 'Esto es una demostración: no hay conexión real y los datos son inventados.',
    'pt': 'Isto é uma demonstração: não há conexão real e os dados são inventados.',
    'it': 'Questa è una demo: non c’è una vera connessione e i dati sono inventati.',
    'tr': 'Bu bir demo: gerçek bir bağlantı yok, veriler de uydurma.',
    'ja': 'これはデモです。実際の接続はなく、データは架空のものです。',
    'zh': '这是演示：没有真实连接，数据均为虚构。',
    'ar': 'هذا عرض تجريبي ببيانات وهمية. لن يتصل البرنامج بالشبكة.',
    'fa': 'این یک نمایش آزمایشی است. داده\u200cها ساختگی\u200cاند و اتصالی برقرار نمی\u200cشود.',
    'hi': 'यह डेमो है। कनेक्शन नहीं बनता और सभी आँकड़े काल्पनिक हैं।',
    'id': 'Ini demo. Tidak ada koneksi sungguhan dan semua data hanya contoh.',
    'vi': 'Đây là bản minh họa. Không có kết nối thật và mọi dữ liệu đều là ví dụ.',
    'ko': '체험판입니다. 실제로 연결되지 않으며 표시되는 데이터는 예시입니다.',
    'ur': 'یہ صرف ایک نمونہ ہے۔ اصل رابطہ قائم نہیں ہوتا اور تمام اعداد و شمار فرضی ہیں۔',
    'bn': 'এটি একটি ডেমো। আসলে কোনো সংযোগ তৈরি হয় না। সব তথ্যই উদাহরণ।',
    'uz': 'Bu namoyish. Haqiqiy ulanish o‘rnatilmaydi, barcha ma’lumotlar misol uchun berilgan.',
    'kk': 'Бұл таныстыру нұсқасы. Нақты байланыс орнатылмайды, барлық дерек мысал ретінде берілген.',
    'az': 'Bu, nümayiş versiyasıdır. Həqiqi bağlantı qurulmur, bütün məlumatlar nümunədir.',
    'my': 'ဤသည်မှာ သရုပ်ပြမှုသာ ဖြစ်သည်။ အမှန်တကယ် ချိတ်ဆက်မည် မဟုတ်ပါ။ အချက်အလက်များသည် နမူနာများသာ ဖြစ်သည်။',
}
SITE_URL = 'https://proxyworkbench.com/'
SITE = {
    'en': 'To the website',
    'ru': 'На сайт',
    'uk': 'На сайт',
    'pl': 'Na stronę',
    'de': 'Zur Website',
    'fr': 'Vers le site',
    'es': 'Al sitio web',
    'pt': 'Ao site',
    'it': 'Al sito',
    'tr': 'Web sitesine',
    'ja': 'サイトへ',
    'zh': '访问网站',
    'ar': 'إلى الموقع',
    'fa': 'رفتن به سایت',
    'hi': 'वेबसाइट पर जाएँ',
    'id': 'Ke situs web',
    'vi': 'Đến trang web',
    'ko': '웹사이트로 이동',
    'ur': 'ویب سائٹ پر جائیں',
    'bn': 'ওয়েবসাইটে যান',
    'uz': 'Saytga o‘tish',
    'kk': 'Сайтқа өту',
    'az': 'Sayta keç',
    'my': 'ဝဘ်ဆိုက်သို့ သွားရန်',
}
RELEASES = 'https://github.com/DavidVoitenko/proxy-workbench/releases/latest'
NOTICES = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/THIRD_PARTY_NOTICES.md'
ENTRY = re.compile(r"""^\s+(['"])([\w.-]+)\1:\s""")
#: The first layer of a style wins with !important, so this one stands before the style of the app.
FIRST = '''@layer demo {
  /* The way to the advanced pages is out, they are not here. Everything that sticks to the top leaves room for the line of the demo. */
  html { scroll-padding-top: calc(var(--demo-bar, 0px) + var(--top-height, 54px) + 10px) !important; }
  #workspace-mode, #open-tool-finder, #start-tab-field, #shell-row-mode, #shell-row-start, #shell-menu a[href*="demo.html"] { display: none !important; }
  @media (min-width: 768px) {
    aside.sidebar { top: var(--demo-bar, 0px) !important; height: calc(100dvh - var(--demo-bar, 0px)) !important; min-height: 0 !important; }
    main { min-height: calc(100dvh - var(--demo-bar, 0px)) !important; }
    #details-dialog[open], #shell-filters[open] { top: calc(var(--demo-bar, 0px) + 12px) !important; max-height: calc(100vh - var(--demo-bar, 0px) - 24px) !important; }
  }
  @media (min-width: 1101px) {
    main > header { top: var(--demo-bar, 0px) !important; }
  }
  @media (min-width: 768px) and (max-width: 1100px) {
    main > header { top: -16px !important; }
  }
  @media (max-width: 767px) {
    main > header { inset: var(--demo-bar, 0px) auto auto !important; }
    main { padding-bottom: calc(var(--bar-height, 94px) + 28px) !important; }
    #page-unblock { padding-bottom: calc(var(--bar-height, 94px) + 28px) !important; }
    #page-unblock.ob-ready .ob-hero { padding-block: 4px 10px !important; }
    #page-unblock #ob-pill { margin-bottom: 6px !important; }
    #page-unblock.ob-ready #ob-connect { --pw-lens-size: clamp(236px, 68vw, 276px) !important; margin: -22px !important; }
    .ob-hero[data-lens="connected"] #ob-connect { --pw-lens-size: clamp(220px, 64vw, 260px) !important; margin: -24px !important; }
    #page-unblock.ob-ready #ob-note { margin: 0 0 8px !important; font-size: 16px !important; }
    #page-unblock #ob-home { padding-bottom: 16px !important; }
    #page-unblock .ob-home-links { flex-direction: row !important; flex-wrap: wrap !important; justify-content: center !important; gap: 4px 16px !important; margin-top: 4px !important; }
    #page-unblock .ob-home-links .ob-link { min-height: 36px !important; padding: 4px 8px !important; }
  }
  @media (max-width: 767px) and (max-height: 750px) {
    #page-unblock.ob-ready .ob-hero h2, #page-unblock #ob-headline { font-size: clamp(24px, 7.5vw, 31px) !important; line-height: 1.12 !important; }
    #page-unblock.ob-ready #ob-connect { --pw-lens-size: clamp(192px, 58vw, 232px) !important; margin: -18px !important; }
    .ob-hero[data-lens="connected"] #ob-connect { --pw-lens-size: clamp(184px, 54vw, 220px) !important; margin: -20px !important; }
    #page-unblock.ob-ready #ob-note { font-size: 14.5px !important; margin-bottom: 6px !important; }
    #page-unblock .ob-place { padding: 11px 14px !important; min-height: 68px !important; }
  }
}
'''
STYLE = '''
/* The demo: a line that says what this is. */
.demo-bar { position: sticky; top: 0; z-index: 60; display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .15rem 1rem;
  padding: .45rem 1rem; border-bottom: 1px solid rgb(217 161 28 / .45); background: #2a210b; color: #fde9b5; font: 500 .9375rem/1.35 system-ui, sans-serif; text-align: center; }
.demo-bar-links { display: inline-flex; flex-wrap: wrap; align-items: center; gap: .2rem .85rem; }
.demo-bar a { flex: none; color: #fff3cf; font-weight: 700; white-space: nowrap; text-underline-offset: .2em; }
.demo-bar a.demo-bar-site { font-weight: 500; opacity: .88; }
.demo-bar [hidden] { display: none !important; }
@media (max-width: 767px) { .demo-bar { justify-content: space-between; padding: .35rem .75rem; font-size: .8125rem; text-align: left; } }
'''


def used(key, words, groups):
    """Whether a script or the page can ask for this text. Names put together from parts keep their whole group."""
    short = key.removeprefix('workspace.')
    return key in words or short in words or any(name.startswith(group) for name in (key, short) for group in groups)


def slim(text, words, groups):
    """A dictionary without the texts of the panels that are not in the demo."""
    rows = []
    for row in text.splitlines():
        entry = ENTRY.match(row)
        if entry is None or used(entry[2], words, groups):
            rows.append(row)
    return '\n'.join(rows) + '\n'


def minify_css(text):
    """Strip CSS comments (outside strings), trim lines, drop blank lines, and collapse horizontal spaces."""
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in '"\'':
            quote = ch
            j = i + 1
            while j < n and text[j] != quote:
                if text[j] == '\\':
                    j += 1
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif ch == '/' and i + 1 < n and text[i + 1] == '*':
            end = text.find('*/', i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    lines = []
    for line in ''.join(out).splitlines():
        stripped = line.strip()
        if stripped:
            lines.append(re.sub(r'[ \t]{2,}', ' ', stripped))
    return '\n'.join(lines) + '\n'


def minify_html(text):
    """Strip HTML comments and surrounding line whitespace outside raw-text elements."""
    text = re.sub(r'<!--[\s\S]*?-->', '', text)
    out = []
    raw_depth = 0
    for line in text.splitlines():
        low = line.lower()
        if raw_depth == 0:
            stripped = line.strip()
            if not stripped:
                continue
            out.append(stripped)
        else:
            out.append(line)
        for m in re.finditer(r'<(/?)(pre|textarea|style|script)\b', low):
            if m.group(1):
                raw_depth = max(0, raw_depth - 1)
            else:
                raw_depth += 1
    return '\n'.join(out) + '\n'


def collect(app):
    """Every file of the demo: its path below docs/ and its content."""
    sys.path.insert(0, str(app))
    from proxy_workbench.web import app as gui, http as gui_http
    from proxy_workbench.base.branding import PRODUCT_VERSION
    from proxy_workbench.unblock.service import actions as service_actions
    from proxy_workbench.unblock.sharing import share
    from proxy_workbench.workspace.yaml import loads_own_texts

    ui = app / 'proxy_workbench' / 'ui'
    page = (ui / 'index.html').read_text(encoding='utf-8').replace('__PRODUCT_VERSION__', PRODUCT_VERSION)
    # The browser runs plain scripts while it reads the page and deferred ones after that, each group in its order.
    tags = re.findall(r'<script src="/([\w-]+)\.js[^"]*"( defer)?></script>', page)
    order = [name for wait in ('', ' defer') for name, late in tags if late == wait and name not in LEFT_OUT]
    scripts = {name: (ui / f'{name}.js').read_text(encoding='utf-8').replace('__PRODUCT_VERSION__', PRODUCT_VERSION) for name in order}

    # The dictionaries of the two built-in languages stand inside app.js, between `const messages = {` and its end.
    start = scripts['app'].index('const messages = {')
    stop = scripts['app'].index('\n};\n', start)
    source = '\n'.join([page, scripts['app'][:start], scripts['app'][stop:], *(text for name, text in scripts.items() if name != 'app')])
    words = set(re.findall(r'[\w.-]+', source))
    groups = {word for word in re.findall(r'''['"`]([\w-]+(?:\.[\w-]+)*\.)(?=['"`]|\$\{)''', source)} - {'workspace.'}
    scripts['app'] = scripts['app'][:start] + slim(scripts['app'][start:stop], words, groups).rstrip('\n') + scripts['app'][stop:]

    names = {path.stem: loads_own_texts(path.read_bytes())['nav']['download'] for path in (ROOT / 'docs/_data/site').glob('*.yml')}
    data = {
        'note': NOTE, 'download': {code.split('-')[0]: name for code, name in sorted(names.items()) if code.split('-')[0] in NOTE},
        'site': SITE, 'siteUrl': SITE_URL, 'places': PLACES,
        'releases': RELEASES, 'codes': {name: share.qr_svg(text).replace('"', "'") for name, text in (('app', RELEASES), ('example', 'https://example.org/'))},
        'settings': gui.defaults(), 'ai': service_actions.ai_services(None),
        'catalog': {'revision': 0, 'published_at': None, 'total': 0, 'sets': [], 'access_groups': [], 'facets': {}, 'supports': {}, 'sources': []},
    }
    policy = re.sub(r"connect-src [^;]+", "connect-src 'none'", gui_http._GUI_CSP).replace("frame-ancestors 'none'; ", '')
    page = re.sub(r'\s*<script\b[^>]*></script>', '', page)
    page = re.sub(r'<link rel="stylesheet"[^>]*>', '<link rel="stylesheet" href="demo.css">', page)
    # The app writes this page itself. The website has no such file, the repository has the same texts.
    assert page.count('href="/licences.txt"') == 1
    page = page.replace('href="/licences.txt"', f'href="{NOTICES}"')
    # Keep one level-1 heading per tab even when "More settings" disclosures are expanded.
    for key in ('scan.title', 'results.title', 'gateway.heading', 'sources.title'):
        old_h1 = f'<h1 data-i18n="{key}">'
        assert page.count(old_h1) == 1, key
        page = page.replace(old_h1, f'<h1 role="heading" aria-level="2" data-i18n="{key}">', 1)
    page = re.sub(r'<title>.*?</title>', '<title>Demo · Proxy Workbench</title>', page, count=1)
    meta = (
        '<meta name="description" content="Interactive browser demo of Proxy Workbench: try one-button free VPN, proxy checking, and local gateway with sample data.">\n'
        '<meta name="robots" content="noindex">\n'
        '<link rel="canonical" href="https://proxyworkbench.com/try.html">\n'
        '<meta name="theme-color" content="#0b111a" media="(prefers-color-scheme: dark)">\n'
        '<meta name="theme-color" content="#f5f7f6" media="(prefers-color-scheme: light)">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">\n'
        '<meta name="referrer" content="no-referrer">\n'
        '<script src="demo.js" defer></script>\n</head>'
    )
    page = page.replace('</head>', meta, 1)

    service = f'const DEMO = {json.dumps(data, ensure_ascii=False, separators=(",", ":"))};\n' + (HERE / 'service.js').read_text(encoding='utf-8')
    app_code = '\n'.join(f'// ---- {name}.js\n{text}' for name, text in scripts.items())
    code = service + '\n' + app_code
    style = minify_css(FIRST + (ui / 'style.css').read_text(encoding='utf-8') + STYLE)
    page = minify_html(page)
    files = {'demo.html': page, 'demo.js': code, 'demo.css': style}
    # Addresses without a slash in front work on the website, in the app and from a folder.
    files = {name: re.sub(r'''(['"`(])/(art|i18n)/''', r'\1\2/', text) for name, text in files.items()}
    for path in sorted((ui / 'i18n').glob('*.js')):
        files[f'i18n/{path.name}'] = slim(path.read_text(encoding='utf-8'), words, groups)
    for path in sorted((ui / 'art').glob('*.webp')):
        files[f'art/{path.name}'] = path.read_bytes()
    for path in sorted((ui / 'art').glob('*.svg')):
        files[f'art/{path.name}'] = path.read_bytes()
    return {name: text if isinstance(text, bytes) else text.encode() for name, text in files.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--app', type=Path, default=ROOT, help='the working copy with the app')
    parser.add_argument('--check', action='store_true', help='compare the files and write nothing')
    args = parser.parse_args(argv)
    docs, files = ROOT / 'docs', collect(args.app.resolve())
    old = {path.relative_to(docs).as_posix() for folder in ('i18n', 'art') for path in (docs / folder).glob('*')} - set(files)
    stale = [name for name, content in files.items() if not (docs / name).is_file() or (docs / name).read_bytes() != content]
    if args.check:
        if stale or old:
            print('Run python packaging/readme/demo/build.py:', ', '.join([*stale, *sorted(old)]), file=sys.stderr)
        return 1 if stale or old else 0
    for name in stale:
        (docs / name).parent.mkdir(exist_ok=True)
        (docs / name).write_bytes(files[name])
    for name in old:
        (docs / name).unlink()
    print(f'Written: {len(stale)} of {len(files)} files, {sum(map(len, files.values())) / 1e6:.1f} MB')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
