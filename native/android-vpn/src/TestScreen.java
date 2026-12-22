// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.ConnectivityManager;
import android.net.Network;
import android.os.SystemClock;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;

/** Checks the keys, or the sites that open without a server, below the VPN. */
final class TestScreen extends Screen {
    // The last answers, for the list of keys and for the report. In memory only, read on main.
    static OpenNodes tested;            // the list that `keys` describes
    static OpenNodes.Report keys, sites;

    private final boolean alone, report;
    private CoreSession session;
    private boolean asked, running;
    private TextView words;

    /** `report`: the person is on the way to a report and goes back to it with the answers. */
    TestScreen(boolean alone, boolean report) {
        this.alone = alone;
        this.report = report;
    }

    @Override String saved() { return null; }

    @Override String title() { return t(alone ? "bypass_test" : "keys_test"); }

    @Override void build() {
        if (!asked) {
            asked = true;
            start();
        }
        if (running) {
            LinearLayout box = ui.progress(page, t(alone ? "testing_sites" : "testing_keys"), this::finish);
            words = (TextView) box.getTag();
            return;
        }
        if (alone && sites != null) show(sites);
        ui.button(page, t("again"), Ui.TONAL, () -> {
            asked = false;
            redraw();
        });
    }

    private void finish() {
        leave();
        app.onBackPressed();
    }

    @Override boolean working() { return running; }

    @Override void leave() {
        running = false;
        if (session != null) session.cancel();
        session = null;
        super.leave();
    }

    private void start() {
        OpenNodes state = alone ? app.state().choose(OpenNodes.Mode.ALONE, null) : app.state();
        if (!alone && state.mode == OpenNodes.Mode.ALONE) state = state.choose(OpenNodes.Mode.AUTO, null);
        ConnectivityManager networks = app.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) {
            app.say(Problem.text("vpn".equals(Look.link(app)) ? "vpn_is_on" : "no_network"), Ui.BAD);
            return;
        }
        OpenNodes list = state;
        OpenNodes.Report[] latest = new OpenNodes.Report[1];
        CoreSession[] mine = new CoreSession[1];
        mine[0] = session = new CoreSession(app, list, null, network, SystemClock.elapsedRealtime() + 5 * 60_000L, fresh -> {
            if (session != mine[0]) return;
            latest[0] = fresh;
            if (words != null && !alone) Ui.put(words, t("testing_done", fresh.delays.size(), list.nodes.size(), fresh.alive()));
        }, null, result -> {
            if (session != mine[0]) return;
            session = null;
            running = false;
            app.keepAwake();
            // An interrupted check has answers for the first sites only. The others are not closed, nobody has asked them.
            boolean same = CoreSession.current(networks, network, false);
            if (latest[0] == null || result == Pool.Check.ERROR || !same) {
                redraw();
                app.say(same ? t("test_failed") : Problem.text("network_changed"), Ui.BAD);
            } else if (alone) {
                sites = latest[0];
                if (report) app.onBackPressed();
                else redraw();
            } else {
                keys = latest[0];
                tested = list;
                app.onBackPressed(); // the page that asked shows the answers
                app.say(t("testing_done", keys.delays.size(), list.nodes.size(), keys.alive()), keys.alive() > 0 ? Ui.GOOD : Ui.BAD);
            }
        });
        running = true;
        app.keepAwake();
        new Thread(session, "test").start();
    }

    private void show(OpenNodes.Report report) {
        List<String> open = new ArrayList<>(), around = new ArrayList<>(), closed = new ArrayList<>();
        for (int i = 0; i < Health.SITES.length; i++) {
            if (report.delays.getOrDefault(i, 0) <= 0) closed.add(Health.SITES[i]);
            else (report.forms.getOrDefault(i, 0) == 0 ? open : around).add(Health.SITES[i]);
        }
        if (!around.isEmpty()) ui.message(page, t("test_around", String.join(", ", around)), Ui.GOOD);
        if (!open.isEmpty()) ui.message(page, t("test_open", String.join(", ", open)), Ui.IDLE);
        if (!closed.isEmpty()) ui.message(page, t("test_closed", String.join(", ", closed)), Ui.BAD);
        if (!around.isEmpty()) ui.button(page, t("bypass_on"), Ui.PRIMARY, () -> {
            if (!app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) return;
            app.bare(true);
            app.home("", Ui.IDLE);
            app.connect();
        });
        else if (!closed.isEmpty()) ui.button(page, t("add_key"), Ui.PRIMARY, () -> app.open(new AddScreen()));
        else ui.button(page, t("why_title"), Ui.PRIMARY, () -> app.open(new WhyScreen())); // the trouble is with another site
    }
}
