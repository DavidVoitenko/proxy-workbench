// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Context;
import android.text.format.DateUtils;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.TimeZone;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.screens.keys.GiveScreen;
import org.proxyworkbench.vpn.screens.settings.WarpScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Shows what kind of network this is, whether the reserve is ready, and what else helps when only approved sites open. */
public final class ClosedNetScreen extends Screen {
    private final Runnable listener = this::onReserveChanged;
    private boolean checking;
    private SiteCheck.Allowed lastResult;
    private TextView progressLine;
    private String drawn;

    static NetState.Kind networkState(Context context) {
        return NetState.of(Look.link(context) != null, TunnelService.health.state,
            TunnelService.openSession(), ReserveKeeper.limited(context), WhyScreen.active(context));
    }

    @Override public String title() { return t("closed_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("closed_lead"), false);

        NetState.Kind net = networkState(app);
        p.section(page, t("closed_net_section"));
        LinearLayout netCard = p.card(page);
        if (net == NetState.Kind.APPROVED_ONLY) p.hint(netCard, "warned", NetState.pageLine(net), Parts.AMBER);
        else if (net == NetState.Kind.ORDINARY) p.hint(netCard, "wifi", NetState.pageLine(net), Parts.GREEN);
        else if (net == NetState.Kind.NO_INTERNET) p.hint(netCard, "wifi", NetState.pageLine(net), Parts.RED);
        else p.hint(netCard, "wifi", NetState.pageLine(net), Parts.AZURE);
        SiteCheck.Allowed allowed = lastResult != null ? lastResult : WhyScreen.lastAllowed(app);
        if (allowed != null) {
            if (allowed.clock) {
                p.hint(netCard, "clock", t("trouble_clock"), Parts.AMBER);
                p.row(netCard, "clock", Parts.AZURE, Trouble.Help.DATE.text(), () -> Model.take(app, Trouble.Help.DATE));
            } else if (allowed.active == null && lastResult != null) {
                p.note(netCard, t("allowed_unclear"));
            }
            if (!allowed.detail().isEmpty()) p.note(netCard, allowed.detail());
        }
        if (checking) {
            p.busy(netCard, t("allowed_checking"), () -> {
                forget();
                checking = false;
                redrawHere();
            });
        } else {
            p.second(netCard, t("closed_check_now"), this::checkNow);
        }

        ReserveKeeper.Status status = ReserveKeeper.status(app);
        p.section(page, t("closed_reserve_section"));
        LinearLayout resCard = p.card(page);
        String summary = NetState.reserveSummary(status.count, status.at,
            System.currentTimeMillis() / 1000L, TimeZone.getDefault(), olderDate(status.at));
        if (status.count > 0) p.hint(resCard, "check", summary, Parts.GREEN);
        else p.hint(resCard, "clock", summary, Parts.AMBER);
        p.note(resCard, t("closed_reserve_honest"));
        if (ReserveKeeper.metered(app)) p.note(resCard, t("closed_mobile_data"));
        if (status.running) {
            progressLine = p.busy(resCard, NetState.progressText(status.testing, status.done, status.total), () -> {
                ReserveKeeper.cancel();
                redrawHere();
            });
        } else {
            progressLine = null;
            // Only a missing reserve asks for a press. A ready one renews itself.
            if (status.count > 0) p.second(resCard, t("closed_get_ready"), this::prepare);
            else p.main(resCard, t("closed_get_ready"), this::prepare);
        }

        p.section(page, t("closed_help_section"));
        LinearLayout help = p.group(page);
        p.row(help, "server", Parts.BLUE, t("closed_help_entry"), t("closed_help_entry_hint"), "", () -> app.open(new EntryScreen(null)));
        p.row(help, "guard", Parts.AZURE, t("help_warp"), t(Warp.accepted(app) ? "way_on" : "warp_hint"), "", () -> app.open(new WarpScreen()));
        p.row(help, "share", Parts.GREEN, t("closed_help_give"), t("closed_help_give_hint"), "", () -> app.open(new GiveScreen(null)));

        ReserveKeeper.changed = listener;
        drawn = snapshot(net, status);
        String outcome = ReserveKeeper.takeOutcome();
        if (outcome != null) app.say(t(outcome), Ui.WAIT);
    }

    private String olderDate(long atSeconds) {
        if (atSeconds <= 0) return "";
        return DateUtils.formatDateTime(app, atSeconds * 1000L,
            DateUtils.FORMAT_SHOW_DATE | DateUtils.FORMAT_SHOW_TIME | DateUtils.FORMAT_NO_YEAR | DateUtils.FORMAT_ABBREV_MONTH);
    }

    private static String snapshot(NetState.Kind net, ReserveKeeper.Status status) {
        return net.name() + ":" + status.count + ":" + status.at + ":" + status.running;
    }

    private void onReserveChanged() {
        if (app == null || app.top() != this) return;
        String outcome = ReserveKeeper.takeOutcome();
        ReserveKeeper.Status status = ReserveKeeper.status(app);
        NetState.Kind net = networkState(app);
        String next = snapshot(net, status);
        if (!next.equals(drawn)) redrawHere();
        else if (progressLine != null && status.running) {
            Ui.put(progressLine, NetState.progressText(status.testing, status.done, status.total));
        }
        if (outcome != null) app.say(t(outcome), Ui.WAIT);
    }

    private void checkNow() {
        if (checking) return;
        WhyScreen.checkAllowed(app, this, () -> {
            checking = true;
            redrawHere();
        }, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                checking = false;
                lastResult = result;
                redrawHere();
            }
            @Override public void failed(String code) {
                checking = false;
                redrawHere();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    private void prepare() {
        if (!AutoRun.strangers(app)) {
            app.consent(t("way_risk"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                startPrepare();
            });
            return;
        }
        startPrepare();
    }

    private void startPrepare() {
        if (!app.readable()) return;
        // The reserve test contacts candidates directly, even if a VPN can fetch the lists.
        if (!Shield.two(app) && (Shield.unseen(app) || app.state().tor() || Pairs.chosen(app.state())))
            app.confirm(t("shows_address"), t("check"), this::collect);
        else collect();
    }

    private void collect() {
        String err = ReserveKeeper.prepare(app);
        if (err != null) {
            int tone = "no_network".equals(err) || "vpn_is_on".equals(err) ? Ui.BAD : Ui.WAIT;
            String message = err.startsWith("closed_") || "error_busy".equals(err) ? t(err) : Problem.text(err);
            app.say(message, tone);
        } else {
            redrawHere();
        }
    }

    @Override public void refresh() {
        if (drawn == null || app == null || app.top() != this) return;
        ReserveKeeper.Status status = ReserveKeeper.status(app);
        String next = snapshot(networkState(app), status);
        if (!next.equals(drawn)) redrawHere();
        else if (progressLine != null && status.running) {
            Ui.put(progressLine, NetState.progressText(status.testing, status.done, status.total));
        }
    }

    @Override public boolean awake() {
        return working() || ReserveKeeper.status(app).running;
    }

    @Override public void resumed() {
        ReserveKeeper.changed = listener;
        redrawHere();
    }

    @Override public void paused() {
        if (ReserveKeeper.changed == listener) ReserveKeeper.changed = null;
        super.paused();
    }

    @Override public void leave() {
        if (ReserveKeeper.changed == listener) ReserveKeeper.changed = null;
        checking = false;
        super.leave();
    }

    @Override public void closed() {
        if (ReserveKeeper.changed == listener) ReserveKeeper.changed = null;
        super.closed();
    }
}
