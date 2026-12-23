// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import org.proxyworkbench.vpn.qr.Qr;
import org.proxyworkbench.vpn.update.Updates;

/** What the picture of a result tells others, and what never gets into it. */
public final class CardTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static void first(ResultCard card, boolean shown, String wanted) {
        String[] lines = card.text(shown).split("\n");
        expect(lines.length == 3 && lines[0].replace('\u00A0', ' ').equals(wanted), "Not \"" + wanted + "\": " + card.text(shown));
        expect(lines[2].equals(Updates.PROJECT), "The link of the project ends the text");
    }

    public static void main(String[] args) throws Exception {
        expect(ResultCard.PROJECT.equals(Updates.PROJECT), "One address of the project");
        expect(Qr.draw(ResultCard.PROJECT).length == 33, "The picture has room for 33 modules");
        expect(ResultCard.fresh(1_000, 500_000) && !ResultCard.fresh(1_000, 700_000), "Yesterday is not \"right now\"");
        Texts.use("en");
        ResultCard whole = ResultCard.line(142.3, .8f, 84, "JP", true, true, true);
        first(whole, true, "My VPN right now: 142 Mbit/s · Japan · clean address · no leaks · free");
        first(whole, false, "My VPN right now: 142 Mbit/s · clean address · no leaks · free · 84 ms");
        expect(whole.facts(true).size() == 4 && whole.facts(true).get(0).sign.isEmpty(), "The country has its flag");
        first(ResultCard.line(4.25, .3f, 0, "nowhere", false, false, false), true, "My VPN right now: 4.3 Mbit/s");
        expect(ResultCard.line(9, .4f, 9, null, false, false, false).countries.isEmpty(), "No country without a name");
        first(ResultCard.proxies(50, 5_900, Arrays.asList("DE", "NL", "DE")), true, "Working proxies found: 50 in 6 s · free");
        first(ResultCard.proxies(3, 131_000, Arrays.asList("DE", "NL", "DE")), true, "Working proxies found: 3 in 3 min · countries: 2 · free");
        first(ResultCard.proxies(3, 0, Arrays.asList("DE", null, null)), true, "Working proxies found: 3 · free"); // one known country of three
        first(ResultCard.proxies(4, 0, Collections.nCopies(4, "FR")), true, "Working proxies found: 4 · France · free");
        Texts.use("ru");
        first(whole, true, "Мой VPN сейчас: 142 Мбит/с · Япония · адрес чистый · утечек нет · бесплатно");
        first(ResultCard.proxies(21, 21_000, Arrays.asList("DE", "NL")), true, "Нашлось рабочих прокси: 21 за 21 с · бесплатно");
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            expect(!whole.unit().isEmpty() && !whole.text(true).contains("%"), "Numbers in " + language);
        }
        System.out.println("Cards OK");
    }
}
