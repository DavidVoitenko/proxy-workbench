// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;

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

        String[] many = new String[150];
        for (int i = 0; i < many.length; i++) many[i] = (i < 140 ? "1.0.0." : "5.0.0.") + i;
        reserve = Reserve.EMPTY.fill(servers(many), open, 1);
        expect(reserve.list.nodes.size() == Reserve.SIZE && order(reserve).startsWith("5.0.0.140 ") && order(reserve).endsWith(" 1.0.0.89"));

        List<PublicLists.Source> lists = PublicLists.read(read("../../proxy_workbench/unblock/public_sources.json"));
        for (String name : Reserve.SOURCES) expect(lists.stream().anyMatch(source -> source.id.equals(name)));
        String desktop = read("../../proxy_workbench/unblock/service_auto.py");
        expect(desktop.contains("RESERVE_SOURCES = ('" + String.join("', '", Reserve.SOURCES) + "')"));
        System.out.println("Reserve OK");
    }
}
