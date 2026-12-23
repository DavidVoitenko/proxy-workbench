// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.state.Json;

/**
 * Proxies as sellers write them: lines, tables, cards with labels, cells below each other, JSON and links. The same reader
 * as proxy_workbench/unblock/nodes/proxy_lines.py, and tests/desktop/proxies.json holds the answers of that one. Nobody should
 * have to learn one spelling. Nothing is contacted here. What cannot be read is reported by its line and a code, never by
 * its text, because it may hold a password. A proxy is never taken without a login that stands beside it.
 *
 * The expressions of Android and of the JVM differ in \w, \b and \s outside of ASCII, so none of them is used there.
 */
final class ProxyLines {
    /** One proxy. Without `kind` only the proxy itself knows whether it is SOCKS5 or HTTP. */
    static final class Row implements Cloneable {
        int line, last;         // `last` is the last line of a proxy written in several, or 0
        String host, user, word, kind, country; // `country` is what the seller promises
        int port;

        private Row with(java.util.function.Consumer<Row> change) {
            try {
                Row copy = (Row) clone();
                change.accept(copy);
                return copy;
            } catch (CloneNotSupportedException impossible) { throw new AssertionError(impossible); }
        }
    }

    static final class Found {
        List<Row> rows = new ArrayList<>();
        final List<Object[]> skipped = new ArrayList<>();   // line or null, code
        String rest = "";       // the text without them, with the same numbers of lines
    }

    private static final int MOST = 2000, FLAGS = Pattern.UNIX_LINES, LOOSE = FLAGS | Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE;
    private static final Set<String> CODES = set("AD AE AF AG AL AM AO AR AT AU AZ BA BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN"
        + " CO CR CU CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FR GA GB GD GE GH GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IN IQ"
        + " IR IS IT JM JO JP KE KG KH KM KP KR KW KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MK ML MM MN MO MR MT MU MV MW MX MY MZ"
        + " NA NE NG NI NL NO NP NZ OM PA PE PG PH PK PL PR PS PT PY QA RO RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SY SZ TD"
        + " TG TH TJ TL TM TN TO TR TT TW TZ UA UG UK US UY UZ VA VC VE VN VU WS YE ZA ZM ZW", " ");
    private static final Map<String, String> NAMES = new HashMap<>(), KINDS = new HashMap<>(), SCHEMES = new HashMap<>(), LABELS = new HashMap<>();
    private static Set<String> set(String words, String gap) { return Collections.unmodifiableSet(new HashSet<>(Arrays.asList(words.split(gap)))); }

    static {
        for (String row : ("AT:austria,австрия|AU:australia,австралия|AM:armenia,армения|BE:belgium,бельгия|BG:bulgaria,болгария|BR:brazil,бразилия"
                + "|BY:belarus,беларусь,белоруссия|CA:canada,канада|CH:switzerland,швейцария|CN:china,китай|CZ:czechia,czech republic,czech,чехия"
                + "|DE:germany,deutschland,германия|DK:denmark,дания|EE:estonia,эстония|ES:spain,испания|FI:finland,финляндия|FR:france,франция"
                + "|GB:united kingdom,great britain,england,uk,великобритания,англия|GE:georgia,грузия|GR:greece,греция|HK:hong kong,гонконг"
                + "|HU:hungary,венгрия|ID:indonesia,индонезия|IE:ireland,ирландия|IL:israel,израиль|IN:india,индия|IT:italy,италия|JP:japan,япония"
                + "|KG:kyrgyzstan,киргизия,кыргызстан|KR:south korea,korea,корея|KZ:kazakhstan,казахстан|LT:lithuania,литва|LV:latvia,латвия"
                + "|MD:moldova,молдова,молдавия|MX:mexico,мексика|MY:malaysia,малайзия|NL:netherlands,holland,the netherlands,нидерланды,голландия"
                + "|NO:norway,норвегия|PL:poland,польша|PT:portugal,португалия|RO:romania,румыния|RS:serbia,сербия|RU:russia,russian federation,россия"
                + "|SE:sweden,швеция|SG:singapore,сингапур|SK:slovakia,словакия|TH:thailand,таиланд|TR:turkey,türkiye,turkiye,турция|TW:taiwan,тайвань"
                + "|UA:ukraine,украина|US:united states,usa,america,сша|UZ:uzbekistan,узбекистан|VN:vietnam,вьетнам|ZA:south africa,юар").split("\\|"))
            for (String name : row.substring(3).split(",")) NAMES.put(name, row.substring(0, 2));
        // A word next to an address. "HTTPS" there means an HTTP proxy that opens HTTPS sites, or one behind TLS.
        for (String row : ("http:http https: socks5:socks5 socks5h:socks5 socks: socks4:socks4 socks4a:socks4 http(s):http http/https:http http/s:http"
                + " http/socks5:").split(" ")) KINDS.put(row.split(":")[0], row.endsWith(":") ? null : row.split(":")[1]);
        for (String row : "http:http https:https socks:socks5 socks5:socks5 socks5h:socks5 socks4:socks4 socks4a:socks4".split(" "))
            SCHEMES.put(row.split(":")[0], row.split(":")[1]);
        String[][] labels = {{"host", "ip|host|hostname|address|server|proxy|proxy ip|proxy address|proxy host|ip address|ip адрес|ip-адрес|адрес|хост|сервер|айпи|прокси"},
            {"port", "port|proxy port|порт"}, {"http", "http port|port http|https port|port https|порт http|порт https|http порт|port (http)|порт (http)|порт (https)"
                + "|порт http/https|порт http(s)|port http/https"},
            {"socks5", "socks5 port|port socks5|socks port|порт socks5|socks5 порт|port (socks5)|порт (socks5)|порт socks"},
            {"username", "user|username|login|user name|proxy user|proxy username|логин|пользователь|имя пользователя"},
            {"password", "pass|password|passwd|pwd|proxy pass|proxy password|пароль"},
            {"kind", "type|protocol|scheme|proxy type|тип|протокол|тип прокси"}, {"country", "country|country code|country_code|geo|location|страна|гео|локация"}};
        for (String[] row : labels) for (String name : row[1].split("\\|")) {
            LABELS.put(name, row[0]);
            LABELS.put(name.replace(' ', '_'), row[0]);
        }
    }

    private static final String LETTER = "[\\p{L}\\p{M}\\p{N}_]";
    /** An address, or a name with a real last label: "12:30", "v1.2:80" and "note:5" are ordinary text. */
    private static final String HOST = "(?:(?:[0-9]{1,3}\\.){3}[0-9]{1,3}|\\[[0-9A-Fa-f:.]+\\]|"
        + "(?:[A-Za-z0-9](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?\\.){1,126}(?:[A-Za-z]{2,24}|xn--[A-Za-z0-9-]{2,59}))";
    private static final String ADDRESS = "(?<host>" + HOST + "):(?<port>[0-9]{1,5})";
    /** How an address and a login stand together. The first two are the usual ones. */
    private static final Pattern[] FORMS = {
        Pattern.compile(ADDRESS + "(?::(?<user>[^\\s:]+)(?::(?<word>\\S*))?)?", FLAGS),
        Pattern.compile("(?<user>[^\\s:@]+)(?::(?<word>\\S*))?@" + ADDRESS, FLAGS),
        Pattern.compile(ADDRESS + "@(?<user>[^\\s:]+)(?::(?<word>\\S*))?", FLAGS),
        Pattern.compile("(?<user>[^\\s:]+):(?<word>\\S+):" + ADDRESS, FLAGS),
        Pattern.compile(ADDRESS + "/(?<user>[^\\s:/]+):(?<word>\\S+)", FLAGS)};
    /** "1.2.3.4:80:bob:word:socks5" and "socks5:1.2.3.4:80:bob:word". */
    private static final Pattern KIND_BEHIND = Pattern.compile("(?<proxy>" + HOST + ":[0-9]{1,5}(?::\\S+)?|\\S+@" + HOST + ":[0-9]{1,5})[:,;|](?<kind>https?|socks[45]?[ah]?)", LOOSE),
        KIND_BEFORE = Pattern.compile("(?<kind>https?|socks[45]?[ah]?)[:,;|](?<proxy>[^\\s/]\\S*)", LOOSE),
        LITERAL = Pattern.compile("(?:[0-9]{1,3}\\.){3}[0-9]{1,3}(?![0-9])|\\[", FLAGS), BULLET = Pattern.compile("(?:[-*•–—]|[0-9]{1,5}[.)])\\s+", FLAGS),
        LINK = Pattern.compile("(https?|socks(?:4a?|5h?)?)://", LOOSE), DIGITS = Pattern.compile("[0-9]{1,5}"),
        PLACE = Pattern.compile(HOST, FLAGS), PLACED = Pattern.compile(HOST + "(?::[0-9]{1,5})?", FLAGS), LONE = Pattern.compile("(?:[0-9]{1,3}\\.){3}[0-9]{1,3}(?::[0-9]{1,5})?"),
        NOTED = Pattern.compile(ADDRESS + "(?<note>#.*)", FLAGS), SPACED = Pattern.compile(HOST + "(?::\\s|\\s+:)", FLAGS),
        ORDINARY = Pattern.compile("(?:[^\\s@/?#]*@)?" + HOST + ":[0-9]{1,5}/?(?:[?#]\\S*)?", FLAGS),
        NAMED = Pattern.compile("(?:[^\\s@]*@)?" + HOST + ":[0-9]{1,5}/?(?:\\?[^#]*)?#", FLAGS),
        WHOLE = Pattern.compile("(?:https?|socks5?h?)://(?:[^\\s@/]*@)?" + HOST + ":[0-9]{1,5}/?", LOOSE),
        SIX = Pattern.compile("([0-9A-Fa-f:]+):[0-9]{1,5}(?:\\s|$)", FLAGS), WORD = Pattern.compile("[\\p{L}\\p{M}\\p{N}_/]+"), LETTERS = Pattern.compile("[\\p{L}\\p{M}]+"),
        TELEGRAM = Pattern.compile("(?:tg://|(?<![\\p{L}\\p{N}_./-])(?:https?://)?(?:t|telegram)\\.me/)(socks|proxy)\\?(\\S+)", LOOSE),
        TOLD = Pattern.compile("(?:login|user(?:name)?|логин|логін):? (\\S+) (?:pass(?:word)?|pwd|пароль):? (\\S+)", LOOSE),
        NOISE = Pattern.compile("elite|anonymous|transparent|high|low|medium|anonymity|online|alive|live|working|ok|good|yes|no|private|shared|residential|mobile|datacenter"
            + "|isp|ipv4|ipv6|v4|v6|[0-9]+(?:[.,][0-9]+)? ?(?:ms|s|sec|мс|с|%)|[0-9]{4}-[0-9][0-9]-[0-9][0-9]|[0-9][0-9]\\.[0-9][0-9]\\.[0-9]{4}|[0-9][0-9]:[0-9][0-9](?::[0-9][0-9])?", LOOSE),
        /* A profile of a client. Its fields look like a letter with an address and a port, but it is no proxy. */
        FILE = Pattern.compile("\\A\\s*(?:\\{|\\[\\s*[{\"])|^[ \\t]*(?:[\"']?(?:proxies|Proxy|proxy-providers|outbounds|mixed-port)[\"']?[ \\t]*:[ \\t]*(?:[\\[{]|$)|"
            + "\\[(?:Interface|Peer)\\]|-[ \\t]+(?:\\{[ \\t]*)?[\"']?(?:name|type|server)[\"']?[ \\t]*:)", FLAGS | Pattern.MULTILINE),
        COMMAND = Pattern.compile("(?:(?:^|\\s)(?:-x|--proxy|--socks5(?:-hostname)?)[ =]|(?<![\\p{L}\\p{N}_])[a-z_]*proxy\\s*[=:])\\s*[\"']?((?:https?|socks(?:4a?|5h?)?)://[^\\s\"']+)", LOOSE),
        /* `curl -x address:port -U login:password`, the example in the account of many sellers. */
        CURL = Pattern.compile("(?<![\\p{L}\\p{N}_])curl(?![\\p{L}\\p{N}_])(?=.*\\s(?:-x|--proxy)[ =]\\s*[\"']?(?<place>[^\\s\"']+))(?=.*\\s(?:-U|--proxy-user)[ =]\\s*[\"']?(?<login>[^\\s\"']+))", FLAGS),
        /* The link of a mobile proxy that changes its address: behind the proxy, alone or in brackets. */
        CHANGE = Pattern.compile("(?<=.)\\s*[\\[(<]?\\s*https?://[^\\s/?]+[/?][^\\s]+$", FLAGS), FLAG = Pattern.compile("[\\x{1F1E6}-\\x{1F1FF}]{2}"),
        CIPHER = Pattern.compile("^[^\\p{L}\\p{N}_\\n]*(?:method|cipher|encryption|uuid|sni|метод|шифрование)(?![\\p{L}\\p{N}_])[^:=\\n]*[:=]", LOOSE | Pattern.MULTILINE),
        LOGIN = Pattern.compile("login|passw|pwd|логин|логін|парол", LOOSE);
    /** The labels of a card. A value ends at a space, at its closing quote, or where the next label begins. */
    private static final Pattern CARD = Pattern.compile("(?<![\\p{L}\\p{N}_.:/@?&])[\"']?(?:"
        + "(?<port>(?:(?:https?|socks5?|proxy)[ /_-]*)?(?:port|порт)(?:[ ]*\\(?(?:https?(?:/https?|\\(s\\))?|socks5?)\\)?)?)"
        + "|(?<host>(?:proxy[ _](?:ip|address|host))|ip(?:[ -]?(?:address|адрес))?|host(?:name)?|server|address|proxy|айпи|хост|сервер|адреса?|прокс[иі])"
        + "|(?<username>(?:proxy[ _]?)?(?:login|user(?:[ _-]?name)?)|логин|логін|имя[ ]пользователя|пользователь|користувач)"
        + "|(?<password>(?:proxy[ _]?)?(?:pass(?:word|wd)?|pwd)|пароль)"
        + "|(?<kind>(?:proxy[ _])?type|protocol|scheme|тип(?:[ ]прокси)?|протокол)"
        + "|(?<country>country(?:[ _]code)?|geo|location|страна|країна|гео|локация))[\"']?[ \\t]{0,9}(?:[:=\\t]\\s{0,99}|[ ][–—-][ ]\\s{0,9}|(?<space>[ ])(?=\\S{1,1024}[ \\t]{0,9}$))"
        + "(?:(?<quote>[\"'])(?<quoted>[^\\n]{1,1024}?)\\k<quote>(?=[\\s,;}\\]]|$)"
        + "|(?<value>\\S{1,1024}?)(?=[,;|]*(?:\\s|$)|[,;][\"']?" + LETTER + "{1,20}[\"']?[:=]))"
        + "|(?<alone>(?<![\\p{L}\\p{N}_.:@/-])(?:(?:https?|socks[45]?[ah]?)(?:://|[ \\t]+))?" + HOST + ":[0-9]{1,5}(?=/?[,;.)]*(?:\\s|$)))", LOOSE | Pattern.MULTILINE);
    private static final String[] PARTS = {"host", "port", "username", "password", "kind", "country", "alone"};
    private static final String SENTENCE = " \t\"'`«»“”<>()[],;.!";

    private ProxyLines() { }

    // ---- Small helpers with the meaning that Python gives them ----

    private static OpenNodes.Failure unreadable(String code) { return new OpenNodes.Failure(code); }
    private static String low(String text) { return text.toLowerCase(Locale.ROOT); }

    private static String strip(String text, String marks) {
        int from = 0, to = text.length();
        while (from < to && marks.indexOf(text.charAt(from)) >= 0) from++;
        while (to > from && marks.indexOf(text.charAt(to - 1)) >= 0) to--;
        return text.substring(from, to);
    }

    private static List<String> split(String text) {
        List<String> words = new ArrayList<>();
        for (String word : text.split("\\s+")) if (!word.isEmpty()) words.add(word);
        return words;
    }

    private static boolean printable(String text) {
        return text.codePoints().allMatch(c -> {
            int type = Character.getType(c);
            return c == ' ' || type != Character.CONTROL && type != Character.FORMAT && type != Character.SURROGATE && type != Character.PRIVATE_USE
                && type != Character.UNASSIGNED && type != Character.LINE_SEPARATOR && type != Character.PARAGRAPH_SEPARATOR && type != Character.SPACE_SEPARATOR;
        });
    }

    private static boolean starts(Pattern pattern, String text) { return pattern.matcher(text).lookingAt(); }
    private static boolean is(Pattern pattern, String text) { return pattern.matcher(text).matches(); }
    private static boolean has(Pattern pattern, String text) { return pattern.matcher(text).find(); }

    /** The promised country in a comment. The comment itself is dropped: sellers write logins there too. */
    private static String country(String text) {
        List<String> words = new ArrayList<>();
        for (Matcher word = LETTERS.matcher(strip(text, " \t-–—#/()[]{}<>\"',;|")); word.find();) words.add(word.group());
        for (String word : words) if (word.length() == 2 && CODES.contains(word)) return word.equals("UK") ? "GB" : word;
        for (int size = 3; size > 0; size--) for (int start = 0; start + size <= words.size(); start++) {
            String code = NAMES.get(low(String.join(" ", words.subList(start, start + size))));
            if (code != null) return code;
        }
        return null;
    }

    private static Row make(int line, String name, String port, String user, String word, String kind, String country) {
        Row row = new Row();
        row.line = line;
        row.host = OpenNodes.host(name);
        row.port = (int) OpenNodes.port(port);
        row.user = user == null || user.isEmpty() ? null : user;
        row.word = row.user == null ? null : word == null ? "" : word;
        row.kind = kind;
        row.country = country;
        return row;
    }

    /** An address with an optional login in one word, in each of the usual orders, also with the kind beside it. */
    private static Row joined(String text, int line) {
        for (Pattern form : new Pattern[]{KIND_BEHIND, KIND_BEFORE}) {
            Matcher match = form.matcher(text);
            if (!match.matches()) continue;
            Row row = joined(match.group("proxy"), line);
            String kind = KINDS.get(low(match.group("kind")));
            if (row != null) return row.with(it -> { if (it.kind == null) it.kind = kind; });
        }
        List<Row> found = new ArrayList<>();
        List<Boolean> names = new ArrayList<>();
        for (Pattern form : FORMS) {
            Matcher match = form.matcher(text);
            if (!match.matches()) continue;
            String user = match.group("user"), word = match.group("word");
            if ("".equals(word) && (form == FORMS[0] || form == FORMS[2])) return null; // "1.2.3.4:80:bob:" was cut off, and the password is lost
            if (word == null && user != null && match.group("port").equals("22")) continue; // "root@host:22" is a server for SSH
            try { found.add(make(line, match.group("host"), match.group("port"), user, word, null, null)); }
            catch (OpenNodes.Failure other) { continue; }
            names.add(!starts(LITERAL, match.group("host")));
        }
        if (found.isEmpty()) return null;
        if (starts(LITERAL, text) && is(FORMS[0], text)) return found.get(0); // nobody has an address with a port as a login
        int first = Math.max(0, names.indexOf(false));
        if (found.size() > 1 && text.indexOf('@') >= 0 && names.get(first))
            for (int i = 0; i < found.size(); i++) {
                Row row = found.get(i);
                if (row.word == null || ((row.user == null ? "" : row.user) + row.word).indexOf('@') < 0) return row;
            }
        return found.get(first);
    }

    /** Whether a whole word describes a proxy: a kind, a country or noise. "k3DE8s" is a password and names no country. */
    private static boolean says(String word) { return KINDS.containsKey(low(word)) || CODES.contains(word) || NAMES.containsKey(low(word)) || is(NOISE, word); }

    private static final Pattern MARK = Pattern.compile("[#<–—-]+|//|[(\\[{<].*[)\\]}>]", FLAGS), OPENS = Pattern.compile("[#(\\[{<–—-]|//");

    /** Whether a word opens a comment, although a password may begin with the same sign. */
    private static boolean comment(String word) {
        return is(MARK, word) || "#([{<–—-".indexOf(word.charAt(0)) >= 0 && says(strip(word, "#()[]{}<>–—-,"));
    }

    /** What stands behind an address: a login in one or two words, then a kind, a country or noise. */
    private static Row described(List<String> given, Row row, String kind) {
        List<String> words = split(String.join(" ", given));
        if (words.size() > 3 && row.user == null) { // "1.2.3.4:80 login bob password word"
            Matcher told = TOLD.matcher(String.join(" ", words));
            if (told.lookingAt()) {
                row = login(row, told.group(1), told.group(2));
                words = words.subList(4, words.size());
            }
        }
        while (!words.isEmpty() && KINDS.containsKey(low(words.get(0)))) {
            if (kind == null) kind = KINDS.get(low(words.get(0)));
            words = words.subList(1, words.size());
        }
        if (!words.isEmpty() && row.user == null && !says(words.get(0)) && !starts(OPENS, words.get(0))) {
            String first = words.get(0);
            int colon = first.indexOf(':');
            if (colon > 0 && colon < first.length() - 1) {
                row = login(row, first.substring(0, colon), first.substring(colon + 1));
                words = words.subList(1, words.size());
            } else if (colon < 0 && words.size() > 1 && !NAMES.containsKey(low(first + " " + words.get(1))) && !says(words.get(1)) && !comment(words.get(1))) {
                row = login(row, first, words.get(1));
                words = words.subList(2, words.size());
            }
        }
        for (String word : words) {
            if (starts(OPENS, word)) break;
            if (KINDS.containsKey(low(word)) && kind == null) kind = KINDS.get(low(word));
        }
        String known = kind, place = country(String.join(" ", words));
        return row.with(it -> {
            if (it.kind == null) it.kind = known;
            if (it.country == null) it.country = place;
        });
    }

    private static Row login(Row row, String user, String word) {
        return row.with(it -> {
            it.user = user;
            it.word = word;
        });
    }

    private static String kindWord(String word) { return low(strip(word, "[]():")); }

    /** One proxy from separate words: an address with its port, or both apart, with whatever stands around. */
    private static Row words(List<String> words, int line) {
        String kind = null, country = null;
        while (!words.isEmpty()) {
            String word = words.get(0);
            if (KINDS.containsKey(kindWord(word))) {
                if (KINDS.get(kindWord(word)) != null) kind = KINDS.get(kindWord(word));
            } else if (is(BULLET, word + " ") || words.size() > 1 && CODES.contains(word)) country = country(word);
            else break;
            words = words.subList(1, words.size());
        }
        if (words.isEmpty()) return null;
        Row row = joined(words.get(0), line);
        List<String> rest = words.subList(1, words.size());
        if (row == null && words.size() > 1 && is(PLACE, words.get(0)) && is(DIGITS, words.get(1))) {
            row = joined(words.get(0) + ":" + words.get(1), line);
            rest = words.subList(2, words.size());
        }
        if (row == null && words.size() == 4 && is(PLACE, words.get(2)) && is(DIGITS, words.get(3))) {
            row = joined(words.get(2) + ":" + words.get(3), line);
            rest = Collections.emptyList();
            if (row != null) row = login(row, words.get(0), words.get(1));
        }
        if (row == null) return null;
        String place = country;
        return described(rest, row, kind).with(it -> { if (place != null) it.country = place; });
    }

    /** The proxy inside a link of Telegram, or null. Refuses the kind that carries nothing but Telegram. */
    private static Row telegram(String text, int line) {
        Matcher match = TELEGRAM.matcher(text);
        if (!match.find()) return null;
        if (low(match.group(1)).equals("proxy")) throw unreadable("telegram_proxy");
        Map<String, String> q = new HashMap<>();
        for (String pair : strip(match.group(2), SENTENCE).split("&")) {
            int equal = pair.indexOf('=');
            if (equal > 0 && equal < pair.length() - 1) q.putIfAbsent(plain(pair.substring(0, equal).replace('+', ' ')), plain(pair.substring(equal + 1).replace('+', ' ')));
        }
        if (q.get("server") == null || q.get("port") == null || !q.get("port").matches("[0-9]+")) throw unreadable("invalid_link");
        return make(line, q.get("server"), q.get("port"), q.get("user"), q.get("pass"), "socks5", null);
    }

    /** Percent escapes, where a broken one stays as it is written. */
    private static String plain(String text) {
        if (text.indexOf('%') < 0) return text;
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        byte[] source = text.getBytes(StandardCharsets.UTF_8);
        for (int i = 0; i < source.length; i++) {
            int high = source[i] == '%' && i + 2 < source.length ? Character.digit(source[i + 1], 16) : -1, low = high < 0 ? -1 : Character.digit(source[i + 2], 16);
            out.write(low < 0 ? source[i] : high << 4 | low);
            if (low >= 0) i += 2;
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }

    /** `scheme://...` when OpenLinks cannot read it: the login behind the port, or signs in the password that a link escapes. */
    private static Row linked(String line, int number) {
        Matcher match = LINK.matcher(line);
        if (!match.lookingAt()) return null;
        String kind = SCHEMES.get(low(match.group(1))), body = line.substring(match.end());
        if (starts(LINK, body)) { // "http://socks5://..." of a careless export
            Row row = linked(body, number);
            return row != null ? row : made(body, number);
        }
        List<String> words = split(body);
        if (words.isEmpty()) return null;
        String first = words.get(0), name = "";
        List<String> rest = words.subList(1, words.size());
        boolean plain = rest.isEmpty() && is(ORDINARY, first);
        // An ordinary link. A login without a password needs node().
        if (plain && !kind.equals("https") && !kind.equals("socks4") && !(kind.equals("http") && first.matches("(?s)[^\\s:@]+:?@.*"))) return null;
        if (starts(NAMED, first)) {
            name = first.substring(first.indexOf('#') + 1);
            first = first.substring(0, first.indexOf('#'));
        }
        if (plain && first.indexOf('?') >= 0) return null;
        Row row = joined(first.replaceFirst("/+$", ""), number);
        if (row == null) return null;
        if (plain && row.user != null) row = login(row, plain(row.user), plain(row.word));
        row = described(rest, row.with(it -> it.kind = kind), null);
        String place = country(plain(name));
        return row.with(it -> { if (it.country == null) it.country = place; });
    }

    private static Row made(String link, int line) {
        OpenNodes.Node node = OpenLinks.parse(link);
        Row row = make(line, (String) node.options.get("server"), String.valueOf(node.options.get("port")), (String) node.options.get("username"),
            (String) node.options.get("password"), null, null);
        row.word = (String) node.options.get("password");
        row.kind = Boolean.TRUE.equals(node.options.get("tls")) ? "https" : node.kind();
        return row;
    }

    private static Row known(Row row) {
        if ("socks4".equals(row.kind)) throw unreadable("socks4_unsupported");
        return row;
    }

    /** One line as a proxy, or null when it is something else. Refuses with a code when only its form is wrong. */
    static Row line(String line, int number) {
        line = line.replace('\u00a0', ' ').replace("\u200b", "").trim().replaceFirst("[,;]+$", "");
        if (line.isEmpty() || line.length() > 1024) return null;
        StringBuffer flags = new StringBuffer();
        for (Matcher flag = FLAG.matcher(line); ; ) {
            if (!flag.find()) {
                flag.appendTail(flags);
                break;
            }
            int[] signs = flag.group().codePoints().toArray();
            flag.appendReplacement(flags, " " + (char) (signs[0] - 0x1F1E6 + 'A') + (char) (signs[1] - 0x1F1E6 + 'A') + " ");
        }
        line = flags.toString().replaceFirst("^[^\\p{L}\\p{M}\\p{N}_\\x00-\\x7f]+", "").trim(); // a tick or another picture in front
        String given = line;
        Matcher curl = CURL.matcher(line);
        if (curl.find()) {
            String place = curl.group("place");
            int mark = place.lastIndexOf("://");
            line = (mark < 0 ? "" : place.substring(0, mark + 3)) + curl.group("login") + "@" + place.substring(mark < 0 ? 0 : mark + 3);
        }
        line = CHANGE.matcher(line).replaceFirst("");
        if (line.isEmpty() || !printable(line.replace('\t', ' '))) return null;
        Row found = telegram(line, number);
        if (found != null) return known(found);
        Matcher command = COMMAND.matcher(line);
        if (command.find()) { // `curl -x http://...`, `https_proxy=...`
            found = linked(command.group(1), number);
            return known(found != null ? found : made(command.group(1), number));
        }
        if ((found = linked(line, number)) != null) return known(found);
        if (line.contains("://")) { // an ordinary link is read by OpenLinks, but only when it is alone
            if (!line.equals(given) && starts(LINK, line)) return known(made(line, number));
            return starts(LINK, line) || (found = within(line, number)) == null ? null : known(found);
        }
        if (starts(SPACED, line)) line = line.replaceAll("\\s*:\\s*", ":"); // "1.2.3.4 : 80 : bob : word"
        if ((found = joined(line, number)) != null) return known(found);
        if ("\"'`(<-*•–—0123456789".indexOf(line.charAt(0)) >= 0) line = BULLET.matcher(line).replaceFirst("").replaceAll("^[\"'`(<]+|[\"'`)>]+$", "");
        if ((found = joined(line, number)) != null) return known(found);
        Matcher noted = NOTED.matcher(line);
        if (noted.matches()) return make(number, noted.group("host"), noted.group("port"), null, null, null, country(noted.group("note")));
        for (String separator : new String[]{"\t", ";", "|", ",", null}) {
            if (separator != null && !line.contains(separator)) continue;
            List<String> words = new ArrayList<>();
            for (String word : separator == null ? split(line) : Arrays.asList(line.split(Pattern.quote(separator), -1)))
                if (!strip(word, " \"'").isEmpty()) words.add(strip(word, " \"'"));
            if ((found = words(words, number)) != null) return known(found);
        }
        Matcher six = SIX.matcher(line);
        if (six.lookingAt() && six.group(1).replaceAll("[^:]", "").length() > 1) {
            if (OpenNodes.ipv6(six.group(1))) throw unreadable("ipv6_brackets");
            return null;
        }
        return (found = sentence(line, number)) == null ? null : known(found);
    }

    /** The only link of a proxy between other words. An address of a site is none: it has no login and a name. */
    private static Row within(String line, int number) {
        List<Row> rows = new ArrayList<>();
        for (String word : split(line)) {
            word = strip(word, SENTENCE);
            if (!starts(LINK, word)) continue;
            Row row = linked(word, number);
            if (row == null) row = address(word, number);
            if (row != null) rows.add(row);
        }
        return rows.size() == 1 && (rows.get(0).user != null || starts(LITERAL, rows.get(0).host) && !has(LOGIN, line)) ? rows.get(0) : null;
    }

    /** The only proxy between other words: with its login, or an address in digits when nothing is said about a login. */
    private static Row sentence(String line, int number) {
        List<Row> rows = new ArrayList<>();
        for (String word : split(line)) {
            Row row = joined(strip(word, SENTENCE), number);
            if (row != null) rows.add(row);
        }
        if (rows.size() != 1 || rows.get(0).user == null && (!starts(LITERAL, rows.get(0).host) || has(LOGIN, line))) return null;
        Set<String> kinds = new HashSet<>();
        for (Matcher word = WORD.matcher(line); word.find();) if (KINDS.get(low(word.group())) != null) kinds.add(KINDS.get(low(word.group())));
        return rows.get(0).with(it -> { if (it.kind == null && kinds.size() == 1) it.kind = kinds.iterator().next(); });
    }

    // ---- Tables, letters and JSON ----

    /** A proxy from named fields. A separate port for each kind gives a proxy each. */
    private static List<Row> record(int line, Map<String, String> fields) {
        Map<String, String> given = new HashMap<>();
        for (Map.Entry<String, String> field : fields.entrySet())
            if (field.getValue() != null && !field.getValue().isEmpty()) given.put(field.getKey(), field.getValue().trim());
        if (!given.containsKey("host")) return Collections.emptyList();
        String kind = KINDS.get(low(given.getOrDefault("kind", ""))), named = given.getOrDefault("country", "");
        String country = CODES.contains(named.toUpperCase(Locale.ROOT)) ? named.toUpperCase(Locale.ROOT) : country(named);
        List<Row> rows = new ArrayList<>();
        for (String name : new String[]{"http", "socks5"})
            if (given.containsKey(name)) rows.add(make(line, given.get("host"), given.get(name), given.get("username"), given.get("password"), name, country));
        if (!rows.isEmpty()) return rows;
        if (given.containsKey("port"))
            return Collections.singletonList(make(line, given.get("host"), given.get("port"), given.get("username"), given.get("password"), kind, country));
        Row row = joined(given.get("host"), line); // a column with `host:port` in it
        if (row == null) return Collections.emptyList();
        String user = row.user != null ? row.user : given.get("username"), word = row.word != null && !row.word.isEmpty() ? row.word : given.get("password");
        return Collections.singletonList(login(row, user, user == null ? null : word == null ? "" : word).with(it -> {
            it.kind = kind;
            it.country = country;
        }));
    }

    /** The cells of one line, where a quoted one may hold the separator. */
    private static List<String> cells(String line, char separator) {
        List<String> cells = new ArrayList<>();
        StringBuilder cell = new StringBuilder();
        boolean quoted = false, fresh = true;
        for (int i = 0; i < line.length(); i++) {
            char c = line.charAt(i);
            if (quoted) {
                if (c != '"') cell.append(c);
                else if (i + 1 < line.length() && line.charAt(i + 1) == '"') cell.append(line.charAt(++i));
                else quoted = false;
            } else if (c == separator) {
                cells.add(cell.toString());
                cell.setLength(0);
                fresh = true;
                continue;
            } else if (fresh && c == ' ') continue;
            else if (fresh && c == '"') quoted = true;
            else cell.append(c);
            fresh = false;
        }
        cells.add(cell.toString());
        return cells;
    }

    /** Rows of a table whose first line names its columns. The numbers are those of the lines. */
    private static boolean table(List<String> lines, Found found, Set<Integer> used) {
        int first = 0;
        while (first < lines.size() && lines.get(first).trim().isEmpty()) first++;
        if (first == lines.size()) return false;
        List<String> head = new ArrayList<>();
        char separator = 0;
        for (char mark : "\t;|,".toCharArray()) {
            head.clear();
            for (String name : lines.get(first).split(Pattern.quote(String.valueOf(mark)), -1)) head.add(LABELS.get(low(strip(name, " \"'"))));
            Set<String> names = new HashSet<>(head);
            names.remove(null);
            if (names.contains("host") && head.size() > 1 && (names.contains("port") || names.contains("http") || names.contains("socks5") || names.size() > 1)) {
                separator = mark;
                break;
            }
        }
        if (separator == 0) return false;
        Set<Integer> seen = new HashSet<>(Collections.singleton(first));
        List<Row> rows = new ArrayList<>();
        List<Object[]> skipped = new ArrayList<>();
        for (int index = first + 1; index < lines.size(); index++) {
            if (lines.get(index).trim().isEmpty()) continue;
            seen.add(index);
            try {
                List<String> cells = cells(lines.get(index), separator);
                Map<String, String> fields = new HashMap<>();
                for (int i = 0; i < Math.min(head.size(), cells.size()); i++) if (head.get(i) != null) fields.put(head.get(i), cells.get(i));
                List<Row> got = record(index + 1, fields);
                for (Row row : got) known(row);
                if (got.isEmpty()) skipped.add(new Object[]{index + 1, "invalid_entry"});
                rows.addAll(got);
            } catch (OpenNodes.Failure refused) { skipped.add(new Object[]{index + 1, refused.code}); }
        }
        if (rows.isEmpty()) return false;
        found.rows.addAll(rows);
        found.skipped.addAll(skipped);
        used.addAll(seen);
        return true;
    }

    private static final class Card {
        int line, last;
        final List<String[]> ports = new ArrayList<>(); // number, kind
        final Set<Integer> used = new HashSet<>();
        final Map<String, String> fields = new HashMap<>();
    }

    private static final Pattern KIND_WORD = Pattern.compile("https?|socks5?", LOOSE);

    /** Labels with their values, one card for each address. `whole` tells whether a line is one proxy by itself. */
    private static List<Card> cards(String text, java.util.function.IntPredicate whole) {
        List<java.util.regex.MatchResult> labels = new ArrayList<>();
        List<Map<String, String>> groups = new ArrayList<>();
        List<Integer> values = new ArrayList<>();
        boolean heading = false;
        for (Matcher found = CARD.matcher(text); found.find();) {
            Map<String, String> group = new HashMap<>();
            for (String name : PARTS) group.put(name, found.group(name));
            for (String name : new String[]{"space", "quoted", "value"}) group.put(name, found.group(name));
            labels.add(found.toMatchResult());
            groups.add(group);
            values.add(group.get("alone") != null ? found.start("alone") : found.start(group.get("quoted") != null ? "quoted" : "value"));
            heading |= (group.get("username") != null || group.get("password") != null) && group.get("space") == null;
        }
        for (int i = labels.size() - 1; heading && i >= 0; i--) if (groups.get(i).get("space") != null) { // "Login details" is a heading then
            labels.remove(i);
            groups.remove(i);
            values.remove(i);
        }
        List<Card> cards = new ArrayList<>();
        int line = 0, at = 0;
        for (int index = 0; index < labels.size(); index++) {
            java.util.regex.MatchResult found = labels.get(index);
            Map<String, String> group = groups.get(index);
            int start = found.start();
            if (group.get("space") != null && start > 0 && text.charAt(start - 1) != '\n') continue; // "Port 80" is a label only on a line of its own
            line += lines(text, at, start);
            at = start;
            String label = null;
            for (String name : PARTS) if (label == null && group.get(name) != null && !group.get(name).isEmpty()) label = name;
            if (label == null || !label.equals("alone") && whole.test(line)) continue; // "proxy:word@1.2.3.4:80" is a login and not a label
            String value = group.get("alone") != null ? group.get("alone") : group.get("quoted") != null ? group.get("quoted") : group.get("value");
            if (label.equals("host") && !is(PLACE, value) && address(value, line + 1) == null) {
                String place = cards.isEmpty() ? null : country(value);
                if (place == null) continue;
                label = "country"; // "Host: Germany"
                value = place;
            } else if (label.equals("country")) { // its name may have several words
                int end = index + 1 < labels.size() ? labels.get(index + 1).start() : text.length(), stop = text.indexOf('\n', values.get(index));
                value = text.substring(values.get(index), stop < 0 || stop > end ? Math.max(end, values.get(index)) : stop);
            }
            if (label.equals("host") || label.equals("alone") || cards.isEmpty()) {
                Card card = new Card();
                card.line = line;
                cards.add(card);
            }
            Card card = cards.get(cards.size() - 1);
            card.last = line + lines(text, start, found.end());
            for (int i = line; i <= card.last; i++) card.used.add(i);
            if (label.equals("port")) {
                Matcher kind = KIND_WORD.matcher(group.get("port"));
                card.ports.add(new String[]{value.replaceFirst("(?s)[^0-9].*$", ""), kind.find() ? low(kind.group()) : null});
            } else card.fields.putIfAbsent(label, value);
        }
        if (cards.size() > 1 && !cards.get(0).fields.containsKey("host") && !cards.get(0).fields.containsKey("alone")) {
            Card top = cards.get(0), end = cards.get(cards.size() - 1);
            for (String label : new String[]{"username", "password", "kind", "country"}) { // here the login stands before its address
                if (!top.fields.containsKey(label) || end.fields.containsKey(label)) continue;
                for (int i = cards.size() - 1; i > 0; i--) {
                    Card card = cards.get(i), above = cards.get(i - 1);
                    if (above.fields.containsKey(label)) card.fields.put(label, above.fields.remove(label));
                    if (above == top) {
                        card.line = Math.min(card.line, above.line);
                        card.used.addAll(above.used);
                    }
                }
            }
        }
        return cards;
    }

    private static int lines(String text, int from, int to) {
        int count = 0;
        for (int i = from; i < to; i++) if (text.charAt(i) == '\n') count++;
        return count;
    }

    /** `host:port` with everything around it, as the value of a label. Null when it is something else. */
    private static Row address(String text, int line) {
        if (text.length() > 1024) return null;
        try { return is(WHOLE, text) ? made(text, line) : line(text, line); }
        catch (OpenNodes.Failure other) { return null; }
    }

    /** `IP: ... Port: ... Login: ...` in one line or below each other, also with the address alone in its line. */
    private static void letter(List<String> lines, Found result, Set<Integer> used) {
        Map<Integer, Boolean> whole = new HashMap<>();
        for (Card card : cards(String.join("\n", lines), index -> whole.computeIfAbsent(index, it -> joined(lines.get(it).trim(), 1) != null))) {
            boolean user = card.fields.containsKey("username"), word = card.fields.containsKey("password");
            String alone = card.fields.get("alone"), first = alone != null ? alone : card.fields.getOrDefault("host", "");
            if (user && card.ports.size() == 1 && card.ports.get(0)[0].equals("22") && card.ports.get(0)[1] == null) continue; // a server for SSH
            if (alone != null && !user && !word && card.ports.isEmpty() && !card.fields.containsKey("kind")) continue; // its own line tells more
            String kind = low(card.fields.getOrDefault("kind", "").replaceAll("^\\.+|\\.+$", ""));
            if (!KINDS.containsKey(kind)) kind = kind.split("[/,]", -1)[0];
            if (!kind.isEmpty() && !KINDS.containsKey(kind)) continue; // a server of another kind, described with the same words
            List<Row> found = new ArrayList<>();
            try {
                String named = card.fields.getOrDefault("country", ""), place = CODES.contains(named) ? named : country(named);
                List<String[]> ports = strip(first, "[]").indexOf(':') >= 0 && address(first, 1) != null ? Collections.singletonList(new String[2]) : card.ports;
                for (String[] port : ports) {
                    Row row = address(port[0] != null && !port[0].isEmpty() ? first + ":" + port[0] : first, card.line + 1);
                    if (row == null || row.user == null && !user && word) continue; // a password alone belongs to Shadowsocks, Trojan and the like
                    if (row.user == null && user) row = login(row, card.fields.get("username"), card.fields.getOrDefault("password", ""));
                    String said = KINDS.get(port[1] != null ? port[1] : kind);
                    found.add(known(row.with(it -> {
                        if (said != null) it.kind = said;
                        if (place != null) it.country = place;
                        it.last = card.last + 1;
                    })));
                }
            } catch (OpenNodes.Failure refused) {
                result.skipped.add(new Object[]{card.line + 1, refused.code});
                used.addAll(card.used);
                continue;
            }
            if (found.isEmpty()) continue;
            result.rows.addAll(found);
            used.addAll(card.used);
        }
    }

    /** Cells one below another, as a page copies them: an address, a port, a login and a password. */
    private static void stacks(List<String> lines, Found result, Set<Integer> used) {
        List<Integer> block = new ArrayList<>();
        for (int index = 0; index <= lines.size(); index++) {
            String line = index < lines.size() ? lines.get(index).trim() : "";
            if (line.isEmpty() || used.contains(index) || is(LONE, line)) {
                stack(lines, block, result, used);
                block.clear();
            }
            if (!line.isEmpty() && !used.contains(index)) block.add(index);
        }
    }

    private static void stack(List<String> lines, List<Integer> block, Found result, Set<Integer> used) {
        if (block.size() < 2 || block.size() > 6) return;
        List<String> words = new ArrayList<>();
        for (int index : block) words.add(lines.get(index).trim());
        if (!is(PLACED, words.get(0))) return;
        boolean numbers = true;
        for (String word : words.subList(1, words.size())) {
            if (split(word).size() != 1 || word.contains("://") || joined(word, 1) != null) return;
            numbers &= is(DIGITS, word) || says(word);
        }
        Row row = words(words, block.get(0) + 1);
        if (row == null || row.user == null && !numbers) return;
        result.rows.add(known(row).with(it -> it.last = block.get(block.size() - 1) + 1));
        used.addAll(block);
    }

    /** A JSON answer of a seller: objects with an address and a port. Null when it is another format. */
    private static Found objects(String text) {
        String begin = text.trim();
        if (!begin.startsWith("{") && !begin.startsWith("[")) return null;
        Object value;
        try { value = Json.loose(text); }
        catch (OpenNodes.Failure broken) { return null; }
        for (String name : new String[]{"results", "data", "proxies", "list", "items"})
            if (value instanceof Map && (((Map<?, ?>) value).get(name) instanceof List || ((Map<?, ?>) value).get(name) instanceof Map)) value = ((Map<?, ?>) value).get(name);
        List<Object> items = new ArrayList<>();
        if (value instanceof Map && !((Map<?, ?>) value).containsKey("port")) items.addAll(((Map<?, ?>) value).values());
        else if (value instanceof Map) items.add(value);
        else items.addAll((List<?>) value);
        Found found = new Found();
        for (Object item : items) {
            if (item instanceof String) {
                Row row = ((String) item).length() < 1024 ? line((String) item, 1) : null;
                if (row == null) return null;
                found.rows.add(row);
                continue;
            }
            if (!(item instanceof Map)) return null;
            Map<String, Object> object = Json.object(item);
            // A profile of a client, and no list of a seller.
            if (object.containsKey("server") && object.containsKey("type") || object.containsKey("tag") || object.containsKey("protocol") && object.containsKey("settings")) return null;
            Map<String, String> given = new LinkedHashMap<>();
            for (Map.Entry<String, Object> field : object.entrySet()) {
                String key = LABELS.getOrDefault(low(field.getKey()).replace('_', ' '), LABELS.get(low(field.getKey())));
                if (key != null && (field.getValue() instanceof String || field.getValue() instanceof Long)) given.putIfAbsent(key, String.valueOf(field.getValue()));
            }
            try {
                List<Row> rows = record(1, given);
                if (rows.isEmpty()) return null;
                for (Row row : rows) known(row);
                found.rows.addAll(rows);
            } catch (OpenNodes.Failure refused) { found.skipped.add(new Object[]{null, refused.code}); }
        }
        return found.rows.isEmpty() && found.skipped.isEmpty() ? null : found;
    }

    /** Takes what it understands out of a text and leaves the rest, such as links of servers and subscriptions. */
    static Found read(String text) {
        text = text.replaceFirst("^\uFEFF+", "").replaceAll("\r\n?", "\n").replaceAll("[\u0085\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000]", " ");
        Found found = objects(text);
        if (found != null) return found;
        found = new Found();
        if (has(FILE, text) || has(CIPHER, text) && !has(LINK, text)) {
            found.rest = text;
            return found;
        }
        List<String> lines = Arrays.asList(text.split("\n", -1));
        Set<Integer> used = new TreeSet<>();
        if (!table(lines, found, used)) {
            letter(lines, found, used);
            stacks(lines, found, used);
        }
        List<String> rest = new ArrayList<>();
        for (int index = 0; index < lines.size(); index++) {
            String line = lines.get(index);
            rest.add(used.contains(index) ? "" : line);
            if (used.contains(index) || line.trim().isEmpty()) continue;
            try {
                Row row = line(line, index + 1);
                List<Row> several = several(line, index + 1, row != null);
                if (row == null && several.isEmpty()) continue;
                if (several.isEmpty()) found.rows.add(row);
                else found.rows.addAll(several);
            } catch (OpenNodes.Failure refused) { found.skipped.add(new Object[]{index + 1, refused.code}); }
            rest.set(index, "");
        }
        found.rows.sort(java.util.Comparator.comparingInt(row -> row.line));
        found.skipped.sort(java.util.Comparator.comparingInt(row -> (Integer) row[0]));
        if (found.rows.size() > MOST) found.rows = found.rows.subList(0, MOST);
        found.rest = String.join("\n", rest);
        return found;
    }

    /** Several addresses in one line, or nothing. `proxy`: the line as a whole is one already. */
    private static List<Row> several(String line, int number, boolean proxy) {
        List<Row> rows = new ArrayList<>();
        List<String> words = new ArrayList<>();
        for (String word : strip(line, " ,;").split("[\\s,;]+", -1)) words.add(word);
        if (words.size() < 2 || !proxy && line.contains("://")) return rows;
        for (String word : words) rows.add(proxy ? line(word, number) : joined(word, number)); // all of them, since one can refuse the line
        return rows.contains(null) ? Collections.emptyList() : rows;
    }
}
