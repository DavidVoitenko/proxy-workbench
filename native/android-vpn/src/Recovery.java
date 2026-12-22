// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.HashMap;
import java.util.Map;

/** One approved tunnel. Android callbacks, timers and worker results are serialized on main. */
abstract class Recovery<N> {
    static final long RETRY_MS = 15 * 60_000L;
    static final long SETTLE_MS = 2_000L, RESUME_LIMIT_MS = 60_000L;

    final boolean cellularOnly;
    private N network;
    private boolean capable, blocked, stopped, verified;
    private boolean validated, validationLost, immediateStart;
    private long nextResume;
    private Pool.Selection choice;
    private Runnable pending;
    private enum Manual { NONE, CHECKING, HELD }
    private Manual manual = Manual.NONE;

    // A review is bound to the exact attempt. Even returning to the same row
    // after an outage cannot make an earlier confirmation valid again.
    static final class Change {
        final Pool.Selection from, target;

        private Change(Pool.Selection from, Pool.Selection target) {
            this.from = from;
            this.target = target;
        }
    }

    Recovery(Pool.Selection initial, boolean cellularOnly) {
        choice = initial;
        this.cellularOnly = cellularOnly;
        // Also debounce the first validated mobile default after a Wi-Fi pause.
        immediateStart = !cellularOnly;
    }

    abstract long now();
    abstract void schedule(Runnable task, long delay);
    abstract void remove(Runnable task);
    abstract void cancelWorker();
    abstract boolean current(N network);
    abstract void checkApps() throws Exception;
    abstract void probe(Pool.Selection attempt, N network);
    abstract void status(int index, String message);

    /** What the tunnel does now, for a screen that must not compare texts. Set before status() is called. */
    enum Phase { WAITING, SETTLING, CHECKING, WORKS, FAILED, HELD, HALTED }
    private Phase phase = Phase.WAITING;
    final Phase phase() { return phase; }

    private void tell(Phase next, String message) {
        phase = next;
        status(choice.index, message);
    }

    /** A new network must settle, and one that comes and goes must not start a check every time. */
    long settleMs() { return SETTLE_MS; }
    long resumeLimitMs() { return RESUME_LIMIT_MS; }

    final boolean checkingManually() { return manual == Manual.CHECKING; }

    final boolean canSelect() {
        return !stopped && online() && !checkingManually() && (pending == null || choice.waitBeforeRetry);
    }

    final Change review(int index) {
        Pool.Selection target = choice.select(index);
        return target == null || !canSelect() ? null : new Change(choice, target);
    }

    final boolean valid(Change change) {
        return change != null && change.from == choice && canSelect();
    }

    final boolean confirm(Change change) {
        if (!valid(change) || !current(network)) return false;
        choice = change.target;
        verified = false;
        manual = Manual.CHECKING;
        cancel();
        return startProbe();
    }

    // Stop all transfers and retries while retaining the original Android interface.
    final void invalidateApps() {
        if (stopped) return;
        stop();
        tell(Phase.HALTED, "Выбор приложений устарел. Туннель приостановлен. Отключите VPN и повторите выбор");
    }

    final boolean appsCurrent() {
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

    final void cancelManual() {
        if (!stopped && checkingManually()) hold("Переход отменён");
    }

    private void hold(String reason) {
        choice = choice.restart();
        manual = Manual.HELD;
        cancel();
        tell(Phase.HELD, reason + ". Трафик заблокирован. Повторите вручную или отключите VPN");
    }

    // A default callback may describe this app's own VPN even when its
    // sockets are excluded. Only consume capability and block events from
    // the NOT_VPN listener. The active UID network chooses among them.
    private static final class Link {
        boolean usable, validated, cellular, blocked = true;
    }
    private final Map<N, Link> links = new HashMap<>();

    final void foundLink(N link) {
        if (!stopped) links.put(link, new Link());
    }

    final void changedLink(N link, boolean usable, boolean validated, boolean cellular) {
        Link state = links.get(link);
        if (state == null) return;
        state.usable = usable;
        state.validated = validated;
        state.cellular = cellular;
        // Act on a loss immediately. Only an active-network check may resume.
        if (!usable || (cellularOnly && (!cellular || !validated)))
            capabilities(link, usable, validated, cellular);
    }

    final void blockLink(N link, boolean value) {
        Link state = links.get(link);
        if (state == null) return;
        state.blocked = value;
        if (value) blocked(link, true);
    }

    final void removedLink(N link) {
        links.remove(link);
        lost(link);
    }

    final void selectLink(N active) {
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
        // API 29+ supplies the initial blocked status after onAvailable.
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
        // A private server may work even if Android's own validation cannot.
        // Revalidation signals a possible recovery on an unchanged network.
        if (wasOnline && usable && isValidated && !validated && (validationLost || pending != null)) {
            pause();
            wasOnline = false;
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
            tell(Phase.HELD, "Сеть доступна. Трафик заблокирован до ручного подключения");
        } else if (immediateStart) {
            // Initial connection, including a request made while offline.
            startProbe();
            immediateStart = false;
        } else {
            later(Math.max(settleMs(), nextResume - now()), true);
            tell(Phase.SETTLING, "Сеть доступна. Трафик заблокирован до проверки DNS");
        }
    }

    private void pause() {
        if (manual != Manual.NONE) {
            hold(cellularOnly ? "Пауза. Нужен мобильный интернет" : "Сеть изменилась");
            return;
        }
        cancel();
        // A partial pass on the old network proves nothing on the new one.
        choice = choice.restart();
        verified = false;
        waiting();
    }

    final void waiting() {
        tell(Phase.WAITING, cellularOnly
            ? "Пауза до появления мобильного интернета. Трафик заблокирован"
            : "Ожидание сети. Трафик заблокирован");
    }

    private void cancel() {
        if (pending != null) remove(pending);
        pending = null;
        cancelWorker();
    }

    final void stop() {
        stopped = true;
        links.clear();
        manual = Manual.NONE;
        cancel();
    }

    private void later(long delay, boolean resumed) {
        pending = new Runnable() {
            @Override public void run() {
                if (stopped || pending != this || !online()) return;
                pending = null;
                if (resumed) nextResume = now() + resumeLimitMs();
                choice = choice.restart();
                startProbe();
            }
        };
        schedule(pending, delay);
    }

    // Each attempt has a distinct Selection object, even on the same server.
    final void checked(Pool.Selection attempt) {
        if (stopped || choice != attempt || manual == Manual.HELD) return;
        if (!appsCurrent()) return;
        if (!current(network)) {
            cancelWorker();
            failed(attempt, false);
            return;
        }
        manual = Manual.NONE;
        verified = true;
        tell(Phase.WORKS, "DNS через туннель работает");
    }

    final void failed(Pool.Selection attempt, boolean pathFailed) {
        if (stopped || choice != attempt || manual == Manual.HELD) return;
        if (checkingManually()) {
            hold(pathFailed ? "DNS не подтверждён" : "Ошибка проверки");
            return;
        }
        choice = choice.afterFailure(pathFailed, verified);
        verified = false;
        if (choice.waitBeforeRetry) {
            later(RETRY_MS, false);
            tell(Phase.FAILED, "Соединение не подтверждено. Трафик заблокирован, повтор через 15 мин");
        } else {
            startProbe();
        }
    }
}
