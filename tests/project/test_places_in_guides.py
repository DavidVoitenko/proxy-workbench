"""A guide that leads to "All ways and settings" names a row that is really there.

The travel kit was described under this page for a while, and the page had no such row. The names come from the page
itself and from the dictionaries, so a renamed row is found here too.
"""
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
WAYS = {'en': 'All ways and settings', 'ru': 'Все способы и настройки'}
#: Rows that a script puts into the list: family.js, homepc.js, site-doctor.js, open-link.js, health.js, usual.js, asked.js and stay-allowed.js of frontend/app.
INSERTED = {'ob-family-open': 'family.html', 'ob-homepc-open': 'homepc.html', 'ob-sd-ways': 'site-doctor.html',
            'ob-links-open': 'open-link.html', 'ob-health-tile': 'health.html', 'ob-usual-tile': 'usual.html',
            'ob-asked-tile': 'asked.html', 'ob-stay-open': 'stay-allowed.html'}
KEY = re.compile(r'data-i18n="([\w.]+)"')


def words(lang):
    text = (ROOT / f'frontend/app/{lang}.mjs').read_text(encoding='utf-8')
    return {key: json.loads(value) for key, value in re.findall(r"(?m)^\s*'([\w.]+)': (\".*\"),?$", text)}


def rows():
    """The keys of all names on the page: its groups, its rows and the switch for the whole computer."""
    page = (ROOT / 'frontend/index/unblock.html').read_text(encoding='utf-8')
    part = page[page.index('<section id="ob-ways"'):page.index('<dialog id="ob-panel"')]
    for row, file in INSERTED.items():
        text = (ROOT / 'frontend/index' / file).read_text(encoding='utf-8')
        start = text.index(f'id="{row}"')
        part += text[start:text.index('</button>', start)]
    return set(KEY.findall(part))


def guides(lang):
    for path in sorted((ROOT / 'docs').rglob('*.md')):
        name = path.name
        if lang == 'ru' and name.endswith('.ru.md') or lang == 'en' and (name.endswith('.en.md') or name.count('.') == 1):
            yield path
    yield ROOT / 'CHANGELOG.md'


class PlacesInGuides(unittest.TestCase):
    def test_every_path_through_all_ways_names_a_row_of_that_page(self):
        keys, wrong = rows(), []
        self.assertGreater(len(keys), 30)
        for lang, ways in WAYS.items():
            table = words(lang)
            names = {table[key] for key in keys if key in table}
            path = re.compile(re.escape(ways) + r'\s*→\s*([^→*`\n]+)')
            for file in guides(lang):
                for number, line in enumerate(file.read_text(encoding='utf-8').splitlines(), 1):
                    for found in path.findall(line):
                        # A list of functions goes on after the name, a sentence too: the name only has to begin it.
                        if not any(found.strip().lstrip('[').startswith(name) for name in names):
                            wrong.append(f'{file.relative_to(ROOT)}:{number}: {found.strip()[:60]}')
        self.assertEqual(wrong, [])

    def test_a_wireguard_profile_is_never_said_to_limit_ports(self):
        """`render_host_wg` writes addresses and keys only. The port gate of the app listens on this computer alone."""
        from proxy_workbench.vpn import peers
        key = 'A' * 43 + '='
        profile = peers.render_host_wg(key, 51820, [(key, key, '10.66.0.2')])
        self.assertNotRegex(profile, r'(?i)PostUp|iptables|nft|3389|25565')
        for lang, firewall in (('en', 'firewall'), ('ru', 'сетевом экране')):
            table = words(lang)
            for name in ('unblock.homepc.reviewClosed', 'gameUi.invite.hint', 'gameUi.invite.agree', 'gameUi.invite.scopeValue'):
                self.assertIn(firewall, table['workspace.' + name], name)
            for name in ('unblock.homepc.stopped', 'unblock.homepc.disconnected', 'unblock.homepc.ends', 'gameUi.invite.closed', 'gameUi.invite.revoked'):
                self.assertIn('WireGuard', table['workspace.' + name], name)
            self.assertNotRegex(table['workspace.unblock.homepc.reviewTtl'], 'automatic|сам')         # A running tunnel stays.
            self.assertNotRegex(table['workspace.unblock.homepc.tunnelStays'], r'\bports?\b|[Пп]орт')    # The line beside it says that.
        for guide, firewall in (('home-pc-remote.md', 'firewall'), ('home-pc-remote.ru.md', 'сетевом экране'),
                                ('minecraft-with-friend.md', 'firewall'), ('minecraft-with-friend.ru.md', 'сетевом экране')):
            text = (ROOT / 'docs/start' / guide).read_text(encoding='utf-8')
            window = text[:text.index('WireGuard · UDP 51820')]
            self.assertIn(firewall, window, guide)

    def test_uninstall_guides_tell_the_truth_about_macos_helper_and_login_items(self):
        cases = (
            ('docs/program/uninstall.md', 'Without the app they do nothing.', '../start/remove-the-app.md'),
            ('docs/program/uninstall.ru.md', 'Без самой программы они ничего не делают.', '../start/remove-the-app.ru.md'),
        )
        for rel, bad_claim, link in cases:
            with self.subTest(file=rel):
                text = (ROOT / rel).read_text(encoding='utf-8')
                self.assertNotIn(bad_claim, text)
                self.assertIn('/Library/PrivilegedHelperTools/org.proxyworkbench.helper', text)
                self.assertIn('/Library/LaunchDaemons/org.proxyworkbench.helper.plist', text)
                self.assertIn(link, text)


if __name__ == '__main__':
    unittest.main()
