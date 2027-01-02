// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * Classifies whether the outer transport to a server encrypts traffic and checks the server identity.
 * Pure JVM, no Android imports.
 */
public final class Verify {
    public static final int CHECKED_MARGIN_MS = 300;

    private static final Set<String> MODERN_SS = new HashSet<>(Arrays.asList(
        "aes-128-gcm", "aes-192-gcm", "aes-256-gcm",
        "chacha20-ietf-poly1305", "xchacha20-ietf-poly1305",
        "2022-blake3-aes-128-gcm", "2022-blake3-aes-256-gcm", "2022-blake3-chacha20-poly1305"
    ));

    private static final Set<String> MODERN_VMESS = new HashSet<>(Arrays.asList(
        "auto", "aes-128-gcm", "chacha20-poly1305"
    ));

    private Verify() { }

    /** The outer server contacted from this phone (for a pair, its first hop). */
    public static OpenNodes.Node hop(OpenNodes.Node node) {
        return Pairs.pair(node) ? Pairs.halves(node).get(0) : node;
    }

    /** True when the way to the server is encrypted and its identity is checked. */
    public static boolean checked(OpenNodes.Node node) {
        if (node == null) return false;
        OpenNodes.Node outer = hop(node);
        Map<String, Object> options = outer.options;
        if (options.containsKey("shadow-tls-opts")) return !node.unverified();
        String kind = outer.kind();
        if (java.util.Arrays.asList("wireguard", "tor", "shadowquic").contains(kind)) return true;
        if ("sudoku".equals(kind)) return !"none".equals(options.get("aead-method"));
        boolean tls = Boolean.TRUE.equals(options.get("tls"));
        Object reality = options.get("reality-opts");
        if (tls && reality instanceof Map) {
            Object pub = ((Map<?, ?>) reality).get("public-key");
            if (pub instanceof String && !((String) pub).isEmpty()) return true;
        }
        String cipher = String.valueOf(options.getOrDefault("cipher", "")).toLowerCase(Locale.ROOT);
        if ("ss".equals(kind)) return MODERN_SS.contains(cipher);
        if ("vless".equals(kind) && !tls) {
            String encryption = String.valueOf(options.getOrDefault("encryption", "none")).toLowerCase(Locale.ROOT);
            return !encryption.isEmpty() && !"none".equals(encryption);
        }
        if ("vmess".equals(kind) && !tls) {
            Object aid = options.get("alterId");
            long alterId = aid instanceof Long ? (Long) aid : aid instanceof Integer ? ((Integer) aid).longValue() : 0L;
            return alterId == 0L && MODERN_VMESS.contains(cipher);
        }
        if (("socks5".equals(kind) || "http".equals(kind)) && !tls) return false;
        return !outer.unverified();
    }

    /** Applies the 300 ms penalty to unchecked servers so checked ones are preferred automatically. */
    public static int effectiveDelay(OpenNodes.Node node, int ms) {
        if (ms <= 0) return ms;
        return checked(node) ? ms : ms + CHECKED_MARGIN_MS;
    }

    /** Index of the best responding server according to the 300 ms checked preference, or -1. */
    public static int bestIndex(List<OpenNodes.Node> nodes, Map<Integer, Integer> delays) {
        int best = -1;
        int bestRank = Integer.MAX_VALUE;
        boolean bestChecked = false;
        int bestRaw = Integer.MAX_VALUE;
        for (Map.Entry<Integer, Integer> row : delays.entrySet()) {
            int at = row.getKey();
            int ms = row.getValue();
            if (ms <= 0 || at < 0 || at >= nodes.size()) continue;
            OpenNodes.Node node = nodes.get(at);
            boolean ok = checked(node);
            int rank = effectiveDelay(node, ms);
            if (best < 0 || rank < bestRank
                    || rank == bestRank && (ok && !bestChecked || ok == bestChecked && ms < bestRaw)) {
                best = at;
                bestRank = rank;
                bestChecked = ok;
                bestRaw = ms;
            }
        }
        return best;
    }

    /** Whether switching from current to candidate improves identity verification. */
    public static boolean shouldUpgrade(OpenNodes.Node current, OpenNodes.Node candidate) {
        return current != null && candidate != null && !checked(current) && checked(candidate);
    }

    /** Removes unchecked servers when onlyChecked is enabled. */
    public static OpenNodes filterChecked(OpenNodes list, boolean onlyChecked) {
        return onlyChecked ? list.only(Verify::checked) : list;
    }
}
