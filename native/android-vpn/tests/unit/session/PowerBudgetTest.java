// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.Arrays;
import java.util.Collections;

/** Fake-clock JVM tests for PowerBudget wake-up reduction, trim limits, and link fingerprints. */
public final class PowerBudgetTest {
    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(long actual, long expected, String msg) {
        if (actual != expected) throw new AssertionError(msg + ": expected " + expected + ", got " + actual);
    }

    private static void sameText(String actual, String expected, String msg) {
        if (!expected.equals(actual)) throw new AssertionError(msg + ": expected " + expected + ", got " + actual);
    }

    private static void besideHour() {
        long awakeInterval = PowerBudget.besideCheckDelayMs(true, false);
        long asleepInterval = PowerBudget.besideCheckDelayMs(false, false);
        long resumeInterval = PowerBudget.besideCheckDelayMs(false, true);
        same(awakeInterval, 15_000L, "beside awake interval");
        same(asleepInterval, 120_000L, "beside asleep interval");
        same(resumeInterval, 15_000L, "beside pending resume interval");
        same(PowerBudget.eventsPerHour(awakeInterval), 240, "beside awake events/h");
        same(PowerBudget.eventsPerHour(asleepInterval), 30, "beside asleep events/h");
        same(PowerBudget.eventsPerHour(resumeInterval), 240, "beside resume events/h");
    }

    private static void openRetryHour() {
        same(PowerBudget.openRetryDelayMs(true, 0), 60_000L, "open retry awake 0");
        same(PowerBudget.openRetryDelayMs(true, 5), 60_000L, "open retry awake 5");
        same(PowerBudget.openRetryDelayMs(false, -1), 60_000L, "open retry asleep negative");
        same(PowerBudget.openRetryDelayMs(false, 0), 60_000L, "open retry asleep 0");
        same(PowerBudget.openRetryDelayMs(false, 1), 120_000L, "open retry asleep 1");
        same(PowerBudget.openRetryDelayMs(false, 2), 240_000L, "open retry asleep 2");
        same(PowerBudget.openRetryDelayMs(false, 3), 300_000L, "open retry asleep 3");
        same(PowerBudget.openRetryDelayMs(false, 8), 300_000L, "open retry asleep capped");

        long awakeClock = 0L;
        int awakeCount = 0;
        while ((awakeClock += PowerBudget.openRetryDelayMs(true, 0)) <= 3_600_000L) awakeCount++;
        same(awakeCount, 60, "awake retries in first hour");

        long asleepClock = 0L;
        int fails = 0;
        int asleepCount = 0;
        while (true) {
            long delay = PowerBudget.openRetryDelayMs(false, fails);
            if (asleepClock + delay > 3_600_000L) break;
            asleepClock += delay;
            asleepCount++;
            fails = Math.min(fails + 1, 8);
        }
        same(asleepCount, 13, "asleep retries in first hour");
        same(PowerBudget.asleepRetryEventsInFirstHour(), 13, "helper agrees with fake clock");

        int hourTwo = 0;
        long limit = 7_200_000L;
        while (true) {
            long delay = PowerBudget.openRetryDelayMs(false, fails);
            if (asleepClock + delay > limit) break;
            asleepClock += delay;
            hourTwo++;
        }
        same(hourTwo, 12, "asleep retries in second hour");
    }

    private static void glanceAndPeek() {
        same(PowerBudget.eventsPerHour(PowerBudget.GLANCE_AWAKE_MS), 240, "glance awake/h");
        same(PowerBudget.eventsPerHour(PowerBudget.GLANCE_ASLEEP_MS), 12, "glance asleep/h");
        same(PowerBudget.eventsPerHour(PowerBudget.PEEK_AWAKE_MS), 12, "peek awake/h");
        same(PowerBudget.PEEK_ASLEEP_MS, 60_000L, "peek asleep cutoff");
        expect(PowerBudget.shouldScheduleRotate(true, true), "rotate schedules while awake");
        expect(!PowerBudget.shouldScheduleRotate(true, false), "rotate pauses while asleep");
        expect(!PowerBudget.shouldScheduleRotate(false, true), "rotate does not schedule when not counting");
    }

    private static void tvSleepAndWake() {
        expect(PowerBudget.effectiveAwake(true, false, false), "awake when screen on and not idle");
        expect(!PowerBudget.effectiveAwake(true, true, false), "idle TV sleeps core without sharing");
        expect(!PowerBudget.effectiveAwake(false, false, false), "dark screen sleeps core");
        expect(PowerBudget.effectiveAwake(false, true, true), "sharing keeps core awake during Doze");
        expect(PowerBudget.effectiveAwake(true, true, true), "sharing keeps core awake with screen on");

        expect(!PowerBudget.shouldWakeRecover(0L, 60_000L, 30_000L), "no dark timestamp");
        expect(!PowerBudget.shouldWakeRecover(10_000L, 39_999L, 30_000L), "short dark gap");
        expect(PowerBudget.shouldWakeRecover(10_000L, 40_000L, 30_000L), "exact dark threshold");
        expect(PowerBudget.shouldWakeRecover(10_000L, 120_000L, 30_000L), "long dark gap");
    }

    private static void trimRules() {
        expect(!PowerBudget.shouldTrimCore(PowerBudget.TRIM_RUNNING_MODERATE, false, 100_000L, -1L), "ignore moderate");
        expect(!PowerBudget.shouldTrimCore(PowerBudget.TRIM_UI_HIDDEN, true, 100_000L, -1L), "ignore ui hidden while visible");
        expect(PowerBudget.shouldTrimCore(PowerBudget.TRIM_UI_HIDDEN, false, 100_000L, -1L), "trim on ui hidden in background");
        expect(PowerBudget.shouldTrimCore(PowerBudget.TRIM_RUNNING_LOW, true, 100_000L, -1L), "trim on running low even visible");
        expect(!PowerBudget.shouldTrimCore(PowerBudget.TRIM_RUNNING_CRITICAL, false, 129_999L, 100_000L), "cooldown blocks burst");
        expect(PowerBudget.shouldTrimCore(PowerBudget.TRIM_COMPLETE, false, 130_000L, 100_000L), "cooldown expires at 30s");

        expect(!PowerBudget.shouldDropHeavyCaches(PowerBudget.TRIM_RUNNING_LOW, true, false), "keep caches while visible");
        expect(!PowerBudget.shouldDropHeavyCaches(PowerBudget.TRIM_COMPLETE, false, true), "keep caches while searching");
        expect(!PowerBudget.shouldDropHeavyCaches(PowerBudget.TRIM_RUNNING_MODERATE, false, false), "keep caches on moderate");
        expect(PowerBudget.shouldDropHeavyCaches(PowerBudget.TRIM_RUNNING_LOW, false, false), "drop caches on low in background");
        expect(PowerBudget.shouldDropHeavyCaches(PowerBudget.TRIM_COMPLETE, false, false), "drop caches on complete in background");
    }

    private static void linkFingerprints() {
        String a = PowerBudget.linkFingerprint("wlan0", Arrays.asList("192.168.1.20", "192.168.1.10", "", null), Arrays.asList("1.1.1.1", "8.8.8.8"));
        String b = PowerBudget.linkFingerprint("wlan0", Arrays.asList("192.168.1.10", "192.168.1.20"), Arrays.asList("8.8.8.8", "1.1.1.1"));
        String c = PowerBudget.linkFingerprint("wlan0", Arrays.asList("192.168.1.10", "192.168.1.21"), Arrays.asList("8.8.8.8", "1.1.1.1"));
        String d = PowerBudget.linkFingerprint(null, Collections.emptyList(), Collections.emptyList());
        sameText(a, "wlan0|192.168.1.10,192.168.1.20|1.1.1.1,8.8.8.8", "sorted fingerprint");
        sameText(b, a, "order independent fingerprint");
        sameText(d, "||", "empty fingerprint");
        expect(!PowerBudget.linkPropertiesChanged(null, a), "initial observation is not a change");
        expect(!PowerBudget.linkPropertiesChanged(a, null), "null current is not a change");
        expect(!PowerBudget.linkPropertiesChanged(a, b), "reordered values are not a change");
        expect(PowerBudget.linkPropertiesChanged(a, c), "new address is a change");
    }

    public static void main(String[] args) {
        besideHour();
        openRetryHour();
        glanceAndPeek();
        tvSleepAndWake();
        trimRules();
        linkFingerprints();
    }
}
