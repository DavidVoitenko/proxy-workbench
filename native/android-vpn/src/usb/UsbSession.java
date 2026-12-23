// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.usb;

import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/** One confirmation, one default network. Events and ticks run on the activity's main looper. */
final class UsbSession<N> {
    private static final long APPROVAL_MS = 10_000;
    final UsbProxy proxy;
    private final N selected;
    private final BooleanSupplier current;
    private final LongSupplier clock;
    private final long deadline;
    private boolean mobile, unblocked, started;
    enum Failure { NETWORK, TIMEOUT }
    private Failure failure;

    UsbSession(UsbProxy proxy, N selected, BooleanSupplier current, LongSupplier clock) {
        this.proxy = proxy;
        this.selected = selected;
        this.current = current;
        this.clock = clock;
        deadline = clock.getAsLong() + APPROVAL_MS;
    }

    boolean starting() { return started && proxy.port == 0; }

    Failure failure() { return failure; }

    private void fail(Failure reason) {
        if (proxy.closed) return;
        failure = reason;
        proxy.close();
    }

    void available(N network) {
        if (!selected.equals(network)) fail(Failure.NETWORK);
    }

    void lost(N network) {
        if (selected.equals(network)) fail(Failure.NETWORK);
    }

    void capabilities(N network, boolean cellular) {
        if (!selected.equals(network) || !cellular) fail(Failure.NETWORK);
        else mobile = true;
    }

    void blocked(N network, boolean blocked) {
        if (!selected.equals(network) || blocked) fail(Failure.NETWORK);
        else unblocked = true;
    }

    // Poll separately from callbacks. A network lost before registration might
    // never produce onLost, and synchronous snapshots cannot confirm unblocking.
    void tick() {
        if (proxy.closed) return;
        try {
            if (proxy.budget.millisLeft() == 0) {
                proxy.close();
            } else if (!started && clock.getAsLong() >= deadline) {
                fail(Failure.TIMEOUT);
            } else if (!current.getAsBoolean()) {
                fail(Failure.NETWORK);
            } else if (!started && mobile && unblocked) {
                started = true;
                proxy.start();
            }
        } catch (RuntimeException unavailable) {
            fail(Failure.NETWORK);
        }
    }
}
