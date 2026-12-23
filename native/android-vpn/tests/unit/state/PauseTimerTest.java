// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** Pure JVM checks for PauseTimer: durations, expiry, boot recovery, guards, and clock labels. */
public final class PauseTimerTest {
    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual)))
            throw new AssertionError("Expected " + expected + ", got " + actual);
    }

    public static void main(String[] args) throws Exception {
        long t0 = 1_700_000_000_000L;
        PauseTimer p5 = PauseTimer.start(PauseTimer.Kind.PAUSE, t0, PauseTimer.FIVE_MIN_MS);
        same(p5.kind, PauseTimer.Kind.PAUSE);
        same(p5.untilMs, t0 + 300_000L);
        expect(p5.active(t0), "active at start");
        expect(p5.paused(t0 + 1000L), "paused during span");
        expect(!p5.autoOff(t0 + 1000L), "not autoOff");
        same(p5.remainingMs(t0 + 60_000L), 240_000L);
        expect(!p5.active(p5.untilMs), "not active at boundary");
        expect(p5.expired(p5.untilMs), "expired at boundary");
        same(p5.remainingMs(p5.untilMs + 1), 0L);

        PauseTimer off = PauseTimer.start(PauseTimer.Kind.AUTO_OFF, t0, PauseTimer.ONE_HOUR_MS);
        same(off.kind, PauseTimer.Kind.AUTO_OFF);
        expect(off.autoOff(t0 + 1), "autoOff active");
        expect(!off.paused(t0 + 1), "autoOff is not paused");

        same(PauseTimer.start(PauseTimer.Kind.PAUSE, t0, 0), PauseTimer.NONE);
        same(PauseTimer.start(PauseTimer.Kind.NONE, t0, 5000), PauseTimer.NONE);
        same(PauseTimer.ofName("UNKNOWN", t0 + 1000), PauseTimer.NONE);
        same(PauseTimer.ofName("PAUSE", 0), PauseTimer.NONE);
        same(PauseTimer.ofName("PAUSE", t0 + 1000).kind, PauseTimer.Kind.PAUSE);

        // Clock jumped far backward during active timer
        long back = t0 - PauseTimer.MAX_SPAN_MS - 1000L;
        expect(!p5.active(back), "pause not active after far backward clock jump");
        expect(!p5.paused(back), "pause not paused after far backward clock jump");
        expect(p5.expired(back), "pause expired after far backward clock jump");
        same(p5.remainingMs(back), 0L);
        expect(!off.active(back), "autoOff not active after far backward clock jump");
        expect(!off.autoOff(back), "autoOff not autoOff after far backward clock jump");
        expect(!off.expired(back), "autoOff not expired after far backward clock jump");
        same(off.remainingMs(back), 0L);

        // Boot actions
        same(PauseTimer.NONE.onBoot(t0), PauseTimer.BootAction.NONE);
        same(p5.onBoot(t0 + 10_000L), PauseTimer.BootAction.REARM_PAUSE);
        same(p5.onBoot(p5.untilMs), PauseTimer.BootAction.RESUME_NOW);
        same(p5.onBoot(p5.untilMs + 60_000L), PauseTimer.BootAction.RESUME_NOW);
        // Clock jumped far backward
        same(p5.onBoot(t0 - PauseTimer.MAX_SPAN_MS - 1000L), PauseTimer.BootAction.RESUME_NOW);

        same(off.onBoot(t0 + 10_000L), PauseTimer.BootAction.REARM_AUTO_OFF);
        same(off.onBoot(off.untilMs), PauseTimer.BootAction.STAY_OFF);
        same(off.onBoot(off.untilMs + 10_000L), PauseTimer.BootAction.STAY_OFF);
        same(off.onBoot(t0 - PauseTimer.MAX_SPAN_MS - 1000L), PauseTimer.BootAction.NONE);

        // Safety guards
        expect(PauseTimer.canPause(true, true, false), "allowed for open connected session without lockdown");
        expect(!PauseTimer.canPause(false, true, false), "refused when disconnected");
        expect(!PauseTimer.canPause(true, false, false), "refused for private pool");
        expect(!PauseTimer.canPause(true, true, true), "refused under lockdown");
        expect(PauseTimer.needsWarning(true), "alwaysHide warns");
        expect(!PauseTimer.needsWarning(false), "no warning without alwaysHide");

        // Clock formatting and localized labels
        Texts.use("ru");
        same(PauseTimer.clock(14, 35), "14:35");
        same(PauseTimer.clock(0, 5), "00:05");
        same(PauseTimer.clock(99, -3), "23:00");
        same(PauseTimer.pausedLabel("14:35"), "Пауза до 14:35");
        same(PauseTimer.autoOffLabel("15:20"), "Отключится в 15:20");

        Texts.use("en");
        same(PauseTimer.pausedLabel("14:35"), "Paused until 14:35");
        same(PauseTimer.autoOffLabel("15:20"), "Turns off at 15:20");

        Texts.use("fa");
        same(PauseTimer.clock(14, 35), "۱۴:۳۵");

        System.out.println("PauseTimer OK");
    }
}
