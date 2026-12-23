"""Real same-tab comparison with synthetic ICE events and no external observer."""
import json
import shutil
import unittest

from proxy_workbench.sites import observe_panel as panel
from tests.web.test_rtc_review136 import HARNESS, SCRIPT
from tests.support.web_support import node_ok


PAIRS = r"""
(async () => {
  const cases = {};
  for (const mode of ['retained', 'disjoint', 'hidden', 'missing', 'timeout', 'unavailable']) {
    const pair = window.pwbRtcPair();
    assert.equal(await pair.capture('after'), null);
    async function sample(phase, addresses) {
      const reading = pair.capture(phase);
      await tick();
      const p = peers.at(-1);
      assert.deepEqual(p.options, {iceServers:[], iceCandidatePoolSize:0});
      for (const ip of addresses) p.emit(ip);
      if (phase === 'after' && mode === 'timeout') fire(5000);
      else p.done();
      assert.ok(p.closed);
      return reading;
    }
    const before = await sample('before', ['44.207.31.22','44.207.31.23','2605:abcd::1','192.168.3.8']);
    const ips = ['44.207.31.24', mode === 'retained' ? '::ffff:44.207.31.22' : '44.207.31.25'];
    if (mode !== 'missing') ips.push('2605:abcd::2');
    if (mode === 'hidden') ips.push('fixture.local');
    if (mode === 'unavailable') window.RTCPeerConnection = undefined;
    const after = mode === 'unavailable' ? await pair.capture('after') : await sample('after', ips);
    assert.equal(await pair.capture('after'), null);
    cases[mode] = [before, after];
  }
  assert.doesNotMatch(JSON.stringify(cases), /44\.207|2605:|192\.168|fixture|secret-/);
  console.log(JSON.stringify(cases));
})().catch(err => {console.error(err); process.exitCode = 1;});
"""


class PairedBrowser(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_partial_overlap_and_uncertainty_limit_the_desktop_verdict(self):
        cases = json.loads(node_ok(HARNESS + SCRIPT.read_text(encoding='utf-8') + PAIRS))
        for mode, (first, last) in cases.items():
            with self.subTest(mode=mode):
                policy = {'valid_from': first['captured_at']}
                before = panel._tab(first, policy, None, first['captured_at'])
                after = panel._tab(last, policy, before, last['captured_at'])
                self.assertEqual(before['ipv4'], 2)
                if mode == 'retained':
                    self.assertEqual(after['comparison']['ipv4'], 'rtcChanged')
                    self.assertEqual(after['baseline_matches'], {'ipv4': 1, 'ipv6': 0})
                elif mode == 'missing':
                    self.assertEqual(after['baseline_matches'], {'ipv4': 0, 'ipv6': None})
                elif mode != 'disjoint':
                    self.assertEqual(after['baseline_matches'], {'ipv4': None, 'ipv6': None})
                for external in ('no_leak_observed', 'incomplete', 'leak_signal'):
                    report = dict(verdict=external)
                    panel._include_tab(report, before, after)
                    expected = mode if mode in ('retained', 'disjoint') else 'inconclusive'
                    self.assertEqual(report['tab_webrtc']['status'], expected)
                    limited = external == 'no_leak_observed' and mode != 'disjoint'
                    self.assertEqual(report['verdict'], 'incomplete' if limited else external)

    def test_reject_contradictory_or_identifying_counts_and_accept_older_tabs(self):
        policy = dict(valid_from=1)
        first = dict(state='visible', captured_at=1, ipv4=2, ipv6=1,
                     comparison=dict(ipv4='rtcUnknown', ipv6='rtcUnknown'))
        last = dict(first, captured_at=2, comparison=dict(ipv4='rtcChanged', ipv6='rtcSame'))
        before = panel._tab(first, policy, None, 1)
        legacy = panel._tab(last, policy, before, 2)
        self.assertEqual(legacy['baseline_matches'], dict(ipv4=None, ipv6=1))
        for matches in [None, {}, dict(ipv4=0), dict(ipv4=0, ipv6=0), dict(ipv4=1, ipv6=1, name='fixture'),
                        *(dict(ipv4=value, ipv6=1) for value in (True, -1, 2, 3, '192.168.3.8', None))]:
            with self.subTest(matches=matches), self.assertRaises(ValueError):
                panel._tab(dict(last, baseline_matches=matches), policy, before, 2)
        overlap = dict(ipv4=0, ipv6=0)
        with self.assertRaises(ValueError):
            panel._tab(dict(first, baseline_matches=overlap), policy, None, 1)
        with self.assertRaises(ValueError):
            panel._tab(dict(first, state='partial', baseline_matches=overlap), policy, before, 2)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_paired_panel_reports_matches_beside_changed_sets(self):
        from tests.web.test_vpn_observe_ui import CHECKS, DOM, UI

        scripts = '\n'.join((UI / name).read_text(encoding='utf-8')
                            for name in ('host-vpn.js', 'observe-panel.js'))
        node_ok(DOM + r"""
const cancel = false;
const withMatches = async (path, data) => {
  const reply = await api(path, data);
  if (data.action === 'pair-after') {
    const local = reply.report.tab_webrtc;
    local.status = 'retained';
    local.before = {...tab, state:'visible', ipv4:2};
    local.after = {...local.before, comparison:{ipv4:'rtcChanged',ipv6:'rtcUnknown'},
      baseline_matches:{ipv4:1,ipv6:null}};
  }
  return reply;
};
((api) => {
""" + scripts + '\n})(withMatches);\n' + CHECKS + r"""
process.on('beforeExit', () => {
  const panel = $('observe-panel');
  assert.match(panel.textContent, /observeDesk.incompleteobserveDesk.retained/);
  assert.match(panel.textContent, /evidence.before · IPv4 · 2.*evidence.after · IPv4 · 2/);
  assert.match(panel.textContent, /vpn.rtcChanged · observeDesk.matches · 1/);
  assert.doesNotMatch(panel.textContent, /vpn.rtcUnknown · observeDesk.matches/);
});
""")
