// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.text.CollationKey;
import java.text.Collator;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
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

    private static final int MAX_LOCALES = 2, MAX_SPELLED = 600;
    private static final Map<String, Map<String, String>> NAMES = new LinkedHashMap<String, Map<String, String>>(4, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Map<String, String>> eldest) { return size() > MAX_LOCALES; }
    };
    private static final Map<String, Map<String, CollationKey>> KEYS = new LinkedHashMap<String, Map<String, CollationKey>>(4, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Map<String, CollationKey>> eldest) { return size() > MAX_LOCALES; }
    };

    private static Locale words() { return Locale.forLanguageTag(Lang.t("language_code")); }

    public static String name(String code) {
        String lang = Lang.t("language_code");
        synchronized (NAMES) {
            Map<String, String> table = NAMES.computeIfAbsent(lang, k -> new HashMap<>());
            String cached = table.get(code);
            if (cached != null) return cached;
            String name = new Locale("", code).getDisplayCountry(Locale.forLanguageTag(lang));
            String out = name.isEmpty() ? code : name;
            if (table.size() < MAX_SPELLED) table.put(code, out);
            return out;
        }
    }

    private static CollationKey collationKey(String lang, String code, Collator collator) {
        synchronized (KEYS) {
            Map<String, CollationKey> table = KEYS.computeIfAbsent(lang, k -> new HashMap<>());
            CollationKey cached = table.get(code);
            if (cached != null) return cached;
            CollationKey key = collator.getCollationKey(name(code));
            if (table.size() < MAX_SPELLED) table.put(code, key);
            return key;
        }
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
        private static final Map<String, Region> BY_CODE = new HashMap<>();
        static {
            for (Region region : values()) {
                if (region.codes.isEmpty()) continue;
                for (String code : region.codes.split(" ")) BY_CODE.put(code, region);
            }
        }
        Region(String codes) { this.codes = codes; }

        public static Region of(String code) {
            Region found = BY_CODE.get(code);
            return found != null ? found : AFRICA;
        }
    }

    public static List<Country> list(List<Server> servers, String chosen) { return list(servers, Collections.emptyMap(), chosen); }

    public static List<Country> list(List<Server> servers, Map<String, Integer> claimed, String chosen) { return list(servers, claimed, chosen, Order.SPEED); }

    private static final class Count {
        int servers, claimed, ms;
        boolean own;
    }

    /**
     * Countries with a server of the person first, then the checked ones by speed, then all others by name. `claimed`: how
     * many servers of the lists name the country. `chosen` can be null.
     */
    public static List<Country> list(List<Server> servers, Map<String, Integer> claimed, String chosen, Order sorted) {
        Map<String, Count> acc = new HashMap<>(claimed.size() + servers.size());
        for (Map.Entry<String, Integer> row : claimed.entrySet()) {
            if (row.getValue() > 0) {
                Count c = new Count();
                c.claimed = row.getValue();
                acc.put(row.getKey(), c);
            }
        }
        for (Server server : servers) if (server.code != null) {
            Count c = acc.get(server.code);
            if (c == null) {
                c = new Count();
                Integer claim = claimed.get(server.code);
                c.claimed = claim == null ? 0 : claim;
                acc.put(server.code, c);
            }
            c.servers++;
            if (server.own) c.own = true;
            if (server.ms > 0 && (c.ms == 0 || server.ms < c.ms)) c.ms = server.ms;
        }
        List<Country> list = new ArrayList<>(acc.size());
        for (Map.Entry<String, Count> entry : acc.entrySet()) {
            String code = entry.getKey();
            Count c = entry.getValue();
            list.add(new Country(code, c.servers, c.claimed, c.own, c.ms, code.equals(chosen)));
        }
        String lang = Lang.t("language_code");
        Collator names = Collator.getInstance(Locale.forLanguageTag(lang));
        Map<String, CollationKey> order = new HashMap<>(list.size());
        for (Country row : list) order.put(row.code, collationKey(lang, row.code, names));
        Comparator<Country> own = Comparator.comparing(row -> !row.own), name = Comparator.comparing(row -> order.get(row.code)),
            speed = Comparator.comparing((Country row) -> !row.checked()).thenComparing(Country::speed).thenComparing(name);
        list.sort(own.thenComparing(sorted == Order.NAME ? name : sorted == Order.MANY ? Comparator.comparingInt((Country row) -> -Math.max(row.claimed, row.servers)).thenComparing(name)
            : sorted == Order.REGION ? Comparator.comparing((Country row) -> Region.of(row.code)).thenComparing(speed) : speed));
        return Collections.unmodifiableList(list);
    }

    // ---- The search field ----

    private static final java.util.regex.Pattern MARKS = java.util.regex.Pattern.compile("\\p{M}+"), REST = java.util.regex.Pattern.compile("[^\\p{L}\\p{N}]+");
    private static String spelledLang = "";
    private static final Map<String, String[]> SPELLED = new LinkedHashMap<String, String[]>(256, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, String[]> eldest) { return size() > MAX_SPELLED; }
    };

    private static String simple(String text) {
        int len = text.length();
        boolean asciiPlain = true;
        boolean hasUpper = false;
        boolean lastSpace = true;
        boolean needsTrim = false;
        for (int i = 0; i < len; i++) {
            char c = text.charAt(i);
            if (c >= 'a' && c <= 'z' || c >= '0' && c <= '9') {
                lastSpace = false;
            } else if (c >= 'A' && c <= 'Z') {
                hasUpper = true;
                lastSpace = false;
            } else if (c == ' ') {
                if (lastSpace) needsTrim = true;
                lastSpace = true;
            } else {
                asciiPlain = false;
                break;
            }
        }
        if (asciiPlain) {
            if (!hasUpper && !needsTrim && !lastSpace) return text;
            StringBuilder sb = new StringBuilder(len);
            boolean space = true;
            for (int i = 0; i < len; i++) {
                char c = text.charAt(i);
                if (c >= 'A' && c <= 'Z') {
                    sb.append((char) (c + 32));
                    space = false;
                } else if (c >= 'a' && c <= 'z' || c >= '0' && c <= '9') {
                    sb.append(c);
                    space = false;
                } else if (!space) {
                    sb.append(' ');
                    space = true;
                }
            }
            if (sb.length() > 0 && sb.charAt(sb.length() - 1) == ' ') sb.setLength(sb.length() - 1);
            return sb.toString();
        }
        String bare = MARKS.matcher(java.text.Normalizer.normalize(text, java.text.Normalizer.Form.NFD)).replaceAll("");
        return REST.matcher(bare.toLowerCase(Locale.ROOT)).replaceAll(" ").trim();
    }

    /** The name in the language of the app and the English one, with a leading space, and behind them the everyday ones. */
    private static String[] spelled(String code) {
        String lang = Lang.t("language_code");
        synchronized (SPELLED) {
            if (!lang.equals(spelledLang)) {
                SPELLED.clear();
                spelledLang = lang;
            }
            String[] cached = SPELLED.get(code);
            if (cached != null) return cached;
            List<String> names = new ArrayList<>();
            names.add(" " + simple(name(code)));
            names.add(" " + simple(new Locale("", code).getDisplayCountry(Locale.ENGLISH)));
            for (String name : Spellings.of(code).split(",")) if (!name.isEmpty()) names.add(" " + simple(name));
            String[] out = names.toArray(new String[0]);
            SPELLED.put(code, out);
            return out;
        }
    }

    private static boolean matchesSimple(String code, String wanted, String needle, String flagCode) {
        if (wanted.isEmpty()) return true;
        if (code.length() >= wanted.length() && code.regionMatches(true, 0, wanted, 0, wanted.length())) return true;
        for (String name : spelled(code))
            if (name.contains(needle)) return true;
        return code.equals(flagCode);
    }

    /** By the name in the language of the app, by the English one, by the code, and by a city or a short name such as "UK". */
    public static boolean matches(String code, String query) {
        String wanted = simple(query);
        if (wanted.isEmpty()) return true;
        String needle = wanted.length() < 3 ? " " + wanted : wanted;
        String flagCode = wanted.length() > 1 ? Flag.code(wanted) : null;
        return matchesSimple(code, wanted, needle, flagCode);
    }

    /** Filters countries normalizing the query once. */
    public static List<Country> filter(List<Country> list, String query) {
        String wanted = simple(query);
        if (wanted.isEmpty()) return list;
        String needle = wanted.length() < 3 ? " " + wanted : wanted;
        String flagCode = wanted.length() > 1 ? Flag.code(wanted) : null;
        List<Country> found = new ArrayList<>();
        for (Country item : list) if (matchesSimple(item.code, wanted, needle, flagCode)) found.add(item);
        return found;
    }

    /** A country that exists and has no server in any list, so the page can say that, or null. */
    public static String known(String query) {
        String wanted = simple(query), found = null;
        if (wanted.length() < 3) return null;
        String prefix = " " + wanted;
        for (String code : Locale.getISOCountries()) {
            String[] names = spelled(code);
            if (names[0].startsWith(prefix) || names[1].startsWith(prefix)) {
                if (found != null) return null;
                found = code;
            }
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
