// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** Pure decision logic for periodic address rotation. No Android imports. */
public final class Rotate {
    public static final int OFF = 0;
    public static final int TEN_MIN = 10;
    public static final int THIRTY_MIN = 30;
    public static final int SIXTY_MIN = 60;
    public static final int[] INTERVALS = {OFF, TEN_MIN, THIRTY_MIN, SIXTY_MIN};
    public static final long MINUTE_MS = 60_000L;
    public static final long RETRY_MS = 5 * MINUTE_MS;

    public enum Outcome { SWITCHED, NONE_FOUND, CANCELLED }

    private int intervalMinutes = OFF;
    private boolean sessionOpen;
    private boolean connected;
    private boolean paused;
    private boolean userSearching;
    private boolean rotating;
    private boolean sharing;
    private boolean pinnedOwn;
    private boolean retrying;
    private String serverKey;
    private long accumulatedMs;
    private long tickingSinceMs = -1L;

    public static int normalize(int minutes) {
        if (minutes == TEN_MIN || minutes == THIRTY_MIN || minutes == SIXTY_MIN) return minutes;
        return OFF;
    }

    public static long intervalMs(int minutes) {
        return normalize(minutes) * MINUTE_MS;
    }

    public static int displayMinutes(long remainingMs) {
        if (remainingMs <= 0L) return 0;
        return (int) ((remainingMs + MINUTE_MS - 1L) / MINUTE_MS);
    }

    /** Sleep the full interval when no screen displays minutes left; tick every minute while visible. */
    public static long nextTickDelayMs(long remainingMs, boolean uiVisible) {
        return Math.max(250L, uiVisible ? Math.min(remainingMs, MINUTE_MS) : remainingMs);
    }

    public static String summary(int minutes) {
        int n = normalize(minutes);
        return n == OFF ? Lang.t("rotate_off") : Lang.t("rotate_every", n);
    }

    public static String homeLabel(int minutes) {
        return minutes <= 0 ? "" : Lang.t("rotate_next", minutes);
    }

    private void flush(long nowMs) {
        if (tickingSinceMs >= 0L) {
            if (nowMs > tickingSinceMs) {
                accumulatedMs += (nowMs - tickingSinceMs);
            }
            tickingSinceMs = nowMs;
        }
    }

    private boolean eligible() {
        return intervalMinutes > 0 && sessionOpen && connected && !paused
            && !userSearching && !rotating && !sharing && !pinnedOwn;
    }

    private long targetMs() {
        return retrying ? RETRY_MS : intervalMs(intervalMinutes);
    }

    /** Updates state and returns true when it is time to look for another server. */
    public synchronized boolean sync(
            int minutes,
            boolean sessionOpen,
            boolean connected,
            String serverKey,
            boolean paused,
            boolean userSearching,
            boolean sharing,
            boolean pinnedOwn,
            long nowMs) {
        flush(nowMs);
        int nextInterval = normalize(minutes);
        if (nextInterval != this.intervalMinutes) {
            this.intervalMinutes = nextInterval;
            accumulatedMs = 0L;
            retrying = false;
            if (nextInterval == OFF) rotating = false;
        }
        this.sessionOpen = sessionOpen;
        this.connected = connected;
        this.paused = paused;
        this.userSearching = userSearching;
        this.sharing = sharing;
        this.pinnedOwn = pinnedOwn;
        if (!sessionOpen || intervalMinutes == OFF || paused) {
            accumulatedMs = 0L;
            tickingSinceMs = -1L;
            retrying = false;
            rotating = false;
            this.serverKey = null;
            return false;
        }
        if (userSearching || sharing || pinnedOwn) {
            rotating = false;
        }
        if (connected && serverKey != null && !serverKey.isEmpty()) {
            if (this.serverKey != null && !this.serverKey.equals(serverKey)) {
                accumulatedMs = 0L;
                retrying = false;
                if (!rotating) rotating = false;
            }
            this.serverKey = serverKey;
        }
        if (eligible()) {
            if (tickingSinceMs < 0L) tickingSinceMs = nowMs;
            return accumulatedMs >= targetMs();
        }
        tickingSinceMs = -1L;
        return false;
    }

    public synchronized void startAttempt(long nowMs) {
        flush(nowMs);
        rotating = true;
        tickingSinceMs = -1L;
    }

    public synchronized void onOutcome(Outcome outcome, long nowMs) {
        rotating = false;
        if (outcome == Outcome.SWITCHED) {
            accumulatedMs = 0L;
            retrying = false;
        } else if (outcome == Outcome.NONE_FOUND) {
            accumulatedMs = 0L;
            retrying = true;
        }
        tickingSinceMs = eligible() ? nowMs : -1L;
    }

    public synchronized void stop() {
        sessionOpen = false;
        connected = false;
        paused = false;
        userSearching = false;
        rotating = false;
        sharing = false;
        pinnedOwn = false;
        retrying = false;
        serverKey = null;
        accumulatedMs = 0L;
        tickingSinceMs = -1L;
    }

    public synchronized boolean counting() {
        return eligible() && tickingSinceMs >= 0L;
    }

    public synchronized boolean rotating() {
        return rotating;
    }

    public synchronized boolean retrying() {
        return retrying;
    }

    public synchronized long remainingMs(long nowMs) {
        if (!eligible()) return -1L;
        long elapsed = accumulatedMs + (tickingSinceMs >= 0L && nowMs > tickingSinceMs ? nowMs - tickingSinceMs : 0L);
        long left = targetMs() - elapsed;
        return left > 0L ? left : 0L;
    }

    public synchronized int remainingMinutes(long nowMs) {
        long rem = remainingMs(nowMs);
        return rem < 0L ? 0 : displayMinutes(rem);
    }
}
