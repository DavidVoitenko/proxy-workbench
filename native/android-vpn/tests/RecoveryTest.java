// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Fake main queue and worker. Explicitly deliver stale callbacks even after cancellation. */
public final class RecoveryTest extends Recovery<String> {
    private final List<Integer> attempts = new ArrayList<>();
    private Pool.Selection worker;
    private Runnable timer;
    private long time, due;
    private int updates;

    RecoveryTest(int start, boolean automatic) {
        super(new Pool.Selection(start, 3, automatic));
    }

    private static void expect(boolean value) {
        if (!value) throw new AssertionError();
    }

    @Override long now() { return time; }
    @Override void schedule(Runnable task, long delay) {
        expect(timer == null && worker == null && delay > 0);
        timer = task;
        due = time + delay;
    }
    @Override void remove(Runnable task) {
        expect(timer == task);
        timer = null;
    }
    @Override void cancelWorker() { worker = null; }
    @Override void status(int index, String message) { updates++; }
    @Override void probe(Pool.Selection selection) {
        expect(timer == null && worker == null);
        worker = selection;
        attempts.add(selection.index);
    }

    private void advance(long delay) {
        time += delay;
        if (timer != null && time >= due) {
            Runnable task = timer;
            timer = null;
            task.run();
        }
    }

    private void fail(boolean dns) {
        Pool.Selection old = worker;
        expect(old != null);
        worker = null;
        failed(old, dns);
    }

    private void connect(String name) {
        available(name);
        capabilities(name, true, true);
        blocked(name, false);
    }

    private void order(Integer... expected) {
        if (!attempts.equals(Arrays.asList(expected))) throw new AssertionError(attempts);
    }

    private static void sameNetwork() {
        RecoveryTest vpn = new RecoveryTest(1, true);
        vpn.available("wifi");
        vpn.capabilities("wifi", false, false);
        vpn.advance(RETRY_MS);
        vpn.order();
        vpn.connect("wifi");
        vpn.fail(true);
        Pool.Selection old = vpn.worker;
        vpn.capabilities("wifi", false, false);
        vpn.advance(RETRY_MS);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.capabilities("wifi", true, true);
        vpn.connect("wifi");
        vpn.advance(SETTLE_MS - 1);
        vpn.order(1, 2);
        vpn.advance(1);
        vpn.order(1, 2, 2);
        int before = vpn.updates;
        vpn.checked(old);
        vpn.failed(old, true);
        expect(vpn.updates == before && vpn.worker != old);
        // A fresh full pass starts at the interrupted node, even midway through a list.
        for (int i = 0; i < 3; i++) vpn.fail(true);
        vpn.order(1, 2, 2, 0, 1);
        vpn.connect("wifi");
        vpn.advance(RETRY_MS - 1);
        expect(vpn.worker == null);
        vpn.advance(1);
        vpn.order(1, 2, 2, 0, 1, 2);
    }

    private static void findBackupAfterOutage() {
        RecoveryTest vpn = new RecoveryTest(2, true);
        vpn.connect("wifi");
        for (int i = 0; i < 3; i++) vpn.fail(true);
        Runnable oldRetry = vpn.timer;
        vpn.lost("wifi");
        vpn.connect("wifi");
        vpn.advance(SETTLE_MS);
        vpn.fail(true);
        vpn.checked(vpn.worker);
        Pool.Selection healthy = vpn.worker;
        oldRetry.run();
        vpn.advance(RETRY_MS);
        expect(vpn.worker == healthy && healthy.index == 0 && vpn.timer == null);
        vpn.stop();
        vpn.failed(healthy, true);
        vpn.connect("wifi");
        vpn.advance(RETRY_MS);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.order(2, 0, 1, 2, 0);
    }

    private static void changeDuringCooldown() {
        RecoveryTest vpn = new RecoveryTest(2, false);
        vpn.connect("wifi");
        vpn.checked(vpn.worker);
        vpn.fail(true);
        Runnable cooldown = vpn.timer;
        vpn.available("cell");
        vpn.blocked("cell", true);
        vpn.capabilities("cell", true, true);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.blocked("cell", false);
        vpn.lost("wifi");
        vpn.capabilities("wifi", false, false);
        vpn.blocked("wifi", true);
        cooldown.run();
        vpn.advance(SETTLE_MS);
        vpn.order(2, 2);
        vpn.fail(true);
        vpn.advance(RETRY_MS);
        vpn.order(2, 2, 2);
        vpn.lost("cell");
        vpn.capabilities("cell", true, true);
        vpn.advance(RETRY_MS);
        expect(vpn.worker == null);
        vpn.connect("cell");
        vpn.advance(SETTLE_MS);
        vpn.order(2, 2, 2, 2);
    }

    private static void flappingAndStop() {
        RecoveryTest vpn = new RecoveryTest(0, true);
        vpn.connect("a");
        vpn.checked(vpn.worker);
        vpn.connect("b");
        Runnable stale = vpn.timer;
        vpn.advance(1000);
        vpn.connect("c");
        stale.run();
        vpn.advance(SETTLE_MS);
        vpn.order(0, 0);
        vpn.fail(false); // Local process failure never selects a backup.
        for (int i = 0; i < 10; i++) {
            vpn.blocked("c", true);
            vpn.blocked("c", false);
            vpn.advance(3000);
        }
        vpn.order(0, 0);
        vpn.advance(RESUME_LIMIT_MS - 30_000);
        vpn.order(0, 0, 0);
        Pool.Selection last = vpn.worker;
        vpn.lost("c");
        vpn.connect("d");
        Runnable restart = vpn.timer;
        vpn.stop();
        int before = vpn.updates;
        restart.run();
        vpn.checked(last);
        vpn.failed(last, true);
        vpn.connect("e");
        vpn.advance(RETRY_MS);
        expect(vpn.updates == before && vpn.timer == null && vpn.worker == null);
        vpn.order(0, 0, 0);
    }

    private static void revalidation() {
        RecoveryTest vpn = new RecoveryTest(1, false);
        vpn.available("wifi");
        vpn.capabilities("wifi", true, false);
        vpn.order();
        vpn.blocked("wifi", false);
        vpn.order(1);
        vpn.checked(vpn.worker);
        vpn.capabilities("wifi", true, true);
        expect(vpn.worker != null && vpn.timer == null);
        vpn.capabilities("wifi", true, false);
        vpn.capabilities("wifi", true, true);
        vpn.advance(SETTLE_MS);
        vpn.order(1, 1);
        vpn.stop();
        expect(vpn.worker == null && vpn.timer == null);
    }

    private static void successResetsPass() {
        RecoveryTest vpn = new RecoveryTest(0, true);
        vpn.connect("a");
        vpn.fail(true);
        vpn.fail(true);
        vpn.checked(vpn.worker);
        vpn.fail(true);
        vpn.fail(true);
        vpn.fail(true);
        vpn.order(0, 1, 2, 0, 1);
        Runnable retry = vpn.timer;
        vpn.stop();
        retry.run();
        expect(vpn.worker == null && vpn.timer == null);
    }

    public static void main(String[] args) {
        sameNetwork();
        findBackupAfterOutage();
        changeDuringCooldown();
        flappingAndStop();
        revalidation();
        successResetsPass();
        System.out.println("VPN network recovery OK");
    }
}
