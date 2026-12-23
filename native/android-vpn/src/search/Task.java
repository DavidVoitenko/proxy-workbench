// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.PacketLoss;

/**
 * Pure task definitions, title mark parsing, candidate ordering, and final choice rules.
 * No Android dependencies. Java 8 compatible.
 */
public final class Task {
    public static final int CANDIDATES_MIN = 3;
    public static final int CANDIDATES_MAX = 5;
    public static final int VIDEO_MAX_BYTES = 1_000_000;
    public static final int VIDEO_MIN_KBPS = 2_000;
    public static final int CALLS_MAX_DELAY_MS = 250;
    public static final int CALLS_MAX_SPREAD_MS = 80;
    public static final int GAMES_MAX_DELAY_MS = 180;
    public static final int GAMES_MAX_SPREAD_MS = 60;
    public static final long EXTRA_BUDGET_MS = 6_000L;

    private static final int UNVERIFIED_PENALTY_MS = 300;
    private static final int UNVERIFIED_UDP_PENALTY_MS = 120;
    private static final int MAX_DELAY_MS = 60_000;
    private static final int MAX_LIFE_HOURS = 100_000;
    private static final int MAX_SPEED_KBPS = 10_000_000;

    private static final Pattern DUPLICATE_SUFFIX = Pattern.compile("\\s+\\(\\d+\\)$");
    private static final Pattern DELAY_PART = Pattern.compile("(?i)(?:^|\\s)(\\d{1,5})\\s*ms(?:\\s|$)");
    private static final Pattern LIFE_PART = Pattern.compile("(?i)^(\\d+(?:[.,]\\d+)?)\\s*h$");
    private static final Pattern SPEED_PART = Pattern.compile("(?i)^(\\d+(?:[.,]\\d+)?)\\s*(mbps|kbps)$");

    public enum Kind {
        ANY("any"),
        VIDEO("video"),
        CALLS("calls"),
        GAMES("games"),
        AI("ai");

        public final String id;

        Kind(String id) {
            this.id = id;
        }

        public static Kind of(String raw) {
            if (raw == null) return ANY;
            String norm = raw.trim().toLowerCase(Locale.ROOT);
            for (Kind kind : values()) {
                if (kind.id.equals(norm)) return kind;
            }
            return ANY;
        }

        public String icon() {
            switch (this) {
                case VIDEO: return "play";
                case CALLS: return "call";
                case GAMES: return "bolt";
                case AI: return "spark";
                default: return "globe";
            }
        }

        public String titleKey() {
            switch (this) {
                case VIDEO: return "task_video";
                case CALLS: return "task_calls";
                case GAMES: return "task_games";
                case AI: return "task_ai";
                default: return "task_any";
            }
        }

        public String hintKey() {
            switch (this) {
                case VIDEO: return "task_video_hint";
                case CALLS: return "task_calls_hint";
                case GAMES: return "task_games_hint";
                case AI: return "task_ai_hint";
                default: return "task_any_hint";
            }
        }

        public String connectedKey() {
            switch (this) {
                case VIDEO: return "task_for_video";
                case CALLS: return "task_for_calls";
                case GAMES: return "task_for_games";
                case AI: return "task_for_ai";
                default: return null;
            }
        }

        public String wire() {
            switch (this) {
                case VIDEO: return "video";
                case CALLS: return "calls";
                case GAMES: return "games";
                default: return "";
            }
        }

        public boolean udpFirst() {
            return this == CALLS || this == GAMES;
        }

        public boolean measured() {
            return this == VIDEO || this == CALLS || this == GAMES;
        }
    }

    /** Optional measurements carried in a server title separated by middle dot. */
    public static final class Marks {
        public static final Marks EMPTY = new Marks(0, 0, 0);

        public final int delayMs;
        public final int lifeHours;
        public final int speedKbps;

        public Marks(int delayMs, int lifeHours, int speedKbps) {
            this.delayMs = Math.max(0, delayMs);
            this.lifeHours = Math.max(0, lifeHours);
            this.speedKbps = Math.max(0, speedKbps);
        }

        public static Marks parse(String title) {
            if (title == null) return EMPTY;
            String cleaned = DUPLICATE_SUFFIX.matcher(title.trim()).replaceFirst("").trim();
            if (cleaned.isEmpty()) return EMPTY;
            String[] parts = cleaned.split("\\s*\\u00B7\\s*");
            int delay = 0;
            int life = 0;
            int speed = 0;
            for (int i = 0; i < parts.length; i++) {
                String part = parts[i].trim();
                if (part.isEmpty()) continue;
                if (delay == 0) {
                    Matcher dm = DELAY_PART.matcher(part);
                    if (dm.find()) {
                        int parsed = parseIntSafe(dm.group(1));
                        if (parsed >= 1 && parsed <= MAX_DELAY_MS) {
                            delay = parsed;
                        }
                    }
                }
                if (life == 0) {
                    Matcher lm = LIFE_PART.matcher(part);
                    if (lm.matches()) {
                        double value = parseDoubleSafe(lm.group(1));
                        if (value > 0 && Double.isFinite(value)) {
                            long rounded = Math.max(1L, Math.round(value));
                            life = (int) Math.min(rounded, MAX_LIFE_HOURS);
                        }
                        continue;
                    }
                }
                if (speed == 0) {
                    Matcher sm = SPEED_PART.matcher(part);
                    if (sm.matches()) {
                        double value = parseDoubleSafe(sm.group(1));
                        if (value > 0 && Double.isFinite(value)) {
                            String unit = sm.group(2).toLowerCase(Locale.ROOT);
                            double mult = "mbps".equals(unit) ? 1000.0 : 1.0;
                            double scaled = value * mult;
                            if (Double.isFinite(scaled) && scaled > 0) {
                                long rounded = Math.max(1L, Math.round(scaled));
                                speed = (int) Math.min(rounded, MAX_SPEED_KBPS);
                            }
                        }
                    }
                }
            }
            if (delay == 0 && life == 0 && speed == 0) return EMPTY;
            return new Marks(delay, life, speed);
        }

        private static int parseIntSafe(String raw) {
            try {
                return Integer.parseInt(raw);
            } catch (NumberFormatException ignored) {
                return 0;
            }
        }

        private static double parseDoubleSafe(String raw) {
            try {
                return Double.parseDouble(raw.replace(',', '.'));
            } catch (NumberFormatException ignored) {
                return 0.0;
            }
        }
    }

    /** Measured probe result for one candidate during task selection. */
    public static final class Sample {
        public final int index;
        public final int tcpMs;
        public final int kbps;
        public final int udpMs;
        public final int spreadMs;
        public final int lossPct;
        public final boolean verified;

        public Sample(int index, int tcpMs, int kbps, int udpMs, int spreadMs, boolean verified) {
            this(index, tcpMs, kbps, udpMs, spreadMs, -1, verified);
        }

        public Sample(int index, int tcpMs, int kbps, int udpMs, int spreadMs, int lossPct, boolean verified) {
            this.index = index;
            this.tcpMs = tcpMs;
            this.kbps = kbps;
            this.udpMs = udpMs;
            this.spreadMs = spreadMs;
            this.lossPct = lossPct;
            this.verified = verified;
        }
    }

    /** Final chosen candidate index and whether it met the task requirement. */
    public static final class Decision {
        public final int picked;
        public final boolean matched;

        public Decision(int picked, boolean matched) {
            this.picked = picked;
            this.matched = matched;
        }
    }

    private Task() { }

    public static boolean allowVideoDownload(boolean metered, boolean userPressed) {
        return !metered || userPressed;
    }

    public static int udpTier(OpenNodes.Node node, boolean noDatagrams) {
        if (node == null) return 3;
        if (Boolean.FALSE.equals(node.options.get("udp")) || node.proxy()) return 3;
        Queue.Kind kind = Queue.Kind.of(node);
        if (kind == Queue.Kind.DATAGRAMS || kind == Queue.Kind.TUNNEL) {
            return noDatagrams ? 2 : 0;
        }
        if (kind == Queue.Kind.REALITY || kind == Queue.Kind.TLS || kind == Queue.Kind.PLAIN) {
            return 1;
        }
        return 2;
    }

    public static int videoScore(Marks marks) {
        if (marks == null) return 0;
        int speed = Math.min(Math.max(0, marks.speedKbps), 100_000);
        int life = Math.min(Math.max(0, marks.lifeHours), 168);
        int bonus = (speed >= 5_000 && life >= 12) ? 10_000 : 0;
        return speed + life * 100 + bonus;
    }

    public static List<OpenNodes.Node> order(List<OpenNodes.Node> nodes, Kind task) {
        return order(nodes, task, Queue.Sight.NOTHING);
    }

    public static List<OpenNodes.Node> order(List<OpenNodes.Node> nodes, Kind task, Queue.Sight sight) {
        if (nodes == null || nodes.isEmpty()) return Collections.emptyList();
        List<OpenNodes.Node> out = new ArrayList<>(nodes);
        if (task == null || !task.measured() || out.size() <= 1) return out;
        boolean noDatagrams = sight != null && sight.noDatagrams;
        final Map<OpenNodes.Node, Marks> parsed = new IdentityHashMap<>();
        final Map<OpenNodes.Node, Integer> positions = new IdentityHashMap<>();
        for (int i = 0; i < out.size(); i++) {
            OpenNodes.Node node = out.get(i);
            parsed.put(node, Marks.parse(node.name));
            positions.put(node, i);
        }
        out.sort((a, b) -> {
            int cmp = Boolean.compare(a.unverified(), b.unverified());
            if (cmp != 0) return cmp;
            Marks ma = parsed.get(a);
            Marks mb = parsed.get(b);
            if (task == Kind.VIDEO) {
                cmp = Integer.compare(videoScore(mb), videoScore(ma));
                if (cmp != 0) return cmp;
                cmp = Integer.compare(mb.speedKbps, ma.speedKbps);
                if (cmp != 0) return cmp;
                cmp = Integer.compare(mb.lifeHours, ma.lifeHours);
                if (cmp != 0) return cmp;
                cmp = compareDelay(ma.delayMs, mb.delayMs);
                if (cmp != 0) return cmp;
            } else if (task == Kind.CALLS) {
                cmp = Integer.compare(udpTier(a, noDatagrams), udpTier(b, noDatagrams));
                if (cmp != 0) return cmp;
                cmp = compareDelay(ma.delayMs, mb.delayMs);
                if (cmp != 0) return cmp;
                cmp = Integer.compare(mb.lifeHours, ma.lifeHours);
                if (cmp != 0) return cmp;
            } else if (task == Kind.GAMES) {
                cmp = Integer.compare(udpTier(a, noDatagrams), udpTier(b, noDatagrams));
                if (cmp != 0) return cmp;
                cmp = compareDelay(ma.delayMs, mb.delayMs);
                if (cmp != 0) return cmp;
            }
            return Integer.compare(positions.get(a), positions.get(b));
        });
        return out;
    }

    private static int compareDelay(int a, int b) {
        boolean ha = a > 0;
        boolean hb = b > 0;
        if (ha != hb) return ha ? -1 : 1;
        return ha ? Integer.compare(a, b) : 0;
    }

    public static Decision decide(Kind task, List<Sample> samples) {
        if (samples == null || samples.isEmpty()) return new Decision(-1, false);
        Sample fallback = null;
        for (Sample s : samples) {
            if (s == null || s.tcpMs <= 0) continue;
            if (fallback == null || betterFallback(s, fallback)) fallback = s;
        }
        if (fallback == null) return new Decision(-1, false);
        if (task == null || task == Kind.ANY || task == Kind.AI) {
            return new Decision(fallback.index, true);
        }
        Sample best = null;
        for (Sample s : samples) {
            if (s == null || s.tcpMs <= 0) continue;
            if (task == Kind.VIDEO) {
                if (s.kbps < VIDEO_MIN_KBPS) continue;
                if (best == null || betterVideo(s, best)) best = s;
            } else if (task == Kind.CALLS) {
                if (s.udpMs <= 0 || s.udpMs > CALLS_MAX_DELAY_MS) continue;
                if (s.spreadMs > CALLS_MAX_SPREAD_MS) continue;
                if (s.lossPct > PacketLoss.FAIR_MAX_PCT) continue;
                if (best == null || betterUdp(s, best, 2)) best = s;
            } else if (task == Kind.GAMES) {
                if (s.udpMs <= 0 || s.udpMs > GAMES_MAX_DELAY_MS) continue;
                if (s.spreadMs > GAMES_MAX_SPREAD_MS) continue;
                if (s.lossPct > PacketLoss.FAIR_MAX_PCT) continue;
                if (best == null || betterUdp(s, best, 1)) best = s;
            }
        }
        if (best == null) return new Decision(fallback.index, false);
        return new Decision(best.index, true);
    }

    private static boolean betterFallback(Sample a, Sample b) {
        int ra = a.verified ? a.tcpMs : a.tcpMs + UNVERIFIED_PENALTY_MS;
        int rb = b.verified ? b.tcpMs : b.tcpMs + UNVERIFIED_PENALTY_MS;
        if (ra != rb) return ra < rb;
        if (a.verified != b.verified) return a.verified;
        return a.tcpMs < b.tcpMs;
    }

    private static boolean betterVideo(Sample a, Sample b) {
        long ea = a.verified ? a.kbps : ((long) a.kbps * 85L) / 100L;
        long eb = b.verified ? b.kbps : ((long) b.kbps * 85L) / 100L;
        if (ea != eb) return ea > eb;
        if (a.verified != b.verified) return a.verified;
        if (a.kbps != b.kbps) return a.kbps > b.kbps;
        return a.tcpMs < b.tcpMs;
    }

    private static boolean betterUdp(Sample a, Sample b, int spreadWeight) {
        int sa = Math.max(0, a.spreadMs);
        int sb = Math.max(0, b.spreadMs);
        int la = Math.max(0, a.lossPct);
        int lb = Math.max(0, b.lossPct);
        int ra = a.udpMs + spreadWeight * sa + PacketLoss.penaltyMs(a.lossPct) + (a.verified ? 0 : UNVERIFIED_UDP_PENALTY_MS);
        int rb = b.udpMs + spreadWeight * sb + PacketLoss.penaltyMs(b.lossPct) + (b.verified ? 0 : UNVERIFIED_UDP_PENALTY_MS);
        if (ra != rb) return ra < rb;
        if (la != lb) return la < lb;
        if (spreadWeight == 2) {
            if (sa != sb) return sa < sb;
            if (a.udpMs != b.udpMs) return a.udpMs < b.udpMs;
        } else {
            if (a.udpMs != b.udpMs) return a.udpMs < b.udpMs;
            if (sa != sb) return sa < sb;
        }
        return a.tcpMs < b.tcpMs;
    }
}
