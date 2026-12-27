// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

/**
 * Tolerates brief slow-radio failures right after the device wakes from sleep.
 * No Android classes or timers here; Recovery owns scheduling and keeps traffic blocked.
 */
public final class WakeGrace {
    /** Initial failure must arrive within this window after wake. */
    public static final long WAKE_WINDOW_MS = 30_000L;
    /** Upper bound for one wake episode across retries and network flaps. */
    public static final long MAX_SPAN_MS = 120_000L;
    public static final long FIRST_RETRY_MS = 3_000L;
    public static final long NEXT_RETRY_MS = 5_000L;
    /** Consecutive failures on a live validated network before falling back to normal failure action. */
    public static final int LIVE_FAILURE_LIMIT = 3;
    /** Upper bound on retries even if a restricted network never reports validated. */
    public static final int MAX_RETRIES = 3;

    public enum Kind { FAIL, RETRY_LATER, WAIT_FOR_NETWORK }

    public static final class Decision {
        public static final Decision FAIL = new Decision(Kind.FAIL, 0L);
        public static final Decision WAIT = new Decision(Kind.WAIT_FOR_NETWORK, 0L);

        public final Kind kind;
        public final long delayMs;

        private Decision(Kind kind, long delayMs) {
            this.kind = kind;
            this.delayMs = delayMs;
        }

        static Decision retry(long delayMs) {
            return new Decision(Kind.RETRY_LATER, delayMs);
        }
    }

    private boolean active, waitingForRetry;
    private long wokeAt;
    private int liveFailures, retries;

    public void onWake(long nowMs) {
        active = true;
        waitingForRetry = false;
        wokeAt = nowMs;
        liveFailures = 0;
        retries = 0;
    }

    public void onSuccess() {
        reset();
    }

    public void reset() {
        active = false;
        waitingForRetry = false;
        wokeAt = 0L;
        liveFailures = 0;
        retries = 0;
    }

    public void onNetworkLost() {
        waitingForRetry = false;
        liveFailures = 0;
    }

    public void onRetryStarted() {
        waitingForRetry = false;
    }

    /** True once when a validated network arrives while waiting for a wake retry. */
    public boolean onNetworkReady(long nowMs) {
        if (!active || !waitingForRetry) return false;
        if (expired(nowMs)) {
            reset();
            return false;
        }
        waitingForRetry = false;
        return true;
    }

    public Decision onFailure(long nowMs, boolean networkLive, boolean networkValidated) {
        if (!active) return Decision.FAIL;
        if (expired(nowMs)) {
            reset();
            return Decision.FAIL;
        }
        if (!networkLive) {
            waitingForRetry = false;
            liveFailures = 0;
            return Decision.WAIT;
        }
        if (networkValidated) {
            liveFailures++;
            if (liveFailures >= LIVE_FAILURE_LIMIT) {
                reset();
                return Decision.FAIL;
            }
        }
        if (retries >= MAX_RETRIES) {
            reset();
            return Decision.FAIL;
        }
        retries++;
        waitingForRetry = true;
        return Decision.retry(retries == 1 ? FIRST_RETRY_MS : NEXT_RETRY_MS);
    }

    public boolean isActive() { return active; }
    public boolean isWaitingForRetry() { return waitingForRetry; }
    public int liveFailures() { return liveFailures; }
    public int retries() { return retries; }

    private boolean expired(long nowMs) {
        long elapsed = nowMs - wokeAt;
        if (elapsed < 0L) return true;
        return retries == 0 ? elapsed > WAKE_WINDOW_MS : elapsed > MAX_SPAN_MS;
    }
}
