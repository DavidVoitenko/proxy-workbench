// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.net.ConnectivityManager;
import android.net.Network;
import android.os.SystemClock;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Checks the keys, or the sites that open without a server, below the VPN. */
public final class TestScreen extends Screen {
    // The last answers, for the list of keys and for the report. In memory only, read on main.
    public static OpenNodes tested;            // the list that `keys` describes
    public static OpenNodes.Report keys, sites;

    private final boolean alone, report;
    private CoreSession session;
    private boolean asked, running, agreed;
    private TextView words;

    /** `report`: the person is on the way to a report and goes back to it with the answers. */
    public TestScreen(boolean alone, boolean report) {
        this.alone = alone;
        this.report = report;
    }

    @Override public String saved() { return null; }

    @Override public String title() { return t(alone ? "bypass_test" : "keys_test"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (!asked) {
            asked = true;
            start();
        }
        if (running) {
            words = p.busy(page, t(alone ? "testing_sites" : "testing_keys"), this::finish);
            return;
        }
        boolean answers = alone && sites != null;
        if (answers) show(p, sites);
        else Parts.fit(page, p.art(page, "empty", 128), p.dp(80));
        Runnable again = () -> {
            asked = false;
            redraw();
        };
        if (answers) p.quiet(page, t("again"), again);
        else {
            p.main(page, t("again"), again);
            p.calm();
        }
    }

    private void finish() {
        leave();
        app.onBackPressed();
    }

    @Override public boolean working() { return running; }

    @Override public void leave() {
        running = false;
        if (session != null) session.cancel();
        session = null;
        super.leave();
    }

    /**
     * Asks the servers of a list, or the sites without one, below the VPN. `end` gets null when the answers are whole. Returns null
     * when there is no network to ask in. The caller starts the thread.
     */
    public static CoreSession probe(MainActivity app, OpenNodes list, Consumer<OpenNodes.Report> step, Consumer<String> end) {
        ConnectivityManager networks = app.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) return null;
        OpenNodes.Report[] latest = new OpenNodes.Report[1];
        return new CoreSession(app, list, null, network, SystemClock.elapsedRealtime() + 5 * 60_000L, fresh -> {
            latest[0] = fresh;
            step.accept(fresh);
        }, null, result -> {
            // An interrupted check has answers for the first sites only. The others are not closed, nobody has asked them.
            boolean same = CoreSession.current(networks, network, false);
            if (latest[0] == null || result == Pool.Check.ERROR || !same) end.accept(same ? "failed" : "network_changed");
            else end.accept(null);
        });
    }

    private void start() {
        if (alone && Shield.unseen(app) && !agreed) { // the sites would see this phone
            page.post(() -> {
                if (app.top() == this) app.confirm(t("shows_address"), t("check"), () -> {
                    agreed = true;
                    asked = false;
                    redraw();
                });
            });
            return;
        }
        OpenNodes state = alone ? app.state().hide(false).choose(OpenNodes.Mode.ALONE, null) : app.state(); // the person was asked before this test
        if (!alone && state.mode == OpenNodes.Mode.ALONE) state = state.choose(OpenNodes.Mode.AUTO, null);
        OpenNodes single = Pairs.without(state), list = single.nodes.isEmpty() ? state : single; // a pair is tested by its own search
        OpenNodes.Report[] latest = new OpenNodes.Report[1];
        CoreSession[] mine = new CoreSession[1];
        mine[0] = session = probe(app, list, fresh -> {
            if (session != mine[0]) return;
            latest[0] = fresh;
            if (words != null && !alone) Ui.put(words, t("testing_done", fresh.delays.size(), list.nodes.size(), fresh.alive()));
        }, code -> {
            if (session != mine[0]) return;
            session = null;
            running = false;
            app.keepAwake();
            if (code != null) {
                redraw();
                app.say(code.equals("failed") ? t("test_failed") : Problem.text(code), Ui.BAD);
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
        if (session == null) {
            app.say(Problem.text("vpn".equals(Look.link(app)) ? "vpn_is_on" : "no_network"), Ui.BAD);
            return;
        }
        running = true;
        app.keepAwake();
        new Thread(session, "test").start();
    }

    /** Every site with a word of its own: a list to look at, not a sentence to read. */
    private void show(Parts p, OpenNodes.Report report) {
        boolean around = false, closed = false;
        LinearLayout list = p.group(page);
        for (int i = 0; i < Health.SITES.length; i++) {
            boolean opens = report.delays.getOrDefault(i, 0) > 0, helped = opens && report.forms.getOrDefault(i, 0) != 0;
            around |= helped;
            closed |= !opens;
            LinearLayout row = p.bare(list, null);
            p.tile(row, opens ? "check" : "close", opens ? Parts.GREEN : Parts.RED, p.large() ? 36 : Parts.TILE);
            p.text(row, Health.SITES[i], t(helped ? "test_around" : opens ? "test_open" : "test_closed"));
        }
        if (around && !Shield.unseen(app)) p.main(page, t("bypass_on"), () -> { // that way shows the address
            if (Shield.unseen(app) || !app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) return;
            app.bare(true);
            app.home("", Ui.IDLE);
            Shield.connect(app);
        });
        else if (around || closed) p.main(page, t("connect"), () -> {
            app.home("", Ui.IDLE);
            if (Model.asked(app)) Model.press(app);
            else app.open(new FirstScreen());
        });
        else p.main(page, t("site_title"), () -> app.open(new WhyScreen())); // the trouble is with another site
    }
}
