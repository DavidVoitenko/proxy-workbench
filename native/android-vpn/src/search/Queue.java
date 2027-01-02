// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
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
            if (Arrays.asList("hysteria2", "tuic", "shadowquic").contains(type) || Boolean.TRUE.equals(node.options.get("quic"))) return DATAGRAMS;
            if (type.equals("wireguard") || type.equals("openvpn")) return TUNNEL;
            if (node.options.containsKey("reality-opts")) return REALITY;
            if (type.equals("ss")) {
                String plugin = String.valueOf(node.options.get("plugin"));
                Object rawOpts = node.options.get("plugin-opts");
                String mode = rawOpts instanceof Map ? String.valueOf(((Map<?, ?>) rawOpts).get("mode")) : "";
                if (plugin.equals("shadow-tls") || plugin.equals("restls") || mode.equals("tls")) return TLS;
                if (mode.equals("websocket")) return CARRIED;
            }
            boolean secure = Boolean.TRUE.equals(node.options.get("tls")) || Arrays.asList("trojan", "anytls", "trusttunnel").contains(type);
            if (!secure) return PLAIN;
            return Arrays.asList("ws", "grpc", "h2", "http", "xhttp").contains(network) ? CARRIED : TLS;
        }
    }

    /** What a look at the network has shown. False is also "nobody knows". */
    static final class Sight {
        static final Sight NOTHING = new Sight(false, false);
        final boolean noDatagrams, cuts, afterSilent;
        Sight(boolean noDatagrams, boolean cuts) {
            this(noDatagrams, cuts, false);
        }
        Sight(boolean noDatagrams, boolean cuts, boolean afterSilent) {
            this.noDatagrams = noDatagrams;
            this.cuts = cuts;
            this.afterSilent = afterSilent;
        }

        /** Updates the sight from a completed wave of tested servers. */
        Sight observe(List<OpenNodes.Node> tested, Set<String> answeredKeys, Set<String> cutKeys) {
            int udpTested = 0, udpAnswered = 0, tcpAnswered = 0;
            for (OpenNodes.Node node : tested) {
                boolean isUdp = datagrams(node);
                boolean answered = answeredKeys.contains(node.key);
                if (isUdp) {
                    udpTested++;
                    if (answered) udpAnswered++;
                } else if (answered) {
                    tcpAnswered++;
                }
            }
            boolean nextNoDatagrams = udpAnswered > 0 ? false : (udpTested >= 4 && tcpAnswered >= 1 ? true : noDatagrams);
            boolean nextCuts = cuts || !cutKeys.isEmpty();
            return new Sight(nextNoDatagrams, nextCuts, afterSilent);
        }
    }

    private static final Kind[] SILENT_ORDER = {Kind.REALITY, Kind.DATAGRAMS, Kind.TLS, Kind.PLAIN, Kind.CARRIED, Kind.TUNNEL};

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
        return order(nodes, worked, sight, passes, seed, Collections.emptyMap(), 0);
    }

    /** Same as above. Inside every kind, servers of a hosting company that is closed in this network come later, see Hosting. */
    static List<OpenNodes.Node> order(Collection<OpenNodes.Node> nodes, java.util.function.Predicate<String> worked, Sight sight, Kind passes, long seed,
                                      Map<Long, Hosting.Row> hosts, long now) {
        List<OpenNodes.Node> first = new ArrayList<>(), last = new ArrayList<>();
        Map<Kind, List<OpenNodes.Node>> kinds = new EnumMap<>(Kind.class);
        for (OpenNodes.Node node : nodes) {
            if (worked.test(node.key)) first.add(node);
            else kinds.computeIfAbsent(Kind.of(node), kind -> new ArrayList<>()).add(node);
        }
        List<List<OpenNodes.Node>> rows = new ArrayList<>();
        Kind[] sequence = sight.afterSilent ? SILENT_ORDER : Kind.values();
        for (Kind kind : sequence) {
            List<OpenNodes.Node> group = kinds.get(kind);
            if (group == null || group.isEmpty()) continue;
            boolean closed = sight.noDatagrams && (kind == Kind.DATAGRAMS || kind == Kind.TUNNEL);
            if (closed) last.addAll(spread(group, seed, hosts, now));
            // One connection for everything is stopped less often than many.
            else if (!sight.afterSilent && sight.cuts && (kind == Kind.DATAGRAMS || kind == Kind.CARRIED)) rows.add(0, spread(group, seed, hosts, now));
            else rows.add(spread(group, seed, hosts, now));
        }
        // After a silent wave, do not double-slot a stale kind that failed to answer.
        if (!sight.afterSilent) {
            // The kind that has passed here goes first and has two places in every turn, so the others are not held up for long.
            for (List<OpenNodes.Node> row : new ArrayList<>(rows)) if (Kind.of(row.get(0)) == passes) {
                rows.remove(row);
                List<OpenNodes.Node> odd = new ArrayList<>(), even = new ArrayList<>();
                for (int i = 0; i < row.size(); i++) (i % 2 == 0 ? odd : even).add(row.get(i));
                rows.add(0, even);
                rows.add(0, odd);
            }
        }
        for (int turn = 0, left = nodes.size() - first.size() - last.size(); left > 0; turn++)
            for (List<OpenNodes.Node> row : rows) if (turn < row.size()) {
                first.add(row.get(turn));
                left--;
            }
        first.addAll(last);
        return first;
    }

    /** Prefers SS-2022 over legacy SS/bare VMess inside PLAIN, and AmneziaWG over raw WireGuard inside TUNNEL. */
    private static int variantRank(OpenNodes.Node node) {
        String type = node.kind();
        if (type.equals("ss")) {
            String cipher = String.valueOf(node.options.get("cipher")).toLowerCase(java.util.Locale.ROOT);
            return cipher.startsWith("2022-blake3-") ? 0 : 1;
        }
        if (type.equals("wireguard")) {
            return node.options.containsKey("amnezia-wg-option") ? 0 : 1;
        }
        return Kind.of(node) == Kind.PLAIN ? 1 : 0;
    }

    /** The usual port first, because strict networks close the others, and every neighbourhood before the second server of any. */
    private static List<OpenNodes.Node> spread(List<OpenNodes.Node> nodes, long seed, Map<Long, Hosting.Row> hosts, long now) {
        List<OpenNodes.Node> rows = new ArrayList<>(nodes);
        if (seed != 0L) rows.sort((a, b) -> Spread.compare(seed, a.key, b.key));
        Map<String, Integer> seen = new HashMap<>(), turn = new HashMap<>();
        for (OpenNodes.Node node : rows)
            turn.put(node.key, seen.merge(((String) node.options.get("server")).replaceFirst("[.:][^.:]*$", "") + usual(node), 1, Integer::sum));
        // Somebody on the way could take the place of a server that proves nothing, so such a one waits for the others.
        java.util.Comparator<OpenNodes.Node> order = java.util.Comparator.comparing(OpenNodes.Node::unverified)
            .thenComparing(node -> turn.get(node.key))
            .thenComparing(node -> !usual(node))
            .thenComparingInt(Queue::variantRank);
        if (seed != 0L) order = order.thenComparing((a, b) -> Spread.compare(seed, a.key, b.key));
        rows.sort(order);
        if (hosts.isEmpty()) return rows;
        // Whose network it is says nothing about who answers there, so a server without a proof goes on waiting.
        List<OpenNodes.Node> sure = new ArrayList<>(), others = new ArrayList<>();
        for (OpenNodes.Node node : rows) (node.unverified() ? others : sure).add(node);
        List<OpenNodes.Node> result = new ArrayList<>(Hosting.order(sure, node -> node.name, hosts, now));
        result.addAll(Hosting.order(others, node -> node.name, hosts, now));
        return result;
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
