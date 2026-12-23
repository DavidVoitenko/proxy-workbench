// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * The order in which servers of strangers are tested. A search has less than a minute, and a network may close a whole
 * kind of them: some let no datagrams through, others stop a foreign connection after its first kilobytes. So every kind
 * has its turn before the second server of any, and what this network was seen to close comes last. Nothing is left out.
 */
final class Queue {
    /** By what the network sees, the ones that look like ordinary sites first. */
    enum Kind {
        REALITY,        // TLS with the certificate of another site
        CARRIED,        // inside web requests, which also pass a delivery network
        TLS,
        DATAGRAMS,      // Hysteria2 and TUIC
        PLAIN,          // looks like nothing at all, which some filters look for
        TUNNEL;         // WireGuard, easy to recognise

        static Kind of(OpenNodes.Node node) {
            String type = node.kind(), network = String.valueOf(node.options.get("network"));
            if (type.equals("hysteria2") || type.equals("tuic")) return DATAGRAMS;
            if (type.equals("wireguard")) return TUNNEL;
            if (node.options.containsKey("reality-opts")) return REALITY;
            boolean secure = Boolean.TRUE.equals(node.options.get("tls")) || type.equals("trojan") || type.equals("anytls");
            if (!secure) return PLAIN;
            return Arrays.asList("ws", "grpc", "h2", "http", "xhttp").contains(network) ? CARRIED : TLS;
        }
    }

    /** What a look at the network has shown. False is also "nobody knows". */
    static final class Sight {
        static final Sight NOTHING = new Sight(false, false);
        final boolean noDatagrams, cuts;
        Sight(boolean noDatagrams, boolean cuts) {
            this.noDatagrams = noDatagrams;
            this.cuts = cuts;
        }
    }

    private Queue() { }

    static List<OpenNodes.Node> order(Collection<OpenNodes.Node> nodes, java.util.function.Predicate<String> worked, Sight sight) {
        return order(nodes, worked, sight, null);
    }

    /** `worked` has carried a connection on this phone. `passes` is the kind that did in this very network the last time, or null. */
    static List<OpenNodes.Node> order(Collection<OpenNodes.Node> nodes, java.util.function.Predicate<String> worked, Sight sight, Kind passes) {
        return order(nodes, worked, sight, passes, 0L);
    }

    /** Same as above, spreading unknown servers with `seed` within each kind and neighbourhood turn when `seed != 0`. */
    static List<OpenNodes.Node> order(Collection<OpenNodes.Node> nodes, java.util.function.Predicate<String> worked, Sight sight, Kind passes, long seed) {
        List<OpenNodes.Node> first = new ArrayList<>(), last = new ArrayList<>();
        Map<Kind, List<OpenNodes.Node>> kinds = new EnumMap<>(Kind.class);
        for (OpenNodes.Node node : nodes) {
            if (worked.test(node.key)) first.add(node);
            else kinds.computeIfAbsent(Kind.of(node), kind -> new ArrayList<>()).add(node);
        }
        List<List<OpenNodes.Node>> rows = new ArrayList<>();
        for (Map.Entry<Kind, List<OpenNodes.Node>> row : kinds.entrySet()) {
            boolean closed = sight.noDatagrams && (row.getKey() == Kind.DATAGRAMS || row.getKey() == Kind.TUNNEL);
            if (closed) last.addAll(spread(row.getValue(), seed));
            // One connection for everything is stopped less often than many.
            else if (sight.cuts && (row.getKey() == Kind.DATAGRAMS || row.getKey() == Kind.CARRIED)) rows.add(0, spread(row.getValue(), seed));
            else rows.add(spread(row.getValue(), seed));
        }
        // The kind that has passed here goes first and has two places in every turn, so the others are not held up for long.
        for (List<OpenNodes.Node> row : new ArrayList<>(rows)) if (Kind.of(row.get(0)) == passes) {
            rows.remove(row);
            List<OpenNodes.Node> odd = new ArrayList<>(), even = new ArrayList<>();
            for (int i = 0; i < row.size(); i++) (i % 2 == 0 ? odd : even).add(row.get(i));
            rows.add(0, even);
            rows.add(0, odd);
        }
        for (int turn = 0, left = nodes.size() - first.size() - last.size(); left > 0; turn++)
            for (List<OpenNodes.Node> row : rows) if (turn < row.size()) {
                first.add(row.get(turn));
                left--;
            }
        first.addAll(last);
        return first;
    }

    /** The usual port first, because strict networks close the others, and every neighbourhood before the second server of any. */
    private static List<OpenNodes.Node> spread(List<OpenNodes.Node> nodes, long seed) {
        List<OpenNodes.Node> rows = new ArrayList<>(nodes);
        if (seed != 0L) rows.sort((a, b) -> Spread.compare(seed, a.key, b.key));
        Map<String, Integer> seen = new HashMap<>(), turn = new HashMap<>();
        for (OpenNodes.Node node : rows)
            turn.put(node.key, seen.merge(((String) node.options.get("server")).replaceFirst("[.:][^.:]*$", "") + usual(node), 1, Integer::sum));
        // Somebody on the way could take the place of a server that proves nothing, so such a one waits for the others.
        java.util.Comparator<OpenNodes.Node> order = java.util.Comparator.comparing(OpenNodes.Node::unverified)
            .thenComparing(node -> turn.get(node.key)).thenComparing(node -> !usual(node));
        if (seed != 0L) order = order.thenComparing((a, b) -> Spread.compare(seed, a.key, b.key));
        rows.sort(order);
        return rows;
    }

    static boolean usual(OpenNodes.Node node) { return Long.valueOf(443).equals(node.options.get("port")); }

    /** Whether it needs datagrams. A strict network closes them before anything else. */
    static boolean datagrams(OpenNodes.Node node) {
        Kind kind = Kind.of(node);
        return kind == Kind.DATAGRAMS || kind == Kind.TUNNEL;
    }

    /** What several lists have brought so far. */
    static final class Stock {
        private final Set<String> keys = new HashSet<>();
        final List<OpenNodes.Node> nodes = new ArrayList<>();
        private int lists, datagrams;

        void add(OpenNodes.Import list) {
            lists++;
            for (OpenNodes.Node node : list.nodes) if (keys.add(node.key)) {
                nodes.add(node);
                if (datagrams(node)) datagrams++;
            }
        }

        /** One list often has servers of one kind only, and then a network that closes this kind closes all of them. */
        boolean enough() { return lists >= 4 || lists >= 2 && datagrams >= 10 && nodes.size() - datagrams >= 30; }
    }
}
