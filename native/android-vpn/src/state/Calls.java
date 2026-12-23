// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.List;

/**
 * What the main page says about calls and games. They need datagrams, which not every server carries. engine/calls.go has asked:
 * milliseconds, -1 when nothing came back, 0 while nobody knows. It proves the way and not one particular messenger, so the words stay careful.
 */
public final class Calls {
    /** From here on people talk over each other. A limit of this app and no standard. */
    public static final int LAG_MS = 250;
    public static final int GAMES_MS = 80;
    public static final int CALLS_MS = 150;
    public static final int GAIN_MS = 15;
    public static final int SAMPLE = 5;
    public static final long LIMIT_MS = 20_000;

    public enum Level { NONE, GOOD, CALLS, SLOW }

    public static final class Measured {
        public final String key;
        public final int udpMs;

        public Measured(String key, int udpMs) {
            this.key = key;
            this.udpMs = udpMs;
        }
    }

    private Calls() { }

    /** One line, or null: without an answer there is no guess. `vain`: a search for a better server has just ended. */
    public static String text(int calls, boolean vain) {
        if (calls == 0) return null;
        if (calls < 0) return Lang.join(Lang.t("calls_none") + (vain ? "." : ""), vain ? Lang.t("calls_vain") : "");
        return Lang.t(calls > LAG_MS ? "calls_slow" : "calls_good", calls);
    }

    /** Range classification for the games and calls page, or null while unknown (0). */
    public static Level level(int calls) {
        if (calls == 0) return null;
        if (calls < 0) return Level.NONE;
        if (calls <= GAMES_MS) return Level.GOOD;
        if (calls <= CALLS_MS) return Level.CALLS;
        return Level.SLOW;
    }

    /** Plain words for the measured UDP answer time, or null while unknown (0). */
    public static String verdict(int calls) {
        Level kind = level(calls);
        if (kind == null) return null;
        switch (kind) {
            case NONE: return Lang.t("games_udp_none");
            case GOOD: return Lang.t("games_udp_good", calls);
            case CALLS: return Lang.t("games_udp_calls", calls);
            default: return Lang.t("games_udp_slow", calls);
        }
    }

    /**
     * Picks the server with the lowest positive UDP answer time.
     * Servers without UDP (<= 0) never win. Ties keep the present server, and the present server
     * stays when the gain is below GAIN_MS. Returns null when no switch should happen.
     */
    public static String pickBest(List<Measured> candidates, String presentKey, int presentUdpMs) {
        if (candidates == null || candidates.isEmpty()) return null;
        int current = presentUdpMs;
        if (current <= 0 && presentKey != null) {
            for (Measured row : candidates) {
                if (row != null && presentKey.equals(row.key) && row.udpMs > 0) {
                    current = row.udpMs;
                    break;
                }
            }
        }
        Measured best = null;
        for (Measured row : candidates) {
            if (row == null || row.key == null || row.udpMs <= 0) continue;
            if (best == null) {
                best = row;
            } else if (row.udpMs < best.udpMs) {
                best = row;
            } else if (row.udpMs == best.udpMs && presentKey != null && presentKey.equals(row.key) && !presentKey.equals(best.key)) {
                best = row;
            }
        }
        if (best == null) return null;
        if (presentKey != null && presentKey.equals(best.key)) return null;
        if (current > 0 && current - best.udpMs < GAIN_MS) return null;
        return best.key;
    }

    /** Whether enough good servers were sampled, no candidates remain, or the time limit expired. */
    public static boolean enough(int goodCount, int remainingCandidates, long elapsedMs) {
        return elapsedMs >= LIMIT_MS || goodCount >= SAMPLE || remainingCandidates <= 0;
    }
}
