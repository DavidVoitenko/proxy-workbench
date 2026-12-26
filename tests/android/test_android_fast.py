# SPDX-License-Identifier: GPL-3.0-only
"""Static and offline invariants for battery, data, memory, startup, drawing, lists, and APK size."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native' / 'android-vpn'
SRC = PHONE / 'src'
ENGINE = PHONE / 'engine'


class BuildAndEngine(unittest.TestCase):
    def test_build_tags_and_zip_compression(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        tags_line = next(line for line in build.splitlines() if line.strip().startswith('tags='))
        self.assertIn('with_low_memory', tags_line)
        self.assertIn('no_fake_tcp', tags_line)
        self.assertIn('compresslevel=9', build)

    def test_go_runtime_limits_and_screen_signals(self):
        main_go = (ENGINE / 'main.go').read_text(encoding='utf-8')
        self.assertIn('configureRuntime()', main_go)
        self.assertIn('debug.SetGCPercent', main_go)
        self.assertIn('debug.SetMemoryLimit', main_go)
        self.assertIn("case b[0] == 'z':", main_go)
        self.assertIn("case b[0] == 'Z':", main_go)


class BackgroundAndConcurrency(unittest.TestCase):
    def test_tunnel_service_screen_sleep_rotate_beside_and_notify_dedup(self):
        svc = (SRC / 'TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('ACTION_SCREEN_OFF', svc)
        self.assertIn('ACTION_SCREEN_ON', svc)
        self.assertIn('session.screen(', svc)
        self.assertIn('AutoRun.screenOn()', svc)
        self.assertIn('Rotate.nextTickDelayMs(rem, changed != null)', svc)
        self.assertIn('if (due && !screenOn)', svc)
        self.assertIn('BESIDE_CHECK_MS = 15_000L', svc)
        check = svc[svc.index('private void checkBesideNow()'):svc.index('private void pauseBeside()')]
        worker_part = check[check.index('new Thread(() -> {'):check.index('main.post(() -> {')]
        main_part = check[check.index('main.post(() -> {'):]
        self.assertRegex(worker_part, r'List<String> addresses = Beside\.localAddresses\(\);\s+boolean ok = Beside\.stillAvailable\(shared\.host, addresses\)')  # the worker is busy with the session
        self.assertNotIn('Beside.localAddresses()', main_part)
        self.assertIn('lastNotification', svc)

    def test_autorun_stops_peek_polling_while_asleep_and_caps_metered_portion(self):
        run = (SRC / 'search' / 'AutoRun.java').read_text(encoding='utf-8')
        peek = run[run.index('private void peek()'):run.index('private void peeked(')]
        self.assertIn('if (!interactive && now - awake > ASLEEP_MS) return;', peek)
        self.assertIn('public static void screenOn()', run)
        portion = run[run.index('private void portion('):run.index('private void download(')]
        self.assertIn('ReserveKeeper.metered(context) ? SMALL : Known.PORTION', portion)
        self.assertNotIn('Known.PORTION, node ->', portion)

    def test_core_session_and_look_pass_light_flag(self):
        core = (SRC / 'session' / 'CoreSession.java').read_text(encoding='utf-8')
        self.assertIn('public synchronized void screen(boolean awake)', core)
        self.assertIn('public static boolean light(Context context)', core)
        self.assertIn('isLowRamDevice()', core)
        self.assertIn('availableProcessors() <= 4', core)
        self.assertIn('base.put("Light", true)', core)
        look = (SRC / 'check' / 'Look.java').read_text(encoding='utf-8')
        proxies = look[look.index('public static Look proxies('):look.index('public static String country(')]
        self.assertIn('CoreSession.light(context)', proxies)
        self.assertIn('task.put("Light", true)', proxies)


class StartupDrawingAndLists(unittest.TestCase):
    def test_startup_backdrop_lazy_and_locales_cached(self):
        parts = (SRC / 'ui' / 'Parts.java').read_text(encoding='utf-8')
        backdrop = parts[parts.index('public static final class Backdrop'):parts.index('private static final class Orb')]
        self.assertIn('if (plain)', backdrop)
        self.assertIn('dirty', backdrop)
        locales = (SRC / 'state' / 'Locales.java').read_text(encoding='utf-8')
        self.assertIn('loadedKey', locales)
        self.assertIn('loadedTexts', locales)

    def test_drawing_overdraw_animations_and_allocations(self):
        main = (SRC / 'MainActivity.java').read_text(encoding='utf-8')
        self.assertIn('getWindow().setBackgroundDrawable(null);', main)
        self.assertIn('TunnelService.syncRotate();', main)

        home = (SRC / 'screens' / 'HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('aurora.setVisibility(View.GONE)', home)
        self.assertIn('aurora.setVisibility(View.VISIBLE)', home)

        parts = (SRC / 'ui' / 'Parts.java').read_text(encoding='utf-8')
        ring = parts[parts.index('public static final class Ring'):parts.index('@Override protected void onDraw(Canvas canvas) {\n            float c = getWidth() / 2f')]
        self.assertIn('onVisibilityAggregated(boolean isVisible)', ring)
        qr = parts[parts.index('static final class QrView'):parts.index('private static class Sized')]
        self.assertIn('settled', qr)

        step = (SRC / 'ui' / 'StepMark.java').read_text(encoding='utf-8')
        self.assertIn('getLocalVisibleRect(', step)

        tile = (SRC / 'ui' / 'TileIcon.java').read_text(encoding='utf-8')
        self.assertNotIn('saveLayer', tile)
        self.assertIn('drawBitmap', tile)

        flags = (SRC / 'ui' / 'Flags.java').read_text(encoding='utf-8')
        self.assertNotIn('c.clipPath(', flags)
        self.assertNotIn('new Paint().hasGlyph(', flags)
        self.assertIn('emoji', flags)

        nav = (SRC / 'ui' / 'Navigation.java').read_text(encoding='utf-8')
        self.assertNotIn('clipPath', nav)

    def test_lists_debounce_chunking_and_lazy_icons(self):
        keys = (SRC / 'screens' / 'keys' / 'KeysScreen.java').read_text(encoding='utf-8')
        self.assertIn('OpenNodes.delayIndex(', keys)
        delay_fn = keys[keys.index('public static Integer delay(String key)'):keys.index('private static List<String> dead(')]
        self.assertNotIn('for (int i = 0;', delay_fn)

        countries = (SRC / 'screens' / 'CountriesScreen.java').read_text(encoding='utf-8')
        self.assertIn('filterTick', countries)
        self.assertIn('postDelayed(filterTick', countries)
        self.assertNotIn('reading || kept>0 ? found.size() : AT_ONCE', countries)

        places = (SRC / 'screens' / 'PlacesScreen.java').read_text(encoding='utf-8')
        self.assertIn('filterTick', places)
        self.assertIn('postDelayed(filterTick', places)

        apps = (SRC / 'screens' / 'settings' / 'AppsScreen.java').read_text(encoding='utf-8')
        load_fn = apps[apps.index('private void load()'):apps.index('@Override public boolean back()')]
        self.assertNotIn('info.loadIcon(manager)', load_fn)
        self.assertIn('filterTick', apps)
        self.assertIn('iconCache', apps)


if __name__ == '__main__':
    unittest.main()
