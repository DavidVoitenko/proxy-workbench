// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.servers.Pool;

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

    private boolean hurried; // the open mode does not make a person wait for a minute
    @Override public long settleMs() { return hurried ? 1_000 : super.settleMs(); }
    @Override public long resumeLimitMs() { return hurried ? 5_000 : super.resumeLimitMs(); }
    private int looks; // the open mode asks its core instead of cutting the connections
    @Override public boolean revalidated() { return hurried && phase() == Phase.WORKS && ++looks > 0; }

    @Override public long now() { return time; }
    @Override public void schedule(Runnable task, long delay) {
        expect(timer == null && worker == null && delay > 0);
        timer = task;
        due = time + delay;
    }
    @Override public void remove(Runnable task) {
        expect(timer == task);
        timer = null;
    }
    @Override public void cancelWorker() { worker = null; }
    @Override public void checkApps() throws Exception {
        if (scope != null) scope.checkApps(packages);
    }
    @Override public boolean current(String network) { return current; }
    @Override public void status(int index, String... notes) {
        lastStatus = String.join(" ", notes);
        updates++;
    }
    @Override public void probe(Pool.Selection selection, String network) {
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
        // A working session of the open mode stays. One that has failed uses the good news for a new attempt.
        vpn = new RecoveryTest(1, false);
        vpn.hurried = true;
        vpn.connect("wifi");
        Pool.Selection session = vpn.worker;
        vpn.checked(session);
        for (boolean valid : new boolean[]{false, true, false, true}) vpn.capabilities("wifi", true, valid, false);
        expect(vpn.worker == session && vpn.phase() == Phase.WORKS && vpn.timer == null && vpn.looks == 2);
        vpn.fail(true);
        vpn.capabilities("wifi", true, false, false);
        vpn.capabilities("wifi", true, true, false);
        expect(vpn.phase() == Phase.SETTLING && vpn.looks == 2);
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
        expect(vpn.lastStatus.contains("note_wait_mobile") && vpn.timer == null);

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
        expect(vpn.lastStatus.contains("note_wait_mobile"));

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
            expect(vpn.lastStatus.contains("note_manual"));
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
        expect(vpn.lastStatus.equals("note_apps_stale") && !vpn.confirm(old) && !vpn.canSelect());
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

    private static void physicalNetworks() {
        RecoveryTest app = new RecoveryTest(0, true);
        // Default callbacks first announce the physical link, then the VPN
        // itself. getActiveNetwork() for the excluded UID still selects eth.
        app.selectLink("eth");
        app.foundLink("eth");
        app.changedLink("eth", true, false, false);
        app.selectLink("eth");
        app.order();
        app.blockLink("eth", false);
        app.selectLink("eth");
        Pool.Selection old = app.worker;
        app.checked(old);
        for (int i = 0; i < 3; i++) app.selectLink("eth");
        expect(app.worker == old && app.timer == null);
        app.order(0);

        app.foundLink("cell");
        app.changedLink("cell", true, true, true);
        app.blockLink("cell", false);
        app.selectLink("eth");
        expect(app.worker == old);
        app.selectLink("cell");
        expect(app.worker == null && app.timer != null);
        app.removedLink("eth");
        app.changedLink("eth", true, true, false);
        app.blockLink("eth", false);
        app.checked(old);
        app.advance(SETTLE_MS);
        app.order(0, 0);
        expect("cell".equals(app.lastNetwork));
        app.blockLink("cell", true);
        expect(app.worker == null && app.timer == null);
        app.blockLink("cell", false);
        app.selectLink("vpn");
        app.selectLink(null);
        app.advance(RESUME_LIMIT_MS);
        app.order(0, 0);
        app.selectLink("cell");
        app.advance(SETTLE_MS);
        app.order(0, 0, 0);
        app.removedLink("cell");
        expect(app.worker == null);
        app.stop();
        app.foundLink("cell");
        app.changedLink("cell", true, true, true);
        app.blockLink("cell", false);
        app.selectLink("cell");
        app.advance(RETRY_MS);
        app.order(0, 0, 0);

        RecoveryTest mobile = new RecoveryTest(1, false, true);
        mobile.foundLink("wifi");
        mobile.changedLink("wifi", true, true, false);
        mobile.blockLink("wifi", false);
        mobile.foundLink("cell");
        mobile.changedLink("cell", true, false, true);
        mobile.blockLink("cell", false);
        mobile.selectLink("cell");
        mobile.advance(SETTLE_MS);
        mobile.order();
        mobile.changedLink("cell", true, true, true);
        mobile.selectLink("wifi");
        mobile.advance(SETTLE_MS);
        mobile.order();
        mobile.selectLink("cell");
        mobile.advance(SETTLE_MS);
        mobile.order(1);
        mobile.changedLink("cell", true, false, true);
        expect(mobile.worker == null && mobile.timer == null);
    }

    /** Home Wi-Fi goes, mobile data comes, and the screen can tell every step from the next. */
    private static void leavingHome() {
        RecoveryTest vpn = new RecoveryTest(0, false);
        vpn.hurried = true;
        expect(vpn.phase() == Phase.WAITING);
        vpn.connect("wifi");
        expect(vpn.phase() == Phase.CHECKING);
        vpn.checked(vpn.worker);
        expect(vpn.phase() == Phase.WORKS);
        vpn.lost("wifi");
        expect(vpn.phase() == Phase.WAITING && vpn.worker == null);
        vpn.connect("mobile");
        expect(vpn.phase() == Phase.SETTLING);
        vpn.advance(999);
        expect(vpn.worker == null);
        vpn.advance(1);
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("mobile"));
        vpn.checked(vpn.worker);
        // And back at once: a network that flickers waits five seconds, not a minute.
        vpn.available("wifi");
        expect(vpn.phase() == Phase.WAITING && vpn.worker == null);
        vpn.connect("wifi");
        vpn.advance(3_999);
        expect(vpn.phase() == Phase.SETTLING);
        vpn.advance(1_001);
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("wifi"));
        vpn.fail(true);
        expect(vpn.phase() == Phase.FAILED);
        vpn.stop();
        vpn.connect("mobile");
        expect(vpn.worker == null);
    }

    /** Another key was chosen while the VPN runs. */
    private static void newKeys() {
        RecoveryTest vpn = new RecoveryTest(0, false);
        vpn.hurried = true;
        vpn.renew(); // before any network has come
        expect(vpn.worker == null && vpn.timer == null && vpn.phase() == Phase.WAITING && vpn.lastStatus.contains("note_wait_network"));
        vpn.connect("wifi");
        Pool.Selection old = vpn.worker;
        vpn.checked(old);
        vpn.renew();
        expect(vpn.worker != null && vpn.worker != old && vpn.phase() == Phase.CHECKING);
        vpn.checked(old); // an answer about the old keys proves nothing about the new ones
        expect(vpn.phase() == Phase.CHECKING);
        vpn.fail(true);
        expect(vpn.phase() == Phase.FAILED && vpn.timer != null);
        vpn.renew(); // the person does not wait for the next attempt
        expect(vpn.phase() == Phase.CHECKING && vpn.timer == null && vpn.worker != null);
        vpn.lost("wifi");
        vpn.connect("mobile");
        expect(vpn.phase() == Phase.SETTLING);
        vpn.renew();
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("mobile") && vpn.timer == null);
        vpn.stop();
        vpn.renew();
        expect(vpn.worker == null && vpn.timer == null);
    }

    private static void captivePortalValidated() {
        RecoveryTest vpn = new RecoveryTest(1, false);
        vpn.hurried = true;
        vpn.available("wifi");
        vpn.capabilities("wifi", true, false, false);
        vpn.blocked("wifi", false);
        Pool.Selection session = vpn.worker;
        vpn.checked(session);
        vpn.capabilities("wifi", true, true, false);
        expect(vpn.worker == session && vpn.phase() == Phase.WORKS && vpn.looks == 1);
    }

    private void link(String name) {
        foundLink(name);
        changedLink(name, true, true, name.equals("cell"));
        blockLink(name, false);
    }

    private static void waking() {
        for (boolean open : new boolean[]{true, false}) {
            RecoveryTest vpn = new RecoveryTest(0, false);
            vpn.hurried = open;
            vpn.link("wifi");
            vpn.selectLink("wifi");
            Pool.Selection before = vpn.worker;
            vpn.checked(before);
            expect(vpn.checkNow() && vpn.worker == before); // a healthy stream survives the wake check
            vpn.fail(true);
            Runnable retry = vpn.timer;
            expect(!vpn.checkNow() && vpn.worker != null && vpn.worker != before);
            retry.run();
            vpn.order(0, 0);
            vpn.checked(vpn.worker);
            // The default changed in sleep, before the old link's loss arrived.
            vpn.link("cell");
            vpn.selectLink("cell");
            expect(!vpn.checkNow() && vpn.worker == null && vpn.phase() == Phase.SETTLING);
            vpn.removedLink("wifi");
            vpn.checked(before);
            vpn.advance(vpn.settleMs());
            expect(vpn.lastNetwork.equals("cell"));
            vpn.checked(vpn.worker);
            vpn.current = false;
            expect(!vpn.checkNow() && vpn.worker == null && vpn.phase() == Phase.WAITING);
            vpn.current = true;
            vpn.blockLink("cell", true);
            vpn.selectLink("cell");
            expect(!vpn.checkNow() && vpn.worker == null);
            vpn.blockLink("cell", false);
            vpn.selectLink("cell");
            vpn.advance(RESUME_LIMIT_MS);
            vpn.checked(vpn.worker);
            expect(vpn.checkNow());
        }
    }

    private static void failedReplacement() {
        RecoveryTest vpn = new RecoveryTest(0, false);
        vpn.link("wifi");
        vpn.selectLink("wifi");
        vpn.checked(vpn.worker);
        Pool.Selection old = vpn.worker;
        vpn.renew();
        Pool.Selection next = vpn.worker;
        vpn.halt("note_blocked");
        vpn.checked(old);
        vpn.checked(next);
        vpn.failed(next, true);
        vpn.link("cell");
        vpn.selectLink("cell");
        vpn.renew();
        vpn.advance(RETRY_MS);
        expect(!vpn.checkNow() && vpn.phase() == Phase.HALTED && vpn.worker == null && vpn.timer == null);
        vpn.order(0, 0);
    }

    private static void sleepSettleOverdue() {
        for (boolean open : new boolean[]{true, false}) {
            RecoveryTest vpn = new RecoveryTest(0, false);
            vpn.hurried = open;
            vpn.link("wifi");
            vpn.selectLink("wifi");
            vpn.checked(vpn.worker);
            vpn.link("cell");
            vpn.selectLink("cell");
            expect(vpn.phase() == Phase.SETTLING && vpn.timer != null);
            Runnable stale = vpn.timer;
            vpn.time += vpn.settleMs() - 1;
            expect(!vpn.checkNow() && vpn.phase() == Phase.SETTLING && vpn.worker == null && vpn.timer == stale);
            // Deep sleep advances elapsedRealtime while Handler.postDelayed stays frozen.
            vpn.time += 1;
            expect(!vpn.checkNow() && vpn.phase() == Phase.CHECKING && vpn.worker != null
                && vpn.timer == null && vpn.lastNetwork.equals("cell"));
            Pool.Selection active = vpn.worker;
            stale.run();
            expect(vpn.phase() == Phase.CHECKING && vpn.worker == active);
            vpn.checked(active);
            expect(vpn.phase() == Phase.WORKS);
        }
    }

    private static void privateNetworkHandover() {
        RecoveryTest vpn = new RecoveryTest(0, false);
        vpn.link("wifi");
        vpn.link("cell");
        vpn.selectLink("wifi");
        vpn.checked(vpn.worker);
        vpn.selectLink("cell");
        vpn.advance(SETTLE_MS);
        vpn.checked(vpn.worker);
        vpn.selectLink("wifi");
        vpn.advance(SETTLE_MS);
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(5_000 - SETTLE_MS);
        expect(vpn.phase() == Phase.CHECKING && "wifi".equals(vpn.lastNetwork));
        // A probe taking 3s counts toward the 5s handover floor measured from resume start.
        vpn.advance(3_000);
        vpn.checked(vpn.worker);
        vpn.selectLink("cell");
        vpn.advance(SETTLE_MS - 1);
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(1);
        expect(vpn.phase() == Phase.CHECKING && "cell".equals(vpn.lastNetwork));
        vpn.checked(vpn.worker);
        vpn.advance(8_000);
        vpn.selectLink("wifi");
        vpn.advance(SETTLE_MS);
        vpn.checked(vpn.worker);
        // The leak test stops the core and reopens the app between radio cycles.
        vpn.advance(8_000);
        vpn.fail(false);
        expect(!vpn.checkNow() && vpn.worker != null);
        Pool.Selection old = vpn.worker;
        vpn.checked(old);
        vpn.removedLink("wifi");
        vpn.selectLink("cell");
        vpn.checked(old);
        vpn.advance(SETTLE_MS - 1);
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(1);
        expect(vpn.phase() == Phase.CHECKING && "cell".equals(vpn.lastNetwork));
        vpn.checked(old);
        expect(vpn.phase() == Phase.CHECKING);
        // A failed pass still throttles the next network, even if it is different.
        vpn.fail(true);
        vpn.link("wifi");
        vpn.selectLink("wifi");
        vpn.advance(RESUME_LIMIT_MS - 1);
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(1);
        expect(vpn.phase() == Phase.CHECKING);
    }

    private static void wifiToMobileTransitions() {
        // (a) Mobile comes up before Wi-Fi drops.
        RecoveryTest vpn = new RecoveryTest(0, false);
        vpn.hurried = true;
        vpn.link("wifi");
        vpn.selectLink("wifi");
        Pool.Selection old = vpn.worker;
        vpn.checked(old);
        vpn.link("cell");
        vpn.selectLink("cell");
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.removedLink("wifi");
        vpn.checked(old);
        vpn.advance(vpn.settleMs());
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("cell") && vpn.worker != null);
        vpn.checked(vpn.worker);
        expect(vpn.phase() == Phase.WORKS);

        // (b) Wi-Fi drops before mobile arrives.
        vpn.removedLink("cell");
        expect(vpn.phase() == Phase.WAITING && vpn.worker == null);
        vpn.link("cell2");
        vpn.selectLink("cell2");
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(vpn.resumeLimitMs());
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("cell2"));
        vpn.checked(vpn.worker);
        expect(vpn.phase() == Phase.WORKS);

        // (c) Wi-Fi flaps back during cooldown.
        vpn.link("wifi2");
        vpn.selectLink("wifi2");
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(vpn.settleMs());
        expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
        vpn.advance(vpn.resumeLimitMs());
        expect(vpn.phase() == Phase.CHECKING && vpn.lastNetwork.equals("wifi2"));
        vpn.checked(vpn.worker);
        expect(vpn.phase() == Phase.WORKS);

        // (d) Wake with link up but dead internet enters FAILED retry state, then next checkNow() retries immediately.
        expect(vpn.checkNow());
        vpn.fail(true);
        expect(vpn.phase() == Phase.FAILED && vpn.worker == null && vpn.timer != null);
        Runnable failedRetry = vpn.timer;
        expect(!vpn.checkNow() && vpn.phase() == Phase.CHECKING && vpn.worker != null && vpn.timer == null);
        failedRetry.run();
        vpn.checked(vpn.worker);
        expect(vpn.phase() == Phase.WORKS);

        // (d2) With automatic backup enabled, a failed server switches immediately to index 1.
        RecoveryTest backup = new RecoveryTest(0, true);
        backup.hurried = true;
        backup.link("wifi");
        backup.selectLink("wifi");
        backup.checked(backup.worker);
        expect(backup.checkNow());
        backup.fail(true);
        expect(backup.phase() == Phase.CHECKING && backup.worker != null && backup.worker.index == 1);
        backup.checked(backup.worker);
        expect(backup.phase() == Phase.WORKS);

        // (e) Server replacement ignores stale checked(old) and halt keeps tunnel closed.
        Pool.Selection beforeRenew = vpn.worker;
        vpn.renew();
        Pool.Selection replacement = vpn.worker;
        expect(replacement != null && replacement != beforeRenew && vpn.phase() == Phase.CHECKING);
        vpn.checked(beforeRenew);
        expect(vpn.phase() == Phase.CHECKING);
        vpn.halt("note_blocked");
        vpn.checked(replacement);
        vpn.link("cell3");
        vpn.selectLink("cell3");
        vpn.renew();
        vpn.advance(RETRY_MS);
        expect(!vpn.checkNow() && vpn.phase() == Phase.HALTED && vpn.worker == null && vpn.timer == null);
    }

    private static void wakeGrace() {
        // 1. Wake + 1st failure on live validated network enters SETTLING, retries, then recovers.
        for (boolean open : new boolean[]{false, true}) {
            RecoveryTest vpn = new RecoveryTest(0, false);
            vpn.hurried = open;
            vpn.link("wifi");
            vpn.selectLink("wifi");
            vpn.checked(vpn.worker);
            vpn.woke();
            Pool.Selection failedAttempt = vpn.worker;
            vpn.fail(true);
            expect(vpn.phase() == Phase.SETTLING && vpn.timer != null && vpn.worker == null);
            Runnable retry = vpn.timer;
            vpn.checked(failedAttempt);
            expect(vpn.phase() == Phase.SETTLING && vpn.timer == retry && vpn.worker == null);
            vpn.failed(failedAttempt, true);
            expect(vpn.phase() == Phase.SETTLING && vpn.timer == retry && vpn.worker == null);
            vpn.advance(WakeGrace.FIRST_RETRY_MS - 1L);
            expect(vpn.phase() == Phase.SETTLING && vpn.worker == null);
            vpn.advance(1L);
            expect(vpn.phase() == Phase.CHECKING && vpn.worker != null);
            vpn.checked(vpn.worker);
            expect(vpn.phase() == Phase.WORKS);
        }

        // 2. Wake + failure while unvalidated retries immediately on validation; duplicate validated event does not.
        RecoveryTest unvalidated = new RecoveryTest(0, false);
        unvalidated.available("wifi");
        unvalidated.capabilities("wifi", true, false, false);
        unvalidated.blocked("wifi", false);
        unvalidated.checked(unvalidated.worker);
        unvalidated.woke();
        unvalidated.fail(true);
        expect(unvalidated.phase() == Phase.SETTLING && unvalidated.timer != null && unvalidated.worker == null);
        unvalidated.capabilities("wifi", true, true, false);
        expect(unvalidated.phase() == Phase.CHECKING && unvalidated.timer == null && unvalidated.worker != null);
        unvalidated.fail(true);
        expect(unvalidated.phase() == Phase.SETTLING && unvalidated.timer != null && unvalidated.worker == null);
        Runnable waiting = unvalidated.timer;
        unvalidated.capabilities("wifi", true, true, false);
        expect(unvalidated.phase() == Phase.SETTLING && unvalidated.timer == waiting && unvalidated.worker == null);
        unvalidated.advance(WakeGrace.NEXT_RETRY_MS);
        expect(unvalidated.phase() == Phase.CHECKING && unvalidated.worker != null);

        // 3. Three consecutive live validated failures fall back to FAILED (single) or backup index 1 (automatic).
        RecoveryTest single = new RecoveryTest(0, false);
        single.connect("wifi");
        single.checked(single.worker);
        single.woke();
        single.fail(true);
        single.advance(WakeGrace.FIRST_RETRY_MS);
        single.fail(true);
        single.advance(WakeGrace.NEXT_RETRY_MS);
        single.fail(true);
        expect(single.phase() == Phase.FAILED && single.timer != null && single.due == single.time + RETRY_MS);

        RecoveryTest backup = new RecoveryTest(0, true);
        backup.connect("wifi");
        backup.checked(backup.worker);
        backup.woke();
        backup.fail(true);
        expect(backup.phase() == Phase.SETTLING);
        backup.advance(WakeGrace.FIRST_RETRY_MS);
        expect(backup.worker.index == 0);
        backup.fail(true);
        expect(backup.phase() == Phase.SETTLING);
        backup.advance(WakeGrace.NEXT_RETRY_MS);
        expect(backup.worker.index == 0);
        backup.fail(true);
        expect(backup.phase() == Phase.CHECKING && backup.worker != null && backup.worker.index == 1 && backup.timer == null);

        // 4. Wake + failure when network is no longer current stays closed in WAITING.
        RecoveryTest lost = new RecoveryTest(0, false);
        lost.connect("wifi");
        lost.checked(lost.worker);
        lost.woke();
        lost.current = false;
        lost.fail(true);
        expect(lost.phase() == Phase.WAITING && lost.worker == null && lost.timer == null);

        // 5. wakeHealthy() clears grace so the next failure enters FAILED immediately.
        RecoveryTest healthy = new RecoveryTest(0, false);
        healthy.hurried = true;
        healthy.connect("wifi");
        healthy.checked(healthy.worker);
        healthy.woke();
        healthy.wakeHealthy();
        healthy.fail(true);
        expect(healthy.phase() == Phase.FAILED && healthy.timer != null);

        // 6. Failure past WAKE_WINDOW_MS enters FAILED immediately.
        RecoveryTest expired = new RecoveryTest(0, false);
        expired.connect("wifi");
        expired.checked(expired.worker);
        expired.woke();
        expired.time += WakeGrace.WAKE_WINDOW_MS + 1L;
        expired.fail(true);
        expect(expired.phase() == Phase.FAILED && expired.timer != null);

        // 7. renew(), halt() and stop() clear wake grace.
        RecoveryTest renewed = new RecoveryTest(0, false);
        renewed.connect("wifi");
        renewed.checked(renewed.worker);
        renewed.woke();
        renewed.renew();
        renewed.fail(true);
        expect(renewed.phase() == Phase.FAILED && renewed.timer != null);

        RecoveryTest halted = new RecoveryTest(0, false);
        halted.connect("wifi");
        halted.checked(halted.worker);
        halted.woke();
        halted.halt("note_blocked");
        expect(halted.phase() == Phase.HALTED && halted.worker == null && halted.timer == null);

        RecoveryTest stopped = new RecoveryTest(0, false);
        stopped.connect("wifi");
        stopped.checked(stopped.worker);
        stopped.woke();
        Pool.Selection old = stopped.worker;
        stopped.stop();
        stopped.failed(old, true);
        expect(stopped.worker == null && stopped.timer == null);
    }

    public static void main(String[] args) throws Exception {
        waking();
        wakeGrace();
        sleepSettleOverdue();
        wifiToMobileTransitions();
        privateNetworkHandover();
        failedReplacement();
        captivePortalValidated();
        leavingHome();
        newKeys();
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
        physicalNetworks();
        System.out.println("VPN app selection through recovery OK");
        System.out.println("Manual VPN server changes OK");
        System.out.println("VPN network recovery OK");
    }
}
