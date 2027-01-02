"""A button that the server adds to a page stands beside the tool it belongs to."""
import unittest

from tests.support.web_support import ROOT, node_ok

SOURCE = (ROOT / 'frontend' / 'app' / 'tool-groups.js').read_text(encoding='utf-8')


class ToolGroups(unittest.TestCase):
    def test_the_vpn_button_follows_the_providers_as_in_the_page_of_the_server(self):
        page = (ROOT / 'proxy_workbench' / 'web' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('id="vpn-session-enable"', page)
        groups = SOURCE[:SOURCE.index('function groupTools')]
        own = node_ok(groups + "process.stdout.write(TOOL_GROUPS.sources.find(([name]) => name === 'tools.src.own')[1].join(' '));")
        self.assertIn('personal-providers vpn-session-enable', own)


if __name__ == '__main__':
    unittest.main()
