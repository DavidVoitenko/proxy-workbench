// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Collections;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * The server before a change that the person has asked for, for two minutes. It is in memory only, and a change that nobody has
 * asked for offers nothing: that server was silent, or it did not fit. No Android here, AutoRun keeps the one of now.
 */
final class Previous {
    static final long LIMIT_MS = 120_000;

    final OpenNodes list;       // this server alone, with its origin
    final OpenNodes.Node node;
    final String country;       // the choice of that time: two letters, or null for the fastest one
    final boolean byHand;       // it was "only this server" of the person
    private final long until;

    private Previous(OpenNodes list, String country, boolean byHand, long until) {
        this.list = list;
        this.node = list.nodes.get(0);
        this.country = country;
        this.byHand = byHand;
        this.until = until;
    }

    /**
     * `saved`: the choice before the change, `key`: the server that has carried it. Null when there is nothing to return to by
     * itself: the way without a server, Tor and WARP have pages of their own, and of two servers in a row one is never taken alone.
     */
    static Previous of(OpenNodes saved, String key, String country, boolean byHand, long now) {
        if (saved == null || key == null || saved.service != null || saved.mode == OpenNodes.Mode.ALONE) return null;
        for (OpenNodes.Node node : saved.nodes) if (node.key.equals(key)) {
            if (Pairs.pair(node)) return null;
            OpenNodes one = saved.strangers.contains(key) ? OpenNodes.strangers(Collections.singletonList(node)) : OpenNodes.of(Collections.singletonList(node));
            return one.nodes.isEmpty() ? null : new Previous(one, country, byHand, now + LIMIT_MS);
        }
        return null;
    }

    /** The same, from the moment on when the new server works. A search can take longer than the two minutes. */
    Previous from(long now) { return new Previous(list, country, byHand, now + LIMIT_MS); }

    boolean stranger() { return !list.strangers.isEmpty(); }

    long left(long now) { return Math.max(0, until - now); }

    /** Whether the button stands there now. `current`: the server in use, or null while nothing works. */
    boolean offered(String current, long now) { return left(now) > 0 && current != null && !node.key.equals(current); }
}
