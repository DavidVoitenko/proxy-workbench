"""Website accessibility checks across home, download, servers/map, vpn-check and header."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'


class SiteA11yStaticTests(unittest.TestCase):
    def test_servers_map_and_controls_are_accessible(self):
        html = (DOCS / '_layouts/servers.html').read_text(encoding='utf-8')
        js = (DOCS / 'servers.js').read_text(encoding='utf-8')
        css = (DOCS / 'servers.css').read_text(encoding='utf-8')
        self.assertIn('<svg id="world-map" viewBox="0 0 1000 440" role="group"', html)
        self.assertNotIn('id="world-map" viewBox="0 0 1000 440" role="img"', html)
        self.assertIn('id="country-empty" role="status" aria-live="polite"', html)
        for rel in ('fresh.txt', 'proxies.txt', 'proxies/http.txt', 'proxies/socks5.txt',
                    'fresh.json', 'proxies.json', 'history.json'):
            self.assertRegex(html, rf'data-copy-rel="{re.escape(rel)}"[^>]*aria-label=')
            self.assertRegex(html, rf'href="\{{\{{ cdn_base \}}\}}/{re.escape(rel)}"[^>]*aria-label=')
        self.assertIn("tip.setAttribute('role', 'region')", js)
        self.assertIn("ev.key === 'Escape' && state.selectedCountry", js)
        self.assertIn("'aria-label': `${T.copy_url || 'Copy link'}: ${row.name || row.code}`", js)
        self.assertIn("'aria-label': `${T.link_mirror || 'mirror'}: ${row.name || row.code}`", js)
        self.assertIn('.site .map-tip a.map-tip-jump', css)

    def test_vpn_check_live_regions_and_toggle_labels(self):
        html = (DOCS / '_layouts/vpn-check.html').read_text(encoding='utf-8')
        js = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        self.assertNotRegex(html, r'id="vc-results"[^>]*aria-live=')
        self.assertRegex(html, r'id="vc-answer"[^>]*role="status"[^>]*aria-live="polite"')
        self.assertRegex(html, r'id="vc-ip-toggle"[^>]*aria-label=')
        self.assertRegex(html, r'id="vc-rtc-toggle"[^>]*aria-label=')
        self.assertIn("ipToggle.setAttribute('aria-label'", js)
        self.assertIn("rtcToggle.setAttribute('aria-label'", js)

    def test_home_walk_steps_lamp_and_tabs(self):
        html = (DOCS / '_layouts/home.html').read_text(encoding='utf-8')
        self.assertIn('aria-describedby="vpn-step-{{ number }}"', html)
        self.assertIn('<i data-cable="down" aria-hidden="true"></i></button><span id="vpn-step-{{ number }}">', html)
        self.assertIn('<i class="lamp is-on" aria-hidden="true"></i><a href="{{ url }}">{{ sd.heading }}</a>', html)
        self.assertIn('aria-selected="{% if forloop.first %}true{% else %}false{% endif %}"', html)

    def test_download_copy_buttons_and_live_status(self):
        html = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        self.assertIn('id="download-status" role="status" aria-live="polite"', html)
        for cmd_id, label_part in (('cmd-win', '(Windows)'), ('cmd-mac', '(macOS)'), ('cmd-lin', '(Linux)')):
            self.assertRegex(html, rf'data-copy="#{cmd_id}"[^>]*aria-label="[^"]*{re.escape(label_part)}"')

    def test_header_nav_labels_and_offer_focus_return(self):
        html = ''.join((DOCS / '_includes' / name).read_text(encoding='utf-8') for name in ('header-frame.html', 'header.html'))
        self.assertIn('<nav class="site-nav" aria-label="{{ t.nav.main }}">', html)
        self.assertIn('<nav aria-label="{{ t.nav.menu | default: \'Menu\' }}">', html)
        self.assertIn('fallback.focus({ preventScroll: true })', html)

    def test_site_css_reduced_motion_and_forced_colors(self):
        css = (DOCS / 'site.css').read_text(encoding='utf-8')
        self.assertIn('scroll-behavior: auto !important;', css)
        self.assertIn('@media (forced-colors: active)', css)


def _render_site_pages():
    site_ru = loads_own_texts((DOCS / '_data/site/ru.yml').read_bytes())
    servers_ru = loads_own_texts((DOCS / '_data/servers.yml').read_bytes())['ru']
    front = json.loads((DOCS / '_data/front.json').read_text(encoding='utf-8'))
    f_ru = front['texts']['ru']
    app_ru = front['app']['ru']

    def header(active_key):
        t = site_ru
        menu_label = t['nav'].get('menu', 'Меню')
        return (
            f'<a class="site-skip" href="#main">{t["nav"]["skip"]}</a>'
            '<header class="site-header"><div class="site-bar">'
            '<a class="site-brand" href="/home.html"><svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="14" fill="#0a6a4a"/></svg><span>Proxy Workbench</span></a>'
            f'<nav class="site-nav" aria-label="{t["nav"]["main"]}"><ul>'
            f'<li><a href="/servers.html"{ " aria-current=page" if active_key == "servers" else "" }>{servers_ru["nav"]}</a></li>'
            f'<li><a href="/vpn-check.html">{t["vpn_check"]["nav"]}</a></li>'
            '</ul></nav>'
            f'<a class="site-get" href="/download.html">{t["nav"]["download"]}</a>'
            f'<details class="site-menu"><summary class="site-menu-key"><span>{menu_label}</span></summary>'
            f'<div class="site-menu-plate"><nav aria-label="{menu_label}"><ul class="site-menu-links"><li><a href="/servers.html">{servers_ru["nav"]}</a></li></ul></nav></div></details>'
            '</div></header>'
        )

    def wrap(title, body, css_files, js_files, active_key):
        links = '\n'.join(f'<link rel="stylesheet" href="/{c}">' for c in ['site.css', *css_files])
        scripts = '\n'.join(f'<script defer src="/{j}"></script>' for j in ['site.js', *js_files])
        return (f'<!doctype html><html lang="ru" dir="ltr"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f"<script>document.documentElement.classList.add('js');</script><title>{title}</title>{links}{scripts}</head>"
                f'<body id="top" class="site">{header(active_key)}<div id="main" tabindex="-1">{body}</div>'
                '<footer class="site-footer"><div class="site-wrap"><div class="plate"><b>Proxy Workbench</b></div></div></footer></body></html>')

    def body_of(rel):
        return (DOCS / rel).read_text(encoding='utf-8').split('---\n', 2)[2]

    # Servers
    sp = servers_ru
    opens = site_ru['opens']
    srv = body_of('_layouts/servers.html')
    srv = srv.replace('{{ p | jsonify }}', json.dumps(sp, ensure_ascii=False))
    srv = srv.replace('{{ opens_t | default: opens_en | jsonify }}', json.dumps(opens, ensure_ascii=False))
    srv = srv.replace('{{ lang }}', 'ru')
    srv = srv.replace('{{ raw_base }}', 'http://site.local/mock-servers')
    srv = srv.replace('{{ cdn_base }}', 'http://site.local/mock-servers')
    srv = srv.replace("{{ '/works.json' | relative_url }}", '/works.json')
    for k, v in (('opens_heading', opens['heading']), ('opens_lead', opens['lead']),
                 ('opens_group_label', opens['group_label']), ('opens_note', opens['note']),
                 ('cap_note', sp.get('cap_note', '')), ('map_swipe_hint', sp.get('map_swipe_hint', '')),
                 ('links_intro', sp.get('links_intro', '')), ('use_vpn_title', sp.get('use_vpn_title', '')),
                 ('use_vpn_text', sp.get('use_vpn_text', '')),
                 ('link_branch_title', sp.get('link_branch_title', 'Country files')),
                 ('link_open_gh', sp.get('link_open_github', 'Open on GitHub'))):
        srv = srv.replace('{{ ' + k + ' }}', v)
    srv = re.sub(r'\{\{\s*p\.([a-z0-9_]+)(?:\s*\|[^}]*)?\s*\}\}', lambda m: str(sp.get(m[1], m[1])), srv)
    srv = re.sub(r'\{%.*?%\}', '', srv, flags=re.S)
    srv = re.sub(r'\{\{[^}]+\}\}', '', srv)

    # VPN Check
    vp = site_ru['vpn_check']
    vc = body_of('_layouts/vpn-check.html')
    vc = vc.replace('{{ p | jsonify }}', json.dumps(vp, ensure_ascii=False)).replace('{{ lang }}', 'ru')
    vc = re.sub(r'\{%.*?%\}', '', vc, flags=re.S)
    vc = re.sub(r'\{\{\s*p\.([a-z0-9_]+)(?:\s*\|[^}]*)?\s*\}\}', lambda m: str(vp.get(m[1], m[1])), vc)
    vc = re.sub(r'\{\{[^}]+\}\}', '', vc)

    # Download
    dp = site_ru['download']
    dl = body_of('_layouts/download.html')
    dl = dl.replace('{{ copy_icon }}', '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 9h9v9H9z"/></svg>')
    dl = dl.replace('{{ version }}', '4.5.0')
    dl = dl.replace('{{ commands.command_title }}', 'Установка одной командой')
    dl = dl.replace('{{ commands.command_read }}', 'Скрипт ставит программу')
    dl = dl.replace('{{ commands.command_more }}', 'Подробнее')
    dl = dl.replace('{{ commands.lang }}', 'ru')
    bay = '\n'.join(
        f'<li><a class="cartridge" href="#{s}" data-system="{s}"><b>{dp[s]["heading"]}</b><i class="lamp" aria-hidden="true"></i></a></li>'
        for s in ('windows', 'mac', 'linux', 'android', 'iphone', 'docker'))
    dl = re.sub(r'\{%-?\s*for system in systems\s*-?%\}.*?\{%-?\s*endfor\s*-?%\}', bay, dl, flags=re.S)
    def dlook(path):
        cur = dp
        for part in path.split('.'):
            cur = cur.get(part, '') if isinstance(cur, dict) else ''
        return str(cur)
    dl = re.sub(r'\{\{\s*p\.([a-z0-9_.]+)(?:\s*\|[^}]*)?\s*\}\}', lambda m: dlook(m[1]), dl)
    dl = re.sub(r'\{%-?\s*include text\.html s=p\.([a-z0-9_.]+)\s*-?%\}', lambda m: dlook(m[1]), dl)
    dl = dl.replace('{% include text.html s=heading_clean %}', dp['heading'].replace('{version}', '').strip())
    dl = re.sub(r'\{%.*?%\}', '', dl, flags=re.S)
    dl = re.sub(r'\{\{[^}]+\}\}', '', dl)

    # Home
    hp = site_ru['home']
    hm = body_of('_layouts/home.html')
    hm = hm.replace('{{ promise[0] }}', f_ru['intro.line'].split('. ')[0])
    hm = hm.replace('{{ promise[1] }}', f_ru['intro.line'].split('. ')[1])
    step_lis = '\n'.join(
        f'<li data-step="{n}"{" class=is-now" if n == 1 else ""}>'
        f'<button type="button" data-go="{n}" aria-label="{n}: {f_ru.get(f"open.step{n}", "")}" aria-describedby="vpn-step-{n}">{n}<i data-cable="down" aria-hidden="true"></i></button>'
        f'<span id="vpn-step-{n}">{f_ru.get(f"open.step{n}", "")}</span></li>'
        for n in (1, 2, 3))
    hm = re.sub(r'\{%-?\s*for number in steps\s*-?%\}\{% capture step %\}open\.step\{\{ number \}\}.*?\{%-?\s*endfor\s*-?%\}', step_lis, hm, flags=re.S)
    tabs = '\n'.join(
        f'<button type="button" role="tab" id="way-{c}" aria-controls="who-{c}" aria-selected="{"true" if i == 0 else "false"}" data-way="{c}">{f_ru.get(f"choice.{c}", c)}</button>'
        for i, c in enumerate(front['choices']))
    panels = '\n'.join(
        f'<div class="who-panel" role="tabpanel" id="who-{c}" aria-labelledby="way-{c}"><h3>{f_ru.get(f"choice.{c}", c)}</h3></div>'
        for c in front['choices'])
    hm = re.sub(r'\{%-?\s*for choice in front\.choices\s*-?%\}.*?id="way-\{\{ choice \}\}".*?\{%-?\s*endfor\s*-?%\}', tabs, hm, flags=re.S)
    hm = re.sub(r'\{%-?\s*for choice in front\.choices\s*-?%\}.*?id="who-\{\{ choice \}\}".*?\{%-?\s*endfor\s*-?%\}', panels, hm, flags=re.S)
    hm = re.sub(r'\{\{\s*app\.([a-z0-9_]+)(?:\s*\|[^}]*)?\s*\}\}', lambda m: str(app_ru.get(m[1], m[1])), hm)
    hm = re.sub(r'\{\{\s*f\["([^"]+)"\](?:\s*\|[^}]*)?\s*\}\}', lambda m: str(f_ru.get(m[1], m[1])), hm)
    hm = re.sub(r'\{\{\s*p\.([a-z0-9_]+)(?:\s*\|[^}]*)?\s*\}\}', lambda m: str(hp.get(m[1], '')), hm)
    hm = re.sub(r'\{\{\s*t\.nav\.([a-z0-9_]+)\s*\}\}', lambda m: str(site_ru['nav'].get(m[1], m[1])), hm)
    hm = re.sub(r'\{\{\s*t\.jobs\.([a-z0-9_]+)\s*\}\}', lambda m: str(site_ru['jobs'].get(m[1], m[1])), hm)
    hm = re.sub(r'\{%-?\s*include line\.html key="([^"]+)"\s*-?%\}', lambda m: str(f_ru.get(m[1], '')), hm)
    hm = re.sub(r'\{%.*?%\}', '', hm, flags=re.S)
    hm = re.sub(r'\{\{[^}]+\}\}', '', hm)

    # Roadmap (read-only audit target)
    rm = re.sub(r'\{\{[^}]+\}\}', '/home.html', body_of('development/roadmap.html'))

    return {
        '/home.html': wrap(hp['title'], hm, ['home.css'], ['home.js'], 'home'),
        '/download.html': wrap(dp['title'], dl, ['download.css'], [], 'download'),
        '/servers.html': wrap(sp['title'], srv, ['servers.css'], ['servers.js'], 'servers'),
        '/vpn-check.html': wrap(vp['title'], vc, ['vpn-check.css'], ['vpn-check.js'], 'vpn-check'),
        '/roadmap.html': wrap('Все функции и планы', rm, ['development/roadmap.css'],
                              ['development/roadmap-data.js', 'development/functions-data.js',
                               'development/versions-data.js', 'development/roadmap.js'], 'roadmap'),
    }


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SiteA11yBrowserTests(unittest.TestCase):
    def test_site_pages_keyboard_ax_contrast_zoom_and_reduced_motion(self):
        from playwright.sync_api import sync_playwright

        pages = _render_site_pages()
        fresh = {'checked_at': '2026-12-26T08:00:00Z', 'published': 140, 'servers': 140,
                 'countries': {'DE': {'servers': 80, 'best_ms': 42}, 'NL': {'servers': 60, 'best_ms': 55}}}
        proxies = {'checked_at': '2026-12-26T08:00:00Z', 'asked': 5000, 'opened': 200, 'published': 150,
                   'http': 100, 'socks5': 50, 'countries': {'DE': 90, 'NL': 60}}
        history = {'days': [{'date': '2026-12-25', 'servers': 140, 'proxies': 150}]}
        works = {'checked_at': '2026-12-26T08:00:00Z',
                 'services': [{'id': 'chatgpt', 'name': 'ChatGPT', 'open': ['DE', 'NL'], 'refused': []}]}

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:1'])
            try:
                for scheme in ('light', 'dark'):
                    ctx = browser.new_context(locale='ru-RU', color_scheme=scheme,
                                              reduced_motion='reduce', viewport={'width': 1440, 'height': 900})
                    def handle(route):
                        u = route.request.url
                        if 'cdn-cgi/trace' in u:
                            return route.fulfill(body='ip=198.51.100.42\nloc=DE\n', content_type='text/plain')
                        if 'fresh.json' in u:
                            return route.fulfill(json=fresh)
                        if 'proxies.json' in u:
                            return route.fulfill(json=proxies)
                        if 'history.json' in u:
                            return route.fulfill(json=history)
                        if 'works.json' in u:
                            return route.fulfill(json=works)
                        if u.startswith('http://site.local'):
                            p = u.split('http://site.local', 1)[1].split('?')[0].split('#')[0]
                            if p in pages:
                                return route.fulfill(body=pages[p], content_type='text/html; charset=utf-8')
                            fp = DOCS / p.lstrip('/')
                            if fp.is_file():
                                ct = 'text/css' if fp.suffix == '.css' else 'text/javascript' if fp.suffix == '.js' else 'application/octet-stream'
                                return route.fulfill(path=fp, content_type=ct)
                        return route.abort()
                    ctx.route('**/*', handle)
                    page = ctx.new_page()
                    page.set_default_timeout(8000)

                    # 1. Servers & interactive world map
                    page.goto('http://site.local/servers.html')
                    page.wait_for_selector('#world-map .map-marker')
                    cdp = ctx.new_cdp_session(page)
                    try:
                        ax = cdp.send('Accessibility.getFullAXTree')
                    finally:
                        cdp.detach()
                    map_buttons = [n for n in ax.get('nodes', [])
                                   if not n.get('ignored') and (n.get('role') or {}).get('value') == 'button'
                                   and 'VPN' in ((n.get('name') or {}).get('value') or '')]
                    self.assertTrue(map_buttons, 'world-map marker buttons must be exposed in AX tree')

                    marker = page.locator('#world-map .map-marker').first
                    code = marker.get_attribute('data-code')
                    marker.focus()
                    page.keyboard.press('Enter')
                    tip = page.locator('#map-tip.is-pinned')
                    tip.wait_for()
                    self.assertEqual(tip.get_attribute('role'), 'region')
                    contrast = page.evaluate("""() => {
                        const a = document.querySelector('.map-tip-jump');
                        const bg = getComputedStyle(document.querySelector('#map-tip')).backgroundColor;
                        const fg = getComputedStyle(a).color;
                        const parse = s => s.match(/\\d+/g).slice(0,3).map(Number);
                        const lum = c => c.map(v => { v /= 255; return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); });
                        const L = c => { const [r,g,b] = lum(parse(c)); return 0.2126*r + 0.7152*g + 0.0722*b; };
                        const l1 = L(fg), l2 = L(bg);
                        return (Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05);
                    }""")
                    self.assertGreaterEqual(contrast, 4.5, f'map-tip-jump contrast {contrast:.2f} too low in {scheme}')
                    page.locator('.map-tip-jump').focus()
                    page.keyboard.press('Escape')
                    self.assertTrue(page.evaluate("() => document.getElementById('map-tip').hidden"))
                    self.assertEqual(page.evaluate("() => document.activeElement?.getAttribute('data-code')"), code)

                    # Distinct copy and mirror labels on link buttons
                    copy_labels = page.evaluate("() => [...document.querySelectorAll('.live-mini-copy')].map(b => b.getAttribute('aria-label'))")
                    self.assertEqual(len(copy_labels), len(set(copy_labels)), f'duplicate copy aria-labels: {copy_labels}')

                    # 2. VPN Check
                    page.goto('http://site.local/vpn-check.html')
                    page.locator('#vc-start').press('Enter')
                    page.wait_for_selector('#vc-results:not([hidden])')
                    self.assertIsNone(page.locator('#vc-results').get_attribute('aria-live'))
                    page.locator('#vc-ans-yes').press('Enter')
                    self.assertEqual(page.locator('#vc-answer').get_attribute('role'), 'status')
                    self.assertNotEqual(page.locator('#vc-ip-toggle').get_attribute('aria-label'),
                                        page.locator('#vc-rtc-toggle').get_attribute('aria-label'))

                    # 3. Download
                    page.goto('http://site.local/download.html')
                    page.locator('.cartridge[data-system="linux"]').press('Enter')
                    self.assertTrue((page.locator('#download-status').text_content() or '').strip())
                    cmd_labels = page.evaluate("() => ['#cmd-win','#cmd-mac','#cmd-lin'].map(s => document.querySelector('[data-copy=\"'+s+'\"]').getAttribute('aria-label'))")
                    self.assertEqual(len(cmd_labels), len(set(cmd_labels)))

                    # 4. Home & 5. Roadmap (read-only overflow & reduced motion check)
                    for path in ('/home.html', '/download.html', '/servers.html', '/vpn-check.html', '/roadmap.html'):
                        page.goto('http://site.local' + path)
                        for width, height in ((1440, 900), (720, 450), (390, 844)):
                            page.set_viewport_size({'width': width, 'height': height})
                            page.wait_for_timeout(120)
                            overflow = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                            self.assertLessEqual(overflow, 0, f'overflow {overflow} on {path} {width}x{height} {scheme}')
                        running = page.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').length")
                        self.assertEqual(running, 0, f'animations running on {path} under reduced motion')
                    ctx.close()
            finally:
                browser.close()
