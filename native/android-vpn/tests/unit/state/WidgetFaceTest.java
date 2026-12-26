// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import org.proxyworkbench.vpn.session.Health;

/** Pure JVM checks for WidgetFace labels, state flags, and tap guard rules. */
public final class WidgetFaceTest {
    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual)))
            throw new AssertionError("Expected " + expected + ", got " + actual);
    }

    public static void main(String[] args) throws Exception {
        Texts.use("ru");
        WidgetFace off = WidgetFace.of(Health.State.OFF, false, false, null, null, null);
        same(off.kind, WidgetFace.Kind.OFF);
        expect(!off.on && !off.lit, "off is inactive");
        same(off.label, "Выключен");
        same(off.actionKey, "connect");

        WidgetFace failed = WidgetFace.of(Health.State.OFF, false, true, null, "de", null);
        same(failed.kind, WidgetFace.Kind.FAILED);
        expect(!failed.on && !failed.lit, "failed off is inactive");
        same(failed.countryCode, "DE");

        WidgetFace paused = WidgetFace.of(Health.State.OFF, false, false, null, "de", "14:35");
        same(paused.kind, WidgetFace.Kind.PAUSED);
        expect(!paused.on && !paused.lit, "paused is inactive");
        same(paused.label, "Пауза до 14:35");
        same(paused.actionKey, "quick_resume_now");
        same(paused.countryCode, "DE");

        WidgetFace conn = WidgetFace.of(Health.State.CONNECTED, true, false, "Германия", "DE", null);
        same(conn.kind, WidgetFace.Kind.CONNECTED);
        expect(conn.on && conn.lit, "connected is lit");
        same(conn.label, "Подключено · Германия");
        same(conn.actionKey, "disconnect");
        same(conn.countryCode, "DE");

        WidgetFace connNoCountry = WidgetFace.of(Health.State.CONNECTED, true, false, null, "bad", null);
        same(connNoCountry.label, "Подключено");
        same(connNoCountry.countryCode, null);

        WidgetFace bypass = WidgetFace.of(Health.State.BYPASS, true, false, "Германия", "DE", null);
        same(bypass.kind, WidgetFace.Kind.CONNECTED);
        expect(bypass.on && bypass.lit, "bypass is lit");
        same(bypass.countryCode, null);

        for (Health.State s : new Health.State[]{Health.State.OFF, Health.State.STARTING, Health.State.SEARCHING}) {
            WidgetFace search = WidgetFace.of(s, true, false, "Германия", "DE", null);
            same(search.kind, WidgetFace.Kind.SEARCHING);
            expect(search.on && !search.lit, "searching is on but not lit");
            same(search.label, "Ищем сервер");
        }

        WidgetFace noNet = WidgetFace.of(Health.State.NO_NETWORK, true, false, null, null, null);
        same(noNet.kind, WidgetFace.Kind.FAILED);
        expect(noNet.on && !noNet.lit, "no network is on but not lit");
        same(noNet.label, "Нет сети");

        // All 8 combinations of (asked, permitted, saved)
        for (int bits = 0; bits < 8; bits++) {
            boolean asked = (bits & 1) != 0;
            boolean permitted = (bits & 2) != 0;
            boolean saved = (bits & 4) != 0;
            same(conn.tap(asked, permitted, saved), WidgetFace.Tap.STOP);
            same(off.tap(asked, permitted, saved), bits == 7 ? WidgetFace.Tap.START : WidgetFace.Tap.OPEN);
            same(paused.tap(asked, permitted, saved), bits == 7 ? WidgetFace.Tap.RESUME : WidgetFace.Tap.OPEN);
            same(conn.shortcut(asked, permitted, saved), WidgetFace.Tap.OPEN);
            same(noNet.shortcut(asked, permitted, saved), WidgetFace.Tap.OPEN);
            same(off.shortcut(asked, permitted, saved), bits == 7 ? WidgetFace.Tap.START : WidgetFace.Tap.OPEN);
            same(paused.shortcut(asked, permitted, saved), bits == 7 ? WidgetFace.Tap.RESUME : WidgetFace.Tap.OPEN);
        }

        Texts.use("en");
        same(WidgetFace.of(Health.State.OFF, false, false, null, null, null).label, "Off");
        same(WidgetFace.of(Health.State.OFF, false, false, null, null, "14:35").label, "Paused until 14:35");
        same(WidgetFace.of(Health.State.CONNECTED, true, false, "Germany", "DE", null).label, "Connected · Germany");
        same(WidgetFace.of(Health.State.SEARCHING, true, false, null, null, null).label, "Finding a server");

        System.out.println("WidgetFace OK");
    }
}
