// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/** The memory of hosting companies, with the cases of the computer: tests/fixtures/hosting_memory.json. */
public final class HostingTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected, Object why) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError(why + "\nExpected " + expected + "\nReceived " + actual);
    }

    /** The files of cases have thousandths, because Json reads whole numbers only. */
    private static double real(Object value) { return (Long) value / 1000.0; }

    private static Map<Long, Hosting.Row> known(Object value) {
        Map<Long, Hosting.Row> found = new LinkedHashMap<>();
        for (Map.Entry<String, Object> row : Json.object(value).entrySet()) {
            List<?> parts = (List<?>) row.getValue();
            found.put(Long.parseLong(row.getKey()), new Hosting.Row(real(parts.get(0)), real(parts.get(1)), (Long) parts.get(2)));
        }
        return found;
    }

    private static String shown(Map<Long, Hosting.Row> rows) {
        List<String> lines = new ArrayList<>();
        for (Map.Entry<Long, Hosting.Row> row : rows.entrySet())
            lines.add(String.format(Locale.ROOT, "%d %.2f %.2f %d", row.getKey(), row.getValue().good, row.getValue().expected, row.getValue().at));
        Collections.sort(lines);
        return lines.toString();
    }

    private static void rules(Map<String, Object> cases) {
        for (Object item : Json.list(cases, "titles")) {
            List<?> row = (List<?>) item;
            same(Hosting.number((String) row.get(0)), row.get(1) == null ? 0L : row.get(1), row);
            same(Hosting.shown((String) row.get(0)), row.get(2), row);
        }
        for (Object item : Json.list(cases, "looks")) {
            Map<String, Object> look = Json.object(item);
            List<Long> numbers = new ArrayList<>();
            List<Hosting.Outcome> outcomes = new ArrayList<>();
            for (Object row : Json.list(look, "rows")) {
                Object number = ((List<?>) row).get(0);
                numbers.add(number == null ? 0L : (Long) number);
                outcomes.add(Hosting.Outcome.valueOf(((String) ((List<?>) row).get(1)).toUpperCase(Locale.ROOT)));
            }
            same(shown(Hosting.learn(known(look.get("known")), numbers, outcomes, Json.number(look, "now"))), shown(known(look.get("then"))), look.get("why"));
        }
        for (Object item : Json.list(cases, "worth")) {
            Map<String, Object> row = Json.object(item);
            expect(Math.abs(Hosting.worth(known(row.get("known")), Json.number(row, "of"), Json.number(row, "now")) - real(row.get("then"))) < .001);
        }
        for (Object item : Json.list(cases, "orders")) {
            Map<String, Object> row = Json.object(item);
            List<?> given = Json.list(row, "items");
            List<Integer> places = new ArrayList<>();
            for (int i = 0; i < given.size(); i++) places.add(i);
            same(Hosting.order(places, at -> given.get(at) == null ? "x" : "x \u00B7 AS" + given.get(at), known(row.get("known")), Json.number(row, "now")),
                Json.list(row, "then"), row.get("why"));
        }
    }

    private static void memory() {
        long now = 1_800_000_000L;
        Map<Long, Hosting.Row> rows = new LinkedHashMap<>();
        rows.put(24940L, new Hosting.Row(1.5, 6.25, now));
        Hosting all = new Hosting().put("home", rows);
        same(shown(Hosting.read(all.save()).of("home", now)), shown(rows), "read again");
        same(shown(Hosting.read(all.save().replace("\n", "\r\n")).of("home", now)), shown(rows), "read CRLF");
        same(Hosting.shown(null), "", "null title");
        expect(all.of("home", now + 14 * 86_400).isEmpty() && all.of("other", now).isEmpty() && all.of(null, now).isEmpty());
        expect(Hosting.read("home 0 1 2 3\nhome 4294967296 1 2 3\nhome 1 x 2 3\nhome 24940 1 -2 3\nhome\n\nho me 1 1 1 1\n").size() == 0);
        expect(Hosting.read(new String(new char[70_000])).size() == 0 && Hosting.read(null).size() == 0);
        Hosting guarded = new Hosting().put(null, rows).put("", rows).put("bad net", rows).put("home", null);
        expect(guarded.size() == 0 && guarded.save().isEmpty());
        for (int i = 0; i < 40; i++) all.put("net" + i, rows);
        expect(all.size() == 24 && all.of("home", now).isEmpty() && !all.of("net39", now).isEmpty());
    }

    /** In the queue of the phone: only inside a kind, and never past the proof of who a server is. */
    private static void queue() {
        long now = 1_800_000_000L;
        List<OpenNodes.Node> all = OpenNodes.parse(String.join("\n",
            "trojan://x@1.0.0.1:443?sni=a.example#a1%20%C2%B7%20AS1", "trojan://x@1.0.1.1:443?sni=a.example#a2%20%C2%B7%20AS1",
            "trojan://x@2.0.0.1:443?sni=a.example#b1%20%C2%B7%20AS2", "trojan://x@3.0.0.1:443?sni=a.example&allowInsecure=1#c1%20%C2%B7%20AS3",
            "ss://YWVzLTI1Ni1nY206eA@5.0.0.1:443#p1%20%C2%B7%20AS1")).nodes;
        Map<Long, Hosting.Row> hosts = new LinkedHashMap<>();
        hosts.put(1L, new Hosting.Row(0, 9, now));
        hosts.put(3L, new Hosting.Row(9, 1, now));
        List<String> names = new ArrayList<>();
        for (OpenNodes.Node node : Queue.order(all, key -> false, Queue.Sight.NOTHING, null, 0, hosts, now)) names.add(Hosting.shown(node.name));
        same(names, "[b1, p1, a1, a2, c1]", "a closed company waits, an unproven server waits longer, and every kind keeps its turn");
        expect(names.size() == all.size());
        same(Queue.order(all, key -> false, Queue.Sight.NOTHING, null, 0, Collections.emptyMap(), now).get(0).name, "a1 \u00B7 AS1", "nothing learned");
        expect(Task.Marks.parse("\uD83C\uDDE9\uD83C\uDDEA Germany 120 ms \u00B7 24 h \u00B7 15.5 Mbps \u00B7 AS24940").speedKbps == 15_500);
    }

    public static void main(String[] args) throws Exception {
        rules(Json.read(new String(Files.readAllBytes(Paths.get("../../tests/fixtures/hosting_memory.json")), StandardCharsets.UTF_8)));
        memory();
        queue();
    }
}
