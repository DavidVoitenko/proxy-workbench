// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;

/** The button in the quick settings is lit only after a page has opened, and it never starts what has to be asked first. */
public final class TileTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    public static void main(String[] args) throws Exception {
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            for (Health.State state : Health.State.values()) for (boolean on : new boolean[]{false, true}) for (boolean failed : new boolean[]{false, true}) {
                TileFace face = TileFace.of(state, on, failed, null);
                expect(face.lit == (on && (state == Health.State.CONNECTED || state == Health.State.BYPASS)) && face.on == on);
                expect(!face.text.isEmpty() && !face.text.contains("_") && face.text.length() <= 26); // the second line is short
                // A tap ends whatever runs, and nothing else can come of it.
                if (on) for (int bits = 0; bits < 8; bits++) same(face.tap((bits & 1) > 0, (bits & 2) > 0, (bits & 4) > 0), "STOP");
                else for (int bits = 0; bits < 8; bits++) same(face.tap((bits & 1) > 0, (bits & 2) > 0, (bits & 4) > 0), bits == 7 ? "START" : "OPEN");
            }
        }
        Texts.use("ru");
        same(TileFace.of(Health.State.OFF, false, false, null).text, "Выключено");
        same(TileFace.of(Health.State.STOPPED, false, false, null).text, "Выключено");
        same(TileFace.of(Health.State.OFF, false, true, null).text, "Не удалось");
        for (Health.State state : new Health.State[]{Health.State.OFF, Health.State.STARTING, Health.State.SEARCHING}) same(TileFace.of(state, true, false, "Нидерланды").text, "Ищем сервер…");
        same(TileFace.of(Health.State.CONNECTED, true, false, null).text, "Подключено"); // nobody has seen the country yet
        same(TileFace.of(Health.State.CONNECTED, true, true, "Нидерланды").text, "Нидерланды");
        same(TileFace.of(Health.State.BYPASS, true, false, "Нидерланды").text, "Без сервера");
        same(TileFace.of(Health.State.NO_NETWORK, true, false, null).text, "Нет сети");
        for (Health.State state : new Health.State[]{Health.State.NO_KEY, Health.State.NO_INTERNET, Health.State.ALLOWED_ONLY, Health.State.BYPASS_FAILS, Health.State.UNCLEAR})
            same(TileFace.of(state, true, false, "Нидерланды").text, "Не удалось");
        // The page of the app says "finding" while a lost server is being replaced, and the button says the same.
        for (Health.State state : Health.State.values()) {
            boolean answers = state == Health.State.CONNECTED || state == Health.State.BYPASS;
            same(TileFace.during(true, true, state), answers || state == Health.State.NO_NETWORK ? state : "SEARCHING");
            same(TileFace.during(false, true, state), TileFace.during(true, true, state)); // between two searches
            same(TileFace.during(true, false, state), "SEARCHING"); // nothing has opened in this search
            same(TileFace.during(false, false, state), state);
        }
        for (Recovery.Phase phase : Recovery.Phase.values()) expect((TileFace.pool(phase) == Health.State.CONNECTED) == (phase == Recovery.Phase.WORKS));
        same(TileFace.pool(null), "STARTING");
        System.out.println("Quick settings button OK");
    }
}
