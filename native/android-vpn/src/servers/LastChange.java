// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.state.Json;

/** The servers that came last, or their new address, which the person can take back for ten minutes. Undo keeps it in a file. */
public final class LastChange {
    public static final long LIMIT_MS = 10 * 60_000L;
    private static volatile LastChange latest;

    /** The servers were here before and have only moved. */
    public final boolean address;
    /** For a new address: what OpenStore had in FamilyAddress.FILE before, or null. */
    public final String file;
    private final Set<String> added;
    private final Map<String, OpenNodes.Node> back;
    private final long since;

    private LastChange(boolean address, String file, Set<String> added, Map<String, OpenNodes.Node> back, long since) {
        this.address = address;
        this.file = file;
        this.added = added;
        this.back = back;
        this.since = since;
    }

    /** `now` is a clock that never goes back. Servers that were in the list already are not among them. */
    public static void added(OpenNodes before, OpenNodes after, long now) {
        Set<String> fresh = new HashSet<>();
        for (OpenNodes.Node node : after.nodes) fresh.add(node.key);
        for (OpenNodes.Node node : before.nodes) fresh.remove(node.key);
        if (!fresh.isEmpty()) latest = new LastChange(false, null, fresh, Collections.emptyMap(), now);
    }

    public static void moved(FamilyAddress change, String file, long now) {
        latest = new LastChange(true, file, Collections.emptySet(), change.back, now);
    }

    public static LastChange of(long now) {
        LastChange last = latest;
        return last != null && now >= last.since && now - last.since < LIMIT_MS ? last : null;
    }

    public static void forget() { latest = null; }

    /** `wall` is the time of day. Together with `now` it tells ten minutes also after the phone has started anew. */
    String save(long now, long wall) {
        Map<String, Object> document = new LinkedHashMap<>(), nodes = new LinkedHashMap<>();
        for (Map.Entry<String, OpenNodes.Node> row : back.entrySet()) nodes.put(row.getKey(), row.getValue().outbound());
        document.put("address", address);
        if (file != null) document.put("file", file);
        document.put("added", new ArrayList<Object>(added));
        document.put("back", nodes);
        document.put("since", since);
        document.put("wall", wall - (now - since));
        return Json.text(document);
    }

    /** False when it is too old, from before a restart of the phone, or cannot be read. A newer change in memory stays. */
    static boolean restore(String text, long now, long wall) {
        if (of(now) != null) return true;
        try {
            Map<String, Object> document = Json.read(text), nodes = Json.object(document.get("back"));
            long since = Json.number(document, "since"), age = wall - Json.number(document, "wall");
            if (since < 0 || now < since || now - since >= LIMIT_MS || age < 0 || age >= LIMIT_MS) return false;
            Map<String, OpenNodes.Node> back = new LinkedHashMap<>();
            for (Map.Entry<String, Object> row : nodes.entrySet()) {
                Map<String, Object> raw = Json.object(row.getValue());
                back.put(row.getKey(), OpenNodes.Node.build(raw, Json.string(raw, "name")));
            }
            boolean addr = Json.flag(document, "address");
            Set<String> added = new HashSet<>(Json.strings(document, "added"));
            if (addr ? back.isEmpty() : added.isEmpty()) return false;
            latest = new LastChange(addr, (String) document.get("file"), added, back, since);
            return true;
        } catch (RuntimeException damaged) {
            return false;
        }
    }

    public int count() { return address ? back.size() : added.size(); }

    /** The list without this change, or null when nothing of it is left there. Whatever else has changed since then stays. */
    public OpenNodes undone(OpenNodes now) {
        Set<String> ours = address ? back.keySet() : added;
        boolean found = now.nodes.stream().anyMatch(node -> ours.contains(node.key)
            || Pairs.pair(node) && Pairs.halves(node).stream().anyMatch(half -> ours.contains(half.key)));
        if (!found) return null;
        OpenNodes result = address ? now.moved(back) : now;
        for (String key : ours) result = Pairs.forget(result, key);
        return result;
    }
}
