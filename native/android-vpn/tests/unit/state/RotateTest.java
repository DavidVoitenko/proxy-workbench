// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** Pure JVM checks for Rotate: intervals, connected time, retry, pause, sharing, pinned own server, and labels. */
public final class RotateTest {
    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected " + expected + ", got " + actual);
        }
    }

    public static void main(String[] args) throws Exception {
        // Normalization and interval durations
        same(Rotate.normalize(0), Rotate.OFF);
        same(Rotate.normalize(10), Rotate.TEN_MIN);
        same(Rotate.normalize(30), Rotate.THIRTY_MIN);
        same(Rotate.normalize(60), Rotate.SIXTY_MIN);
        same(Rotate.normalize(-5), Rotate.OFF);
        same(Rotate.normalize(5), Rotate.OFF);
        same(Rotate.normalize(15), Rotate.OFF);
        same(Rotate.normalize(99), Rotate.OFF);

        same(Rotate.intervalMs(0), 0L);
        same(Rotate.intervalMs(10), 600_000L);
        same(Rotate.intervalMs(30), 1_800_000L);
        same(Rotate.intervalMs(60), 3_600_000L);
        same(Rotate.intervalMs(15), 0L);

        // Display rounding boundaries
        same(Rotate.displayMinutes(-1L), 0);
        same(Rotate.displayMinutes(0L), 0);
        same(Rotate.displayMinutes(1L), 1);
        same(Rotate.displayMinutes(59_999L), 1);
        same(Rotate.displayMinutes(60_000L), 1);
        same(Rotate.displayMinutes(60_001L), 2);
        same(Rotate.displayMinutes(12 * 60_000L), 12);
        same(Rotate.displayMinutes(60 * 60_000L), 60);

        // Connected time accumulation for 10, 30, 60 min
        long t = 1_000L;
        Rotate r = new Rotate();
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "not due at start");
        expect(r.counting(), "counting when eligible");
        same(r.remainingMinutes(t), 10);
        same(r.remainingMs(t), 600_000L);

        t += 4 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "not due at 4 min");
        same(r.remainingMinutes(t), 6);

        // Offline gap freezes connected time
        expect(!r.sync(Rotate.TEN_MIN, true, false, null, false, false, false, false, t), "offline not due");
        expect(!r.counting(), "not counting offline");
        same(r.remainingMs(t + 10 * Rotate.MINUTE_MS), -1L);
        same(r.remainingMinutes(t + 10 * Rotate.MINUTE_MS), 0);

        t += 20 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "reconnected same key keeps elapsed");
        same(r.remainingMinutes(t), 6);

        // Complete the remaining 6 minutes
        t += 6 * Rotate.MINUTE_MS - 1L;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "1ms early");
        same(r.remainingMinutes(t), 1);
        t += 1L;
        expect(r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "due at 10 min");

        // Attempt fails: retry in 5 min
        r.startAttempt(t);
        expect(r.rotating(), "rotating during attempt");
        expect(!r.counting(), "not counting during attempt");
        same(r.remainingMs(t + 10_000L), -1L);
        t += 30_000L;
        r.onOutcome(Rotate.Outcome.NONE_FOUND, t);
        expect(!r.rotating(), "attempt ended");
        expect(r.retrying(), "retrying after none found");
        same(r.remainingMinutes(t), 5);

        t += 4 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "not due before 5 min retry");
        same(r.remainingMinutes(t), 1);
        t += Rotate.MINUTE_MS;
        expect(r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "due after 5 min retry");

        // Attempt succeeds: back to full 10 min interval
        r.startAttempt(t);
        r.onOutcome(Rotate.Outcome.SWITCHED, t + 5_000L);
        expect(!r.retrying(), "retry cleared after switch");
        same(r.remainingMinutes(t + 5_000L), 10);

        // Server change resets elapsed and retry mode
        t += 5_000L;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k1", false, false, false, false, t), "start k1");
        t += 7 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "switched to k2 resets");
        same(r.remainingMinutes(t), 10);

        // Cancelled attempt preserves elapsed
        t += 3 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "at 3 min");
        r.startAttempt(t);
        r.onOutcome(Rotate.Outcome.CANCELLED, t + 10_000L);
        expect(!r.retrying(), "cancelled does not force retry");
        same(r.remainingMinutes(t + 10_000L), 7);

        // User search freezes time without counting search duration
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, true, false, false, t + 10_000L), "user search blocks");
        expect(!r.counting(), "not counting during user search");
        t += 15 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "search ended, same elapsed");
        same(r.remainingMinutes(t), 7);

        // Sharing with TV stops rotation and does not count sharing time
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, true, false, t), "sharing blocks");
        expect(!r.counting(), "not counting during sharing");
        same(r.remainingMs(t), -1L);
        same(r.remainingMinutes(t), 0);
        t += 15 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "sharing stopped");
        same(r.remainingMinutes(t), 7);

        // Own pinned server disables rotation
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, true, t), "pinned own blocks");
        expect(!r.counting(), "not counting for pinned own");
        same(r.remainingMs(t), -1L);
        same(r.remainingMinutes(t), 0);
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "unpinned resumes");
        same(r.remainingMinutes(t), 7);

        // Pause resets timer
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", true, false, false, false, t), "paused blocks");
        expect(!r.counting(), "not counting paused");
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t + 5_000L), "after pause starts fresh");
        same(r.remainingMinutes(t + 5_000L), 10);

        // Interval change resets cleanly (60 -> 30 -> off)
        t += 10_000L;
        expect(!r.sync(Rotate.SIXTY_MIN, true, true, "k2", false, false, false, false, t), "60 min started");
        same(r.remainingMinutes(t), 60);
        t += 20 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.THIRTY_MIN, true, true, "k2", false, false, false, false, t), "60 -> 30 resets");
        same(r.remainingMinutes(t), 30);
        t += 30 * Rotate.MINUTE_MS;
        expect(r.sync(Rotate.THIRTY_MIN, true, true, "k2", false, false, false, false, t), "due at 30 min");
        expect(!r.sync(Rotate.OFF, true, true, "k2", false, false, false, false, t), "turned off");
        same(r.remainingMinutes(t), 0);

        // Session close and explicit stop() reset state
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "start again");
        t += 5 * Rotate.MINUTE_MS;
        expect(!r.sync(Rotate.TEN_MIN, false, false, null, false, false, false, false, t), "session closed");
        same(r.remainingMinutes(t), 0);
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k2", false, false, false, false, t), "fresh session");
        same(r.remainingMinutes(t), 10);
        r.stop();
        expect(!r.counting(), "stopped");
        same(r.remainingMs(t), -1L);

        // Backward clock safety
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k3", false, false, false, false, 100_000L), "start k3");
        expect(!r.sync(Rotate.TEN_MIN, true, true, "k3", false, false, false, false, 50_000L), "clock moved back");
        same(r.remainingMinutes(50_000L), 10);

        // Localized labels
        Texts.use("ru");
        same(Rotate.summary(Rotate.OFF), "Выключено");
        same(Rotate.summary(Rotate.THIRTY_MIN), "Каждые 30 минут");
        same(Rotate.homeLabel(12), "Новый адрес через 12 мин");
        same(Rotate.homeLabel(0), "");

        Texts.use("en");
        same(Rotate.summary(Rotate.OFF), "Off");
        same(Rotate.summary(Rotate.THIRTY_MIN), "Every 30 minutes");
        same(Rotate.homeLabel(12), "New address in 12 min");
        same(Rotate.homeLabel(0), "");

        Texts.use("fa");
        if (!Rotate.homeLabel(12).contains("۱۲")) throw new AssertionError(Rotate.homeLabel(12)); // the digits of the language, whatever the words are

        // Tick delay backs off to full remaining interval when no UI displays minutes left.
        same(Rotate.nextTickDelayMs(3_600_000L, true), 60_000L);
        same(Rotate.nextTickDelayMs(3_600_000L, false), 3_600_000L);
        same(Rotate.nextTickDelayMs(10_000L, true), 10_000L);
        same(Rotate.nextTickDelayMs(10_000L, false), 10_000L);
        same(Rotate.nextTickDelayMs(50L, true), 250L);
        same(Rotate.nextTickDelayMs(50L, false), 250L);

        System.out.println("Rotate OK");
    }
}
