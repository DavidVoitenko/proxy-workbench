// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.EditText;
import android.widget.LinearLayout;
import java.util.Objects;

/**
 * A task of the desktop wizard: this phone looks at an address from the mobile network and makes an answer.
 * Somebody else wrote the task, so the person sees the address first. Nothing is sent by itself.
 */
final class EntryScreen extends Screen {
    private EntryTask task;
    private String problem, answer;
    private boolean anyway, checking, away;

    EntryScreen(String link) { read(link); }

    private void read(String link) {
        problem = null;
        if (link == null) return;
        try { task = new EntryTask(link); }
        catch (OpenNodes.Failure failure) { problem = failure.code; }
    }

    @Override String saved() { return task == null ? super.saved() : null; }

    @Override String title() { return t("entry_title"); }

    @Override void build() {
        if (answer != null) result();
        else if (checking) ui.progress(page, t("entry_checking"), () -> {
            leave();
            redraw();
        });
        else if (task != null) review();
        else input();
    }

    private void input() {
        if (problem != null) ui.message(page, Problem.text(problem), Ui.BAD);
        ui.label(page, t("entry_hint"), 16);
        EditText link = ui.field(page, t("entry_link"), EntryTask.TASK + "…", 3);
        ui.button(page, t("add_paste"), Ui.TONAL, () -> {
            String text = app.clipboard();
            if (text.trim().isEmpty()) app.say(t("clipboard_empty"), Ui.WAIT);
            else open(text);
        });
        ui.button(page, t("add_scan"), Ui.SECONDARY, () -> app.replace(new ScanScreen(null)));
        ui.button(page, t("next"), Ui.PRIMARY, () -> {
            String text = link.getText().toString();
            if (text.trim().isEmpty()) Ui.missing(link);
            else open(text);
        });
    }

    private void open(String text) {
        read(EntryTask.recognized(text) ? text : Incoming.inside(text)); // a message may be around the link
        redraw();
    }

    private void review() {
        if (task.expired(System.currentTimeMillis() / 1000)) ui.message(page, t("entry_expired"), Ui.WAIT);
        ui.label(page, task.address == null ? t("entry_network") : t("entry_target", task.target()), 16);
        String link = Look.link(app);
        follow(page, link);
        boolean own = TunnelService.active >= 0 || TunnelService.starting(), vpn = own || "vpn".equals(link);
        if (vpn) {
            ui.message(page, t("entry_vpn"), Ui.WAIT);
            if (own) ui.button(page, t("disconnect"), Ui.PRIMARY, app::disconnect);
            else ui.button(page, t("again"), Ui.TONAL, this::redraw);
        } else if (link == null) {
            ui.message(page, Problem.text("no_network"), Ui.WAIT);
            ui.button(page, t("again"), Ui.TONAL, this::redraw);
        } else if (!link.equals("mobile") && !anyway) {
            ui.message(page, t("entry_wifi"), Ui.WAIT);
            ui.button(page, t("again"), Ui.TONAL, this::redraw);
            ui.button(page, t("entry_anyway"), Ui.SECONDARY, () -> {
                anyway = true;
                redraw();
            });
        } else {
            ui.button(page, t("check"), Ui.PRIMARY, this::check);
        }
    }

    /** The person is told to turn Wi-Fi off, and does it without leaving this page. */
    private void follow(LinearLayout drawn, String link) {
        away = false;
        drawn.postDelayed(() -> {
            if (away || page != drawn || app.top() != this) return;
            if (Objects.equals(link, Look.link(app))) follow(drawn, link);
            else redraw();
        }, 2_000);
    }

    // The state of the VPN and the network decides what this page offers.
    private boolean shownWithVpn;
    @Override void refresh() {
        boolean own = TunnelService.active >= 0 || TunnelService.starting();
        if (own == shownWithVpn) return;
        shownWithVpn = own;
        if (task != null && answer == null && !checking) redraw();
    }

    @Override void resumed() { if (task != null && answer == null && !checking) redraw(); }

    @Override void leave() {
        away = true;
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

    private void result() {
        ui.message(page, t("entry_done"), Ui.GOOD);
        ui.button(page, t("entry_copy"), Ui.PRIMARY, () -> app.copy(answer));
        ui.button(page, t("share"), Ui.TONAL, () -> app.shareText(answer));
        if (Qr.fits(answer)) {
            ui.note(page, t("entry_show"));
            ui.qr(page, answer, t("entry_code"));
        }
        ui.button(page, t("again"), Ui.SECONDARY, () -> {
            answer = null;
            redraw();
        });
    }

    @Override void turned() { if (answer != null) redraw(); }
}
