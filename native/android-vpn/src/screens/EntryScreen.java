// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import java.util.Objects;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.EntryTask;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.qr.Qr;
import org.proxyworkbench.vpn.screens.keys.ScanScreen;
import org.proxyworkbench.vpn.servers.Incoming;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * A task of the desktop wizard: this phone looks at an address from the mobile network and makes an answer.
 * Somebody else wrote the task, so the person sees the address first. Nothing is sent by itself.
 */
public final class EntryScreen extends Screen {
    private EntryTask task;
    private String problem, answer;
    private boolean anyway, checking, away;
    private Runnable poll;

    public EntryScreen(String link) { read(link); }

    private void read(String link) {
        problem = null;
        if (link == null) return;
        try { task = new EntryTask(link); }
        catch (OpenNodes.Failure failure) { problem = failure.code; }
    }

    @Override public String saved() { return task == null ? super.saved() : null; }

    @Override public String title() { return t("entry_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (answer != null) result(p);
        else if (checking) p.busy(page, t("entry_checking"), () -> {
            leave();
            redraw();
        });
        else if (task != null) review(p);
        else input(p);
    }

    private void input(Parts p) {
        p.lead(page, t("entry_hint"), false);
        if (problem != null) p.hint(page, "help", Problem.text(problem), Parts.AMBER);
        p.pair(page, t("own_paste"), () -> app.clipboard(this::open), "scan", t("add_scan"), () -> app.replace(new ScanScreen(null)));
    }

    private void open(String text) {
        read(EntryTask.recognized(text) ? text : Incoming.inside(text)); // a message may be around the link
        redraw();
    }

    private void review(Parts p) {
        p.lead(page, task.address == null ? t("entry_network") : t("entry_target", task.target()), false);
        if (task.expired(System.currentTimeMillis() / 1000)) p.hint(page, "clock", t("entry_expired"), Parts.AMBER);
        String link = Look.link(app);
        follow(page, link);
        boolean own = TunnelService.active >= 0 || TunnelService.starting(), vpn = own || "vpn".equals(link);
        if (vpn) {
            p.hint(page, "shield", t("entry_vpn"), Parts.AMBER);
            if (own) p.main(page, t("disconnect"), app::disconnect);
            else p.main(page, t("again"), this::redraw);
        } else if (link == null) {
            p.hint(page, "wifi", Problem.text("no_network"), Parts.AMBER);
            p.main(page, t("again"), this::redraw);
        } else if (!link.equals("mobile") && !anyway) {
            p.hint(page, "wifi", t("entry_wifi"), Parts.AMBER);
            p.main(page, t("again"), this::redraw);
            p.quiet(page, t("entry_anyway"), () -> {
                anyway = true;
                redraw();
            });
        } else {
            p.main(page, t("check"), this::check);
        }
    }

    /** The person is told to turn Wi-Fi off, and does it without leaving this page. */
    private void follow(LinearLayout drawn, String link) {
        if (poll != null && page != null) page.removeCallbacks(poll);
        away = false;
        poll = () -> {
            if (away || page != drawn || app.top() != this) return;
            if (Objects.equals(link, Look.link(app))) follow(drawn, link);
            else redraw();
        };
        drawn.postDelayed(poll, 2_000);
    }

    // The state of the VPN and the network decides what this page offers.
    private boolean shownWithVpn;
    @Override public void refresh() {
        boolean own = TunnelService.active >= 0 || TunnelService.starting();
        if (own == shownWithVpn) return;
        shownWithVpn = own;
        if (task != null && answer == null && !checking) redraw();
    }

    @Override public void resumed() { if (task != null && answer == null && !checking) redraw(); }

    @Override public void paused() {
        away = true;
        if (poll != null && page != null) page.removeCallbacks(poll);
        poll = null;
        super.paused();
    }

    @Override public void leave() {
        away = true;
        if (poll != null && page != null) page.removeCallbacks(poll);
        poll = null;
        checking = false;
        super.leave();
    }

    private void check() {
        ask(Look.entry(app, task, new Look.Answer<String>() {
            @Override public void done(String link) {
                answered();
                checking = false;
                answer = link;
                redraw();
            }
            @Override public void failed(String code) {
                answered();
                checking = false;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        }));
        checking = true;
        redraw();
    }

    private void result(Parts p) {
        if (Qr.fits(answer)) p.code(page, answer, t("entry_code"), t("entry_show"), false);
        p.lead(page, t("entry_done"), false);
        p.main(page, t("share"), () -> app.shareText(answer));
        p.second(page, t("entry_copy"), () -> app.copy(answer));
        p.quiet(page, t("again"), () -> {
            answer = null;
            redraw();
        });
    }

    @Override public void turned() { if (answer != null) redraw(); }
}
