// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.HashMap;
import java.util.Map;
import org.proxyworkbench.vpn.servers.Pool;

/** One approved tunnel. Android callbacks, timers and worker results are serialized on main. */
public abstract class Recovery<N> {
    public static final long RETRY_MS = 15 * 60_000L;
    static final long SETTLE_MS = 2_000L, HANDOVER_LIMIT_MS = 5_000L, RESUME_LIMIT_MS = 60_000L;

    public final boolean cellularOnly;
    private N network;
    private boolean capable, blocked, stopped, verified;
    private boolean validated, validationLost, immediateStart;
    private long nextResume, resumedAt;
    private Pool.Selection choice;
    private final WakeGrace wakeGrace = new WakeGrace();
    private Runnable pending;
    private long pendingAt;
    private boolean pendingResumed, pendingWake;
    private enum Manual { NONE, CHECKING, HELD }
    private Manual manual = Manual.NONE;

    // A review is bound to the exact attempt. Even returning to the same row
    // after an outage cannot make an earlier confirmation valid again.
    public static final class Change {
        public final Pool.Selection from, target;

        private Change(Pool.Selection from, Pool.Selection target) {
            this.from = from;
            this.target = target;
        }
    }

    public Recovery(Pool.Selection initial, boolean cellularOnly) {
        choice = initial;
        this.cellularOnly = cellularOnly;
        // Also debounce the first validated mobile default after a Wi-Fi pause.
        immediateStart = !cellularOnly;
    }

    public abstract long now();
    public abstract void schedule(Runnable task, long delay);
    public abstract void remove(Runnable task);
    public abstract void cancelWorker();
    public abstract boolean current(N network);
    public abstract void checkApps() throws Exception;
    public abstract void probe(Pool.Selection attempt, N network);
    /** `notes` are names of texts, so the screen shows them in the language it has then. */
    public abstract void status(int index, String... notes);

    /** What the tunnel does now, for a screen that must not compare texts. Set before status() is called. */
    public enum Phase { WAITING, SETTLING, CHECKING, WORKS, FAILED, HELD, HALTED }
    private Phase phase = Phase.WAITING;
    public final Phase phase() { return phase; }

    private void tell(Phase next, String... notes) {
        phase = next;
        status(choice.index, notes);
    }

    /** A new network must settle, and one that comes and goes must not start a check every time. */
    public long settleMs() { return SETTLE_MS; }
    public long resumeLimitMs() { return RESUME_LIMIT_MS; }

    /**
     * Android has confirmed the same network again. True when the running session has checked itself, so its
     * connections stay. In a network that blocks Android's test page now and then every change would cut them.
     */
    public boolean revalidated() { return false; }

    /** Mark that the device just woke from sleep, so a single slow-radio failure does not drop straight to FAILED. */
    public final void woke() {
        if (stopped || manual != Manual.NONE) return;
        wakeGrace.onWake(now());
    }

    /** A running open session has confirmed working traffic after wake. */
    public final void wakeHealthy() {
        if (!stopped) wakeGrace.onSuccess();
    }

    /** Check a running path in place. A failed one needs a worker, not its sleeping retry timer. */
    public final boolean checkNow() {
        if (stopped || !online() || manual != Manual.NONE) return false;
        if (!current(network)) {
            lost(network);
            return false;
        }
        if (phase == Phase.FAILED) renew();
        else if (phase == Phase.SETTLING && pending != null && now() >= pendingAt) {
            boolean resumed = pendingResumed;
            boolean wake = pendingWake;
            cancel();
            if (resumed) markResumed();
            if (wake) wakeGrace.onRetryStarted();
            choice = choice.restart();
            startProbe();
        }
        return phase == Phase.WORKS;
    }

    public final boolean checkingManually() { return manual == Manual.CHECKING; }

    public final boolean canSelect() {
        return !stopped && online() && !checkingManually() && (pending == null || choice.waitBeforeRetry);
    }

    public final Change review(int index) {
        Pool.Selection target = choice.select(index);
        return target == null || !canSelect() ? null : new Change(choice, target);
    }

    public final boolean valid(Change change) {
        return change != null && change.from == choice && canSelect();
    }

    public final boolean confirm(Change change) {
        if (!valid(change) || !current(network)) return false;
        choice = change.target;
        verified = false;
        manual = Manual.CHECKING;
        wakeGrace.reset();
        cancel();
        return startProbe();
    }

    /**
     * The person changed the keys or the rules. The Android interface stays, old connections close and the
     * new choice is checked at once, so nothing goes out directly in between.
     */
    public final void renew() {
        if (stopped) return;
        manual = Manual.NONE;
        wakeGrace.reset();
        cancel();
        choice = choice.restart();
        verified = false;
        if (online()) startProbe();
        else waiting();
    }

    // Stop all transfers and retries while retaining the original Android interface.
    public final void invalidateApps() {
        if (!stopped) halt("note_apps_stale");
    }

    /** Keep the Android interface, but never run another worker with rejected rules. */
    public final void halt(String... notes) {
        stop();
        tell(Phase.HALTED, notes);
    }

    public final boolean appsCurrent() {
        if (stopped) return false;
        try {
            checkApps();
            return true;
        } catch (Exception unavailable) {
            invalidateApps();
            return false;
        }
    }

    private boolean startProbe() {
        if (!appsCurrent()) return false;
        phase = Phase.CHECKING;
        probe(choice, network);
        return true;
    }

    public final void cancelManual() {
        if (!stopped && checkingManually()) hold("note_switch_cancelled");
    }

    private void hold(String reason) {
        choice = choice.restart();
        manual = Manual.HELD;
        wakeGrace.reset();
        cancel();
        tell(Phase.HELD, reason, "note_blocked", "note_manual");
    }

    // A default callback may describe this app's own VPN even when its
    // sockets are excluded. Only consume capability and block events from
    // the NOT_VPN listener. The active UID network chooses among them.
    private static final class Link {
        boolean usable, validated, cellular, blocked = true;
    }
    private final Map<N, Link> links = new HashMap<>();

    public final void foundLink(N link) {
        if (!stopped) links.put(link, new Link());
    }

    public final void changedLink(N link, boolean usable, boolean validated, boolean cellular) {
        Link state = links.get(link);
        if (state == null) return;
        state.usable = usable;
        state.validated = validated;
        state.cellular = cellular;
        // Act on a loss immediately. Only an active-network check may resume.
        if (!usable || (cellularOnly && (!cellular || !validated)))
            capabilities(link, usable, validated, cellular);
    }

    public final void blockLink(N link, boolean value) {
        Link state = links.get(link);
        if (state == null) return;
        state.blocked = value;
        if (value) blocked(link, true);
    }

    public final void removedLink(N link) {
        links.remove(link);
        lost(link);
    }

    public final void selectLink(N active) {
        if (stopped) return;
        Link state = links.get(active);
        if (state == null) {
            if (network != null) lost(network);
            return;
        }
        available(active);
        if (state.blocked) blocked(active, true);
        capabilities(active, state.usable, state.validated, state.cellular);
        if (!state.blocked) blocked(active, false);
    }

    final void available(N current) {
        if (stopped || current.equals(network)) return;
        boolean wasOnline = online();
        network = current;
        capable = validated = validationLost = false;
        // API 29+ supplies the initial blocked status after onAvailable, LinkCallback before that.
        blocked = true;
        if (wasOnline) pause();
    }

    final void lost(N previous) {
        if (stopped || !previous.equals(network)) return;
        boolean wasOnline = online();
        network = null;
        capable = blocked = false;
        if (wasOnline) pause();
    }

    private boolean online() {
        return capable && !blocked;
    }

    final void capabilities(N current, boolean usable, boolean isValidated, boolean cellular) {
        if (stopped || !current.equals(network)) return;
        boolean wasOnline = online();
        if (cellularOnly) usable = usable && cellular && isValidated;
        // A validated transition during wake retry can probe right away instead of waiting out the pause.
        if (wasOnline && usable && isValidated && !validated && pendingWake && wakeGrace.onNetworkReady(now())) {
            validationLost = false;
            validated = true;
            capable = true;
            cancel();
            choice = choice.restart();
            startProbe();
            return;
        }
        // A private server may work even if Android's own validation cannot.
        // Revalidation signals a possible recovery on an unchanged network.
        if (wasOnline && usable && isValidated && !validated) {
            if (validationLost || pending != null) {
                if (!revalidated()) {
                    pause();
                    wasOnline = false;
                }
            } else if (phase == Phase.WORKS) {
                revalidated();
            }
        }
        validationLost = usable && !isValidated && (validationLost || validated);
        validated = isValidated;
        capable = usable;
        transition(wasOnline);
    }

    final void blocked(N current, boolean value) {
        if (stopped || !current.equals(network)) return;
        boolean wasOnline = online();
        blocked = value;
        transition(wasOnline);
    }

    private void transition(boolean wasOnline) {
        if (wasOnline == online()) return;
        if (!online()) {
            pause();
        } else if (manual == Manual.HELD) {
            tell(Phase.HELD, "note_network_back", "note_blocked_manual");
        } else if (immediateStart) {
            // Initial connection, including a request made while offline.
            startProbe();
            immediateStart = false;
        } else {
            later(Math.max(settleMs(), nextResume - now()), true);
            tell(Phase.SETTLING, "note_network_back", "note_blocked_dns");
        }
    }

    private void pause() {
        if (manual != Manual.NONE) {
            hold(cellularOnly ? "note_need_mobile" : "note_network_changed");
            return;
        }
        cancel();
        wakeGrace.onNetworkLost();
        // A partial pass on the old network proves nothing on the new one.
        choice = choice.restart();
        verified = false;
        waiting();
    }

    public final void waiting() {
        tell(Phase.WAITING, cellularOnly ? "note_wait_mobile" : "note_wait_network", "note_blocked");
    }

    private void cancel() {
        if (pending != null) remove(pending);
        pending = null;
        pendingAt = 0L;
        pendingResumed = false;
        pendingWake = false;
        cancelWorker();
    }

    public final void stop() {
        stopped = true;
        links.clear();
        manual = Manual.NONE;
        wakeGrace.reset();
        cancel();
    }

    private void markResumed() {
        resumedAt = now();
        nextResume = resumedAt + resumeLimitMs();
    }

    private void later(long delay, boolean resumed) {
        pendingAt = now() + Math.max(0L, delay);
        pendingResumed = resumed;
        pendingWake = false;
        pending = new Runnable() {
            @Override public void run() {
                if (stopped || pending != this || !online()) return;
                pending = null;
                pendingAt = 0L;
                pendingResumed = false;
                pendingWake = false;
                if (resumed) markResumed();
                choice = choice.restart();
                startProbe();
            }
        };
        schedule(pending, delay);
    }

    private void laterWake(long delay) {
        pendingAt = now() + Math.max(0L, delay);
        pendingResumed = false;
        pendingWake = true;
        pending = new Runnable() {
            @Override public void run() {
                if (stopped || pending != this || !online()) return;
                pending = null;
                pendingAt = 0L;
                pendingResumed = false;
                pendingWake = false;
                wakeGrace.onRetryStarted();
                choice = choice.restart();
                startProbe();
            }
        };
        schedule(pending, delay);
    }

    // Each attempt has a distinct Selection object, even on the same server.
    public final void checked(Pool.Selection attempt) {
        if (stopped || choice != attempt || manual == Manual.HELD) return;
        if (!appsCurrent()) return;
        if (!current(network)) {
            cancelWorker();
            failed(attempt, false);
            return;
        }
        manual = Manual.NONE;
        verified = true;
        // A healthy handover does not keep the full failure throttle against the next network switch.
        if (!cellularOnly && nextResume > resumedAt)
            nextResume = Math.min(nextResume, resumedAt + Math.min(resumeLimitMs(), HANDOVER_LIMIT_MS));
        wakeGrace.onSuccess();
        tell(Phase.WORKS, "note_dns_works");
    }

    public final void failed(Pool.Selection attempt, boolean pathFailed) {
        if (stopped || choice != attempt || manual == Manual.HELD) return;
        if (checkingManually()) {
            hold(pathFailed ? "note_dns_failed" : "note_check_failed");
            return;
        }
        boolean live = online() && current(network);
        WakeGrace.Decision decision = wakeGrace.onFailure(now(), live, validated);
        if (decision.kind == WakeGrace.Kind.WAIT_FOR_NETWORK) {
            verified = false;
            if (online()) lost(network);
            else waiting();
            return;
        }
        if (decision.kind == WakeGrace.Kind.RETRY_LATER) {
            verified = false;
            choice = choice.restart(); // Ignore any remaining callbacks from the failed attempt.
            laterWake(decision.delayMs);
            tell(Phase.SETTLING, "note_checking_dns", "note_blocked");
            return;
        }
        choice = choice.afterFailure(pathFailed, verified);
        verified = false;
        if (choice.waitBeforeRetry) {
            later(RETRY_MS, false);
            tell(Phase.FAILED, "note_unconfirmed", "note_blocked_retry");
        } else {
            startProbe();
        }
    }
}
