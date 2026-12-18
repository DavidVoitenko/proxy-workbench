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
    private String lastStatus, lastNetwork;
    private boolean current = true;
    private VpnRequest scope;
    private VpnRequest.Lookup packages;

    RecoveryTest(int start, boolean automatic) {
        this(start, automatic, false);
    }

    RecoveryTest(int start, boolean automatic, boolean cellularOnly) {
        super(new Pool.Selection(start, 3, automatic), cellularOnly);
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
    @Override void checkApps() throws Exception {
        if (scope != null) scope.checkApps(packages);
    }
    @Override boolean current(String network) { return current; }
    @Override void status(int index, String message) {
        lastStatus = message;
        updates++;
    }
    @Override void probe(Pool.Selection selection, String network) {
        lastNetwork = network;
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
        capabilities(name, true, true, false);
        blocked(name, false);
    }

    private void order(Integer... expected) {
        if (!attempts.equals(Arrays.asList(expected))) throw new AssertionError(attempts);
    }

    private static void sameNetwork() {
        RecoveryTest vpn = new RecoveryTest(1, true);
        vpn.available("wifi");
        vpn.capabilities("wifi", false, false, false);
        vpn.advance(RETRY_MS);
        vpn.order();
        vpn.connect("wifi");
        vpn.fail(true);
        Pool.Selection old = vpn.worker;
        vpn.capabilities("wifi", false, false, false);
        vpn.advance(RETRY_MS);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.capabilities("wifi", true, true, false);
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
        vpn.capabilities("cell", true, true, false);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.blocked("cell", false);
        vpn.lost("wifi");
        vpn.capabilities("wifi", false, false, false);
        vpn.blocked("wifi", true);
        cooldown.run();
        vpn.advance(SETTLE_MS);
        vpn.order(2, 2);
        vpn.fail(true);
        vpn.advance(RETRY_MS);
        vpn.order(2, 2, 2);
        vpn.lost("cell");
        vpn.capabilities("cell", true, true, false);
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
        vpn.capabilities("wifi", true, false, false);
        vpn.order();
        vpn.blocked("wifi", false);
        vpn.order(1);
        vpn.checked(vpn.worker);
        vpn.capabilities("wifi", true, true, false);
        expect(vpn.worker != null && vpn.timer == null);
        vpn.capabilities("wifi", true, false, false);
        vpn.capabilities("wifi", true, true, false);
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

    private void mobile(String name) {
        available(name);
        blocked(name, false);
        capabilities(name, true, true, true);
    }

    private static void cellularSession() {
        RecoveryTest vpn = new RecoveryTest(1, true, true);
        vpn.waiting();
        vpn.connect("wifi");
        vpn.connect("ethernet");
        vpn.advance(RETRY_MS);
        vpn.order();
        expect(vpn.lastStatus.contains("мобильного") && vpn.timer == null);

        vpn.available("sim1");
        vpn.capabilities("sim1", true, true, true);
        expect(vpn.timer == null); // Android hasn't reported the blocked state.
        vpn.capabilities("sim1", true, false, true);
        vpn.blocked("sim1", false);
        vpn.advance(RETRY_MS);
        vpn.order();
        vpn.mobile("sim1");
        Runnable old = vpn.timer;
        vpn.capabilities("sim1", true, true, false); // Mixed transport on the same network.
        old.run();
        vpn.advance(SETTLE_MS);
        vpn.order();
        vpn.mobile("sim1");
        vpn.advance(SETTLE_MS - 1);
        vpn.order();
        vpn.advance(1);
        vpn.order(1);
        expect("sim1".equals(vpn.lastNetwork));
        vpn.fail(true);
        Pool.Selection saved = vpn.worker;
        vpn.checked(saved);
        vpn.connect("wifi");
        int before = vpn.updates;
        vpn.checked(saved);
        vpn.failed(saved, true);
        vpn.capabilities("sim1", true, true, true);
        vpn.blocked("sim1", false);
        vpn.advance(SETTLE_MS);
        expect(vpn.updates == before && vpn.worker == null && vpn.timer == null);
        expect(vpn.lastStatus.contains("Пауза"));

        vpn.mobile("sim2");
        vpn.advance(RESUME_LIMIT_MS - SETTLE_MS - 1);
        vpn.order(1, 2);
        vpn.advance(1);
        vpn.order(1, 2, 2);
        expect("sim2".equals(vpn.lastNetwork));
        vpn.capabilities("sim2", true, false, true);
        expect(vpn.worker == null && vpn.timer == null);
        vpn.mobile("sim2");
        Runnable resume = vpn.timer;
        vpn.stop();
        resume.run();
        vpn.mobile("sim3");
        vpn.advance(RETRY_MS);
        vpn.order(1, 2, 2);
    }

    private static void cellularRetry() {
        RecoveryTest vpn = new RecoveryTest(0, false, true);
        vpn.mobile("cell");
        vpn.advance(SETTLE_MS);
        vpn.fail(true);
        Runnable retry = vpn.timer;
        vpn.connect("wifi");
        retry.run();
        vpn.advance(RETRY_MS);
        vpn.order(0);
        vpn.mobile("cell");
        vpn.advance(SETTLE_MS);
        vpn.order(0, 0);
        vpn.connect("wifi");
        vpn.stop();
        vpn.mobile("cell");
        vpn.advance(RETRY_MS);
        vpn.order(0, 0);
    }

    private static void switchServer() {
        for (boolean backup : new boolean[]{false, true}) {
            RecoveryTest vpn = new RecoveryTest(0, backup);
            expect(vpn.review(1) == null);
            vpn.connect("a");
            Pool.Selection old = vpn.worker;
            vpn.checked(old);
            expect(vpn.review(-1) == null && vpn.review(3) == null);
            Change abandoned = vpn.review(2);
            Change move = vpn.review(1);
            expect(move.from == old && move.target.index == 1 && vpn.worker == old);
            RecoveryTest other = new RecoveryTest(0, backup);
            other.connect("a");
            expect(!other.confirm(move));
            vpn.current = false;
            expect(!vpn.confirm(move) && vpn.worker == old);
            vpn.current = true;
            expect(vpn.confirm(move) && vpn.worker == move.target && vpn.checkingManually());
            expect(!vpn.confirm(move) && !vpn.confirm(abandoned) && vpn.review(2) == null);
            int before = vpn.updates;
            vpn.checked(old);
            vpn.failed(old, true);
            expect(vpn.updates == before && vpn.worker == move.target);
            vpn.checked(vpn.worker);
            vpn.cancelManual(); // Late cancel after success.
            expect(vpn.worker == move.target && !vpn.checkingManually());
            vpn.fail(true);
            if (backup) vpn.order(0, 1, 2);
            else {
                vpn.order(0, 1);
                expect(vpn.timer != null);
            }
        }
    }

    private static void manualFailure() {
        for (boolean dns : new boolean[]{false, true}) {
            RecoveryTest vpn = new RecoveryTest(2, true);
            vpn.connect("a");
            vpn.fail(false);
            Runnable retry = vpn.timer;
            expect(vpn.confirm(vpn.review(0)));
            Pool.Selection interrupted = vpn.worker;
            vpn.fail(dns);
            expect(vpn.lastStatus.contains("вручную"));
            retry.run();
            vpn.checked(interrupted);
            vpn.failed(interrupted, true);
            vpn.connect("b");
            vpn.advance(RETRY_MS * 2);
            vpn.order(2, 0);
            expect(vpn.timer == null && vpn.worker == null);
            expect(vpn.confirm(vpn.review(0)));
            Pool.Selection cancelled = vpn.worker;
            vpn.cancelManual();
            vpn.checked(cancelled);
            vpn.failed(cancelled, true);
            vpn.advance(RETRY_MS);
            expect(vpn.timer == null && vpn.worker == null);
            expect(vpn.confirm(vpn.review(1)));
            vpn.current = false;
            vpn.checked(vpn.worker);
            expect(vpn.timer == null && vpn.worker == null && !vpn.checkingManually());
            vpn.order(2, 0, 0, 1);
        }
    }

    private static void switchDuringNetworkChange() {
        RecoveryTest vpn = new RecoveryTest(0, true, true);
        vpn.mobile("sim1");
        expect(vpn.review(1) == null);
        vpn.advance(SETTLE_MS);
        Change stale = vpn.review(1);
        vpn.lost("sim1");
        vpn.mobile("sim1");
        vpn.advance(RESUME_LIMIT_MS);
        expect(!vpn.confirm(stale) && vpn.confirm(vpn.review(1)));
        Pool.Selection interrupted = vpn.worker;
        vpn.connect("wifi");
        vpn.checked(interrupted);
        vpn.failed(interrupted, true);
        expect(vpn.review(1) == null && vpn.worker == null);
        vpn.mobile("sim2");
        vpn.advance(RETRY_MS);
        vpn.order(0, 0, 1);
        expect(vpn.confirm(vpn.review(2)) && vpn.lastNetwork.equals("sim2"));
        Pool.Selection last = vpn.worker;
        vpn.stop();
        vpn.checked(last);
        vpn.failed(last, true);
        vpn.mobile("sim3");
        vpn.advance(RETRY_MS);
        expect(vpn.review(0) == null && !vpn.confirm(stale) && vpn.worker == null && vpn.timer == null);
        vpn.order(0, 0, 1, 2);
    }

    private static void reviewDuringRetry() {
        RecoveryTest vpn = new RecoveryTest(1, false);
        vpn.connect("wifi");
        vpn.fail(true);
        Change stale = vpn.review(0);
        expect(stale != null);
        vpn.advance(RETRY_MS);
        expect(!vpn.confirm(stale));
        Change afterRetry = vpn.review(0);
        vpn.stop();
        expect(!vpn.confirm(afterRetry));
        vpn.order(1, 1);
    }

    private static void selectedApps() throws Exception {
        RecoveryTest vpn = new RecoveryTest(0, true);
        String name = "org.example.one";
        byte[] pool = {1};
        List<String> allowed = new ArrayList<>();
        vpn.packages = pkg -> name.equals(pkg) ? new VpnRequest.Installed(10200, 1, 1) : null;
        vpn.scope = new VpnRequest(pool, 0, true, false, true, name, "org.example.vpn", 10201, vpn.packages, 0);
        vpn.scope.confirm(pool, 0, true, false, true, name, 0, vpn.packages);
        vpn.scope.configure(pool, 0, vpn.packages, allowed::add, pkg -> { throw new AssertionError(); });
        vpn.connect("wifi");
        vpn.checked(vpn.worker);
        vpn.lost("wifi");
        vpn.advance(RETRY_MS); // The review deadline only applies before startup.
        vpn.connect("cell");
        vpn.advance(SETTLE_MS);
        vpn.fail(true);
        vpn.checked(vpn.worker);
        expect(vpn.confirm(vpn.review(2)));
        vpn.checked(vpn.worker);
        Change old = vpn.review(0);
        vpn.lost("cell");
        vpn.packages = pkg -> null;
        vpn.connect("wifi");
        vpn.advance(RESUME_LIMIT_MS);
        expect(vpn.lastStatus.contains("устарел") && !vpn.confirm(old) && !vpn.canSelect());
        vpn.packages = pkg -> new VpnRequest.Installed(10200, 1, 1);
        vpn.connect("cell");
        vpn.advance(RETRY_MS);
        expect(vpn.worker == null && vpn.timer == null && allowed.equals(Arrays.asList(name)));
        vpn.order(0, 0, 1, 2);

        RecoveryTest removed = new RecoveryTest(1, true);
        removed.connect("wifi");
        Pool.Selection oldWorker = removed.worker;
        removed.invalidateApps(); // Package removal while probing.
        removed.checked(oldWorker);
        removed.failed(oldWorker, true);
        removed.connect("cell");
        removed.advance(RETRY_MS);
        expect(removed.worker == null && removed.timer == null && !removed.canSelect());
        removed.order(1);
    }

    public static void main(String[] args) throws Exception {
        sameNetwork();
        findBackupAfterOutage();
        changeDuringCooldown();
        flappingAndStop();
        revalidation();
        successResetsPass();
        cellularSession();
        cellularRetry();
        switchServer();
        manualFailure();
        switchDuringNetworkChange();
        reviewDuringRetry();
        selectedApps();
        System.out.println("VPN app selection through recovery OK");
        System.out.println("Manual VPN server changes OK");
        System.out.println("VPN network recovery OK");
    }
}
