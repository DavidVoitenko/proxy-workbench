"""Pictures of the program against the fake server of the tests.
   look.py before|after [scene,scene] [ru,en,ar] [1280,390] [dark,light]"""
import os, sys, json
from pathlib import Path
ROOT = Path(os.environ.get('LOOK_ROOT') or Path(__file__).resolve().parents[1]).resolve()
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from tests.unblock.servers import test_unblock_ui as ui

OUT = Path(os.environ.get('LOOK_OUT') or ROOT / '.loop' / 'shots').resolve() / sys.argv[1]
only = sys.argv[2].split(',') if len(sys.argv) > 2 and sys.argv[2] != '-' else None
langs = (sys.argv[3] if len(sys.argv) > 3 else 'ru').split(',')
widths = [int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else '1280').split(',')]
themes = (sys.argv[5] if len(sys.argv) > 5 else 'dark').split(',')
SCENES = {}
def scene(f): SCENES[f.__name__] = f; return f

ROWS = [dict(country='FI', count=18, own=0, working=5, latency_ms=38), dict(country='SE', count=12, own=0, working=3, latency_ms=62),
        dict(country='NL', count=30, own=0, working=8, latency_ms=94), dict(country='PL', count=8, own=0, working=2, latency_ms=190),
        dict(country='DE', count=40, own=0, working=0, latency_ms=None)]

def base(s):
    s.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False)
    s.stub.state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
    s.stub.state['capabilities'] = dict(device=True)
    s.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True, system_proxy=True, hide_address=False, kill_switch=False)
    s.stub.state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
        minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False), invite=dict(running=False, peers=[]))
    s.stub.state['shield'] = dict(level='one', now='one', order='auto', pair=None, proving=False, question=None, code=None)
    s.stub.replies['countries'] = dict(ok=True, order='speed', reading=False, due=False, read_at=1790000000, read_asks=False, unnamed=0, banned=0,
        usual=['FR', 'JP'], countries=ROWS, chosen='')

def on(s, **session):
    s.stub.state['nodes'] = [ui.node(1, name='x', source='public', last=ui.passed(94), country='NL', country_checked=True),
                             ui.node(2, name='y', source='public', last=ui.passed(118), country='NL', country_checked=True)]
    s.stub.connected()
    s.stub.state['session'].update(dict(way='public', address_hidden=True, device=False, system_proxy=True, system_proxy_wanted=True, sites='connection', current=dict(s.stub.state['nodes'][0], latency_ms=94)) | session)
    s.stub.replies['countries.servers'] = dict(ok=True, country='NL', known=5, left=3, servers=[
        dict(id=r['id'], name=None, own=False, star=False, ok=True, latency_ms=r['last']['latency_ms'], at=1, checked=n == 0) for n, r in enumerate(s.stub.state['nodes'])])

def show(s, name='', tab='unblock'):
    s.page.goto(s.url + (f'?ob={name}#{tab}' if name else f'#{tab}'))
    if tab == 'unblock': s.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
    s.page.wait_for_timeout(700)

@scene
def first(s):
    s.stub.state['auto'] = dict(asked=False, running=False, steps=[], code=None)
    s.fresh = True
    s.page.goto(s.url); s.page.wait_for_timeout(1200)
@scene
def idle(s): show(s)
@scene
def consent(s):
    s.stub.state['auto']['asked'] = False; s.stub.state['options'].pop('allow_public')
    s.stub.state['tools']['tor'] = dict(available=True, running=False, progress=0, download_bytes=19_000_000)
    show(s); s.page.locator('#ob-connect').click(); s.page.wait_for_timeout(600)
@scene
def connected(s): on(s); show(s)
@scene
def connected_device(s): on(s, device=True); show(s)
@scene
def connected_two(s):
    on(s); s.stub.state['shield'].update(level='two', now='two', pair=dict(entry=dict(country='FI'), exit=dict(country='NL'))); show(s)
@scene
def past(s): on(s, sites='direct', system_proxy=False, system_proxy_wanted=False); show(s)
@scene
def past_guard(s): on(s, sites='direct', system_proxy=False, system_proxy_wanted=False); show(s, 'guard')
@scene
def refused(s):
    s.stub.state['options']['system_proxy'] = False
    on(s, sites='direct', system_proxy=False, system_proxy_wanted=False); show(s)
@scene
def simple(s): on(s); show(s); s.page.locator('#ob-simple').click(); s.page.wait_for_timeout(500)
@scene
def ways(s): on(s); show(s, 'ways')
@scene
def ways_all(s): on(s); show(s, 'ways'); s.full = '#ob-ways'
@scene
def ways_idle(s): show(s, 'ways')
@scene
def must(s): on(s); show(s, 'ways'); s.page.locator('#ob-ways [data-ob-open="connection"]').click(); s.page.wait_for_timeout(600)
@scene
def routes(s): on(s); show(s, 'routes')
@scene
def guard(s): show(s, 'guard')
@scene
def countries(s): on(s); show(s, 'countries')
@scene
def countries_none(s): show(s, 'countries'); s.page.locator('#ob-country-find').fill({'ru': 'Мальт', 'en': 'Malta', 'ar': 'مالطا'}[s.lang]); s.page.wait_for_timeout(400)
@scene
def signin(s):
    s.stub.state['options']['country'] = 'DE'
    s.stub.state['auto'].update(code='nothing_worked', country=dict(country='DE', known=12, left=3, more=True))
    s.stub.state['session'].update(code='nothing_worked', reason='sign_in_first'); show(s)
@scene
def signin_closed(s):
    s.stub.state['options'].update(hide_address=True)
    s.stub.state['auto'].update(code='nothing_worked')
    s.stub.state['session'].update(code='nothing_worked', reason='sign_in_first', running=True, phase='blocked', sites='closed'); show(s)
@scene
def nothing(s):
    s.stub.state['auto'].update(code='nothing_worked'); s.stub.state['session'].update(code='nothing_worked'); show(s)
@scene
def nothing_country(s):
    s.stub.state['options']['country'] = 'DE'
    s.stub.state['auto'].update(code='nothing_worked', country=dict(country='DE', known=12, left=3, more=True))
    s.stub.state['session'].update(code='nothing_worked'); show(s)
@scene
def othervpn(s): on(s); s.stub.state['truth']['other_vpn'] = True; show(s)
@scene
def repair(s): on(s); show(s, 'repair')
@scene
def repair_on(s):
    on(s); s.stub.do_repair_inspect = lambda body: s.stub.job('repair.inspect', lambda: None, dict(rows=[], blocked='protected', conflicts=False))
    show(s, 'repair'); s.page.locator('#ob-repair-inspect').click(); s.page.wait_for_timeout(3000)
@scene
def check(s): on(s); show(s, 'check')
@scene
def help(s): show(s, '', 'help')
@scene
def game(s): on(s); show(s, 'game')
@scene
def phone(s): on(s); show(s, 'phone')
@scene
def family(s): on(s); show(s, 'family')
@scene
def homeexit(s): show(s, 'homeexit')
@scene
def why(s): on(s); show(s, 'why')
@scene
def tools(s): show(s, '', 'tools')
@scene
def iphone(s): on(s); show(s, 'phone'); s.page.locator('#ob-phone-os-ios').click(); s.page.wait_for_timeout(700)
@scene
def tv(s): on(s); show(s, 'phone'); s.page.locator('#ob-phone-os-tv').click(); s.page.wait_for_timeout(700)
@scene
def handoff(s): on(s); show(s, 'handoff')
@scene
def warp(s): s.stub.state['shield'].update(level='sealed', now='one'); show(s, 'warp')

@scene
def ways_scrolled(s):
    on(s); show(s, 'ways'); s.page.mouse.move(700, 500); s.page.mouse.wheel(0, 520); s.page.wait_for_timeout(500)
def find(words):
    def go(s):
        show(s); s.page.keyboard.press('Control+k'); out = []
        for word in words[s.lang]:
            s.page.locator('#tool-finder-query').fill(word); s.page.wait_for_timeout(80)
            out.append((word, s.page.locator('#tool-finder-results button > span:first-child').all_inner_texts()[:4]))
        print(json.dumps(out, ensure_ascii=False, indent=0))
    return go
SCENES['find'] = find(dict(ru=['отель', 'wi-fi', 'чужие сети', 'гостиница', 'сайт из страны', 'ноутбук', 'семья', 'мама', 'голос', 'голосовой чат', 'discord', 'задержка', 'скрыть адрес', 'всегда скрывать', 'закрытая защита', 'весь компьютер', 'страна', 'samsung', 'телевизор', 'пауза', 'банк', 'второй компьютер', 'помощь', 'пароль wi-fi', 'программы'],
    en=['hotel', 'wifi', 'wi-fi', 'unfamiliar', 'site from a country', 'laptop', 'family', 'mom', 'voice chat', 'discord', 'delay', 'hide address', 'always hide', 'sealed', 'entire computer', 'country', 'samsung', 'tv', 'help', 'programs'], ar=['vpn']))
def opened(name, click):
    def go(s): SCENES[name](s); s.page.locator(click).first.click(); s.page.wait_for_timeout(500)
    return go
@scene
def refusal(s):
    s.stub.state['options'].update(hide_address=True, device=True, kill_switch=True)
    s.stub.replies['auto.start'] = lambda body: s.stub.job('auto.start', lambda: None, code='device_refused')
    show(s); s.page.locator('#ob-connect').click(); s.page.wait_for_timeout(3500)
@scene
def consent_two(s):
    s.stub.state['shield'].update(level='two'); consent(s)
@scene
def check_failed(s):
    on(s); bad = dict(state='failed')
    s.stub.replies['check.now'] = dict(ok=True, line=dict(job='', running=False, way='server', at=1, speed=bad, address=bad, leaks=bad, moved=False, code=None))
    s.stub.replies['check.line'] = dict(ok=True, job='')
    show(s, 'check'); s.page.locator('#ob-check-again').click(); s.page.wait_for_timeout(1500)
@scene
def why_ok(s):
    on(s); s.stub.do_diagnose = lambda body: s.stub.job('diagnose', lambda: None, dict(code='ok', confidence='high', evidence=[], advice=[]))
    show(s, 'why'); s.page.locator('#ob-host').fill('example.org'); s.page.keyboard.press('Enter'); s.page.wait_for_timeout(3500)
@scene
def game_nat(s):
    on(s); s.stub.state['game'].update(nat=dict(nat_type='cone', udp=True, servers_replied=2, elapsed_ms=420, suitable=True),
        ping=dict(verdict='worse', before=dict(ok=True, delay_ms=26, spread_ms=3, loss_pct=0), after=dict(ok=True, delay_ms=118, spread_ms=14, loss_pct=6), delta_ms=92, before_source='previous', direct_note=None))
    show(s, 'game'); s.page.locator('#ob-game-nat-verdict').scroll_into_view_if_needed(); s.page.wait_for_timeout(300)

class Look(ui.Desktop):
    def runTest(self): pass

def run(name, lang, width, theme):
    case = Look('runTest')
    problems = []
    def go():
        case.setUp()
        case.lang = lang; case.full = None; case.fresh = False
        base(case)
        case.page.set_viewport_size(dict(width=width, height=900 if width > 600 else 844))
        case.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}'); localStorage.setItem('proxy-workbench-theme', '{theme}');"
            + ("" if name == 'first' else "localStorage.setItem('proxy-workbench-advanced-v1', localStorage.getItem('proxy-workbench-advanced-v1') || 'no')"))
        SCENES[name](case)
        target = OUT / f'{name}-{lang}-{width}-{theme}.png'
        if case.full: case.page.locator(case.full).screenshot(path=str(target))
        else: case.page.screenshot(path=str(target), full_page=width < 600 and not case.page.evaluate("Boolean(document.querySelector('dialog[open]'))"))
        print('ok', target.name, flush=True)
    try: go()
    except Exception as e: print('FAIL', name, lang, width, theme, str(e)[:300], flush=True)
    finally:
        try: case.doCleanups()
        except Exception as e: print('cleanup', e)

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for name in only or SCENES:
        for lang in langs:
            for width in widths:
                for theme in themes:
                    run(name, lang, width, theme)
