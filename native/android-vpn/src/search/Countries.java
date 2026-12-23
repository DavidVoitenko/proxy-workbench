// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.text.Collator;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Spellings;
import org.proxyworkbench.vpn.state.Trouble;

/** Countries of all servers in the lists, those with a checked server first. No Android here, Model feeds it. */
public final class Countries {
    public enum Speed {
        FAST, NORMAL, SLOW, UNKNOWN;

        public static Speed of(int ms) { return ms <= 0 ? UNKNOWN : ms < 300 ? FAST : ms < 800 ? NORMAL : SLOW; }

        /** One word in the language of the app. Empty while nobody has measured. */
        public String word() { return this == UNKNOWN ? "" : Lang.t("speed_" + name().toLowerCase(Locale.ROOT)); }
    }

    /** One line of the page Countries. */
    public static final class Country {
        public final String code;      // two capital letters
        public final String flag;      // the flag as text
        public final int servers;      // of the person, or seen in this country by a check. 0: nobody has checked one there
        public final int claimed;      // how many servers of the lists say they stand there
        public final boolean own;      // some of them belong to the person
        public final int ms;           // of the fastest one, 0 while nobody has measured
        public final boolean chosen;   // the person wants only this country

        public Country(String code, int servers, int claimed, boolean own, int ms, boolean chosen) {
            this.claimed = claimed;
            this.code = code;
            this.flag = Flag.draw(code);
            this.servers = servers;
            this.own = own;
            this.ms = ms;
            this.chosen = chosen;
        }

        public Speed speed() { return Speed.of(ms); }

        public boolean checked() { return servers > 0; }

        /** In the language of the app. */
        public String name() { return Countries.name(code); }
    }

    public static final class Server {
        public final String code;      // or null when nobody knows the country
        public final boolean own;
        final int ms;           // or 0

        public Server(String code, boolean own, int ms) {
            this.code = code;
            this.own = own;
            this.ms = ms;
        }
    }

    /** What the page of one country shows. */
    public enum Stage {
        REST,       // nothing was looked for here, the person has stopped it, or `trouble` has
        READING,    // the lists are on their way
        TESTING,    // servers are being asked, `done` of `total`
        OPENING,    // one has shown this country, and a page is being opened through it
        HERE,       // sites see this country
        VAIN        // nobody has answered here
    }

    public static final class Place {
        public final Stage stage;
        public final int done, total;
        public final int asked;                    // in the last searches here, all in vain
        public final boolean keeps;                // another connection works meanwhile
        public final boolean hidden;               // sites see the server and not this phone
        public final boolean vain;                 // HERE, and no other server was found
        public final String using;                 // the key of the server in use, or null
        public final List<Finds.Found> servers;    // that have shown this country, in the order to try them
        public final List<Country> near;           // checked countries near by, for VAIN
        public final Trouble.Reason trouble;       // REST: the search has ended for a reason that says nothing about the country, or null
        public final Trouble.Help help;            // the button for that, or null
        public final boolean widened;              // nobody who names this country works, and servers that name none are asked now
        public final int[] extra;                  // done and total of the look for more servers beside the connection, or null
        public final boolean more;                 // such a look can begin

        public Place(Stage stage, int done, int total, int asked, boolean keeps, boolean hidden, boolean vain, String using, List<Finds.Found> servers, List<Country> near,
              Trouble.Reason trouble, Trouble.Help help, boolean widened, int[] extra, boolean more) {
            this.widened = widened;
            this.extra = extra;
            this.more = more;
            this.trouble = trouble;
            this.help = help;
            this.stage = stage;
            this.done = done;
            this.total = total;
            this.asked = asked;
            this.keeps = keeps;
            this.hidden = hidden;
            this.vain = vain;
            this.using = using;
            this.servers = servers;
            this.near = near;
        }
    }

    /** `looks`: a search for this very country is under way. `ended`: why the last one here has found nothing, or null. */
    public static Stage stage(boolean looks, boolean reading, Moment.Step step, boolean there, Trouble.Reason ended) {
        if (looks) return reading ? Stage.READING : step == Moment.Step.SITES ? Stage.OPENING : Stage.TESTING;
        return there ? Stage.HERE : ended == Trouble.Reason.COUNTRY_SILENT ? Stage.VAIN : Stage.REST;
    }

    /** The country that sites see now, or were seen to see through this server. The title of a stranger's server counts for nothing. */
    public static String seen(Moment.Now now, Finds.Found known) {
        if (now.state != Moment.State.CONNECTED || now.serverless) return null;
        if (now.exit != null && now.exit.country != null) return now.exit.country;
        return known != null ? known.country : now.others ? null : now.country;
    }

    /** What a person can do about it besides another search, which has a button of its own. */
    public static Trouble.Help help(List<Trouble.Help> all) {
        for (Trouble.Help help : all) if (help != Trouble.Help.RETRY && help != Trouble.Help.OWN_SERVER) return help;
        return null;
    }

    private Countries() { }

    private static Locale words() { return Locale.forLanguageTag(Lang.t("language_code")); }

    public static String name(String code) {
        String name = new Locale("", code).getDisplayCountry(words());
        return name.isEmpty() ? code : name;
    }

    /** How the page Countries is sorted. The person's own servers always come first. */
    public enum Order {
        SPEED,      // the checked ones by speed, then all others by name
        NAME,
        MANY,       // most servers first
        REGION      // by part of the world, inside it as with SPEED
    }

    /** Parts of the world in the order of the page. A country that none of them names stands in the last one. */
    public enum Region {
        EUROPE("AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SK SM UA VA XK"),
        ASIA("AE AF AM AZ BD BH BN BT CN GE HK ID IL IN IQ IR JO JP KG KH KP KR KW KZ LA LB LK MM MN MO MV MY NP OM PH PK PS QA SA SG SY TH TJ TL TM TR TW UZ VN YE"),
        AMERICA("AG AI AR AW BB BL BM BO BR BS BZ CA CL CO CR CU CW DM DO EC FK GD GF GL GP GT GY HN HT JM KN KY LC MF MQ MS MX NI PA PE PM PR PY SR SV SX TC TT US UY VC VE VG VI"),
        OCEANIA("AS AU CK FJ FM GU KI MH MP NC NF NR NU NZ PF PG PW SB TK TO TV VU WF WS"),
        AFRICA("");

        private final String codes;
        Region(String codes) { this.codes = codes; }

        public static Region of(String code) {
            for (Region region : values()) if (region.codes.contains(code)) return region;
            return AFRICA;
        }
    }

    public static List<Country> list(List<Server> servers, String chosen) { return list(servers, Collections.emptyMap(), chosen); }

    public static List<Country> list(List<Server> servers, Map<String, Integer> claimed, String chosen) { return list(servers, claimed, chosen, Order.SPEED); }

    /**
     * Countries with a server of the person first, then the checked ones by speed, then all others by name. `claimed`: how
     * many servers of the lists name the country. `chosen` can be null.
     */
    public static List<Country> list(List<Server> servers, Map<String, Integer> claimed, String chosen, Order sorted) {
        Map<String, Country> rows = new TreeMap<>();
        for (Map.Entry<String, Integer> row : claimed.entrySet())
            if (row.getValue() > 0) rows.put(row.getKey(), new Country(row.getKey(), 0, row.getValue(), false, 0, row.getKey().equals(chosen)));
        for (Server server : servers) if (server.code != null) {
            Country old = rows.get(server.code);
            int ms = old == null || old.ms == 0 ? server.ms : server.ms == 0 ? old.ms : Math.min(old.ms, server.ms);
            rows.put(server.code, new Country(server.code, old == null ? 1 : old.servers + 1, claimed.getOrDefault(server.code, 0), server.own || old != null && old.own, ms,
                server.code.equals(chosen)));
        }
        List<Country> list = new ArrayList<>(rows.values());
        Collator names = Collator.getInstance(words());
        Map<String, java.text.CollationKey> order = new TreeMap<>();
        for (Country row : list) order.put(row.code, names.getCollationKey(row.name()));
        Comparator<Country> own = Comparator.comparing(row -> !row.own), name = Comparator.comparing(row -> order.get(row.code)),
            speed = Comparator.comparing((Country row) -> !row.checked()).thenComparing(Country::speed).thenComparing(name);
        list.sort(own.thenComparing(sorted == Order.NAME ? name : sorted == Order.MANY ? Comparator.comparingInt((Country row) -> -Math.max(row.claimed, row.servers)).thenComparing(name)
            : sorted == Order.REGION ? Comparator.comparing((Country row) -> Region.of(row.code)).thenComparing(speed) : speed));
        return Collections.unmodifiableList(list);
    }

    // ---- The search field ----

    private static final java.util.regex.Pattern MARKS = java.util.regex.Pattern.compile("\\p{M}+"), REST = java.util.regex.Pattern.compile("[^\\p{L}\\p{N}]+");
    private static final Map<String, String[]> SPELLED = new java.util.concurrent.ConcurrentHashMap<>();

    private static String simple(String text) {
        String bare = MARKS.matcher(java.text.Normalizer.normalize(text, java.text.Normalizer.Form.NFD)).replaceAll("");
        return REST.matcher(bare.toLowerCase(Locale.ROOT)).replaceAll(" ").trim();
    }

    /** The name in the language of the app and the English one, as simple() writes them, and behind them the everyday ones. */
    private static String[] spelled(String code) {
        return SPELLED.computeIfAbsent(Lang.t("language_code") + code, key -> {
            List<String> names = new ArrayList<>();
            names.add(simple(name(code)));
            names.add(simple(new Locale("", code).getDisplayCountry(Locale.ENGLISH)));
            for (String name : Spellings.of(code).split(",")) if (!name.isEmpty()) names.add(simple(name));
            return names.toArray(new String[0]);
        });
    }

    /** By the name in the language of the app, by the English one, by the code, and by a city or a short name such as "UK". */
    public static boolean matches(String code, String query) {
        String wanted = simple(query);
        if (wanted.isEmpty()) return true;
        if (code.toLowerCase(Locale.ROOT).startsWith(wanted)) return true;
        for (String name : spelled(code))
            if ((" " + name).contains(wanted.length() < 3 ? " " + wanted : wanted)) return true;
        return wanted.length() > 1 && code.equals(Flag.code(wanted));
    }

    /** A country that exists and has no server in any list, so the page can say that, or null. */
    public static String known(String query) {
        String wanted = simple(query), found = null;
        if (wanted.length() < 3) return null;
        for (String code : Locale.getISOCountries()) if (spelled(code)[0].startsWith(wanted) || spelled(code)[1].startsWith(wanted)) {
            if (found != null) return null;
            found = code;
        }
        return found;
    }

    /** Servers that say nothing about their country. */
    public static int elsewhere(List<Server> servers) {
        int count = 0;
        for (Server server : servers) if (server.code == null) count++;
        return count;
    }
}
