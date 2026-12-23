// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Predicate;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * Servers of strangers for a day when only approved sites open and nothing can be downloaded, as class Reserve of
 * proxy_workbench/unblock/service/auto.py. An approved address is the best sign that a server will open then, but
 * some pass for a reason nobody here knows, so every live server is kept and the likely ones only come first.
 */
public final class Reserve {
    static final int SIZE = 100;
    static final long DAY = 86_400;
    static final int TESTS = 200; // servers of the lists that one collection may have to test
    public static final Reserve EMPTY = new Reserve(OpenNodes.EMPTY, Collections.emptySet(), Collections.emptySet(), 0);

    final OpenNodes list;           // in the order to try them
    final Set<String> approved;     // keys at approved addresses
    private final Set<String> worked; // keys that have carried a connection
    final long at;                  // Unix time of the last collection, or 0

    private Reserve(OpenNodes list, Set<String> approved, Set<String> worked, long at) {
        this.list = list;
        this.approved = approved;
        this.worked = worked;
        this.at = at;
    }

    private static Reserve order(Collection<OpenNodes.Node> nodes, Predicate<String> open, Set<String> worked, long at) {
        Set<String> approved = new HashSet<>();
        Map<String, Integer> turn = new HashMap<>(), seen = new HashMap<>();
        for (OpenNodes.Node node : nodes) {
            String server = (String) node.options.get("server");
            if (!open.test(server)) continue;
            approved.add(node.key);
            // The lists err by whole subnets, and a search has only seconds, so every subnet has its turn before the
            // second server of any.
            turn.put(node.key, seen.merge(server.replaceFirst("[.:][^.:]*$", ""), 1, Integer::sum));
        }
        List<OpenNodes.Node> rows = new ArrayList<>(nodes);
        rows.sort(java.util.Comparator.comparing((OpenNodes.Node node) -> !approved.contains(node.key))
            .thenComparing(node -> !worked.contains(node.key))
            // Such networks were seen to close other ports and all datagrams, and a search has only seconds.
            .thenComparing(node -> !Queue.usual(node) || Queue.datagrams(node)).thenComparing(node -> turn.getOrDefault(node.key, 0)));
        rows = rows.subList(0, Math.min(SIZE, rows.size()));
        approved.retainAll(keys(rows));
        return new Reserve(list(rows), approved, worked, at);
    }

    private static Set<String> keys(Collection<OpenNodes.Node> nodes) {
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : nodes) keys.add(node.key);
        return keys;
    }

    private static OpenNodes list(Collection<OpenNodes.Node> found) {
        List<OpenNodes.Node> nodes = new ArrayList<>(found);
        nodes.removeIf(node -> !node.closed()); // an earlier version has kept some that the network can read along
        if (nodes.isEmpty()) return OpenNodes.EMPTY;
        List<Object> rows = new ArrayList<>();
        for (OpenNodes.Node node : nodes) rows.add(node.outbound());
        Map<String, Object> document = new LinkedHashMap<>();
        document.put("pwbpool", 2L);
        document.put("nodes", rows);
        return OpenNodes.EMPTY.add(OpenNodes.parse(Json.text(document)).ofStrangers());
    }

    /**
     * The lists that can help on such a day in this country, two small letters, or in any when nobody knows it. The
     * catalog decides: only a region with lists made for approved networks has them, and its other small lists fill up
     * the rest. Empty for every other country, so nothing is downloaded there in vain.
     */
    static List<PublicLists.Source> sources(List<PublicLists.Source> all, String country) {
        List<PublicLists.Source> result = new ArrayList<>();
        Set<String> regions = new LinkedHashSet<>();
        for (PublicLists.Source source : all)
            if (source.purpose.equals("whitelist") && (country.isEmpty() || source.region.equals(country))) regions.add(source.region);
        for (String region : regions) {
            int count = 0;
            for (PublicLists.Source source : all) if (source.region.equals(region) && source.purpose.equals("whitelist")) {
                result.add(source);
                count += source.nodes;
            }
            for (PublicLists.Source source : all) if (source.region.equals(region) && !source.purpose.equals("whitelist") && count + source.nodes <= TESTS) {
                result.add(source);
                count += source.nodes;
            }
        }
        return result;
    }

    /** Lists for a manual "Get ready" run: whitelist lists where they exist, otherwise suited general lists. */
    static List<PublicLists.Source> prepareSources(List<PublicLists.Source> all, String country, boolean small) {
        List<PublicLists.Source> lists = sources(all, country);
        if (!lists.isEmpty()) {
            if (small) lists.removeIf(source -> !source.purpose.equals("whitelist"));
            return lists;
        }
        return PublicLists.suited(all, country, false);
    }

    /**
     * The servers at the addresses of their names, looked up while the network is still open. Under limits the resolver of
     * the operator may know approved names only, and the encrypted ones are closed. A name that is not in `addresses`
     * keeps its server as it is.
     */
    static OpenNodes pinned(OpenNodes list, Map<String, String> addresses) {
        List<OpenNodes.Node> rows = new ArrayList<>();
        for (OpenNodes.Node node : list.nodes) {
            String address = addresses.get((String) node.options.get("server"));
            rows.add(address == null ? node : node.at(address));
        }
        return list(rows);
    }

    /** Live servers of a new collection, the fastest first. The old ones go. */
    Reserve fill(List<OpenNodes.Node> alive, Predicate<String> open, long now) {
        return alive.isEmpty() ? this : order(alive, open, worked, now);
    }

    /** Servers from a code or a file of somebody. What is here already stays. */
    Reserve merge(Collection<OpenNodes.Node> more, Predicate<String> open, long now) {
        Map<String, OpenNodes.Node> all = new LinkedHashMap<>();
        for (OpenNodes.Node node : list.nodes) all.put(node.key, node);
        for (OpenNodes.Node node : more) all.putIfAbsent(node.key, node);
        return all.size() == list.nodes.size() ? this : order(all.values(), open, worked, at == 0 ? now : at);
    }

    /**
     * Servers that have just answered while the network was open. Their number is limited, so the old ones that nobody has
     * seen alive since then go first. In most countries this is all that a day with limits finds here.
     */
    Reserve alive(Collection<OpenNodes.Node> more, Predicate<String> open, long now) {
        Map<String, OpenNodes.Node> all = new LinkedHashMap<>();
        for (OpenNodes.Node node : more) all.put(node.key, node);
        for (OpenNodes.Node node : list.nodes) all.putIfAbsent(node.key, node);
        return more.isEmpty() ? this : order(all.values(), open, worked, at == 0 ? now : at);
    }

    /** This server has carried a connection. It goes before the unknown ones from now on. */
    Reserve mark(String key) {
        if (worked.contains(key) || !keys(list.nodes).contains(key)) return this;
        List<String> next = new ArrayList<>(worked);
        next.add(key);
        Set<String> kept = new LinkedHashSet<>(next.subList(Math.max(0, next.size() - SIZE), next.size()));
        Set<String> servers = new HashSet<>();
        for (OpenNodes.Node node : list.nodes) if (approved.contains(node.key)) servers.add((String) node.options.get("server"));
        return order(list.nodes, servers::contains, kept, at);
    }

    static boolean due(int count, long at, long now) { return count == 0 || now < at || now - at >= DAY; }

    /** ASCII text for an encrypted file. */
    public String save() {
        List<Object> rows = new ArrayList<>();
        for (OpenNodes.Node node : list.nodes) rows.add(node.outbound());
        Map<String, Object> document = new LinkedHashMap<>();
        document.put("at", at);
        document.put("approved", new ArrayList<>(approved));
        document.put("worked", new ArrayList<>(worked));
        document.put("nodes", rows);
        return Json.text(document);
    }

    public static Reserve restore(String text) {
        Map<String, Object> document = Json.read(text);
        List<OpenNodes.Node> nodes = new ArrayList<>();
        for (Object item : Json.list(document, "nodes")) {
            Map<String, Object> raw = Json.object(item);
            nodes.add(OpenNodes.Node.build(raw, Json.string(raw, "name")));
        }
        return new Reserve(list(nodes), new HashSet<>(Json.strings(document, "approved")),
            new LinkedHashSet<>(Json.strings(document, "worked")), Json.number(document, "at"));
    }
}
