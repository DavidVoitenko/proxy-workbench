import os, sys, time, unittest
sys.path.insert(0, '.')
from tests.unblock.sharing import test_home_door_ui as t
NOW=t.NOW
LANG,WIDTH,THEME=os.environ['L'],int(os.environ['W']),os.environ['T']
OUT=f"{os.environ['S']}/shots/{LANG}-{WIDTH}-{THEME}-"
from playwright.sync_api import Page, expect
_old=Page.set_default_timeout
Page.set_default_timeout=lambda self,ms: _old(self,45000)
def _until(self, condition):
    end=time.monotonic()+45
    while not self.page.evaluate(condition):
        assert time.monotonic()<end; self.page.wait_for_timeout(50)
class Shots(t.HomeDoorTests):
    until=_until
    def snap(self, name, sel='#ob-homepc'):
        self.page.wait_for_timeout(700)
        print(name, 'overflow', self.page.evaluate('document.documentElement.scrollWidth - innerWidth'))
        box=self.page.locator(sel).first
        box.screenshot(path=OUT+name+'.png')
    def test_shots(self):
        self.context.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang','{LANG}'); localStorage.setItem('proxy-workbench-theme','{THEME}'); }} catch {{}}")
        self.page.emulate_media(color_scheme=THEME)
        self.tools()
        running=dict(running=True, phase='running')
        def opened(body):
            self.tools(dict(running, guests=[t.guest()]))
            return dict(ok=True, invite=dict(guest='g1', name='Anna', kind=body['kind'], expires=NOW+7200, code=t.CODE))
        self.stub.replies.update({'door.find': dict(ok=True, ports=[]), 'door.open': opened})
        self.stub.state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
            minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False),
            invite=dict(running=False, stopped_by_protection=False, blocked_by_protection=[], peers=[]))
        try: self.begin(WIDTH)
        except Exception as e:
            self.page.screenshot(path=OUT+'fail.png'); print('HASH', self.page.url)
            self.page.evaluate("location.hash='#unblock'"); self.page.evaluate("document.querySelector('#ob-home-ways').click()")
        self.page.locator('#ob-ways-game').click()
        self.snap('0-games', '#ob-game-invite-card')
        self.page.locator('#ob-game-invite-friend').click()
        a=self.page.locator('#ob-homepc')
        self.snap('1-form')
        a.locator('#ob-door-find').click(); self.page.wait_for_timeout(500)
        a.locator('#ob-door-kind').select_option('files')
        a.locator('#ob-door-form [type=submit]').click(); self.page.wait_for_timeout(800)
        print('MESSAGE', end=' '); a.locator('#ob-door-code button.primary').click(); self.page.wait_for_timeout(300); print(self.page.evaluate('window.fixtureCopy'))
        self.snap('2-code')
        self.tools(dict(running, connected=1, guests=[t.guest(connected=True, lines=1), t.guest(id='g2', name='Борис', kind='files', ports=[dict(protocol='tcp', port=22)], silent=[22], seen=NOW-4000),
           t.guest(id='g3', name='Вера', kind='moonlight', over=True, expires=NOW-50, ports=[dict(protocol='tcp', port=47984), dict(protocol='tcp',port=47989), dict(protocol='udp',port=47998)]),
           t.guest(id='g4', name='Name with a fairly long text to wrap 1234', kind='other', outdated=True, ports=[dict(protocol='tcp', port=7777),dict(protocol='udp', port=7777)])]))
        self.page.wait_for_timeout(3500)
        self.snap('3-live', '#ob-door-live')
        self.tools(dict(again=True, waiting=True, guests=[t.guest()]))
        self.stub.replies['door.again'] = dict(ok=False, code='port_map_failed')
        self.stub.replies['homeexit.check'] = dict(ok=True, state='no', why='shared', router=True, opens=False, ipv6=False, address=None, computer='192.168.7.5', port=8443)
        self.page.wait_for_timeout(3500)
        a.locator('#ob-door-again').click(); self.page.wait_for_timeout(1200)
        self.snap('4-refused')
        # the guest
        shown = dict(kind='files', until=NOW+7200, ports=[dict(protocol='tcp', port=22)])
        self.stub.replies.update({'visit.read': dict(ok=True, **shown)})
        def joined(body):
            self.tools(visit=dict(shown, running=True, reached=False, silent=[22], listed=None, ports=[dict(protocol='tcp', port=22, here=10022, address='127.0.0.1:10022')]))
            return dict(ok=True)
        self.stub.replies['visit.open']=joined
        a.locator('#ob-door-visit > summary').click()
        a.locator('#ob-door-visit-text').fill('Hi '+t.CODE)
        a.locator('#ob-door-visit-form [type=submit]').click(); self.page.wait_for_timeout(600)
        self.snap('5-review', '#ob-door-visit')
        a.locator('#ob-door-visit-review button.primary').click(); self.page.wait_for_timeout(1200)
        self.snap('6-guest', '#ob-door-visit')
        self.tools(visit=dict(shown, kind='minecraft_java', running=True, reached=True, silent=[], listed=False, ports=[dict(protocol='tcp', port=25565, here=25565, address='127.0.0.1:25565')]))
        self.page.wait_for_timeout(3500)
        self.snap('7-guest-mc', '#ob-door-visit')
        a.locator('#ob-homepc-files > summary').click()
        self.snap('8-files', '#ob-homepc-files')
for n in dir(Shots):
    if n.startswith('test_') and n!='test_shots': setattr(Shots,n,None)
if __name__=='__main__': unittest.main(argv=['x','Shots.test_shots'])
