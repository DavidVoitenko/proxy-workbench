// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Map;

/**
 * UDP packet loss classification, wording, ranking penalty, and examination result parsing.
 * Pure JVM, Java 8 compatible.
 *
 * Thresholds follow published voice and real-time game guidance:
 * 0-1% is good (ITU-T G.107, Cisco Enterprise VoIP QoS),
 * 2-5% is fair (tolerable with FEC/PLC and game interpolation),
 * above 5% is poor (noticeable drops in calls and online games).
 */
public final class PacketLoss {
    public static final int GOOD_MAX_PCT = 1;
    public static final int FAIR_MAX_PCT = 5;
    public static final int PENALTY_MS_PER_PCT = 15;

    public enum Level { GOOD, FAIR, POOR }

    public static final class Result {
        public final int delayMs;
        public final int spreadMs;
        public final int lossPct;
        public final int sent;
        public final int got;

        public Result(int delayMs, int spreadMs, int lossPct, int sent, int got) {
            this.delayMs = delayMs;
            this.spreadMs = spreadMs;
            this.lossPct = lossPct;
            this.sent = sent;
            this.got = got;
        }

        public static Result parse(String text) {
            if (text == null || text.trim().isEmpty()) return null;
            try {
                Map<String, Object> doc = Json.read(text);
                return new Result(
                    optInt(doc, "delay", -1),
                    optInt(doc, "spread", -1),
                    optInt(doc, "loss", -1),
                    optInt(doc, "sent", 0),
                    optInt(doc, "got", 0)
                );
            } catch (RuntimeException ignored) {
                return null;
            }
        }

        private static int optInt(Map<String, Object> doc, String key, int fallback) {
            Object raw = doc.get(key);
            if (raw instanceof Long) return ((Long) raw).intValue();
            if (raw instanceof Integer) return (Integer) raw;
            return fallback;
        }
    }

    private static volatile String lastKey;
    private static volatile int lastLoss = -1;

    private PacketLoss() { }

    /** Classifies rounded packet loss percentage, or null while unknown (negative). */
    public static Level level(int lossPct) {
        if (lossPct < 0) return null;
        if (lossPct <= GOOD_MAX_PCT) return Level.GOOD;
        if (lossPct <= FAIR_MAX_PCT) return Level.FAIR;
        return Level.POOR;
    }

    /** Plain word for the loss percentage, or null while unknown. */
    public static String word(int lossPct) {
        Level kind = level(lossPct);
        if (kind == null) return null;
        switch (kind) {
            case GOOD: return Lang.t("loss_good");
            case FAIR: return Lang.t("loss_fair");
            default: return Lang.t("loss_poor");
        }
    }

    /** Full line with percentage and word, or null while unknown. */
    public static String line(int lossPct) {
        String label = word(lossPct);
        if (label == null) return null;
        int clamped = Math.min(100, lossPct);
        return Lang.t("loss_line", Lang.number(clamped) + "%", label);
    }

    /** Equivalent latency penalty in milliseconds when ranking servers for games and calls. */
    public static int penaltyMs(int lossPct) {
        if (lossPct <= 0) return 0;
        return Math.min(100, lossPct) * PENALTY_MS_PER_PCT;
    }

    public static void remember(String serverKey, int lossPct) {
        if (serverKey == null || lossPct < 0) return;
        lastKey = serverKey;
        lastLoss = Math.min(100, lossPct);
    }

    public static int known(String serverKey) {
        if (serverKey == null) return -1;
        return serverKey.equals(lastKey) ? lastLoss : -1;
    }
}
