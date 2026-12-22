// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.text.Collator;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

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

    static final class Server {
        final String code;      // or null when nobody knows the country
        final boolean own;
        final int ms;           // or 0

        Server(String code, boolean own, int ms) {
            this.code = code;
            this.own = own;
            this.ms = ms;
        }
    }

    private Countries() { }

    private static Locale words() { return Locale.forLanguageTag(Lang.t("language_code")); }

    static String name(String code) {
        String name = new Locale("", code).getDisplayCountry(words());
        return name.isEmpty() ? code : name;
    }

    /** Countries with a server of the person first, then the fast ones, then by name. `chosen` can be null. */
    static List<Country> list(List<Server> servers, String chosen) {
        Map<String, Country> rows = new TreeMap<>();
        for (Server server : servers) if (server.code != null) {
            Country old = rows.get(server.code);
            int ms = old == null || old.ms == 0 ? server.ms : server.ms == 0 ? old.ms : Math.min(old.ms, server.ms);
            rows.put(server.code, new Country(server.code, old == null ? 1 : old.servers + 1, server.own || old != null && old.own, ms,
                server.code.equals(chosen)));
        }
        List<Country> list = new ArrayList<>(rows.values());
        Collator names = Collator.getInstance(words());
        list.sort(Comparator.comparing((Country row) -> !row.own).thenComparing(Country::speed).thenComparing(Country::name, names));
        return Collections.unmodifiableList(list);
    }

    /** Servers that say nothing about their country. */
    static int elsewhere(List<Server> servers) {
        int count = 0;
        for (Server server : servers) if (server.code == null) count++;
        return count;
    }
}
