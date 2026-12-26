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
        static final Memory NONE = new Memory(null, null, 0, 0, null, 0);
        final Way way;          // the last one that has worked, or null
        final Queue.Kind kind;  // of the server of a stranger that has worked last, or null
        public final int form;         // of the first bytes, for the way without a server. 0 is the usual one
        final long at;          // System.currentTimeMillis()

        private final String server; // a digest, never the server link
        private final long used;

        private Memory(Way way, Queue.Kind kind, int form, long at, String server, long used) {
            this.server = server;
            this.used = used;
            this.way = way;
            this.kind = kind;
            this.form = form;
            this.at = at;
        }

        /** `server` is the one that carried the connection, or null. */
        Memory with(Way next, OpenNodes.Node server, long now) {
            return new Memory(next, AutoWay.strange(next) && server != null ? Queue.Kind.of(server) : kind, form, now, this.server, used);
        }

        Memory with(int next, long now) { return next == form ? this : new Memory(way, kind, next, now, server, used); }

        Memory carried(String digest, long now) {
            if (digest == null) return new Memory(way, kind, form, at, null, 0);
            if (digest.equals(server) && now >= used && now - used < 3_600_000L) return this;
            return new Memory(way, kind, form, at, digest, now);
        }

        String preferred(long now) {
            return used > 0 && used <= now && now - used < OLD_MS ? server : null;
        }
    }

    private final Map<String, Memory> networks = new LinkedHashMap<>(); // the oldest one first

    /** What cannot be read is no reason for a failure: the search only begins in its usual order. */
    static Learned read(String text) {
        Learned result = new Learned();
        if (text == null || text.length() > 8192) return result;
        for (String line : text.split("\n")) {
            String[] words = line.split(" ");
            if (words.length != 5 && words.length != 7 || !words[0].matches("[a-zA-Z0-9]{1,64}")) continue;
            if (words.length == 7 && !words[5].matches("[0-9a-f]{64}")) continue;
            try {
                result.put(words[0], new Memory(words[1].equals("-") ? null : Way.valueOf(words[1]), words[2].equals("-") ? null : Queue.Kind.valueOf(words[2]),
                    Integer.parseInt(words[3]), Long.parseLong(words[4]),
                    words.length == 7 ? words[5] : null, words.length == 7 ? Long.parseLong(words[6]) : 0));
            } catch (IllegalArgumentException other) { /* a word of another version */ }
        }
        return result;
    }

    String save() {
        StringBuilder text = new StringBuilder();
        for (Map.Entry<String, Memory> row : networks.entrySet()) {
            Memory memory = row.getValue();
            text.append(String.format(Locale.ROOT, "%s %s %s %d %d", row.getKey(), memory.way == null ? "-" : memory.way.name(),
                memory.kind == null ? "-" : memory.kind.name(), memory.form, memory.at));
            if (memory.server != null) text.append(' ').append(memory.server).append(' ').append(memory.used);
            text.append('\n');
        }
        return text.toString();
    }

    Memory of(String network, long now) {
        Memory memory = network == null ? null : networks.get(network);
        if (memory == null) return Memory.NONE;
        if (memory.at > 0 && now - memory.at < OLD_MS && memory.at <= now + 86_400_000L) return memory;
        if (memory.preferred(now) == null) return Memory.NONE;
        if (memory.at == 0 && memory.way == null && memory.kind == null && memory.form == 0) return memory;
        return new Memory(null, null, 0, 0, memory.server, memory.used);
    }

    Learned put(String network, Memory memory) {
        if (network == null) return this;
        networks.remove(network);
        networks.put(network, memory);
        List<String> names = new ArrayList<>(networks.keySet());
        for (String old : names.subList(0, Math.max(0, names.size() - NETWORKS))) networks.remove(old);
        return this;
    }

    void forgetServers() {
        networks.values().removeIf(value -> value.way == null && value.kind == null && value.form == 0);
        networks.replaceAll((name, value) -> value.carried(null, 0));
    }

    /** A recent probe can keep the network useful after its last server has expired. */
    boolean prune(long now) {
        boolean changed = false;
        java.util.Iterator<Map.Entry<String, Memory>> rows = networks.entrySet().iterator();
        while (rows.hasNext()) {
            Map.Entry<String, Memory> row = rows.next();
            Memory memory = row.getValue();
            Memory current = of(row.getKey(), now);
            if (current == Memory.NONE) rows.remove();
            else if (current != memory) row.setValue(current);
            else if (memory.server != null && memory.preferred(now) == null) row.setValue(memory.carried(null, 0));
            else continue;
            changed = true;
        }
        return changed;
    }

    int size() { return networks.size(); }
}
