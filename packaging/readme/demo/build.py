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
}
RELEASES = 'https://github.com/DavidVoitenko/proxy-workbench/releases/latest'
NOTICES = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/THIRD_PARTY_NOTICES.md'
ENTRY = re.compile(r"""^\s+(['"])([\w.-]+)\1:\s""")
#: The first layer of a style wins with !important, so this one stands before the style of the app.
FIRST = '''@layer demo {
  /* The way to the advanced pages is out, they are not here. Everything that sticks to the top leaves room for the line of the demo. */
  html { scroll-padding-top: calc(var(--demo-bar, 0px) + var(--top-height, 54px) + 10px) !important; }
  #workspace-mode, #open-tool-finder, #start-tab-field { display: none !important; }
  @media (min-width: 768px) { aside.sidebar { top: var(--demo-bar, 0) !important; height: calc(100dvh - var(--demo-bar, 0px)) !important; min-height: 0 !important; } }
  @media (max-width: 767px) { main > header { inset: var(--demo-bar, 0) auto auto !important; } }
}
'''
STYLE = '''
/* The demo: a line that says what this is. */
.demo-bar { position: sticky; top: 0; z-index: 60; display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .1rem 1rem;
  padding: .45rem 1rem; border-bottom: 1px solid rgb(217 161 28 / .45); background: #2a210b; color: #fde9b5; font: 500 .9375rem/1.35 system-ui, sans-serif; text-align: center; }
.demo-bar a { flex: none; color: #fff3cf; font-weight: 700; white-space: nowrap; text-underline-offset: .2em; }
@media (max-width: 767px) { .demo-bar { flex-wrap: nowrap; justify-content: space-between; padding: .35rem .75rem; font-size: .8125rem; text-align: left; } }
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
        'note': NOTE, 'download': {code.split('-')[0]: name for code, name in sorted(names.items()) if code.split('-')[0] in NOTE}, 'places': PLACES,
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
    page = re.sub(r'<title>.*?</title>', '<title>Demo · Proxy Workbench</title>', page, count=1)
    page = page.replace('</head>', f'<meta http-equiv="Content-Security-Policy" content="{policy}">\n'
                        '<meta name="referrer" content="no-referrer">\n<script src="demo.js" defer></script>\n</head>', 1)

    service = f'const DEMO = {json.dumps(data, ensure_ascii=False, separators=(",", ":"))};\n' + (HERE / 'service.js').read_text(encoding='utf-8')
    code = '\n'.join([service, *(f'// ---- {name}.js\n{text}' for name, text in scripts.items())])
    style = FIRST + (ui / 'style.css').read_text(encoding='utf-8') + STYLE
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
