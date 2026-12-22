// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.os.SystemClock;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.util.List;

/** Why a site does not open, measured on this phone below the VPN, and what to do about it here. */
final class WhyScreen extends Screen {
    // The last answer about approved sites. It helps to choose public lists and to fill the report.
    private static SiteCheck.Allowed network;
    private static long asked;

    private String typed = "", problem = "", busy;
    private EditText field;
    private SiteCheck site;
    private SiteCheck.Allowed allowed;

    /** On, off or not known. An answer older than half an hour says nothing about the network of now. */
    static Boolean active() { return network == null || SystemClock.elapsedRealtime() - asked > 30 * 60_000L ? null : network.active; }

    /** For a search. Operators switch the limits on and off within minutes, so only a fresh answer counts. */
    static boolean limited() { return Boolean.TRUE.equals(active()) && SystemClock.elapsedRealtime() - asked < 60_000 || TunnelService.health.state == Health.State.ALLOWED_ONLY; }

    @Override String title() { return t("why_title"); }

    @Override void build() {
        field = ui.field(page, t("why_host"), "example.org", 1);
        field.setText(typed);
        if (!problem.isEmpty()) field.setError(problem);
        problem = "";
        if (busy != null) {
            ui.progress(page, busy, () -> {
                leave();
                redraw();
            });
            return;
        }
        ui.button(page, t("why_check"), Ui.PRIMARY, this::check);
        if (site != null) result();
        if (allowed != null) {
            Boolean on = allowed.active;
            LinearLayout card = ui.card(page);
            ui.paint(card, on == null ? Ui.WAIT : on ? Ui.BAD : Ui.GOOD);
            ui.label(card, allowed.title(), 16);
            if (!allowed.detail().isEmpty()) ui.note(card, allowed.detail());
        }
        ui.button(page, t("why_allowed"), Ui.SECONDARY, this::network);
    }

    @Override void leave() {
        busy = null;
        super.leave();
    }

    private void check() {
        typed = field.getText().toString().trim();
        String host = SiteCheck.site(typed);
        site = null;
        if (host == null) {
            problem = Problem.text("invalid_site");
            redraw();
            return;
        }
        ask(Look.site(app, host, !app.state().nodes.isEmpty(), new Look.Answer<SiteCheck>() {
            @Override public void done(SiteCheck result) {
                answered();
                busy = null;
                site = result;
                if (result.allowed != null) remember(result.allowed);
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        }));
        busy = t("why_checking", host);
        redraw();
    }

    private void network() {
        typed = field.getText().toString().trim(); // the page is drawn again
        ask(Look.allowed(app, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                answered();
                busy = null;
                allowed = result;
                remember(result);
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        }));
        busy = t("allowed_checking");
        redraw();
    }

    private static void remember(SiteCheck.Allowed result) {
        network = result;
        asked = SystemClock.elapsedRealtime();
    }

    private void broken(String code) {
        answered();
        busy = null;
        redraw();
        app.say(Problem.text(code), Ui.BAD);
    }

    private void result() {
        LinearLayout card = ui.card(page);
        ui.paint(card, site.opens() ? Ui.GOOD : site.code.equals("site_rate_limited") || site.code.equals("unknown") ? Ui.WAIT : Ui.BAD);
        ui.heading(card, site.host, 18);
        ui.label(card, site.title(), 16);
        if (!site.detail().isEmpty()) ui.note(card, site.detail());
        if (site.viaTunnel) ui.note(card, t("why_via_vpn"));
        if (Boolean.TRUE.equals(site.bypass)) ui.label(card, t("bypass_worked"), 16);

        OpenNodes state = app.state();
        boolean keys = !state.nodes.isEmpty(), connected = TunnelService.openSession() && TunnelService.health.good();
        boolean keyWorks = connected && state.mode != OpenNodes.Mode.ALONE;
        List<SiteCheck.Step> steps = Offer.site(site, keys, keyWorks);
        if (steps.contains(SiteCheck.Step.WAIT)) ui.label(card, SiteCheck.pause(site.waitSeconds), 16);
        if (site.opens()) return; // nothing to get around
        int style = Ui.PRIMARY;
        for (SiteCheck.Step step : steps) {
            if (step == SiteCheck.Step.WAIT || step == SiteCheck.Step.OWN_SERVER) continue;
            if (step == SiteCheck.Step.CONNECT && keyWorks) {
                throughKey(state, style);
            } else if (step == SiteCheck.Step.TURN_ON_BYPASS && connected && state.mode == OpenNodes.Mode.ALONE) {
                ui.message(page, t("why_already"), Ui.IDLE);
            } else {
                ui.button(page, SiteCheck.button(step), style, () -> take(step));
            }
            style = Ui.TONAL;
        }
        if (steps.contains(SiteCheck.Step.OWN_SERVER)) {
            LinearLayout other = ui.card(page);
            ui.heading(other, t("why_other"), 16);
            for (String action : site.actions) if (!action.matches("encrypted_dns|desync|use_node|change_exit_ip|wait_retry_after"))
                ui.label(other, "• " + SiteCheck.advice(action), 15);
        }
    }

    /** The connection works, so the site only has to go through it. */
    private void throughKey(OpenNodes state, int style) {
        boolean covered = state.everything;
        for (String known : state.sites) covered |= site.host.equals(known) || site.host.endsWith("." + known);
        ui.message(page, t("why_already"), Ui.IDLE);
        if (covered || OpenNodes.literal(site.host)) { // the key itself does not open it
            ui.button(page, t("other_address"), style, () -> app.open(new KeysScreen()));
            return;
        }
        ui.button(page, t("why_through"), style, () -> {
            String host = site.host.replaceFirst("^www\\.", "");
            OpenNodes next;
            try { next = app.state().details(String.join("\n", app.state().sites) + "\n" + host, app.state().outside); }
            catch (OpenNodes.Failure invalid) { return; }
            if (app.save(next)) app.home(t("why_added", host), Ui.GOOD);
        });
    }

    private void take(SiteCheck.Step step) {
        switch (step) {
            case TURN_ON_BYPASS:
                if (!app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) return;
                app.bare(true);
                app.home("", Ui.IDLE);
                app.connect();
                break;
            case CONNECT:
                if (app.state().mode == OpenNodes.Mode.ALONE && !app.save(app.state().choose(OpenNodes.Mode.AUTO, null))) return;
                app.home("", Ui.IDLE);
                app.connect();
                break;
            case ADD_KEY: app.open(new AddScreen()); break;
            default: app.open(new KeysScreen());
        }
    }
}
