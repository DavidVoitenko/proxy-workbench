"""Recover a single report across independent phone and Desktop failures."""
import os
import shutil
import unittest

from tests.vpn.sharing import test_devices228 as devices
from tests.project import test_reach_panel140 as panel


PANEL = r"""
const configured_ports = [8081, 8082, 8083];
const pending = configured_ports.map(port => ({port, state:'pending'}));
const final = status('partial', 0, {
  configured_ports, rtt_ms:81,
  entries: [{port:8081,state:'confirmed'}, {port:8082,state:'confirmed'},
            {port:8083,state:'failed',request_received:false}],
  session:{family:4, attempts:[{rtt_ms:81,results:['confirmed','confirmed','no_request']}]}
});
async function start() {
  replies.push(status('idle',0,{id:null,configured_ports}));
  window.pwbReachability();
  await flush();
  replies.push(issued({entries:pending}));
  await click('variants');
  assert.equal(state(), 'pending');
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required for UI tests')
class Desktop(unittest.TestCase):
    run_js = panel.ReachPanel.run_js

    def test_only_status_retried_and_qr_hidden_until_verified_result(self):
        self.run_js(PANEL + r"""
        await start();
        replies.push(Object.assign(new Error(), {status:503}), new Error(), final);
        for (let i=0; i<2; ++i) {
          await advance(2000);
          assert.equal(state(), 'retryStatus');
          assert.equal(el('revoke').hidden, false);
          assert.equal(el('entries').hidden, true);
          noLink();
        }
        await advance(2000);
        assert.equal(state(), 'partial');
        assert.match(el('status').textContent, /reach\.lastReport.*reach\.rtt81/);
        assert.match(el('entries').nodes[2].textContent, /HTTPS 8083 · reach\.noRequest/);
        assert.equal(el('history').hidden, false);
        assert.deepEqual(requests.slice(2), Array(3).fill({action:'reach-status'}));
        noLink();
        assert.equal(timers.size, 0);
        """)

    def test_bounded_retries_and_no_late_poll_after_revoke_or_tab_change(self):
        self.run_js(PANEL + r"""
        await start();
        replies.push(new Error(), new Error(), new Error());
        for (let i=0; i<3; ++i) await advance(2000);
        assert.equal(state(), 'unavailable');
        assert.equal(timers.size, 0);
        await start();
        replies.push(new Error(), status('revoked',0,{entries:pending.map(({port})=>({port,state:'revoked'}))}));
        await advance(2000);
        await click('revoke');
        assert.equal(state(), 'revoked');
        assert.equal(timers.size, 0);
        await start();
        replies.push(new Error());
        await advance(2000);
        document.dispatchEvent(new Event('pwb:tab'));
        assert.equal(timers.size, 0);
        """)

    def test_no_confirmation_or_export_for_inconsistent_history_or_refusal(self):
        self.run_js(PANEL + r"""
        for (const bad of [Object.assign(new Error(), {status:403}), {...final,state:'confirmed'},
            {...final,session:null}, {...final,rtt_ms:80},
            {...final,entries:[...final.entries.slice(0,2), {...final.entries[2],request_received:true}]}]) {
          await start();
          replies.push(bad);
          await advance(2000);
          assert.equal(state(), 'unavailable');
          noLink();
          assert.equal(el('history').hidden, true);
          assert.equal(timers.size, 0);
        }
        """)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    setUp = devices.MobileCheck.setUp
    start = devices.MobileCheck.start
    post = devices.MobileCheck.post
    issue = devices.MobileCheck.issue
    wait_closed = devices.MobileCheck.wait_closed
    open_check = devices.MobileCheck.open_check

    def test_temporary_response_before_or_after_partial_commit(self):
        for committed in (False, True):
            self.open_check()
            self.phone.route(self.urls[1], lambda route: route.abort(), times=1)
            reports = []

            def unavailable(route):
                reports.append(route.request.post_data)
                if committed:
                    reply = self.remote.post('/check/finish', headers=self.origin, json=route.request.post_data_json)
                    self.assertEqual(reply.status_code, 200)
                route.fulfill(status=503)

            self.phone.route(self.finish, unavailable, times=1)
            self.button.tap()
            self.expect(self.button).to_have_text('Send report again')
            self.expect(self.rows).to_have_count(0)
            before = self.post('reach-status')
            self.assertEqual(before['state'], 'partial' if committed else 'pending')
            self.button.evaluate('b => b.click()')
            self.assertEqual(self.posts.count(self.finish), 1)
            with self.phone.expect_response(self.finish) as sent:
                self.button.tap()
            self.assertTrue(sent.value.request.post_data == reports[0])
            self.expect(self.rows).to_have_count(3)
            self.wait_closed()
            self.assertCountEqual(self.posts, [self.tls.origin + '/check/begin', *self.urls,
                                               self.finish, self.finish])
            after = self.post('reach-status')
            attempt, = after['session']['attempts']
            self.assertEqual(attempt['results'], ['confirmed', 'confirmed', 'no_request'])
            if committed:
                self.assertEqual(after, before)
