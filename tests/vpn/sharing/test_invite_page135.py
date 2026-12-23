"""Static checks for recipient assets. No browser, profile service or real tickets."""
from html.parser import HTMLParser
import unittest

from proxy_workbench.vpn.sharing import invite_page as invite
from proxy_workbench.base.branding import PROJECT_URL


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class InvitePageTests(unittest.TestCase):
    def setUp(self):
        self.html = invite.page().decode('utf-8')
        self.js = invite.script().decode('utf-8')
        self.css = invite.stylesheet().decode('utf-8')
        parser = Markup()
        parser.feed(self.html)
        parser.close()
        self.tags = parser.tags

    def test_self_only_resources_and_document_policies(self):
        policies = {attrs['http-equiv']: attrs['content'] for tag, attrs in self.tags
                    if tag == 'meta' and 'http-equiv' in attrs}
        csp = policies['Content-Security-Policy']
        self.assertEqual({rule.strip() for rule in csp.split(';')}, {
            "default-src 'none'", "img-src data:", "script-src 'self'", "style-src 'self'", "connect-src 'self'",
            "base-uri 'none'", "form-action 'none'"})
        self.assertIn(('meta', {'name': 'referrer', 'content': 'no-referrer'}), self.tags)
        self.assertIn(('meta', {'charset': 'utf-8'}), self.tags)
        resources = [(tag, attrs[attr]) for tag, attrs in self.tags for attr in ('src', 'href') if attr in attrs]
        # The link to the project is not a resource: it loads nothing until somebody clicks it.
        self.assertEqual([row for row in resources if row[0] != 'a'], [('script', '/invite.js'), ('link', '/invite.css')])
        self.assertIn([row for row in resources if row[0] == 'a'], ([], [('a', PROJECT_URL)]))
        self.assertFalse(any(attr.startswith('on') or attr == 'style' for _, attrs in self.tags for attr in attrs))
        for marker in ('@import', 'url('):
            self.assertNotIn(marker, self.css)
        for tag in ('form', 'input', 'textarea', 'iframe', 'img', 'style'):
            self.assertNotIn(tag, [name for name, _ in self.tags])

    def test_initial_controls_and_fixed_bilingual_copy(self):
        ids = [attrs['id'] for _, attrs in self.tags if 'id' in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        controls = {attrs['id']: attrs for _, attrs in self.tags if 'id' in attrs}
        self.assertIn('hidden', controls['actions'])
        self.assertIn('hidden', controls['open'])
        self.assertIn('disabled', controls['claim'])
        self.assertEqual(controls['status']['role'], 'status')
        for action in ('claim', 'open', 'check', 'copy', 'clear'):
            self.assertEqual(controls[action]['type'], 'button')
        for choice in ('language', 'platform', 'client'):
            self.assertEqual(controls[choice]['autocomplete'], 'off')
        for text in ('Activate invitation', 'Активировать приглашение', 'Check subscription',
                     'Проверить подписку', 'The subscription profile is available.', 'Профиль подписки доступен.'):
            self.assertIn(text, self.js)
        for token in ('inv_', 'pwg_'):
            self.assertNotIn(token, self.html)

    def test_request_boundaries_and_no_raw_link_in_markup_or_storage(self):
        self.assertLess(self.js.index('history.replaceState('), self.js.index('fetch('))
        self.assertEqual(self.js.count('fetch('), 2)
        for requirement in ("mode:'same-origin'", "credentials:'omit'", "cache:'no-store'", "redirect:'error'",
                            "fetch('/claim'", "method:'POST'", "'Content-Type':'application/json'",
                            "referrerPolicy:'same-origin'", "method:'GET'", "referrerPolicy:'no-referrer'",
                            'response.body.cancel()', 'parsed.origin !== location.origin',
                            "parsed.protocol !== 'https:'", 'setTimeout(clear', "addEventListener('pagehide'",
                            'sing-box://import-remote-profile?url=', 'clash://install-config?url=',
                            'encodeURIComponent(url)'):
            self.assertIn(requirement, self.js)
        for marker in ('innerHTML', 'localStorage', 'sessionStorage', 'document.cookie', 'console.',
                       'response.json()', 'response.text()', 'response.arrayBuffer()', 'response.blob()'):
            self.assertNotIn(marker, self.js)
