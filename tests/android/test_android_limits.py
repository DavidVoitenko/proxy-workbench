# SPDX-License-Identifier: GPL-3.0-only
"""Numbers that stand in two places of the phone app, and what may be dropped when memory is short."""
import json
from pathlib import Path
import re
import unittest

from proxy_workbench.vpn import sensitive

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'


def read(path):
    return (PHONE / path).read_text(encoding='utf-8')


def number(pattern, text):
    found = re.search(pattern, text)
    if not found:
        raise AssertionError('Not found: ' + pattern)
    return int(found[1])


def method(text, head):
    """From the head of a method or a function to its closing brace, which stands as deep as the head."""
    start = text.index(head)
    line = text.rindex('\n', 0, start) + 1
    deep = re.match(r'[ \t]*', text[line:])[0]
    return text[start:text.index('\n' + deep + '}', start)]


class SignOfLifeTests(unittest.TestCase):
    """CoreSession ends a core that has said nothing for BEAT_MS, and the traffic stands still until the next one has begun."""

    def setUp(self):
        self.health = read('engine/health.go')
        self.fly = method(self.health, 'func (p *pilot) fly(')

    def test_dark_screen_and_a_long_list_of_silent_servers(self):
        limit = number(r'BEAT_MS = (\d+) \* 60_000L', read('src/session/CoreSession.java')) * 60
        beat = number(r'time\.Since\(\*last\) < (\d+)\*time\.Minute', method(self.health, 'func (p *pilot) beat(')) * 60
        rest = number(r'glanceAsleep = (\d+) \* time\.Minute', self.health) * 60
        policy = read('engine/policy.go')
        node = number(r'nodeTimeout = (\d+) \* time\.Second', policy)
        most = number(r'maxNodes\s+= (\d+)', policy)
        session = read('engine/session.go')
        slow = re.search(r'func patient\(\) pace \{ return pace\{\d+, (\d+), (\d+) \* nodeTimeout / (\d+)\} \}', session)
        lanes, patient = int(slow[1]), int(slow[2]) * node / int(slow[3])
        # Every server of the longest list is silent, and the line is slow. One such look alone is longer than the limit.
        survey = most / lanes * patient
        self.assertGreater(survey + rest, limit)
        # So the core has to speak while it looks: at the latest one test after its time, and then it may rest once more.
        self.assertLess(beat + patient + 1 + rest, limit)
        self.assertIn('alive := func([]tested) { p.beat(&beat) }', self.fly)
        self.assertEqual(re.findall(r'p\.request\.answers\((.*?)\)', self.fly), ['alive', 'alive'])
        answers = method(self.health, 'func (r openRequest) answers(alive func([]tested)) bool')
        self.assertRegex(answers, r'rows := surveyed\(.*, 1, alive\)\n')


class ShortMemoryTests(unittest.TestCase):
    """Android asks for memory when the person leaves the app or takes it off the list of recent apps, often during a search."""

    def setUp(self):
        self.known = read('src/search/Known.java')
        self.trim = method(self.known, 'public static void trimMemory(boolean severe)')

    def test_servers_of_a_country_can_be_read_again(self):
        # fetchCountry() reads a country once an hour and keeps its servers only here. The mark must not outlive them.
        self.assertIn('if (last != null && now - last <= HOUR_MS) return false;', method(self.known, 'static boolean fetchCountry('))
        drop = method(self.trim, 'if (!AutoRun.view().running()) {')
        self.assertIn('countryCache.clear();', drop)
        self.assertIn('taken.keySet().removeIf(id -> id.startsWith(COUNTRY));', drop)
        self.assertEqual(self.trim.count('countryCache.clear()'), 1)
        self.assertIn('String mark = COUNTRY + country;', self.known)

    def test_measured_speeds_stay_when_the_person_leaves_the_app(self):
        # The page Countries tests the servers again only after TEST_AGAIN_MS.
        self.assertIn('now - tested < TEST_AGAIN_MS', self.known)
        self.assertIn('speeds.clear();', method(self.trim, 'if (severe) {'))
        self.assertEqual(self.trim.count('speeds.clear()'), 1)

    def test_a_cache_that_goes_away_in_between_does_not_end_the_app(self):
        # trimMemory() runs on the main thread while other threads read. A second look at a field may find nothing.
        self.assertIn('seeds = null;', self.trim)
        self.assertNotIn('seeds.open()', self.known)
        seeds = method(self.known, 'static Seeds seeds(Context context)')
        self.assertIn('Seeds now = seeds;', seeds)
        self.assertIn('return now;', seeds)
        strangers = method(self.known, 'static List<OpenNodes.Node> strangers()')
        for field in ('list', 'seeds', 'reserve'):
            self.assertEqual(len(re.findall(r'(?<![\w.])' + field + r'\b', strangers)), 1, field)


class SharingTests(unittest.TestCase):
    def test_a_television_does_not_wait_longer_because_the_phone_is_dark(self):
        plan = method(read('src/TunnelService.java'), '@Override public void schedule(Runnable task, long delay)')
        self.assertIn('boolean awake = screenOn || sharing();', plan)
        self.assertIn('PowerBudget.openRetryDelayMs(awake, asleepRetries)', plan)
        self.assertIn('if (!awake) asleepRetries', plan)


class PackagedFilesTests(unittest.TestCase):
    """The core refuses a whole request when one of its lists is too long, and the app a file that is too large."""

    def test_lists_of_the_package_fit_the_core(self):
        policy, lists = read('engine/policy.go'), read('engine/lists.go')
        self.assertLessEqual(len(sensitive.past_strangers()), number(r'len\(r\.Spared\) <= (\d+)', policy))
        sources = json.loads((ROOT / 'proxy_workbench/unblock/public_sources.json').read_text(encoding='utf-8'))['sources']
        # The list of the project itself stands before them.
        self.assertLess(len([row for row in sources if row.get('format') != 'clash']), number(r'maxLists\s+= (\d+)', lists))
        for row in sources:
            self.assertLessEqual(1 + len(row.get('mirrors', ())), number(r'len\(list\) > (\d+)', lists), row['id'])

    def test_files_of_the_package_fit_the_app(self):
        limit = number(r'MAX_BYTES = (\d+) << 20', read('src/servers/OpenNodes.java')) << 20
        for name in ('unblock/public_sources.json', 'unblock/whitelist_data.json', 'data/service_sets.json', 'unblock/seed_servers.json'):
            self.assertLess((ROOT / 'proxy_workbench' / name).stat().st_size, limit, name)


if __name__ == '__main__':
    unittest.main()
