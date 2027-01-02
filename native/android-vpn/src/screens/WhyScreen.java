// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Drawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.Uri;
import android.os.SystemClock;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.inputmethod.EditorInfo;
import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Offer;
import org.proxyworkbench.vpn.state.Passing;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.ServiceBadgeView;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * Why a site does not open: one picture, one sentence and the button that helps. While a server carries this site, the site is
 * asked through it. Below the VPN it would see the address of this phone, and the answer would say nothing about the server.
 */
public final class WhyScreen extends Screen {
    /** Sites that people ask about most: the name of the sign, the words and the address. */
    private static final String[][] SITES = {{"youtube", "YouTube", "youtube.com"}, {"instagram", "Instagram", "instagram.com"},
        {"x", "X", "x.com"}, {"chatgpt", "ChatGPT", "chatgpt.com"}};
    // The last answer about approved sites. It helps to choose public lists and to fill the report.
    private static SiteCheck.Allowed network;
    private static Network measuredOn;
    private static long asked;

    private String typed = "", problem = "", busy;
    private Parts.Field field;
    private SiteCheck site;
    private SiteCheck.Allowed allowed;
    private String served, answer; // the site that was asked through the server in use, and the code of its answer
    private boolean asks;          // the person has asked about `typed` already, on the page of a shared address

    public WhyScreen() { }

    /** The question about this site, asked as soon as the page is open. */
    WhyScreen(String host) {
        typed = host;
        asks = true;
    }

    /** On, off or not known. An answer older than half an hour says nothing about the network of now. */
    static Boolean active() { return network == null || SystemClock.elapsedRealtime() - asked > 30 * 60_000L ? null : network.active; }

    /** For a search. Operators switch the limits on and off within minutes, so only a fresh answer counts. */
    public static boolean limited(Context context) { return Boolean.TRUE.equals(active(context)) && SystemClock.elapsedRealtime() - asked < 60_000 || TunnelService.health.state == Health.State.ALLOWED_ONLY; }

    @Override public String title() { return t("site_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        field = p.new Field(page, "globe", t("why_host"), "example.org", false);
        field.edit.setText(typed);
        field.edit.setImeOptions(field.edit.getImeOptions() & ~EditorInfo.IME_MASK_ACTION | EditorInfo.IME_ACTION_GO);
        field.edit.setOnEditorActionListener((view, action, event) -> {
            check();
            return true;
        });
        sign(p);
        field.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) { sign(p); }
        });
        if (!problem.isEmpty()) field.edit.setError(problem);
        problem = "";
        if (asks) {
            asks = false;
            page.post(this::check);
        }
        if (busy != null) {
            p.busy(page, busy, () -> {
                leave();
                redraw();
            });
            return;
        }
        if (site != null || answer != null) {
            if (site != null) result(p);
            else served(p);
            p.quiet(page, t("site_another"), () -> {
                site = null;
                answer = null;
                typed = "";
                redraw();
            });
            return;
        }
        Parts.Flow chips = p.chips(page);
        for (String[] known : SITES) p.chip(chips, ServiceBadgeView.drawable(ui, ServiceFace.Sign.of(known[2]), null, 24), known[1], known[2].equals(typed), () -> {
            field.edit.setText(known[2]);
            check();
        });
        p.main(page, t("check"), this::check);
        LinearLayout more = p.details(page, allowed != null);
        if (allowed != null) {
            p.hint(more, "wifi", allowed.title(), allowed.active == null ? Parts.AMBER : allowed.active ? Parts.RED : Parts.GREEN);
            if (!allowed.detail().isEmpty()) p.note(more, allowed.detail());
            if (allowed.clock) p.row(more, "clock", Parts.AZURE, Trouble.Help.DATE.text(), () -> Model.take(app, Trouble.Help.DATE));
        }
        p.row(more, "wifi", Parts.AZURE, t("why_allowed"), this::network);
    }

    /** The sign of any known service beside its address, and a globe for all others. */
    private void sign(Parts p) {
        ServiceFace.Sign sign = ServiceFace.Sign.of(field.text());
        field.icon.setImageDrawable(sign.id != null ? ServiceBadgeView.drawable(ui, sign, null, 26)
            : p.line("globe", 28, p.tints()[Parts.GREEN][2]));
    }

    private void attachServiceBadge(Parts p, LinearLayout card, String host, ServiceFace.Badge badge) {
        if (card.getChildCount() == 0 || !(card.getChildAt(0) instanceof LinearLayout)) return;
        LinearLayout headRow = (LinearLayout) card.getChildAt(0);
        if (headRow.getChildCount() == 0) return;
        int side = p.dp(p.large() ? 36 : Parts.TILE);
        headRow.removeViewAt(0);
        headRow.addView(new ServiceBadgeView(ui, ServiceFace.Sign.of(host), badge, false), 0, new LinearLayout.LayoutParams(side, side));
    }

    @Override public void leave() {
        busy = null;
        super.leave();
    }

    /** The test goes past the VPN, or it would say nothing about the network. Whoever counts on a hidden address is asked first. */
    private boolean hidden() {
        OpenNodes state = app.state();
        return Shield.unseen(app) || TunnelService.openSession() && state.mode != OpenNodes.Mode.ALONE;
    }

    private void check() {
        if (busy != null) return;
        typed = field.text();
        String host = SiteCheck.site(typed);
        site = null;
        answer = null;
        if (host == null) {
            problem = Problem.text("invalid_site");
            redraw();
            return;
        }
        OpenNodes.Node server = ServiceDesk.server(app);
        if (server == null || !covered(app.state(), host)) direct(() -> measure(host));
        else through(host, server);
    }

    /** Whatever leaves this phone past a server shows its address. A person who never wants that is asked. */
    private void direct(Runnable look) {
        if (hidden()) app.confirm(t("site_direct_ask"), t("check"), () -> { if (app.top() == this && busy == null) look.run(); });
        else look.run();
    }

    /** What the site says to the server that carries the traffic now. */
    private void through(String host, OpenNodes.Node server) {
        ask(Look.services(app, ServiceDesk.catalog(app).question(java.util.Collections.singleton(host)), server, new Look.Answer<java.util.Map<String, Object>>() {
            @Override public void done(java.util.Map<String, Object> codes) {
                answered();
                busy = null;
                served = host;
                answer = String.valueOf(codes.get(host)); // without an answer it is silent
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        }));
        busy = t("why_checking", host);
        redraw();
    }

    private void measure(String host) {
        answer = null;
        ask(Look.site(app, host, !app.state().nodes.isEmpty(), new Look.Answer<SiteCheck>() {
            @Override public void done(SiteCheck result) {
                answered();
                busy = null;
                site = result;
                if (result.allowed != null) remember(app, result.allowed);
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        }));
        busy = t("why_checking", host);
        redraw();
    }

    private void network() { direct(this::limits); }

    private void limits() {
        typed = field.text(); // the page is drawn again
        ask(Look.allowed(app, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                answered();
                busy = null;
                allowed = result;
                remember(app, result);
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        }));
        busy = t("allowed_checking");
        redraw();
    }

    private static void remember(Context context, SiteCheck.Allowed result) {
        network = result;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        measuredOn = networks == null ? null : networks.getActiveNetwork();
        asked = SystemClock.elapsedRealtime();
    }

    private static boolean sameNetwork(Context context) {
        if (network == null || SystemClock.elapsedRealtime() - asked > 30 * 60_000L || measuredOn == null) return false;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        return networks != null && measuredOn.equals(networks.getActiveNetwork());
    }

    /** Measured state for the currently active network only, or null while unknown or stale. */
    static Boolean active(Context context) {
        return !sameNetwork(context) || network.clock ? null : network.active;
    }

    static SiteCheck.Allowed lastAllowed(Context context) {
        return sameNetwork(context) ? network : null;
    }

    /** Reuses the same direct-probe confirmation and Look.allowed call for ClosedNetScreen. */
    static void checkAllowed(org.proxyworkbench.vpn.MainActivity app, Screen owner, Runnable started, Look.Answer<SiteCheck.Allowed> answer) {
        Runnable run = () -> {
            started.run();
            owner.ask(Look.allowed(app, new Look.Answer<SiteCheck.Allowed>() {
                @Override public void done(SiteCheck.Allowed result) {
                    owner.answered();
                    remember(app, result);
                    answer.done(result);
                }
                @Override public void failed(String code) {
                    owner.answered();
                    answer.failed(code);
                }
            }));
        };
        OpenNodes state = app.state();
        boolean hidden = Shield.unseen(app) || TunnelService.openSession() && state.mode != OpenNodes.Mode.ALONE;
        if (hidden) app.confirm(Lang.t("site_direct_ask"), Lang.t("check"), run);
        else run.run();
    }

    /** Whether a direct network probe would expose the address of a person who keeps it hidden or uses a VPN server. */
    static boolean directWouldShow(org.proxyworkbench.vpn.MainActivity app) {
        return Shield.unseen(app) || TunnelService.openSession() && app.state().mode != OpenNodes.Mode.ALONE;
    }

    private void broken(String code) {
        answered();
        busy = null;
        redraw();
        app.say(Problem.text(code), Ui.BAD);
    }

    // ---- The answer ----

    private void served(Parts p) {
        LinearLayout card;
        if (answer.isEmpty()) {
            card = p.result(page, "open", t("site_server_opens"), t("site_opens_more"));
            attachServiceBadge(p, card, served, ServiceFace.Badge.OPENED);
            p.main(card, t("site_visit"), () -> visit(served));
        } else {
            Services.Answer said = Services.Answer.of(answer);
            card = p.result(page, "blocked", t(said == Services.Answer.SILENT ? "site_still" : "site_server_refuses"),
                said == Services.Answer.HUMAN || said == Services.Answer.COUNTRY ? said.text() : "");
            attachServiceBadge(p, card, served, ServiceFace.badge(said, false));
            p.main(card, t("site_find"), () -> another(served));
            instead(p, card, served);
            p.quiet(page, t("home_change"), () -> app.home(t("site_change"), Ui.IDLE));
        }
        LinearLayout more = p.details(page, false);
        p.row(more, "direct", Parts.AZURE, t("site_direct"), t("address_visible"), "", () -> direct(() -> measure(served)));
        p.note(more, t("why_cast"));
    }

    /** Banks and shops refuse servers as such. Then no other one helps, and the site has to see this phone. */
    private void instead(Parts p, LinearLayout card, String host) {
        if (app.state().hide || OpenNodes.literal(host)) return;
        p.second(card, t("site_past"), () -> past(host));
        p.note(card, t("routes_direct_hint"));
    }

    /** The connection goes on until a server is found through which this site opens. */
    private void another(String host) {
        app.home("", Ui.IDLE);
        Model.seekSite(app, host);
    }

    private void result(Parts p) {
        OpenNodes state = app.state();
        boolean connected = TunnelService.openSession() && TunnelService.health.good(), served = connected && state.mode != OpenNodes.Mode.ALONE;
        List<SiteCheck.Step> steps = Offer.site(site, !state.nodes.isEmpty(), served);
        LinearLayout card;
        if (served && covered(state, site.host)) { // it goes through a server, and this answer came without one
            card = p.result(page, site.opens() ? "open" : "blocked", t(site.opens() ? "site_direct_opens" : "site_blocked"), t("site_still_more"));
            p.main(card, t("site_find"), () -> another(site.host));
            if (site.opens()) instead(p, card, site.host);
        } else if (site.opens()) {
            card = p.result(page, "open", t("site_opens"), t("site_opens_more"));
            p.main(card, t("site_visit"), () -> visit(site.host));
        } else if (site.code.equals("offline")) {
            card = p.result(page, "blocked", t("site_offline"), t("site_offline_more"));
            p.main(card, t("give_hotspot"), app::networks);
        } else if (site.code.equals("site_rate_limited")) {
            card = p.result(page, "blocked", t("site_wait"), SiteCheck.pause(site.waitSeconds));
            p.main(card, t("again"), this::check);
        } else {
            boolean refused = site.code.equals("site_refused"), few = site.code.equals("whitelist_only"), unknown = site.code.equals("unknown");
            card = p.result(page, "blocked", t(refused ? "site_refuses" : few ? "site_few" : unknown ? "site_unknown" : "site_blocked"),
                t(refused ? "site_refuses_more" : few ? "site_few_more" : "site_blocked_more"));
            p.main(card, t("site_through"), () -> through(connected));
        }
        attachServiceBadge(p, card, site.host, ServiceFace.badgeForSite(site.opens(), site.code));
        reason(p, steps, connected && state.mode == OpenNodes.Mode.ALONE);
    }

    /** What was measured, word for word, and the other ways, for those who ask. */
    private void reason(Parts p, List<SiteCheck.Step> steps, boolean bare) {
        LinearLayout more = p.details(page, false);
        p.note(more, Lang.join(site.title(), site.detail()));
        if (site.viaTunnel) p.note(more, t("why_via_vpn"));
        if (Boolean.TRUE.equals(site.bypass)) p.note(more, t("bypass_worked"));
        if (steps.contains(SiteCheck.Step.TURN_ON_BYPASS) && !bare && !Shield.unseen(app)) p.row(more, "direct", Parts.AZURE, t("bypass_on"), t("address_visible"), "", this::bare);
        if (!site.opens() && steps.contains(SiteCheck.Step.OWN_SERVER)) {
            // The last three need a program that this phone does not have.
            for (String action : site.actions) if (!action.matches("encrypted_dns|desync|use_node|change_exit_ip|wait_retry_after|chain|dns_tunnel|turn_relay"))
                p.note(more, "• " + SiteCheck.advice(action));
        }
        p.row(more, "wifi", Parts.AZURE, t("why_allowed"), () -> {
            site = null;
            network();
        });
        p.note(more, t("why_cast"));
    }

    private void visit(String host) { app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse("https://" + host + "/")), -1, "error_generic"); }

    /** Whether the bank, payment or seller account behind this name goes past every server of a stranger, as the person has allowed. */
    static boolean spared(MainActivity app, String host) {
        OpenNodes state = app.state();
        return !Passing.covers(state.sites, host) && Passing.covers(PassingStore.sites(app, state), host);
    }

    /** Looks for a server through which this site opens. With "Only blocked ones" the site joins them, or it would not use that server. */
    static void seek(MainActivity app, String host) {
        if (!app.readable()) return;
        OpenNodes state = app.state();
        if (state.past(host) || !state.everything && !OpenNodes.literal(host) && !Passing.covers(state.sites, host)) {
            try { if (!app.save(state.details(String.join("\n", state.sites) + "\n" + host.replaceFirst("^www\\.", ""), state.outside))) return; }
            catch (OpenNodes.Failure invalid) { return; }
        }
        app.home("", Ui.IDLE);
        if (Model.asked(app)) Model.seekSite(app, host);
        else app.open(new FirstScreen(host));
    }

    private boolean covered(OpenNodes state, String host) {
        if (state.past(host) || PassingStore.past(app, state, host)) return false;
        boolean covered = state.everything || OpenNodes.literal(host);
        for (String known : state.sites) covered |= host.equals(known) || host.endsWith("." + known);
        return covered;
    }

    /** Whatever connects this phone, this site goes through it from now on. */
    private void through(boolean connected) {
        OpenNodes state = app.state(), next = state;
        if (!covered(state, site.host)) {
            String host = site.host.replaceFirst("^www\\.", "");
            try { next = state.details(String.join("\n", state.sites) + "\n" + host, state.outside); }
            catch (OpenNodes.Failure invalid) { return; }
        }
        if (connected && next.mode == OpenNodes.Mode.ALONE) next = next.choose(OpenNodes.Mode.AUTO, null);
        if (next != state && !app.save(next)) return;
        app.home(connected ? t("why_added", site.host) : "", Ui.GOOD);
        if (!app.idle()) return;
        if (Model.asked(app)) Model.press(app);
        else app.open(new FirstScreen());
    }

    /** This site refuses servers, so it goes past them from now on and sees this phone. */
    private void past(String host) {
        OpenNodes state = app.state();
        OpenNodes next;
        try { next = state.details(String.join("\n", state.sites), String.join("\n", state.direct) + "\n" + host.replaceFirst("^www\\.", ""), state.outside); }
        catch (OpenNodes.Failure invalid) { return; }
        if (app.save(next)) app.home(t("site_past_added", host), Ui.GOOD);
    }

    /** Only the form of the first bytes changes. Sites see the address of this phone. */
    private void bare() {
        if (Shield.unseen(app) || !app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) return;
        app.bare(true);
        app.home("", Ui.IDLE);
        Shield.connect(app);
    }
}
