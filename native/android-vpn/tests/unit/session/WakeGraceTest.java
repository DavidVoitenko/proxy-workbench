// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

/** Table-driven checks for WakeGrace without Android timers or network calls. */
public final class WakeGraceTest {
    private static final class Case {
        final String name;
        final boolean wake;
        final long offsetMs;
        final boolean live, validated;
        final WakeGrace.Kind expectedKind;
        final long expectedDelayMs;
        final boolean expectedActive, expectedWaiting;
        final int expectedLiveFailures, expectedRetries;

        Case(String name, boolean wake, long offsetMs, boolean live, boolean validated,
             WakeGrace.Kind expectedKind, long expectedDelayMs,
             boolean expectedActive, boolean expectedWaiting,
             int expectedLiveFailures, int expectedRetries) {
            this.name = name;
            this.wake = wake;
            this.offsetMs = offsetMs;
            this.live = live;
            this.validated = validated;
            this.expectedKind = expectedKind;
            this.expectedDelayMs = expectedDelayMs;
            this.expectedActive = expectedActive;
            this.expectedWaiting = expectedWaiting;
            this.expectedLiveFailures = expectedLiveFailures;
            this.expectedRetries = expectedRetries;
        }
    }

    private static void expect(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    private static void singleDecisionTable() {
        long base = 1_000_000L;
        Case[] cases = {
            new Case("no wake fails immediately", false, 0L, true, true,
                WakeGrace.Kind.FAIL, 0L, false, false, 0, 0),
            new Case("first failure right after wake retries soon", true, 0L, true, true,
                WakeGrace.Kind.RETRY_LATER, WakeGrace.FIRST_RETRY_MS, true, true, 1, 1),
            new Case("boundary failure at wake window still retries", true, WakeGrace.WAKE_WINDOW_MS, true, true,
                WakeGrace.Kind.RETRY_LATER, WakeGrace.FIRST_RETRY_MS, true, true, 1, 1),
            new Case("failure past wake window fails immediately", true, WakeGrace.WAKE_WINDOW_MS + 1L, true, true,
                WakeGrace.Kind.FAIL, 0L, false, false, 0, 0),
            new Case("clock rollback expires safely", true, -1L, true, true,
                WakeGrace.Kind.FAIL, 0L, false, false, 0, 0),
            new Case("unvalidated live network retries without counting live failure", true, 1_000L, true, false,
                WakeGrace.Kind.RETRY_LATER, WakeGrace.FIRST_RETRY_MS, true, true, 0, 1),
            new Case("non-live network waits without counting failures", true, 1_000L, false, false,
                WakeGrace.Kind.WAIT_FOR_NETWORK, 0L, true, false, 0, 0),
        };
        for (Case c : cases) {
            WakeGrace grace = new WakeGrace();
            if (c.wake) grace.onWake(base);
            WakeGrace.Decision got = grace.onFailure(base + c.offsetMs, c.live, c.validated);
            expect(got.kind == c.expectedKind, c.name + ": kind=" + got.kind);
            expect(got.delayMs == c.expectedDelayMs, c.name + ": delay=" + got.delayMs);
            expect(grace.isActive() == c.expectedActive, c.name + ": active");
            expect(grace.isWaitingForRetry() == c.expectedWaiting, c.name + ": waiting");
            expect(grace.liveFailures() == c.expectedLiveFailures, c.name + ": liveFailures=" + grace.liveFailures());
            expect(grace.retries() == c.expectedRetries, c.name + ": retries=" + grace.retries());
        }
    }

    private static void liveValidatedLimit() {
        WakeGrace grace = new WakeGrace();
        grace.onWake(10_000L);
        WakeGrace.Decision first = grace.onFailure(18_000L, true, true);
        expect(first.kind == WakeGrace.Kind.RETRY_LATER && first.delayMs == WakeGrace.FIRST_RETRY_MS, "first retry");
        grace.onRetryStarted();
        WakeGrace.Decision second = grace.onFailure(25_000L, true, true);
        expect(second.kind == WakeGrace.Kind.RETRY_LATER && second.delayMs == WakeGrace.NEXT_RETRY_MS, "second retry");
        grace.onRetryStarted();
        WakeGrace.Decision third = grace.onFailure(32_000L, true, true);
        expect(third.kind == WakeGrace.Kind.FAIL && third.delayMs == 0L, "third fails");
        expect(!grace.isActive() && !grace.isWaitingForRetry() && grace.liveFailures() == 0 && grace.retries() == 0,
            "reset after limit");
    }

    private static void unvalidatedNetworkReadyAndCap() {
        WakeGrace grace = new WakeGrace();
        grace.onWake(0L);
        WakeGrace.Decision first = grace.onFailure(8_000L, true, false);
        expect(first.kind == WakeGrace.Kind.RETRY_LATER && first.delayMs == WakeGrace.FIRST_RETRY_MS, "unvalidated 1");
        expect(grace.liveFailures() == 0 && grace.retries() == 1 && grace.isWaitingForRetry(), "waiting 1");
        expect(grace.onNetworkReady(9_000L), "network ready triggers once");
        expect(!grace.onNetworkReady(9_100L), "duplicate network ready ignored");
        WakeGrace.Decision second = grace.onFailure(15_000L, true, false);
        expect(second.kind == WakeGrace.Kind.RETRY_LATER && second.delayMs == WakeGrace.NEXT_RETRY_MS, "unvalidated 2");
        grace.onRetryStarted();
        WakeGrace.Decision third = grace.onFailure(25_000L, true, false);
        expect(third.kind == WakeGrace.Kind.RETRY_LATER && third.delayMs == WakeGrace.NEXT_RETRY_MS, "unvalidated 3");
        grace.onRetryStarted();
        WakeGrace.Decision fourth = grace.onFailure(35_000L, true, false);
        expect(fourth.kind == WakeGrace.Kind.FAIL && !grace.isActive(), "capped at MAX_RETRIES");
    }

    private static void networkLossSpanAndResets() {
        WakeGrace grace = new WakeGrace();
        grace.onWake(1_000L);
        expect(grace.onFailure(5_000L, true, true).kind == WakeGrace.Kind.RETRY_LATER, "retry before loss");
        grace.onNetworkLost();
        expect(grace.isActive() && !grace.isWaitingForRetry() && grace.liveFailures() == 0 && grace.retries() == 1,
            "loss resets liveFailures while keeping episode bound");
        expect(grace.onFailure(8_000L, false, false).kind == WakeGrace.Kind.WAIT_FOR_NETWORK, "still offline waits");
        expect(grace.onFailure(1_000L + WakeGrace.MAX_SPAN_MS + 1L, true, true).kind == WakeGrace.Kind.FAIL,
            "episode expires past MAX_SPAN_MS");

        grace.onWake(2_000L);
        expect(grace.onFailure(4_000L, true, false).kind == WakeGrace.Kind.RETRY_LATER, "retry before ready expiry");
        expect(!grace.onNetworkReady(2_000L + WakeGrace.MAX_SPAN_MS + 1L) && !grace.isActive(),
            "expired networkReady resets");

        grace.onWake(5_000L);
        grace.onSuccess();
        expect(!grace.isActive() && grace.onFailure(6_000L, true, true).kind == WakeGrace.Kind.FAIL,
            "onSuccess clears grace");

        grace.onWake(7_000L);
        grace.reset();
        expect(!grace.isActive() && grace.onFailure(8_000L, true, true).kind == WakeGrace.Kind.FAIL,
            "reset clears grace");
    }

    public static void main(String[] args) {
        singleDecisionTable();
        liveValidatedLimit();
        unvalidatedNetworkReadyAndCap();
        networkLossSpanAndResets();
        System.out.println("Wake grace OK");
    }
}
