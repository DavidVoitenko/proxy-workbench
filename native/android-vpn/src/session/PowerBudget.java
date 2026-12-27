// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Pure wake-up, polling, memory-trim, and link-change policy for battery life
 * and long Android TV sessions. No Android imports.
 */
public final class PowerBudget {
    public static final long BESIDE_AWAKE_MS = 15_000L;
    public static final long BESIDE_ASLEEP_MS = 120_000L;
    public static final long OPEN_RETRY_AWAKE_MS = 60_000L;
    public static final long OPEN_RETRY_ASLEEP_BASE_MS = 60_000L;
    public static final long OPEN_RETRY_ASLEEP_MAX_MS = 300_000L;
    public static final long PEEK_AWAKE_MS = 300_000L;
    public static final long PEEK_ASLEEP_MS = 60_000L;
    public static final long GLANCE_AWAKE_MS = 15_000L;
    public static final long GLANCE_ASLEEP_MS = 300_000L;
    public static final long TRIM_COOLDOWN_MS = 30_000L;

    // ComponentCallbacks2 trim levels without importing Android classes.
    public static final int TRIM_RUNNING_MODERATE = 5;
    public static final int TRIM_RUNNING_LOW = 10;
    public static final int TRIM_RUNNING_CRITICAL = 15;
    public static final int TRIM_UI_HIDDEN = 20;
    public static final int TRIM_BACKGROUND = 40;
    public static final int TRIM_MODERATE = 60;
    public static final int TRIM_COMPLETE = 80;

    private static final long HOUR_MS = 3_600_000L;

    private PowerBudget() { }

    /** Keep hotspot/Wi-Fi sharing checks responsive when awake or resuming; slow down while idle asleep. */
    public static long besideCheckDelayMs(boolean screenOn, boolean pendingResume) {
        return screenOn || pendingResume ? BESIDE_AWAKE_MS : BESIDE_ASLEEP_MS;
    }

    /** Back off failed open-mode retries while asleep: 60s -> 120s -> 240s -> 300s. */
    public static long openRetryDelayMs(boolean screenOn, int consecutiveAsleepFails) {
        if (screenOn) return OPEN_RETRY_AWAKE_MS;
        int shift = Math.min(Math.max(0, consecutiveAsleepFails), 3);
        return Math.min(OPEN_RETRY_ASLEEP_MAX_MS, OPEN_RETRY_ASLEEP_BASE_MS << shift);
    }

    /** Do not schedule rotation wake-ups while the screen is off; screen-on re-evaluates immediately. */
    public static boolean shouldScheduleRotate(boolean counting, boolean screenOn) {
        return counting && screenOn;
    }

    /** Sharing with another device keeps the core attentive even while the screen or TV is idle. */
    public static boolean effectiveAwake(boolean screenOn, boolean deviceIdle, boolean sharing) {
        return (screenOn && !deviceIdle) || sharing;
    }

    /** True once the device has been dark/idle long enough to warrant a wake check. */
    public static boolean shouldWakeRecover(long darkSinceMs, long nowMs, long sleptMs) {
        return darkSinceMs > 0L && nowMs - darkSinceMs >= sleptMs;
    }

    /** Rate-limit native core memory trimming while allowing real pressure levels at any visibility. */
    public static boolean shouldTrimCore(int level, boolean uiVisible, long nowMs, long lastTrimMs) {
        if (level < TRIM_RUNNING_LOW) return false;
        if (uiVisible && level == TRIM_UI_HIDDEN) return false;
        return lastTrimMs < 0L || nowMs - lastTrimMs >= TRIM_COOLDOWN_MS;
    }

    /** Drop heavy cached server lists only in background when no active search needs them. */
    public static boolean shouldDropHeavyCaches(int level, boolean uiVisible, boolean searching) {
        return !uiVisible && !searching && level >= TRIM_RUNNING_LOW;
    }

    /** Order-independent fingerprint of interface name, non-link-local addresses, and DNS servers. */
    public static String linkFingerprint(String iface, List<String> addresses, List<String> dns) {
        List<String> sortedAddrs = sortedClean(addresses);
        List<String> sortedDns = sortedClean(dns);
        String name = iface == null ? "" : iface.trim();
        return name + "|" + String.join(",", sortedAddrs) + "|" + String.join(",", sortedDns);
    }

    private static List<String> sortedClean(List<String> values) {
        if (values == null || values.isEmpty()) return Collections.emptyList();
        List<String> copy = new ArrayList<>(values.size());
        for (String value : values) {
            if (value == null) continue;
            String trimmed = value.trim();
            if (!trimmed.isEmpty()) copy.add(trimmed);
        }
        Collections.sort(copy);
        return copy;
    }

    /** Initial observation (previous == null) and identical updates do not count as a change. */
    public static boolean linkPropertiesChanged(String previous, String current) {
        return previous != null && current != null && !previous.equals(current);
    }

    public static int eventsPerHour(long intervalMs) {
        return intervalMs <= 0L ? 0 : (int) (HOUR_MS / intervalMs);
    }

    /** Simulated failed-retry count during the first full hour asleep (0..3,600,000 ms). */
    public static int asleepRetryEventsInFirstHour() {
        long now = 0L;
        int fails = 0;
        int count = 0;
        while (true) {
            long delay = openRetryDelayMs(false, fails);
            now += delay;
            if (now > HOUR_MS) break;
            count++;
            fails = Math.min(fails + 1, 8);
        }
        return count;
    }
}
