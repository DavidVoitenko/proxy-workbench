// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Predicate;

/**
 * Servers of strangers for a day when only approved sites open and nothing can be downloaded, as class Reserve of
 * proxy_workbench/unblock/service_auto.py. An approved address is the best sign that a server will open then, but
 * some pass for a reason nobody here knows, so every live server is kept and the likely ones only come first.
 */
final class Reserve {
    static final int SIZE = 100;
    static final long DAY = 86_400;
    /** The lists made for such networks. */
    static final List<String> SOURCES = Collections.unmodifiableList(
        java.util.Arrays.asList("igareck-ru-whitelist", "zieng2-ru-whitelist", "igareck-ru-mobile"));
    static final Reserve EMPTY = new Reserve(OpenNodes.EMPTY, Collections.emptySet(), Collections.emptySet(), 0);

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
        for (OpenNodes.Node node : nodes) if (open.test((String) node.options.get("server"))) approved.add(node.key);
        List<OpenNodes.Node> rows = new ArrayList<>(nodes);
        rows.sort(java.util.Comparator.comparing((OpenNodes.Node node) -> !approved.contains(node.key))
            .thenComparing(node -> !worked.contains(node.key)));
        rows = rows.subList(0, Math.min(SIZE, rows.size()));
        approved.retainAll(keys(rows));
        return new Reserve(list(rows), approved, worked, at);
    }

    private static Set<String> keys(Collection<OpenNodes.Node> nodes) {
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : nodes) keys.add(node.key);
        return keys;
    }

    private static OpenNodes list(Collection<OpenNodes.Node> nodes) {
        if (nodes.isEmpty()) return OpenNodes.EMPTY;
        List<Object> rows = new ArrayList<>();
        for (OpenNodes.Node node : nodes) rows.add(node.outbound());
        Map<String, Object> document = new LinkedHashMap<>();
        document.put("pwbpool", 2L);
        document.put("nodes", rows);
        return OpenNodes.EMPTY.add(OpenNodes.parse(Json.text(document)).ofStrangers());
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
    String save() {
        List<Object> rows = new ArrayList<>();
        for (OpenNodes.Node node : list.nodes) rows.add(node.outbound());
        Map<String, Object> document = new LinkedHashMap<>();
        document.put("at", at);
        document.put("approved", new ArrayList<>(approved));
        document.put("worked", new ArrayList<>(worked));
        document.put("nodes", rows);
        return Json.text(document);
    }

    static Reserve restore(String text) {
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
