"""One scheduled group with an authenticated local port and no live peers."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.wireguard import port, port_runtime as runtime
from proxy_workbench.vpn.wireguard import schedule
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.wireguard.test_wireguard_profile import Case, FULL, PRIVATE, keypair


class Slots(Case):
    def test_strict_order_and_carry_across_midnight(self):
        starts = schedule.slots(['01:15', '22:10:01'], 2)
        for t, index in ((0,1), (4499,1), (4500,0), (79800,0), (79801,1), (86400,1), (90900,0)):
            self.assertEqual(schedule.active(starts, t), index)
        for bad in (['01:15'], ['01:15','01:15:00'], ['9:00','11:30'], ['23:59','00:01'],
                    ['00:00','24:00'], ['03:07','11:10:60'], ['00:00','09:00\n']):
            with self.subTest(bad=bad), self.assertRaises(VpnError):
                schedule.slots(bad,2)

    def test_failed_or_unconfirmed_switch_never_tries_another_peer(self):
        state = {'type':'Selector', 'now':'own-wg-1', 'all':['own-wg-1','own-wg-2']}
        with patch.object(schedule, '_request', side_effect=[state,None,state]) as req:
            with self.assertRaisesRegex(VpnError, 'switch_unconfirmed'):
                schedule.switch(None,2,0,1)
            self.assertEqual(req.call_count,3)
        for invalid in [dict(state, now='other'),dict(state,all=['DIRECT','own-wg-2']),
                        dict(state,type='Fallback'),None]:
            with patch.object(schedule, '_request', return_value=invalid) as req:
                with self.assertRaisesRegex(VpnError, 'selector_unverified'):
                    schedule.switch(None,2,0,1)
                req.assert_called_once_with(None)

    def test_owner_identity_is_mandatory(self):
        import struct
        for platform in ('darwin','linux'):
            for pid in (111,222):
                answer = pid if platform=='darwin' else struct.pack('3i',pid,123,45)
                sock=SimpleNamespace(getsockopt=lambda *a:answer)
                with patch.object(schedule,'sys',SimpleNamespace(platform=platform)), \
                     patch.object(schedule,'os',SimpleNamespace(geteuid=lambda:123)), \
                     patch.object(schedule.socket,'SO_PEERCRED',17,create=True):
                    self.assertEqual(schedule._same_process(sock,111),pid==111)


@unittest.skipUnless(os.name=='posix','private file ownership')
class ScheduledCLI(Case):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(port, 'sys',SimpleNamespace(platform='linux',frozen=False)))
        self.enterContext(patch.object(port,'os',SimpleNamespace(getuid=lambda:1000,geteuid=lambda:1000,
                                                                getgid=lambda:1000,getegid=lambda:1000)))
        self.enterContext(patch.object(port.vpn_distribution,'resolve_pinned',
                                       return_value=(self.home/'core','1'*64,'v1.19.35')))
        self.args=['wireguard-port','--data',str(self.home),'--allow','192.0.2.3:443']
        for n in range(2):
            f=self.home/f'profile{n}.conf'
            f.write_text(FULL.replace(PRIVATE,keypair()[0]))
            f.chmod(0o600)
            self.args.extend(['--conf',str(f)])
        self.schedule=['--at','00:00','--at','12:00']

    def cli(self, options, code=0):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(__main__.main(self.args+options),code,out.getvalue())
        self.assertNotIn(str(self.home),out.getvalue())
        return [json.loads(row) for row in out.getvalue().splitlines()]

    def test_schedule_and_number_of_ports_bound_to_approval(self):
        plan,=self.cli(self.schedule)
        self.assertEqual(plan['ports'],[0])
        self.assertEqual(plan['starts_utc'],['00:00','12:00'])
        for other in ([],['--at','00:00','--at','14:00']):
            result,=self.cli(other+['--confirm',plan['confirm']],2)
            self.assertEqual(result['code'],'review_changed')
        self.assertEqual(self.cli(self.schedule+['--port','8345','--port','8346'],2)[0]['code'],
                         'invalid_ports_or_lifetime')

    def test_one_listener_for_both_members_and_stop_on_switch_failure(self):
        transitions=[]

        @contextmanager
        def verified(*args,**kwargs):
            self.assertTrue(kwargs['scheduled'])
            yield self.home/'staged'

        @contextmanager
        def start(core,number,config):
            doc=json.loads(config.to_bytes())
            self.assertEqual(len(doc['proxies']),2)
            self.assertEqual(doc['external-controller-unix'],'selection.sock')
            self.assertNotIn('external-controller',doc)
            self.assertEqual(doc['rules'][-1],'MATCH,REJECT')
            self.assertFalse(doc['allow-lan'])
            self.assertEqual(doc['proxy-groups'][0]['proxies'],['own-wg-1','own-wg-2'])
            transitions.append('open')
            try:yield SimpleNamespace(poll=lambda:None)
            finally:transitions.append('closed')

        plan,=self.cli(self.schedule)
        with patch.object(runtime,'verified_core',verified),patch.object(runtime,'start',start), \
             patch.object(port,'_password',return_value='local-test-only-password'), \
             patch.object(schedule,'active',side_effect=[0,0,1]),patch.object(schedule,'verify'), \
             patch.object(schedule,'switch',side_effect=VpnError('switch_unconfirmed')) as move:
            ready,error=self.cli(self.schedule+['--confirm',plan['confirm']],2)
        self.assertEqual(ready['current'],1)
        self.assertEqual(len(ready['ports']),1)
        self.assertEqual(error['code'],'switch_unconfirmed')
        self.assertEqual(move.call_count,1)
        self.assertEqual(transitions,['open','closed'])
