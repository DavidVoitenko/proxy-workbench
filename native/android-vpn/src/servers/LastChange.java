// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.Collections;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** The servers that came last, or their new address, which the person can take back for ten minutes. Only in memory. */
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

    public int count() { return address ? back.size() : added.size(); }

    /** The list without this change, or null when nothing of it is left there. Whatever else has changed since then stays. */
    public OpenNodes undone(OpenNodes now) {
        Set<String> ours = address ? back.keySet() : added;
        if (now.nodes.stream().noneMatch(node -> ours.contains(node.key))) return null;
        return address ? now.moved(back) : now.only(node -> !ours.contains(node.key));
    }
}
