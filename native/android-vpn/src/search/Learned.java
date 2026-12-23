// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * What passed in each network. A search begins with it the next time. It changes only the order and leaves nothing out, because
 * a filter changes too. A network is known here by a salted hash, so nobody can read from this file where the phone was.
 */
public final class Learned {
    private static final int NETWORKS = 24;
    static final long OLD_MS = 30 * 86_400_000L; // after a month nobody knows what this network lets through

    /** One network. */
    public static final class Memory {
        static final Memory NONE = new Memory(null, null, 0, 0);
        final Way way;          // the last one that has worked, or null
        final Queue.Kind kind;  // of the server of a stranger that has worked last, or null
        public final int form;         // of the first bytes, for the way without a server. 0 is the usual one
        final long at;          // System.currentTimeMillis()

        private Memory(Way way, Queue.Kind kind, int form, long at) {
            this.way = way;
            this.kind = kind;
            this.form = form;
            this.at = at;
        }

        /** `server` is the one that carried the connection, or null. */
        Memory with(Way next, OpenNodes.Node server, long now) {
            return new Memory(next, AutoWay.strange(next) && server != null ? Queue.Kind.of(server) : kind, form, now);
        }

        Memory with(int next, long now) { return next == form ? this : new Memory(way, kind, next, now); }
    }

    private final Map<String, Memory> networks = new LinkedHashMap<>(); // the oldest one first

    /** What cannot be read is no reason for a failure: the search only begins in its usual order. */
    static Learned read(String text) {
        Learned result = new Learned();
        for (String line : text.split("\n")) {
            String[] words = line.split(" ");
            if (words.length != 5) continue;
            try {
                result.networks.put(words[0], new Memory(words[1].equals("-") ? null : Way.valueOf(words[1]), words[2].equals("-") ? null : Queue.Kind.valueOf(words[2]),
                    Integer.parseInt(words[3]), Long.parseLong(words[4])));
            } catch (IllegalArgumentException other) { /* a word of another version */ }
        }
        return result;
    }

    String save() {
        StringBuilder text = new StringBuilder();
        for (Map.Entry<String, Memory> row : networks.entrySet()) {
            Memory memory = row.getValue();
            text.append(String.format(Locale.ROOT, "%s %s %s %d %d\n", row.getKey(), memory.way == null ? "-" : memory.way.name(),
                memory.kind == null ? "-" : memory.kind.name(), memory.form, memory.at));
        }
        return text.toString();
    }

    Memory of(String network, long now) {
        Memory memory = network == null ? null : networks.get(network);
        return memory == null || now - memory.at > OLD_MS || now < memory.at - 86_400_000L ? Memory.NONE : memory;
    }

    Learned put(String network, Memory memory) {
        if (network == null) return this;
        networks.remove(network);
        networks.put(network, memory);
        List<String> names = new ArrayList<>(networks.keySet());
        for (String old : names.subList(0, Math.max(0, names.size() - NETWORKS))) networks.remove(old);
        return this;
    }

    int size() { return networks.size(); }
}
