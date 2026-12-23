// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;

/** Pure decision logic for timed pause and scheduled turn-off. No Android imports. */
public final class PauseTimer {
    public static final long FIVE_MIN_MS = 5 * 60_000L;
    public static final long FIFTEEN_MIN_MS = 15 * 60_000L;
    public static final long ONE_HOUR_MS = 60 * 60_000L;
    public static final long MAX_SPAN_MS = 24 * 60 * 60_000L;

    public enum Kind { NONE, PAUSE, AUTO_OFF }

    public enum BootAction { NONE, RESUME_NOW, REARM_PAUSE, REARM_AUTO_OFF, STAY_OFF }

    public static final PauseTimer NONE = new PauseTimer(Kind.NONE, 0L);

    public final Kind kind;
    public final long untilMs;

    private PauseTimer(Kind kind, long untilMs) {
        this.kind = kind == null ? Kind.NONE : kind;
        this.untilMs = this.kind == Kind.NONE ? 0L : untilMs;
    }

    public static PauseTimer of(Kind kind, long untilMs) {
        if (kind == null || kind == Kind.NONE || untilMs <= 0L) return NONE;
        return new PauseTimer(kind, untilMs);
    }

    public static PauseTimer ofName(String name, long untilMs) {
        if (name == null || name.isEmpty() || untilMs <= 0L) return NONE;
        for (Kind value : Kind.values()) if (value.name().equals(name)) return of(value, untilMs);
        return NONE;
    }

    public static PauseTimer start(Kind kind, long nowMs, long durationMs) {
        if (kind == null || kind == Kind.NONE || durationMs <= 0L) return NONE;
        return new PauseTimer(kind, nowMs + durationMs);
    }

    public boolean active(long nowMs) {
        return kind != Kind.NONE && untilMs > nowMs && untilMs - nowMs <= MAX_SPAN_MS;
    }

    public boolean expired(long nowMs) {
        return kind != Kind.NONE && (untilMs <= nowMs || kind == Kind.PAUSE && untilMs - nowMs > MAX_SPAN_MS);
    }

    public boolean paused(long nowMs) {
        return kind == Kind.PAUSE && active(nowMs);
    }

    public boolean autoOff(long nowMs) {
        return kind == Kind.AUTO_OFF && active(nowMs);
    }

    public long remainingMs(long nowMs) {
        return active(nowMs) ? untilMs - nowMs : 0L;
    }

    /** What to do after a restart of the phone. A pause whose end passed or jumped far away resumes at once. */
    public BootAction onBoot(long nowMs) {
        if (kind == Kind.PAUSE) {
            if (untilMs <= nowMs || untilMs - nowMs > MAX_SPAN_MS) return BootAction.RESUME_NOW;
            return BootAction.REARM_PAUSE;
        }
        if (kind == Kind.AUTO_OFF) {
            if (untilMs <= nowMs) return BootAction.STAY_OFF;
            if (untilMs - nowMs <= MAX_SPAN_MS) return BootAction.REARM_AUTO_OFF;
            return BootAction.NONE;
        }
        return BootAction.NONE;
    }

    /** Pause is only for an active open session, never for lockdown or the private pool. */
    public static boolean canPause(boolean connected, boolean openSession, boolean lockdown) {
        return connected && openSession && !lockdown;
    }

    /** When the person always hides their address, ask before pausing. */
    public static boolean needsWarning(boolean alwaysHide) {
        return alwaysHide;
    }

    /** HH:mm in the digits of the active language. */
    public static String clock(int hour, int minute) {
        int h = Math.max(0, Math.min(23, hour));
        int m = Math.max(0, Math.min(59, minute));
        return Lang.number(String.format(Locale.ROOT, "%02d:%02d", h, m));
    }

    public static String pausedLabel(String time) {
        return Lang.t("quick_paused_until", time == null ? "" : time);
    }

    public static String autoOffLabel(String time) {
        return Lang.t("quick_off_at", time == null ? "" : time);
    }
}
