# SPDX-License-Identifier: GPL-3.0-only
"""Static and offline checks for background preparation, bounded caches, leak fixes, and soak.py."""

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native' / 'android-vpn'
SRC = PHONE / 'src'


def load_soak():
    path = PHONE / 'tests' / 'device' / 'soak.py'
    spec = importlib.util.spec_from_file_location('soak', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WarmupInvariants(unittest.TestCase):
    def test_warm_checks_consent_awake_search_and_protection(self):
        known = (SRC / 'search' / 'Known.java').read_text(encoding='utf-8')
        warm = known[known.index('public static void warm('):known.index('public static void open(')]
        self.assertIn('AutoRun.strangers(context)', warm)
        self.assertIn('AutoRun.view().running()', warm)
        self.assertIn('awake(context)', warm)
        self.assertIn('ReserveKeeper.roaming(context)', warm)
        self.assertIn('CoreSession.eligible(caps, false)', warm)
        self.assertIn('state.hide || Shield.doubled(context)', warm)

        gather = known[known.index('static boolean gather('):known.index('/** For the page Countries:')]
        self.assertIn('if (!AutoRun.strangers(context)) return false;', gather)
        self.assertIn('ReserveKeeper.metered(context)', gather)
        self.assertIn('OpenNodes.MAX_BYTES', gather)

        ready = known[known.index('private static void ready('):known.index('private static void test(')]
        self.assertIn('!AutoRun.strangers(context)', ready)
        self.assertIn('!awake(context)', ready)
        self.assertIn('saved.hide', ready)
        self.assertIn('Shield.doubled(context)', ready)

        # Known.open must not capture MainActivity into background threads.
        open_fn = known[known.index('public static void open('):known.index('private static void startOpen(')]
        self.assertNotIn('new Thread', open_fn)
        self.assertNotIn('MAIN.post', open_fn)
        self.assertIn('app.getApplicationContext()', open_fn)

    def test_reserve_keeper_checks_awake_and_safe_notify(self):
        keeper = (SRC / 'search' / 'ReserveKeeper.java').read_text(encoding='utf-8')
        self.assertIn('PowerManager', keeper)
        self.assertIn('power.isInteractive()', keeper)
        self.assertIn('MAIN.post(ReserveKeeper::notifyChanged)', keeper)
        self.assertNotIn('MAIN.post(listener)', keeper)

    def test_loading_covers_background_check(self):
        known = (SRC / 'search' / 'Known.java').read_text(encoding='utf-8')
        self.assertIn('public static boolean loading() { return loading || test != null || turn != null; }', known)

    def test_warm_triggered_from_main_service_and_consent(self):
        activity = (SRC / 'MainActivity.java').read_text(encoding='utf-8')
        self.assertIn('Known.warm(this, state());', activity)
        service = (SRC / 'TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('Known.warm(TunnelService.this, nodes);', service)
        autorun = (SRC / 'search' / 'AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('Known.armWarm();', autorun)
        self.assertIn('Known.warm(app, app.state());', autorun)


class MainThreadAndCaches(unittest.TestCase):
    def test_bounded_caches_present(self):
        known = (SRC / 'search' / 'Known.java').read_text(encoding='utf-8')
        self.assertIn('MAX_NAMED = 2_048', known)
        self.assertIn('MAX_SPEEDS = 2_048', known)
        self.assertIn('MAX_TAKEN = 128', known)
        self.assertIn('boundedLru(PLACES)', known)

        atlas = (SRC / 'search' / 'Atlas.java').read_text(encoding='utf-8')
        self.assertIn('MAX_CLAIMS = 8_192', atlas)

        flag = (SRC / 'servers' / 'Flag.java').read_text(encoding='utf-8')
        self.assertIn('MAX_LOCALES = 4', flag)

        countries = (SRC / 'search' / 'Countries.java').read_text(encoding='utf-8')
        self.assertIn('MAX_LOCALES = 2, MAX_SPELLED = 600', countries)

        finder = (SRC / 'servers' / 'ProxyFinder.java').read_text(encoding='utf-8')
        self.assertIn('MAX_FOUND = 300', finder)
        self.assertIn('MAX_SILENT = 2_000', finder)
        self.assertIn('MAX_DEAD = 2_000', finder)

        beside = (SRC / 'session' / 'Beside.java').read_text(encoding='utf-8')
        self.assertIn('MAX_ALLOWED = 32', beside)

    def test_main_thread_stores_offloaded(self):
        checkup = (SRC / 'check' / 'Checkup.java').read_text(encoding='utf-8')
        self.assertIn('FILES.execute(() -> memory(appCtx).edit().putString(LAST, saved).apply());', checkup)
        safety = (SRC / 'check' / 'Safety.java').read_text(encoding='utf-8')
        self.assertIn('FILES.execute(() -> memory(app).edit().putString(BAD, joined).apply());', safety)
        where = (SRC / 'search' / 'Where.java').read_text(encoding='utf-8')
        save = where[where.index('private static synchronized void save('):where.index('private static Network trustedIn;')]
        self.assertIn('FILES.execute(() -> {', save)
        self.assertIn('memory(app).edit().putString("learned", saved)', save)
        self.assertIn('putString("hosts", savedHosts)', save)
        self.assertIn('.apply()', save)
        crash = (SRC / 'state' / 'Crash.java').read_text(encoding='utf-8')
        self.assertIn('WeakReference<MainActivity>', crash)
        self.assertIn('"crash-check"', crash)

    def test_model_caches_countries_and_store_caches_state(self):
        model = (SRC / 'state' / 'Model.java').read_text(encoding='utf-8')
        self.assertIn('Known.version()', model)
        self.assertIn('countriesCache', model)
        store = (SRC / 'servers' / 'OpenStore.java').read_text(encoding='utf-8')
        self.assertIn('cachedMtime', store)
        self.assertIn('cachedLength', store)


class LeakFixes(unittest.TestCase):
    def test_static_callbacks_guard_cleared(self):
        main = (SRC / 'MainActivity.java').read_text(encoding='utf-8')
        self.assertIn('if (TunnelService.changed == onChanged) TunnelService.changed = null;', main)
        conn = (SRC / 'screens' / 'ConnectionScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (Checkup.changed == onChanged) Checkup.changed = null;', conn)
        closed = (SRC / 'screens' / 'ClosedNetScreen.java').read_text(encoding='utf-8')
        self.assertGreaterEqual(closed.count('if (ReserveKeeper.changed == listener) ReserveKeeper.changed = null;'), 3)
        upd = (SRC / 'screens' / 'settings' / 'UpdateScreen.java').read_text(encoding='utf-8')
        self.assertGreaterEqual(upd.count('if (AutoUpdate.answer == onAnswer) AutoUpdate.answer = null;'), 3)

    def test_checkup_and_look_do_not_capture_activity(self):
        checkup = (SRC / 'check' / 'Checkup.java').read_text(encoding='utf-8')
        ask_fn = checkup[checkup.index('private static void ask('):checkup.index('private static boolean bare(')]
        self.assertNotIn('MainActivity', ask_fn)
        look = (SRC / 'check' / 'Look.java').read_text(encoding='utf-8')
        self.assertIn('this.context = context.getApplicationContext();', look)

    def test_invite_and_views_clean_up_on_detach(self):
        invite = (SRC / 'state' / 'Invite.java').read_text(encoding='utf-8')
        self.assertIn('public static void cancel(View foot)', invite)
        self.assertIn('addOnAttachStateChangeListener', invite)
        home = (SRC / 'screens' / 'HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('Invite.cancel(foot);', home)
        for rel in ('ui/Parts.java', 'ui/Navigation.java', 'ui/Gauge.java', 'ui/ConnectView.java', 'screens/settings/ShieldScreen.java'):
            text = (SRC / rel).read_text(encoding='utf-8')
            self.assertIn('onDetachedFromWindow', text, rel)
            self.assertIn('.cancel()', text, rel)

    def test_handlers_and_panels_stopped(self):
        for rel in ('screens/CountriesScreen.java', 'screens/PlacesScreen.java', 'screens/EntryScreen.java', 'screens/keys/GiveScreen.java'):
            text = (SRC / rel).read_text(encoding='utf-8')
            self.assertIn('removeCallbacks', text, rel)
        for rel in ('screens/Screen.java', 'screens/SignInScreen.java', 'qr/CodeCamera.java', 'session/CoreSession.java', 'TunnelService.java'):
            text = (SRC / rel).read_text(encoding='utf-8')
            self.assertIn('removeCallbacksAndMessages(null)', text, rel)
        pool = (SRC / 'screens' / 'keys' / 'PoolScreen.java').read_text(encoding='utf-8')
        self.assertGreaterEqual(pool.count('checks.stop()'), 3)
        expert = (SRC / 'screens' / 'settings' / 'ExpertScreen.java').read_text(encoding='utf-8')
        self.assertGreaterEqual(expert.count('mobile.stop()'), 3)


class SoakHelpers(unittest.TestCase):
    def test_parse_meminfo_android_summary(self):
        soak = load_soak()
        sample = """
 App Summary
                       Pss(KB)                        Rss(KB)
                        ------                         ------
           Java Heap:    12340                          22000
         Native Heap:     8450                          15000
                Code:    10000                          20000
           TOTAL PSS:    35120            TOTAL RSS:    60000

 Objects
               Views:       42         ViewRootImpl:        1
         AppContexts:        2           Activities:        1
        """
        parsed = soak.parse_meminfo(sample)
        self.assertEqual(parsed, {
            'java_heap_kb': 12340,
            'native_heap_kb': 8450,
            'total_pss_kb': 35120,
            'views': 42,
            'activities': 1,
        })

    def test_judge_passes_flat_and_fails_leaks(self):
        soak = load_soak()
        flat = [
            {'java_heap_kb': 10000 + (i % 3) * 150, 'native_heap_kb': 8000 + (i % 2) * 100, 'views': 40, 'activities': 1}
            for i in range(12)
        ]
        ok, reasons = soak.judge(flat)
        self.assertTrue(ok, reasons)

        act_leak = [
            {'java_heap_kb': 10000, 'native_heap_kb': 8000, 'views': 40, 'activities': 1 if i < 6 else 3}
            for i in range(12)
        ]
        ok, reasons = soak.judge(act_leak)
        self.assertFalse(ok)
        self.assertTrue(any('activities' in r for r in reasons), reasons)

        view_leak = [
            {'java_heap_kb': 10000, 'native_heap_kb': 8000, 'views': 40 + i * 5, 'activities': 1}
            for i in range(12)
        ]
        ok, reasons = soak.judge(view_leak)
        self.assertFalse(ok)
        self.assertTrue(any('views' in r for r in reasons), reasons)

        java_leak = [
            {'java_heap_kb': 10000 + i * 600, 'native_heap_kb': 8000, 'views': 40, 'activities': 1}
            for i in range(12)
        ]
        ok, reasons = soak.judge(java_leak)
        self.assertFalse(ok)
        self.assertTrue(any('Java heap' in r for r in reasons), reasons)

        native_leak = [
            {'java_heap_kb': 10000, 'native_heap_kb': 8000 + i * 450, 'views': 40, 'activities': 1}
            for i in range(12)
        ]
        ok, reasons = soak.judge(native_leak)
        self.assertFalse(ok)
        self.assertTrue(any('Native heap' in r for r in reasons), reasons)


class EraseLocks(unittest.TestCase):
    def test_an_erase_never_waits_for_a_load(self):
        known = (ROOT / 'native/android-vpn/src/search/Known.java').read_text(encoding='utf-8')
        self.assertNotIn('synchronized (Known.class)', known)
        cleared = known[known.index('public static void cleared('):known.index('public static boolean loading()')]
        self.assertIn('synchronized (CACHES)', cleared)
        move = known[known.index('public static void applyMove('):known.index('public static void pardon(')]
        self.assertLess(move.index('synchronized (OpenStore.class)'), move.index('synchronized (FILES)'))
        load = known[known.index('static synchronized OpenNodes load('):known.index('public static void preload(')]
        self.assertIn('return mine;', load)

    def test_a_list_is_called_present_only_when_it_was_kept(self):
        known = (ROOT / 'native/android-vpn/src/search/Known.java').read_text(encoding='utf-8')
        renew = known[known.index('static OpenNodes renew('):].split('\n    }\n', 1)[0]
        self.assertNotIn('edit.apply();', renew)
        self.assertLess(renew.index('keep(context, '), renew.index('tags.get(id).apply();'))


if __name__ == '__main__':
    unittest.main()
