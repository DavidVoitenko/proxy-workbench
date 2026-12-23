// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/** The servers for a day when only approved sites open. tests/desktop/phone.json holds the answers of the desktop. */
public final class ReserveTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static String read(String path) throws Exception { return new String(Files.readAllBytes(Paths.get(path)), StandardCharsets.UTF_8); }

    private static List<OpenNodes.Node> servers(String... hosts) {
        List<OpenNodes.Node> nodes = new ArrayList<>();
        for (String host : hosts) nodes.addAll(OpenNodes.parse("trojan://x@" + host + ":1#" + host).nodes);
        return nodes;
    }

    private static String order(Reserve reserve) {
        List<String> hosts = new ArrayList<>();
        for (OpenNodes.Node node : reserve.list.nodes) hosts.add((String) node.options.get("server"));
        return String.join(" ", hosts);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static String row(String id, String region, String purpose, int nodes) {
        return "{\"id\":\"" + id + "\",\"homepage\":\"https://a.example\",\"region\":\"" + region + "\",\"purpose\":\"" + purpose
            + "\",\"checked\":\"2026-12-22\",\"nodes\":" + nodes + ",\"url\":\"https://a.example/" + id + "\",\"mirrors\":[],\"format\":\"links\"}";
    }

    private static List<String> names(List<PublicLists.Source> all, String country) {
        List<String> names = new ArrayList<>();
        for (PublicLists.Source source : Reserve.sources(all, country)) names.add(source.id);
        return names;
    }

    public static void main(String[] args) throws Exception {
        Approved approved = new Approved(read("../../proxy_workbench/unblock/" + Approved.FILE));
        int covered = 0;
        for (Map.Entry<String, Object> row : Json.object(Json.read(read("tests/desktop/phone.json")).get("approved")).entrySet()) {
            if (approved.covers(row.getKey()) != (Boolean) row.getValue()) throw new AssertionError(row.getKey());
            if ((Boolean) row.getValue()) covered++;
        }
        expect(covered > 100 && !approved.covers("ya.ru") && !approved.covers("5.45"));

        Predicate<String> open = host -> host.startsWith("5.");
        Reserve reserve = Reserve.EMPTY;
        expect(reserve.list.nodes.isEmpty() && Reserve.due(0, reserve.at, 1000));
        expect(reserve.fill(new ArrayList<>(), open, 1000) == reserve); // a day without a living server changes nothing
        reserve = reserve.fill(servers("1.1.1.1", "2.2.2.2", "5.0.0.1", "3.3.3.3", "5.0.0.2"), open, 1000);
        same(order(reserve), "5.0.0.1 5.0.0.2 1.1.1.1 2.2.2.2 3.3.3.3");
        expect(reserve.approved.size() == 2 && reserve.list.strangers.size() == 5 && reserve.at == 1000);
        expect(!Reserve.due(5, 1000, 1000 + Reserve.DAY - 1) && Reserve.due(5, 1000, 1000 + Reserve.DAY) && Reserve.due(5, 1000, 999));

        // One that has worked goes before the unknown ones, but not before an approved address.
        reserve = reserve.mark(reserve.list.nodes.get(3).key);
        same(order(reserve), "5.0.0.1 5.0.0.2 2.2.2.2 1.1.1.1 3.3.3.3");
        expect(reserve.mark("unknown") == reserve && reserve.approved.size() == 2);
        // The codes of a computer. What is here stays, and the date is still that of the collection.
        Reserve before = reserve;
        reserve = reserve.merge(servers("4.4.4.4", "1.1.1.1", "5.0.0.3"), open, 5000);
        same(order(reserve), "5.0.0.1 5.0.0.2 5.0.0.3 2.2.2.2 1.1.1.1 3.3.3.3 4.4.4.4");
        expect(reserve.at == 1000 && reserve.merge(servers("4.4.4.4"), open, 9) == reserve && before.list.nodes.size() == 5);
        expect(Reserve.EMPTY.merge(servers("4.4.4.4"), open, 5000).at == 5000);

        Reserve restored = Reserve.restore(reserve.save());
        same(order(restored), order(reserve));
        expect(restored.at == 1000 && restored.approved.equals(reserve.approved) && restored.list.strangers.size() == 7);
        same(order(restored.fill(servers("3.3.3.3", "2.2.2.2"), open, 9000)), "2.2.2.2 3.3.3.3"); // it still knows which one has worked

        // Strict networks close other ports and all datagrams, so those servers wait behind the others of their rank.
        List<OpenNodes.Node> ports = new ArrayList<>();
        for (String link : new String[]{"hysteria2://x@6.0.0.1:443?sni=a.example", "trojan://x@6.0.0.2:8443", "trojan://x@6.0.0.3:443", "trojan://x@5.0.0.9:8443", "trojan://x@5.0.0.8:443"})
            ports.addAll(OpenNodes.parse(link).nodes);
        same(order(Reserve.EMPTY.fill(ports, open, 1)), "5.0.0.8 5.0.0.9 6.0.0.3 6.0.0.1 6.0.0.2");
        // Servers that have answered in a search take the places of those that nobody has seen alive for long.
        String[] old = new String[Reserve.SIZE];
        for (int i = 0; i < old.length; i++) old[i] = "1.0.1." + i;
        reserve = Reserve.EMPTY.fill(servers(old), open, 1).mark(servers("1.0.1.99").get(0).key).alive(servers("7.7.7.7", "1.0.1.50"), open, 5000);
        expect(order(reserve).startsWith("1.0.1.99 7.7.7.7 1.0.1.50 1.0.1.0 ") && reserve.list.nodes.size() == Reserve.SIZE && reserve.at == 1);
        expect(reserve.alive(new ArrayList<>(), open, 1) == reserve);

        String[] many = new String[150];
        for (int i = 0; i < many.length; i++) many[i] = (i < 140 ? "1.0.0." : "5.0.0.") + i;
        reserve = Reserve.EMPTY.fill(servers(many), open, 1);
        expect(reserve.list.nodes.size() == Reserve.SIZE && order(reserve).startsWith("5.0.0.140 ") && order(reserve).endsWith(" 1.0.0.89"));

        // Every approved subnet has its turn before the second server of any.
        same(order(Reserve.EMPTY.fill(servers("5.0.0.1", "5.0.0.2", "1.1.1.1", "5.0.0.3", "5.0.1.1", "5.0.1.2", "5.0.2.1"), open, 1)),
            "5.0.0.1 5.0.1.1 5.0.2.1 5.0.0.2 5.0.1.2 5.0.0.3 1.1.1.1");
        // Names become addresses while somebody still answers for them, and then the lists can judge them too.
        Map<String, String> found = new java.util.HashMap<>();
        found.put("one.example", "5.0.0.7");
        found.put("two.example", "1.0.0.7");
        OpenNodes named = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@two.example:1#b\ntrojan://x@one.example:1#a\ntrojan://x@lost.example:1#c").ofStrangers());
        OpenNodes placed = Reserve.pinned(named, found);
        reserve = Reserve.EMPTY.fill(placed.nodes, open, 1);
        same(order(reserve), "5.0.0.7 1.0.0.7 lost.example");
        expect(reserve.approved.size() == 1 && reserve.list.nodes.get(0).options.get("sni").equals("one.example") && placed.strangers.size() == 3);
        // The same change as on the desktop in every kind of link.
        int kinds = 0;
        for (Object row : Json.list(Json.read(read("tests/desktop/phone.json")), "pinned")) {
            Map<String, Object> pair = Json.object(row), node = Json.object(pair.get("node"));
            OpenNodes.Node here = OpenNodes.Node.build(node, "x"), there = OpenNodes.Node.build(Json.object(pair.get("pinned")), "x");
            if (!here.at("198.51.100.77").key.equals(there.key)) throw new AssertionError(Json.text(node) + "\nExpected " + Json.text(there.outbound())
                + "\nReceived " + Json.text(here.at("198.51.100.77").outbound()));
            kinds++;
        }
        expect(kinds > 50);

        List<PublicLists.Source> lists = PublicLists.read(read("../../proxy_workbench/unblock/public_sources.json"));
        // The desktop reads every list that the catalog names for the phone, and maybe one more: a phone tests fewer servers a day.
        String desktop = read("../../proxy_workbench/unblock/service/reserve.py").split("RESERVE_SOURCES = ")[1].split("\\)")[0];
        expect(names(lists, "").size() > 2);
        for (String name : names(lists, "")) expect(desktop.contains("'" + name + "'"));
        for (PublicLists.Source source : lists) if (source.region.matches("[a-z]{2}")) {
            boolean made = lists.stream().anyMatch(other -> other.region.equals(source.region) && other.purpose.equals("whitelist"));
            expect(names(lists, source.region).isEmpty() != made);
        }
        expect(names(lists, "de").isEmpty());
        // A list for another country needs no change here.
        String more = "{\"sources\":[" + row("a-open", "aa", "blocked", 150) + "," + row("a-day", "aa", "whitelist", 60) + "," + row("a-small", "aa", "blocked", 90)
            + "," + row("b-day", "bb", "whitelist", 900) + "," + row("c-open", "cc", "blocked", 9) + "," + row("world", "any", "blocked", 9) + "]}";
        List<PublicLists.Source> all = PublicLists.all(read("../../proxy_workbench/unblock/public_sources.json"));
        expect(all.size() == lists.size() + 1 && all.get(0).id.equals("proxy-workbench-fresh")); // the list that GitHub checks
        expect(PublicLists.suited(all, "", false).get(0) == all.get(0));
        same(names(PublicLists.read(more), "aa"), "[a-day, a-small]");
        same(names(PublicLists.read(more), "bb"), "[b-day]");
        same(names(PublicLists.read(more), "cc"), "[]");
        same(names(PublicLists.read(more), ""), "[a-day, a-small, b-day]");
        // Manual "Get ready" falls back to suited general lists outside whitelist regions, while keeping Reserve.sources() empty.
        List<PublicLists.Source> ruFull = Reserve.prepareSources(all, "ru", false);
        List<PublicLists.Source> ruSmall = Reserve.prepareSources(all, "ru", true);
        expect(!ruFull.isEmpty() && ruFull.stream().anyMatch(s -> s.purpose.equals("whitelist")));
        expect(!ruSmall.isEmpty() && ruSmall.stream().allMatch(s -> s.purpose.equals("whitelist")));
        List<PublicLists.Source> deFull = Reserve.prepareSources(all, "de", false);
        List<PublicLists.Source> deSmall = Reserve.prepareSources(all, "de", true);
        expect(Reserve.sources(all, "de").isEmpty());
        expect(!deFull.isEmpty() && deFull.get(0).id.equals("proxy-workbench-fresh"));
        expect(!deSmall.isEmpty() && deSmall.get(0).id.equals("proxy-workbench-fresh"));
        List<PublicLists.Source> irFull = Reserve.prepareSources(all, "ir", false);
        expect(!irFull.isEmpty() && irFull.stream().anyMatch(s -> s.region.equals("ir")));
        expect(irFull.stream().anyMatch(s -> s.id.equals("proxy-workbench-fresh")));

        // 1300 servers in a first list: some() caps the parse work, Atlas indexes all of them.
        StringBuilder hugeList = new StringBuilder();
        for (int i = 0; i < 1300; i++) {
            hugeList.append("trojan://pw").append(i).append("@198.51.100.").append(i % 250 + 1)
                .append(':').append(1000 + i).append("#S").append(i).append('\n');
        }
        String sampled = PublicLists.some(hugeList.toString());
        expect(sampled.trim().split("[\r\n]+").length == PublicLists.LINES);
        OpenNodes.Import sampledImport = OpenNodes.parse(sampled).ofStrangers();
        expect(sampledImport.nodes.size() == PublicLists.LINES);
        expect(Queue.order(sampledImport.nodes, key -> false, Queue.Sight.NOTHING).size() == PublicLists.LINES);
        Atlas.Maker maker = new Atlas.Maker();
        maker.add(hugeList.toString());
        expect(maker.size() == 1300);

        // 100 valid nodes whose combined JSON exceeds OpenNodes.MAX_BYTES must not fail Reserve.merge().
        char[] padA = new char[8000];
        java.util.Arrays.fill(padA, 'a');
        char[] padB = new char[3000];
        java.util.Arrays.fill(padB, 'b');
        String longPassword = new String(padA);
        String longPath = "/" + new String(padB);
        List<OpenNodes.Node> large = new ArrayList<>();
        for (int i = 0; i < Reserve.SIZE; i++) {
            Map<String, Object> raw = new java.util.LinkedHashMap<>();
            raw.put("type", "trojan");
            raw.put("server", "1.0.2." + (i + 1));
            raw.put("port", 443L);
            raw.put("password", longPassword);
            raw.put("network", "ws");
            Map<String, Object> ws = new java.util.LinkedHashMap<>();
            ws.put("path", longPath);
            raw.put("ws-opts", ws);
            large.add(OpenNodes.Node.build(raw, "L" + i));
        }
        expect(Reserve.EMPTY.merge(large, open, 1).list.nodes.size() == Reserve.SIZE);
        expect(!Reserve.due(5, 1000, 1000 + Reserve.DAY + 599, 600));
        expect(Reserve.due(5, 1000, 1000 + Reserve.DAY + 600, 600));
        expect(!Reserve.due(5, 1000, 1000 + Reserve.DAY + Spread.JITTER_S - 1, Spread.JITTER_S + 9999));
        expect(Reserve.due(5, 1000, 1000 + Reserve.DAY + Spread.JITTER_S, Spread.JITTER_S + 9999));
        System.out.println("Reserve OK");
    }
}
