// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Countries of the servers that this phone knows. No Android here, Model feeds it. */
final class Countries {
    enum Speed {
        FAST, NORMAL, SLOW, UNKNOWN;

        static Speed of(int ms) { return ms <= 0 ? UNKNOWN : ms < 300 ? FAST : ms < 800 ? NORMAL : SLOW; }

        /** One word in the language of the app. Empty while nobody has measured. */
        String word() { return this == UNKNOWN ? "" : Lang.t("speed_" + name().toLowerCase(Locale.ROOT)); }
    }

    /** One line of the page Countries. */
    static final class Country {
        final String code;      // two capital letters
        final String flag;      // the flag as text
        final int servers;      // how many are known, at least one
        final boolean own;      // some of them belong to the person
        final int ms;           // of the fastest one, 0 while nobody has measured
        final boolean chosen;   // the person wants only this country

        Country(String code, int servers, boolean own, int ms, boolean chosen) {
            this.code = code;
            this.flag = Flag.draw(code);
            this.servers = servers;
            this.own = own;
            this.ms = ms;
            this.chosen = chosen;
        }

        Speed speed() { return Speed.of(ms); }

        /** In the language of the app. */
        String name() { return Countries.name(code); }
    }

    private Countries() { }

    static String name(String code) {
        Locale words = Locale.forLanguageTag(Lang.t("language_code"));
        String name = new Locale("", code).getDisplayCountry(words);
        return name.isEmpty() ? code : name;
    }

    static List<Country> list() { return Collections.unmodifiableList(new ArrayList<>()); }
}
