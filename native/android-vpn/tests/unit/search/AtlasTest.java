// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Texts;
import org.proxyworkbench.vpn.state.Trouble;

/** The servers of all countries: what titles claim, what a check has seen, and the search field. No network. */
public final class AtlasTest {
    private static void expect(boolean ok, Object message) { if (!ok) throw new AssertionError(message); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static String link(int number, String title) { return "trojan://word@h" + number + ".example.org:443#" + title; }

    private static Atlas.Body body(Atlas.Packed packed) { return (offset, length) -> Arrays.copyOfRange(packed.body, offset, offset + length); }

    /** A title is only what somebody says, and people write it in many ways. */
    private static void claims() {
        String[][] rows = {{"🇯🇵 Tokyo", "JP"}, {"@channel 🇩🇪", "DE"}, {"NL-2", "NL"}, {"Finland | fast", "FI"}, {"US美国(some.site)", "US"}, {"墨西哥(some.site)", "MX"}, {"香港 01", "HK"},
            {"🇺🇸_US_美国->🇫🇷_FR_法国", "FR"}, {"🇨🇭 → out", "CH"}, {"🇪🇺 Austria", "AT"}, {"🇪🇺 fast", "null"}, {"🏳️ Some VPN 866939", "null"}, {"🌐XX-502", "null"}, {"NO LIMIT", "null"},
            {"🇽🇽 nowhere", "null"}, {"", "null"}, {"@somebody", "null"}};
        for (String[] row : rows) same(row[0] + " " + Atlas.claim(row[0]), row[0] + " " + row[1]);
    }

    private static void tenThousand() throws IOException {
        String[] titles = {"%F0%9F%87%AF%F0%9F%87%B5%20one", "🇩🇪 two", "🇩🇪 three", "", "%zz", "🏳️ four", "Канал @five", "🇳🇱"};
        StringBuilder text = new StringBuilder("# a comment\n\nhttps://example.org/no-server\nsocks5://1.2.3.4:1080#🇯🇵\nssr://nothing\ntrojan://\n");
        for (int i = 0; i < 10_000; i++) text.append(link(i, titles[i % titles.length])).append(i % 3 == 0 ? "\r\n" : "\n");
        text.append(link(1, "🇫🇷 the same server under another name")); // and no end of the line
        long start = System.nanoTime();
        Atlas.Maker maker = new Atlas.Maker();
        maker.add(text.toString());
        maker.add(text.toString()); // a second list with the same servers brings nothing new
        same(maker.size(), 10_000);
        Atlas.Packed packed = maker.pack(77);
        long made = (System.nanoTime() - start) / 1_000_000;
        start = System.nanoTime();
        Atlas atlas = Atlas.open(packed.head);
        Map<String, Integer> counts = atlas.counts();
        long opened = (System.nanoTime() - start) / 1_000_000;
        same(counts, "{DE=2500, JP=1250, NL=1250}");
        expect(atlas.at == 77 && atlas.count(Atlas.NOWHERE) == 5_000 && atlas.count("FR") == 0, "Numbers");
        // The index in memory is small, and the servers in the file are packed and cannot be read without the head.
        expect(packed.head.length() < 400 && packed.body.length < text.length() / 2, packed.body.length);
        expect(!new String(packed.body, StandardCharsets.ISO_8859_1).contains("example.org"), "Readable");
        expect(made < 5_000 && opened < 100, made + " ms, " + opened + " ms");
        // Only what a search asks for becomes a server, and the next portion goes on behind the first one.
        List<OpenNodes.Node> first = atlas.servers("JP", body(packed), 200, node -> true);
        java.util.Set<String> asked = new java.util.HashSet<>();
        for (OpenNodes.Node node : first) asked.add(node.key);
        List<OpenNodes.Node> second = atlas.servers("JP", body(packed), 200, node -> !asked.contains(node.key));
        expect(first.size() == 200 && second.size() == 200 && Collections.disjoint(first, second), "Portions");
        same(first.get(0).options.get("server") + " " + second.get(0).options.get("server"), "h0.example.org h1600.example.org");
        same(atlas.servers("IS", body(packed), 200, node -> true), "[]");
        same(atlas.servers(Atlas.NOWHERE, body(packed), 7, node -> true).size(), 7);
        // A damaged file is an error and never a list.
        packed.body[packed.body.length / 2] ^= 1;
        int broken = 0;
        for (String code : atlas.codes()) try { atlas.lines(code, body(packed)); } catch (IOException damaged) { broken++; }
        same(broken, 1);
        System.out.println("10000 servers in " + made + " ms, the index in " + opened + " ms, " + packed.body.length / 1024 + " KB");
    }

    private static void vmess() throws IOException {
        String json = "{\"v\":\"2\",\"ps\":\"\\ud83c\\uddf8\\ud83c\\uddea one\",\"add\":\"a.example.org\",\"port\":\"443\",\"id\":\"11111111-1111-4111-8111-111111111111\",\"aid\":\"0\",\"net\":\"tcp\",\"tls\":\"tls\"}";
        Atlas.Maker maker = new Atlas.Maker();
        for (String text : new String[]{json, json.replace(" one", " another title")})
            maker.add("vmess://" + Base64.getEncoder().encodeToString(text.getBytes(StandardCharsets.UTF_8)));
        Atlas.Packed packed = maker.pack(1);
        same(Atlas.open(packed.head).counts(), "{SE=1}");
        same(Atlas.open(packed.head).servers("SE", body(packed), 9, node -> true).get(0).options.get("server"), "a.example.org");
    }

    private static void closedOnly() throws IOException {
        // Unusable entries (plain vless/vmess/ss, private/loopback hosts, realm) are dropped before indexing.
        String plainVless = "vless://11111111-1111-4111-8111-111111111111@plain.example.org:80?security=none#DE";
        String plainVmessJson = "{\"v\":\"2\",\"ps\":\"\uD83C\uDDE9\uD83C\uDDEA plain\",\"add\":\"plain2.example.org\",\"port\":\"80\",\"id\":\"11111111-1111-4111-8111-111111111111\",\"aid\":\"0\",\"scy\":\"none\",\"net\":\"tcp\",\"tls\":\"\"}";
        String plainVmess = "vmess://" + Base64.getEncoder().encodeToString(plainVmessJson.getBytes(StandardCharsets.UTF_8));
        String plainOnly = "vless://11111111-1111-4111-8111-111111111111@only.example.org:80?security=none#FR";
        String localHost = "trojan://pw@127.0.0.1:443#DE";
        String plainSs = "ss://" + Base64.getUrlEncoder().withoutPadding().encodeToString("none:pw".getBytes(StandardCharsets.UTF_8)) + "@s.example.org:8388#DE";
        String realmHy2 = "hysteria2://pw@h.example.org:443?realm=example.com#DE";
        Atlas.Maker maker = new Atlas.Maker();
        maker.add(plainVless + "\n" + plainVmess + "\n" + link(9, "\uD83C\uDDE9\uD83C\uDDEA safe") + "\n" + plainOnly
            + "\n" + localHost + "\n" + plainSs + "\n" + realmHy2);
        Atlas.Packed packed = maker.pack(2);
        Atlas atlas = Atlas.open(packed.head);
        same(atlas.counts(), "{DE=1}");
        List<OpenNodes.Node> de = atlas.servers("DE", body(packed), 10, node -> true);
        same(de.size(), 1);
        same(de.get(0).options.get("server"), "h9.example.org");
        same(atlas.servers("FR", body(packed), 10, node -> true).size(), 0);
        expect(atlas.counts() == atlas.counts(), "Cached counts");
    }

    /** Without a network nothing comes, without the consent nothing is asked, and a list that is a page is none. */
    private static void lists() throws IOException {
        List<PublicLists.Source> all = PublicLists.read("{\"sources\":[" + row("far", "xx", "blocked") + "," + row("any", "any", "blocked") + "," + row("here", "aa", "blocked") + ","
            + row("closed", "xx", "whitelist") + "]}");
        List<String> order = new ArrayList<>();
        for (PublicLists.Source source : PublicLists.every(all, "aa", false)) order.add(source.id);
        same(order, "[here, any, far, closed]");
        PublicLists.Network none = (lists, limit, taken) -> { throw new IOException(); };
        try {
            PublicLists.texts(all, true, none, Atlas.LIST_BYTES, (source, text) -> { throw new AssertionError("A list without a network"); });
            throw new AssertionError("No word about it");
        } catch (IOException expected) { /* the stored index stays */ }
        try {
            PublicLists.texts(all, false, (lists, limit, taken) -> { throw new AssertionError("Asked without the consent"); }, 1, (source, text) -> true);
            throw new AssertionError("No refusal");
        } catch (OpenNodes.Failure refused) { same(refused.code, "consent_required"); }
        Atlas.Maker maker = new Atlas.Maker();
        PublicLists.texts(all, true, (lists, limit, taken) -> {
            taken.test(0, "<html>blocked</html>".getBytes(StandardCharsets.UTF_8));
            taken.test(1, Base64.getEncoder().encode((link(1, "🇵🇱 a") + "\n" + link(2, "🇵🇱 b")).getBytes(StandardCharsets.UTF_8)));
        }, Atlas.LIST_BYTES, (source, text) -> {
            maker.add(text);
            return true;
        });
        same(Atlas.open(maker.pack(1).head).counts(), "{PL=2}");
        expect(Atlas.EMPTY.isEmpty() && Atlas.EMPTY.counts().isEmpty() && Atlas.EMPTY.lines("PL", (offset, length) -> { throw new IOException(); }).isEmpty(), "The first start");
    }

    private static String row(String id, String region, String purpose) {
        return "{\"id\":\"" + id + "\",\"homepage\":\"h\",\"region\":\"" + region + "\",\"purpose\":\"" + purpose
            + "\",\"checked\":\"2026-12-01\",\"nodes\":1,\"format\":\"links\",\"url\":\"https://example.org/" + id + "\",\"mirrors\":[]}";
    }

    /** The list says Japan. Only what sites see behind the server counts. */
    private static void lies() {
        OpenNodes list = OpenNodes.EMPTY.add(OpenNodes.parse(link(1, "🇯🇵 a") + "\n" + link(2, "🇯🇵 b") + "\n" + link(3, "🇯🇵 c") + "\n" + link(4, "🇯🇵 d")).ofStrangers());
        OpenNodes.Report report = new OpenNodes.Report("{\"now\":0,\"rows\":[[0,90],[1,80],[2,0],[3,70]],\"places\":{\"0\":\"US\",\"1\":\"JP\",\"2\":\"JP\",\"9\":\"??\"}}");
        StringBuilder there = new StringBuilder();
        for (int i = 0; i < 4; i++) there.append(report.stands(i, "JP") ? "+" : "-");
        same(there, "-+--"); // elsewhere, there, silent, and nobody knows
        expect(report.stands(0, "US") && report.places.size() == 3, "Seen elsewhere");
        same(new OpenNodes.Report("{\"now\":-1,\"rows\":[]}").places, "{}");
        String request = new String(list.request(true, Collections.emptyList(), null, "", false, true, false, true, Collections.singletonMap("Places", true)), StandardCharsets.US_ASCII);
        expect(request.contains("\"Places\":true") && !new String(list.request(true, Collections.emptyList()), StandardCharsets.US_ASCII).contains("Places"), "The question");

        long now = 1_000 * Finds.FRESH_MS;
        Finds finds = Finds.EMPTY.add(list.nodes.get(0), "US", 90, now).add(list.nodes.get(1), "JP", 80, now);
        same(finds.in("JP", now).size() + " " + finds.working(now), "1 {JP=80, US=90}");
        // The same server later shows another country: it moves there, and is never counted twice.
        finds = finds.add(list.nodes.get(0), "JP", 300, now + 1);
        same(finds.working(now + 1), "{JP=80}");
        same(finds.in("JP", now + 1).get(0).ms, 80);
        finds = finds.star(list.nodes.get(0).key, true);
        same(finds.in("JP", now + 1).get(0).ms, 300); // a star goes before speed
        Finds again = Finds.restore(finds.save());
        same(again.save(), finds.save());
        expect(again.of(list.nodes.get(0).key).star && again.of(list.nodes.get(3).key) == null, "Restored");
        // After some days nobody calls a country checked, but its servers are still the first to try.
        long later = now + Finds.FRESH_MS + 5;
        expect(again.working(later).isEmpty() && again.in("JP", later).size() == 2, "Old");
        // Silent ones go. One with a star stays without its word about the speed.
        Finds rest = again.silent(Arrays.asList(list.nodes.get(0).key, list.nodes.get(1).key));
        expect(rest.rows.size() == 1 && rest.rows.get(0).star && !rest.rows.get(0).fresh(now) && rest.working(now).isEmpty(), "Silent");
        expect(rest.silent(Collections.singleton("other")) == rest, "Nothing new");
        for (int i = 0; i < 40; i++) rest = rest.add(OpenNodes.parse(link(100 + i, "x")).nodes.get(0), "DE", i, now + i);
        expect(rest.in("DE", now + 40).size() == Finds.OF_COUNTRY && rest.rows.size() == Finds.OF_COUNTRY + 1, "No endless list");
        // Batch add and strict MOST bound.
        List<OpenNodes.Node> batchNodes = new ArrayList<>();
        List<String> batchCountries = new ArrayList<>();
        List<Integer> batchDelays = new ArrayList<>();
        String[] iso = java.util.Locale.getISOCountries();
        for (int i = 0; i < Finds.MOST + 60; i++) {
            batchNodes.add(OpenNodes.parse(link(5000 + i, "x")).nodes.get(0));
            batchCountries.add(iso[i % 40]);
            batchDelays.add(100 + i);
        }
        Finds batched = Finds.EMPTY.addBatch(batchNodes, batchCountries, batchDelays, now + 50);
        expect(batched.rows.size() == Finds.MOST, "Bounded MOST: " + batched.rows.size());
        expect(batched.of(batchNodes.get(batchNodes.size() - 1).key) != null, "O(1) lookup");
        expect(batched.of("missing") == null, "Missing key");
    }

    private static void page() throws Exception {
        // Every country of the map stands in one part of the world, and the page has a word for each.
        Set<String> once = new HashSet<>();
        for (String code : java.util.Locale.getISOCountries()) if (Countries.Region.of(code) != Countries.Region.AFRICA) expect(once.add(code), code);
        expect(once.size() > 150 && Countries.Region.of("NG") == Countries.Region.AFRICA && Countries.Region.of("UA") == Countries.Region.EUROPE, "Regions");
        Finds kept = Finds.EMPTY.add(OpenNodes.parse(link(700, "x")).nodes.get(0), "DE", 5, 10);
        kept = kept.star(kept.rows.get(0).node.key, true);
        expect(kept.without(kept.rows.get(0).node.key).rows.isEmpty() && kept.without("other").rows.size() == 1, "Nobody wants it again");
        same(Finds.near("JP", Arrays.asList("US", "KR", "DE", "JP", "TW", "XX"), 2), "[KR, TW]");
        same(Finds.near("FI", Arrays.asList("SE", "AU", "EE"), 2), "[EE, SE]");
        for (String language : new String[]{"ru", "en"}) {
            Texts.use(language);
            Map<String, Integer> claimed = new HashMap<>();
            for (String row : "JP=288 DE=659 US=2419 GB=243 AE=40 KR=69 CI=1 CH=172".split(" ")) claimed.put(row.split("=")[0], Integer.valueOf(row.split("=")[1]));
            List<Countries.Server> servers = Arrays.asList(new Countries.Server("DE", false, 900), new Countries.Server("US", false, 100), new Countries.Server(null, false, 5));
            StringBuilder order = new StringBuilder();
            for (Countries.Country row : Countries.list(servers, claimed, "JP")) order.append(row.code).append(row.checked() ? "+" : "").append(row.chosen ? "!" : "").append(' ');
            same(order, language.equals("ru") ? "US+ DE+ GB CI AE KR CH JP! " : "US+ DE+ CI JP! KR CH AE GB "); // the checked ones by speed, the others by name
            for (Countries.Order sorted : Countries.Order.values()) {
                StringBuilder codes = new StringBuilder();
                for (Countries.Country row : Countries.list(servers, claimed, "JP", sorted)) codes.append(row.code).append(' ');
                String wanted = sorted == Countries.Order.MANY ? "US DE JP GB CH KR AE CI " : sorted == Countries.Order.REGION ? language.equals("ru") ? "DE GB CH AE KR JP US CI " : "DE CH GB JP KR AE US CI "
                    : sorted == Countries.Order.NAME ? language.equals("ru") ? "GB DE CI AE KR US CH JP " : "CI DE JP KR CH AE GB US " : order.toString().replace("+", "").replace("!", "");
                same(sorted + " " + codes, sorted + " " + wanted);
            }
            Countries.Country japan = Countries.list(Collections.emptyList(), claimed, null).stream().filter(row -> row.code.equals("JP")).findFirst().get();
            expect(japan.claimed == 288 && japan.ms == 0 && japan.speed() == Countries.Speed.UNKNOWN, "Nobody has measured it");
            for (String query : new String[]{"jp", "JP", "japan", " Jap", language.equals("ru") ? "япон" : "Japan", ""}) expect(Countries.matches("JP", query), language + " " + query);
            expect(!Countries.matches("JP", "german") && !Countries.matches("JP", "an") && Countries.matches("GB", "uk") && Countries.matches("CI", "cote"), language);
            expect(Countries.matches("AE", "dubai") && Countries.matches("US", "usa") && Countries.matches("KR", "korea"), "Short names");
            same(Countries.known("iceland") + Countries.known("zzz") + Countries.known("united"), "ISnullnull");
        }
        expect(Countries.matches("DE", "герм") == false && Countries.matches("DE", "germany"), "Only the language of the app and English");
        List<Countries.Country> all = Countries.list(Collections.emptyList(), new HashMap<String, Integer>() {{
            put("DE", 10); put("JP", 20); put("US", 30);
        }}, null);
        same(Countries.filter(all, "japan").size(), 1);
        same(Countries.filter(all, "japan").get(0).code, "JP");
        same(Countries.filter(all, "").size(), 3);
    }

    /** People type what they say, and that is seldom the official name. */
    private static void words() throws Exception {
        String russian = "США US;сша US;Америка US;Соединённые Штаты US;Нью-Йорк US;Южная Корея KR;корея KR;Сеул KR;Англия GB;Великобритания GB;Лондон GB;Голландия NL;Эмираты AE;ОАЭ AE;Дубай AE;"
            + "Белоруссия BY;Молдавия MD;Токио JP;Варшава PL;ЮАР ZA;Чехия CZ;Франкфурт DE", english = "USA US;America US;South Korea KR;England GB;Britain GB;UK GB;Holland NL;Emirates AE;"
            + "Turkey TR;Czech Republic CZ;hongkong HK;Macau MO;Viet Nam VN;Ivory Coast CI;New York US;Tokyo JP";
        for (String language : new String[]{"ru", "en"}) {
            Texts.use(language);
            for (String row : (language.equals("ru") ? russian + ";" + english : english).split(";")) {
                int end = row.lastIndexOf(' ');
                expect(Countries.matches(row.substring(end + 1), row.substring(0, end)), language + " " + row);
            }
            expect(!Countries.matches("DE", "usa") && !Countries.matches("US", "holland") && !Countries.matches("KP", "seoul"), "Another country");
        }
    }

    /** What the page of one country says at the end of a search, and when it may say "connected". */
    private static void one() {
        Trouble.Reason silent = Trouble.Reason.COUNTRY_SILENT, offline = Trouble.Reason.NO_NETWORK;
        same(Countries.stage(false, false, Moment.Step.SERVERS, false, silent), "VAIN");
        same(Countries.stage(false, false, Moment.Step.SERVERS, false, offline), "REST"); // the country is not to blame
        same(Countries.stage(false, false, Moment.Step.SERVERS, true, silent), "HERE");   // no other server, and this one goes on
        same(Countries.stage(false, false, Moment.Step.SERVERS, false, null), "REST");
        same(Countries.stage(true, true, Moment.Step.SERVERS, false, null) + " " + Countries.stage(true, false, Moment.Step.SITES, false, null) + " "
            + Countries.stage(true, false, Moment.Step.SERVERS, false, null), "READING OPENING TESTING");
        same(Countries.help(Trouble.help(offline, true, true, false)), "OTHER_NETWORK");
        same(Countries.help(Trouble.help(Trouble.Reason.ENDED, true, true, false)), "null"); // the bright button is enough

        OpenNodes stranger = OpenNodes.EMPTY.add(OpenNodes.parse(link(1, "🇯🇵 a")).ofStrangers()), own = OpenNodes.EMPTY.add(OpenNodes.parse(link(1, "🇯🇵 a")));
        Finds.Found known = Finds.EMPTY.add(stranger.nodes.get(0), "JP", 90, 5).rows.get(0);
        same(Countries.seen(connected(stranger, null), null), "null"); // only its title says Japan
        same(Countries.seen(connected(stranger, null), known), "JP");  // a check has seen it a moment before
        same(Countries.seen(connected(stranger, new Exit("US", "", true)), known), "US");
        same(Countries.seen(connected(own, null), null), "JP");        // the person has written that title
        same(Countries.seen(connected(null, null), known), "null");
    }

    private static Moment.Now connected(OpenNodes nodes, Exit exit) {
        Moment.Facts facts = new Moment.Facts();
        facts.search = new AutoWay(null);
        facts.exit = exit;
        if (nodes != null) {
            facts.on = true;
            facts.nodes = nodes;
            facts.health = Health.of(nodes, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":0,\"rows\":[[0,90]],\"real\":95}"), Health.OFF, 100);
        }
        return Moment.at(facts);
    }

    public static void main(String[] args) throws Exception {
        Texts.use("ru");
        claims();
        tenThousand();
        vmess();
        closedOnly();
        lists();
        lies();
        page();
        words();
        one();
        spreadFinds();
        System.out.println("Atlas OK");
    }

    private static void spreadFinds() throws IOException {
        long now = 1_000 * Finds.FRESH_MS;
        Finds finds = Finds.EMPTY;
        for (int i = 0; i < 40; i++) {
            finds = finds.add(OpenNodes.parse(link(200 + i, "🇯🇵 s" + i)).nodes.get(0), "JP", 90 + (i % 20), now);
        }
        String starKey = finds.rows.get(10).node.key;
        finds = finds.star(starKey, true);
        // Star stays first regardless of device seed; non-stars vary between devices.
        List<Finds.Found> a = finds.in("JP", now, 101L);
        List<Finds.Found> b = finds.in("JP", now, 202L);
        expect(a.get(0).node.key.equals(starKey) && b.get(0).node.key.equals(starKey), "Star exact");
        expect(!a.get(1).node.key.equals(b.get(1).node.key) || !a.get(2).node.key.equals(b.get(2).node.key), "Spread");
        // Atlas.servers with seed returns different subsets for large countries.
        Atlas.Maker maker = new Atlas.Maker();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 300; i++) sb.append(link(500 + i, "🇩🇪 d" + i)).append('\n');
        maker.add(sb.toString());
        Atlas.Packed packed = maker.pack(10);
        Atlas atlas = Atlas.open(packed.head);
        List<OpenNodes.Node> s1 = atlas.servers("DE", body(packed), 20, node -> true, 303L);
        List<OpenNodes.Node> s2 = atlas.servers("DE", body(packed), 20, node -> true, 404L);
        expect(s1.size() == 20 && s2.size() == 20 && !s1.get(0).key.equals(s2.get(0).key), "Atlas spread");
    }
}
