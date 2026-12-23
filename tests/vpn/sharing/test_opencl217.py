"""Linux device selection and the security boundaries of the recipient page."""
import shutil
import unittest

from proxy_workbench.vpn.sharing import invite_page as vpn_invite_page
from tests.vpn.sharing import test_invite_links139 as links


@unittest.skipUnless(shutil.which('node'), 'node required for recipient JS')
class LinuxClash(unittest.TestCase):
    run_js = links.InviteLinks.run_js

    def test_linux_clash_uses_checked_url_only_during_user_activation(self):
        self.assertIn(b'<option value="linux">Linux</option>', vpn_invite_page.page())
        self.run_js(r"""
        const s = await recipient('clash');
        s.e.platform.change('linux');
        s.e.language.change('ru');
        assert.ok(s.e.guide.textContent.includes('Clash Verge Rev'));
        assert.equal(s.e.open.textContent, 'Открыть в Clash');
        await s.e.open.click();
        assert.equal(s.handoffs.length, 0);
        await s.e.check.click();
        await s.e.open.click(false);
        s.e.client.change('manual');
        await s.e.open.click();
        assert.equal(s.handoffs.length, 0);
        s.e.client.change('clash');
        await s.e.open.click();
        await s.e.clear.click();
        await s.e.open.click();
        assert.deepEqual(s.handoffs, ['clash://install-config?url=' + encodeURIComponent(s.address) +
                                       '&name=Proxy%20Workbench']);
        s.privatePage();
        """)

    def test_linux_manual_formats_and_unsuccessful_check(self):
        self.run_js(r"""
        for (const kind of ['sing-box', 'base64', 'links', 'clash']) {
          const s = await recipient(kind, kind === 'clash' ? {status:404} : {});
          s.e.platform.change('linux');
          await s.e.check.click();
          assert.equal(s.e.open.disabled, true);
          assert.equal(s.e.open.hidden, kind !== 'clash');
          assert.equal(s.e.copy.disabled, kind === 'clash');
          await s.e.open.click();
          assert.deepEqual(s.handoffs, []);
          s.privatePage();
        }
        """)
