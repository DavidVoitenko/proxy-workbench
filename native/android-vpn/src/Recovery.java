// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/** One approved tunnel. Android callbacks, timers and worker results are serialized on main. */
abstract class Recovery<N> {
    static final long RETRY_MS = 15 * 60_000L;
    static final long SETTLE_MS = 2_000L, RESUME_LIMIT_MS = 60_000L;

    private N network;
    private boolean capable, blocked, stopped, verified;
    private boolean validated, validationLost, started;
    private long nextResume;
    private Pool.Selection choice;
    private Runnable pending;

    Recovery(Pool.Selection initial) {
        choice = initial;
    }

    abstract long now();
    abstract void schedule(Runnable task, long delay);
    abstract void remove(Runnable task);
    abstract void cancelWorker();
    abstract void probe(Pool.Selection attempt);
    abstract void status(int index, String message);

    final void available(N current) {
        if (stopped || current.equals(network)) return;
        if (online()) pause();
        network = current;
        capable = validated = validationLost = false;
        // API 29+ supplies the initial blocked status after onAvailable.
        blocked = true;
    }

    final void lost(N previous) {
        if (stopped || !previous.equals(network)) return;
        if (online()) pause();
        network = null;
        capable = blocked = false;
    }

    private boolean online() {
        return capable && !blocked;
    }

    final void capabilities(N current, boolean usable, boolean isValidated) {
        if (stopped || !current.equals(network)) return;
        boolean wasOnline = online();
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
        } else if (!started) {
            // Initial connection, including a request made while offline.
            probe(choice);
            started = true;
        } else {
            status(choice.index, "Сеть доступна. Трафик заблокирован до проверки DNS");
            later(Math.max(SETTLE_MS, nextResume - now()), true);
        }
    }

    private void pause() {
        cancel();
        // A partial pass on the old network proves nothing on the new one.
        choice = choice.restart();
        verified = false;
        status(choice.index, "Ожидание сети. Трафик заблокирован");
    }

    private void cancel() {
        if (pending != null) remove(pending);
        pending = null;
        cancelWorker();
    }

    final void stop() {
        stopped = true;
        cancel();
    }

    private void later(long delay, boolean resumed) {
        pending = new Runnable() {
            @Override public void run() {
                if (stopped || pending != this || !online()) return;
                pending = null;
                if (resumed) nextResume = now() + RESUME_LIMIT_MS;
                probe(choice);
            }
        };
        schedule(pending, delay);
    }

    // Each attempt has a distinct Selection object, even on the same server.
    final void checked(Pool.Selection attempt) {
        if (stopped || choice != attempt) return;
        verified = true;
        status(choice.index, "DNS через туннель работает");
    }

    final void failed(Pool.Selection attempt, boolean pathFailed) {
        if (stopped || choice != attempt) return;
        choice = choice.afterFailure(pathFailed, verified);
        verified = false;
        if (choice.waitBeforeRetry) {
            status(attempt.index, "Соединение не подтверждено. Трафик заблокирован, повтор через 15 мин");
            later(RETRY_MS, false);
        } else {
            probe(choice);
        }
    }
}
