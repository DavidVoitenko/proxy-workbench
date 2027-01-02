"""Small parts of the page that said or did something else than the guides. The page's own code runs in Node."""
import re
import shutil
import unittest

from tests.support import web_support as ws


FRONTEND = ws.ROOT / 'frontend'
UI = ws.APP_JS.parent


def source(path):
    return path.read_text(encoding='utf-8')


@unittest.skipUnless(shutil.which('node'), 'Node is needed')
class GuideRepairs(unittest.TestCase):
    def run_page(self, *parts):
        return ws.node_ok("const assert = require('node:assert/strict');\n" + '\n'.join(parts))

    def test_a_list_without_countries_refuses_a_damaged_name_before_it_is_sent(self):
        text = source(FRONTEND / 'vpn-preview' / 'destinations.js')
        self.run_page('const byCountry = false;', ws.js_slice('    const label = /^[a-z0-9]', '    function policy(', text), """
assert.equal(valid('shop.example.test'), true);
assert.equal(valid('xn--e1afmkfd.test'), true);
assert.equal(valid('xn--a.example.test'), false);
""")

    def test_a_direct_ping_is_not_offered_when_the_service_would_refuse_it(self):
        text = source(FRONTEND / 'app' / 'game-ui.js')
        self.run_page('let lastOptions = {};', ws.js_slice('  function protectedOn()', '  function formatMetrics(', text), """
for (const [options, closed] of [[{}, false], [{shield: 'one'}, false], [{kill_switch: true}, true], [{hide_address: true}, true], [{shield: 'tor'}, true]]) {
  lastOptions = options;
  assert.equal(protectedOn(), closed, JSON.stringify(options));
}
""")

    def test_too_many_servers_of_minecraft_are_refused_and_not_cut(self):
        text = source(FRONTEND / 'app' / 'game-ui.js')
        self.run_page("const el = () => ({value: Array.from({length: 23}, (_, at) => `s${at}.example.test`).join('\\n')});",
                      ws.js_slice('  function parseServers()', '  function syncInvitePortPlaceholder()', text),
                      'assert.equal(parseServers().length, 23);')

    def test_the_question_about_a_computer_does_not_call_it_a_console(self):
        text = source(UI / 'home-devices.js')
        self.run_page("""
const node = (tag, cls, text) => ({text, parts: [], append(...more) { this.parts.push(...more); }});
const label = key => key, quoted = text => text, button = () => node();
const host = {road: () => 'tv'};
""", ws.js_slice('    const says = item =>', '    function member(item)', text), """
const asked = says => question({address: '192.0.2.5', says}).parts[0].text;
assert.match(asked('Windows'), /devices\\.isYours/);
for (const says of ['PlayStation', 'LG TV', 'Android', null]) assert.match(asked(says), /devices\\.isTv/);
""")

    def test_the_explanation_of_the_route_has_the_name_of_its_step(self):
        key = re.search(r"'#connect-route \.connect-step-title', '\w+', '([\w.]+)'", source(UI / 'glossary.js'))[1]
        page = source(FRONTEND / 'index' / 'gateway.html')
        self.assertIn(f'data-i18n="{key}"', page[page.index('id="connect-route"'):].partition('</li>')[0])


if __name__ == '__main__':
    unittest.main()
