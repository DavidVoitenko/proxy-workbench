// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.res.Configuration;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.Locale;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.PhoneOptions;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.QuickStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.Widget;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.screens.settings.RotateScreen;
import org.proxyworkbench.vpn.screens.settings.SafetyScreen;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Task;
import org.proxyworkbench.vpn.search.TaskStore;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Kind;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Invite;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Passing;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.Rotate;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.state.SessionSummary;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.ConnectView;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Flags;
import org.proxyworkbench.vpn.ui.Haptics;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Scene;
import org.proxyworkbench.vpn.ui.ServiceBadgeView;
import org.proxyworkbench.vpn.ui.StateText;
import org.proxyworkbench.vpn.ui.StepTrack;
import org.proxyworkbench.vpn.ui.Traffic;
import org.proxyworkbench.vpn.ui.Ui;

/** A single lens stays mounted between states. The service, through Model, owns the facts. */
public final class HomeScreen extends Screen {
    private Scene night, aurora;
    private LinearLayout body, foot;
    private StateText heading, timer;
    private ConnectView lens;
    private android.widget.Button simpleButton;
    private TextView simpleState;
    private Traffic traffic;
    private StepTrack stepTrack;
    private Model.Now now;
    private boolean compact, low, active, watching, landscape;
    private java.util.List<Passing.Who> offered = java.util.Collections.emptyList(); // see PassingStore.offered()
    private LinearLayout control;
    private String content;
    private String lastShownCountry;
    private View countryFlagView;
    private final Runnable tick = this::tick;
    private final Runnable pauseTick = this::refresh;

    @Override public String title() { return "Workbench VPN"; }

    @Override public void build() {
        stop();
        active = app.top() == this;
        compact = ui.compact() || app.getResources().getConfiguration().screenHeightDp < 730;
        low = ui.low();
        now = null;
        content = null;
        lastShownCountry = null;
        countryFlagView = null;
        simpleButton = null;
        simpleState = null;
        if (PhoneOptions.simple(app)) {
            lens = null;
            stepTrack = null;
            traffic = null;
            control = body = foot = null;
            timer = heading = null;
            night = aurora = null;
            app.sky(false);
            page.setGravity(Gravity.CENTER);
            page.setPadding(ui.edge(), ui.top(), ui.edge(), ui.dp(16));
            simpleState = ui.type(page, "", 24, 700);
            simpleState.setGravity(Gravity.CENTER);
            simpleState.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            simpleButton = ui.button(page, "", Ui.PRIMARY, () -> {
                if (TunnelService.phase() == Recovery.Phase.HALTED && TunnelService.openSession()) app.reconnect();
                else press(app);
            });
            simpleButton.setTextSize(28);
            simpleButton.setMinimumHeight(ui.dp(128));
            simpleButton.setSingleLine(false);
            simpleButton.setFocusedByDefault(true);
            ui.button(page, t("phone_full"), Ui.SECONDARY, () -> {
                PhoneOptions.simple(app, false);
                redraw();
            });
            return;
        }
        FrameLayout stage = new FrameLayout(app);
        stage.setClipChildren(false);
        page.addView(stage,new LinearLayout.LayoutParams(-1,-2,1));
        night = new Scene(ui,"night"); // the lake before sunrise in the light theme
        stage.addView(night);
        aurora = new Scene(ui,"aurora");
        stage.addView(aurora);
        LinearLayout column = ui.column(null);
        column.setGravity(Gravity.CENTER_HORIZONTAL);
        column.setClipChildren(false);
        stage.addView(column,new FrameLayout.LayoutParams(-1,-1));
        int width = app.getResources().getConfiguration().screenWidthDp;
        landscape = app.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE && width >= 568 && !ui.large();
        int pad = landscape ? Math.max(ui.dp(20),(app.getResources().getDisplayMetrics().widthPixels-ui.dp(940))/2) : ui.edge();
        column.setPadding(pad,ui.top(),pad,ui.dp(10));
        column.setClipToPadding(false);
        if (landscape) {
            column.setOrientation(LinearLayout.HORIZONTAL);
            column.setBaselineAligned(false);
            column.setGravity(Gravity.TOP);
            control = ui.column(column);
            control.setLayoutParams(Ui.share());
            control.setGravity(Gravity.CENTER);
        } else control = null;
        if (!landscape) ui.brand(column);
        body = ui.column(column);
        body.setLayoutParams(landscape ? Ui.share() : new LinearLayout.LayoutParams(-1,-2,1));
        body.setClipChildren(false);
        body.setGravity(Gravity.CENTER_HORIZONTAL);
        ui.space(body,4,.5f);
        heading = new StateText(ui,compact ? 26 : 30,800,ui.text(),true);
        body.addView(heading,Ui.wide(0));
        timer = new StateText(ui,compact ? 30 : 36,750,ui.text(),false);
        timer.soft(true);
        timer.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        body.addView(timer,Ui.wide(ui.dp(4)));
        lens = new ConnectView(ui,() -> press(app));
        (landscape ? control : body).addView(lens,Ui.wide(0));
        lens.active(active);
        foot = ui.column(body);
        foot.setClipChildren(false);
        ui.space(body,4,.5f);
    }

    static void press(MainActivity app) {
        if (!app.readable()) return;
        PauseAlarm.clearPauseIfPaused(app);
        if (app.idle() && !AutoRun.view().running() && !Model.asked(app)) app.open(new FirstScreen());
        else Model.press(app);
    }

    @Override public void turned() { app.show(this); }

    @Override public void leave() {
        super.leave();
        stop();
    }

    @Override public void paused() { stop(); }

    private void stop() {
        active = false;
        if (stepTrack != null) stepTrack.stop();
        if (lens != null) lens.active(false);
        if (timer != null) timer.removeCallbacks(tick);
        if (foot != null) {
            foot.removeCallbacks(pauseTick);
            Invite.cancel(foot);
        }
        if (aurora != null) aurora.animate().cancel();
        if (traffic != null) traffic.stop();
        Model.unwatch();
        watching = false;
    }

    @Override public void resumed() {
        active = true;
        if (stepTrack != null) stepTrack.active(true);
        if (lens != null) lens.active(true);
        refresh();
    }

    private void tick() {
        timer.removeCallbacks(tick);
        if (!active || now == null || now.state != Model.State.CONNECTED) return;
        long ms = Math.max(0,SystemClock.elapsedRealtime()-now.since);
        long sec = ms/1000;
        String text = sec < 3600 ? String.format(Locale.ROOT,"%02d:%02d",sec/60,sec%60)
            : String.format(Locale.ROOT,"%d:%02d:%02d",sec/3600,sec/60%60,sec%60);
        timer.show(Lang.number(text),ui.text());
        timer.postDelayed(tick,1000-ms%1000+12);
    }

    private void rates() {
        if (!active || traffic == null) return;
        Rate rate = Model.rate();
        traffic.setVisibility(rate.known() ? View.VISIBLE : View.GONE);
        if (rate.known()) traffic.sample(rate);
    }

    private void simple() {
        Model.Now state = Model.now(app);
        boolean halted = TunnelService.phase() == Recovery.Phase.HALTED && TunnelService.openSession();
        boolean cancelling = AutoRun.view().running() && AutoRun.present() == null;
        String action = t(halted ? "connect" : cancelling ? "cancel" : app.idle() ? "connect" : "disconnect");
        String status = app.store == null ? t("keys_unreadable") : halted ? t("note_blocked")
            : state.state == Model.State.FAILED ? Model.why(app, state.reason)
            : state.state == Model.State.SEARCHING ? Face.word("home_connecting")
            : state.state == Model.State.WEAK ? Face.word("home_weak")
            : state.serverless ? t("address_visible")
            : t(state.state == Model.State.CONNECTED ? "health_connected" : "health_off");
        if (TunnelService.openSession() && state.state == Model.State.CONNECTED && !state.serverless
                && !app.state().everything) status += "\n" + t("routes_blocked") + "\n" + t("safe_address_some_more");
        if (halted || TunnelService.apart() > 0 && !TunnelService.onlyApps()) {
            String scope = TunnelService.blockedScope();
            if (!scope.isEmpty()) status += "\n" + scope;
        } else if (TunnelService.onlyApps() && !TunnelService.lockdown()) status += "\n" + t("apps_only_hint");
        String warning = Safety.notice();
        if (warning != null) status += "\n" + warning;
        if (state.others && state.state == Model.State.CONNECTED) status += "\n" + t("health_stranger");
        String outside = TunnelService.roadNames();
        if (!outside.isEmpty()) status += "\n" + t("phone_outside", outside);
        if (!status.contentEquals(simpleState.getText())) simpleState.setText(status);
        if (!action.contentEquals(simpleButton.getText())) simpleButton.setText(action);
        simpleButton.setEnabled(app.store != null && !app.starting());
        if (now == null || now.state != state.state) Widget.changed(app);
        now = state;
    }

    @Override public void refresh() {
        if (simpleButton != null) { simple(); return; }
        if (lens == null) return;
        Model.Now next = Model.now(app);
        Model.State prevState = now == null ? null : now.state;
        boolean changed = now == null || now.state != next.state;
        boolean animate = now != null && changed && active && Ui.motion() && body.isLaidOut();
        now = next;
        if (prevState != null && changed && active && body.isLaidOut()) {
            if (next.state == Model.State.CONNECTED) Haptics.connected(lens);
            else if ((prevState == Model.State.CONNECTED || prevState == Model.State.WEAK) && next.state == Model.State.OFF) Haptics.off(lens);
            else if (next.state == Model.State.FAILED) Haptics.error(foot);
        }
        boolean weak = now.state == Model.State.WEAK;
        boolean on = now.state == Model.State.CONNECTED;
        boolean search = now.state == Model.State.SEARCHING;
        boolean halted = TunnelService.phase() == Recovery.Phase.HALTED && TunnelService.openSession();
        boolean trouble = now.state == Model.State.FAILED || app.store == null || halted;
        boolean pool = TunnelService.active >= 0 && !TunnelService.openSession();
        if (watching && (!on || pool)) { Model.unwatch(); watching = false; }
        if (night != null) night.setVisibility(trouble ? View.INVISIBLE : View.VISIBLE);
        if (changed) aurora.animate().cancel();
        float alpha = trouble || pool ? 0 : on ? 1 : weak ? .46f : 0;
        boolean sky = night != null && !trouble || alpha > 0;
        if (animate) {
            // By day the ribbons stay until the sky has covered them.
            if (!sky || night != null) app.sky(sky);
            if (alpha > 0) aurora.setVisibility(View.VISIBLE);
            aurora.animate().alpha(alpha).setDuration(on ? 240 : 200).setInterpolator(Ui.EASE).withEndAction(() -> {
                if (alpha == 0) aurora.setVisibility(View.GONE);
                if (app.top() == this) app.sky(sky);
            }).start();
        } else if (changed || !active || !Ui.motion() || !aurora.hasTransientState()) {
            aurora.setAlpha(alpha);
            aurora.setVisibility(alpha > 0 ? View.VISIBLE : View.GONE);
            app.sky(sky);
        }
        timer.setVisibility(on && !pool && now.since > 0 ? View.VISIBLE : View.GONE);
        if (changed) {
            timer.animate().cancel();
            timer.setAlpha(1);
            timer.setTranslationY(0);
            if (on && animate) ui.enterSoft(timer, 30);
        }
        if (on && !pool && now.since > 0) tick();
        else timer.removeCallbacks(tick);
        if (trouble) {
            heading.setVisibility(View.GONE);
            heading.show("",ui.text());
        } else heading.setVisibility(View.VISIBLE);
        lens.setVisibility(trouble || pool ? View.GONE : View.VISIBLE);
        if (landscape) control.setVisibility(trouble || pool ? View.GONE : View.VISIBLE);
        NetState.Kind net = ClosedNetScreen.networkState(app);
        int rotateMin = on && !pool ? TunnelService.rotateMinutesLeft() : 0;
        long rotateRemMs = on && !pool ? TunnelService.rotateRemainingMs() : -1L;
        PauseTimer pauseTimer = !pool && app.store != null ? PauseAlarm.current(app) : PauseTimer.NONE;
        long nowMs = System.currentTimeMillis();
        boolean paused = !on && !search && !weak && !trouble && !pool && pauseTimer.paused(nowMs);
        String code = on ? now.country : Model.country(app);
        boolean hasRecent = on && !QuickStore.visibleRecent(app, code).isEmpty();
        if (!trouble && !pool) {
            String title = on ? t("health_connected")
                : weak ? Face.word("home_weak")
                : search ? (Shield.sealed(app) ? t("seal_finding") : Shield.doubled(app) ? t("guard_finding") : Face.word("home_connecting"))
                : paused ? PauseTimer.pausedLabel(QuickStore.formatClock(app, pauseTimer.untilMs))
                : Face.word("off");
            heading.show(title, weak || paused ? ui.warn() : ui.text());
            int lensDp = landscape ? 210
                : on || weak ? (hasRecent ? (low ? 120 : compact ? 140 : 160) : (low ? 124 : compact ? 148 : 172))
                : search ? (low ? 132 : compact ? 154 : 176)
                : (low ? (net != NetState.Kind.UNKNOWN ? 164 : 176) : compact ? 208 : 244);
            if (low && ui.large() && !landscape) lensDp = Math.min(lensDp, on || weak ? 114 : 148);
            lens.show(now.state, now.fraction, lensDp);
        }
        // Step and proving update StepTrack in place without rebuilding foot.
        String stepKey = search || weak ? "" : (now.step + ":" + now.proving);
        boolean hotspot = on && !pool && LocalPage.hotspot();
        offered = on && !pool && !Remote.tv(app) ? PassingStore.offered(app, app.state(), now.others) : java.util.Collections.emptyList();
        String key = (pool ? TunnelService.status() : "") + Safety.notice() + now.state + ":" + code + ":" + stepKey + ":" + now.reason + ":" + now.help + ":" +
            (now.exit == null ? null : now.exit.address + now.exit.hidden) + ":" + Model.apart(app) + ":" + Model.past(app) + ":" + TunnelService.apart() + ":" + now.hidden + ":" + now.server + ":" + now.serverless + ":" + now.others + ":" + now.cut + ":" +
            Countries.Speed.of(now.ms) + ":" + Shield.version(app) + ":" + Calls.text(now.calls,AutoRun.callsMissed()) + ":" + Must.text(Model.mustOpen(app),ServiceDesk.answers(app)) + ":" + pool + ":" + (app.store == null) + ":" + now.on + ":" + shut() + ":" + services(now.services) + ":" + Model.askingServices() + ":" + offer() + ":" + now.service + ":" + unproven() + ":" + canSwitch() + ":" + pauseTimer.kind + ":" + pauseTimer.untilMs + ":" + QuickStore.recentKey(app, code) + ":" + rotateMin + ":" + Model.summaryKey() + ":" + hotspot + ":" + offered + ":" + shared() + ":" + spared() + ":" + TaskStore.get(app).id + ":" + AutoRun.taskMissed(app) + ":" + TunnelService.roadNames() + ":" + (on && AutoRun.previousLeft(app) > 0) + ":" + halted + ":" + net;
        if (!key.equals(content)) {
            content = key;
            if (stepTrack != null) stepTrack.stop();
            stepTrack = null;
            if (traffic != null) traffic.stop();
            traffic = null;
            foot.removeAllViews();
            if (pool) {
                heading.setVisibility(View.GONE);
                Face.title(ui,foot,t("pool_title"));
                ui.note(foot,TunnelService.status()).setGravity(Gravity.CENTER);
                ui.button(foot,t("pool_open"),Ui.PRIMARY,() -> app.open(new PoolScreen()));
            } else if (app.store == null) {
                Face.title(ui,foot,Face.word("home_stopped"));
                ui.note(foot,t("keys_unreadable"));
                ui.button(foot,Face.word("home_own"),Ui.SECONDARY,() -> app.open(new KeysScreen()));
            } else if (halted) halted();
            else if (trouble) trouble();
            else if (search) searching();
            else if (on || weak) connected(code,weak);
            else {
                if (paused) pausedFoot(code);
                else {
                    country(code,Face.word("country"),Shield.level(app) == Shield.Level.SEALED ? Kind.SEALED : Shield.level(app) == Shield.Level.TWO ? Kind.TWO : null,code == null ? Face.word("fastest") : Countries.name(code));
                    taskLine(TaskStore.get(app), false);
                    sessionSummaryCard();
                }
                recentCountries(code);
            }
            String direct = TunnelService.roadNames();
            if (!direct.isEmpty()) ui.note(foot, t("phone_outside", direct)).setGravity(Gravity.CENTER);
            if (!pool && !trouble && !weak) ShieldScreen.line(app,ui,foot);
            if (!pool && app.store != null && !trouble && !search && !weak && net != NetState.Kind.UNKNOWN) networkLine(net);
            Invite.below(app,ui,foot,now);
            if (animate) ui.enterSoft(foot, 20);
            else if (!animate && on && code != null && lastShownCountry == null && countryFlagView != null && Ui.motion() && active) {
                countryFlagView.setAlpha(0f);
                countryFlagView.setScaleX(.86f);
                countryFlagView.setScaleY(.86f);
                countryFlagView.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(200).setInterpolator(Ui.EASE).start();
            }
            lastShownCountry = on ? code : null;
            if (changed && active && body.isLaidOut()) app.place(0);
            Widget.changed(app);
        }
        foot.removeCallbacks(pauseTick);
        long delay = Long.MAX_VALUE;
        if (active && pauseTimer.active(nowMs)) {
            delay = Math.min(delay, Math.min(60_000L, pauseTimer.remainingMs(nowMs) + 250L));
        }
        long previousMs = active && on ? AutoRun.previousLeft(app) : 0;
        if (previousMs > 0) delay = Math.min(delay, previousMs + 250L);
        if (active && rotateRemMs > 0L) {
            long toNextMin = ((rotateRemMs - 1L) % Rotate.MINUTE_MS) + 1L + 250L;
            delay = Math.min(delay, Math.min(60_000L, toNextMin));
        }
        if (delay < Long.MAX_VALUE) foot.postDelayed(pauseTick, delay);
        if (stepTrack != null) {
            int current = now.step == null ? 0 : now.step.ordinal();
            stepTrack.active(active);
            stepTrack.update(current, now.proving, now.done, now.total, AutoRun.view().current());
        }
        if (traffic != null && active && !watching) {
            watching = true;
            Model.watch(app,this::rates);
            rates();
        } else if (traffic != null) rates();
    }

    static boolean canSwitch(MainActivity app, boolean serverless) {
        return !serverless && (TunnelService.health.pair || Model.others(app) || Model.ownServers(app) > 1);
    }

    private boolean canSwitch() {
        return canSwitch(app, now.serverless);
    }

    private void country(String code,String name,Kind kind,String hint) {
        LinearLayout row = ui.pane(foot,0,compact ? 60 : 68,() -> app.tab(1));
        int side = ui.large() ? 36 : Parts.TILE;
        Flags.add(row,ui,code,side);
        countryFlagView = row.getChildCount() > 0 ? row.getChildAt(row.getChildCount() - 1) : null;
        LinearLayout text = Face.words(ui,row);
        TextView titleView = ui.type(text,name,ui.large() ? 18 : compact ? 18 : 20,730);
        titleView.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        if (kind != null || !hint.isEmpty()) {
            TextView detail = ui.type(text,hint,compact ? 15 : 16,400);
            if (kind != null) detail.setText(Ui.tidy(kind.before(ui.dark,hint)));
            detail.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            detail.setTextColor(ui.ink());
            detail.setPadding(0,ui.dp(4),0,0);
        }
        ui.arrow(row);
        row.setContentDescription(Lang.join(name,kind == null ? hint : kind.before(ui.dark,hint).toString()));
        row.setTooltipText(t("home_change"));
    }

    private void connected(String code,boolean weak) {
        String name = now.service == AutoWay.Way.TOR ? t("help_tor") : code != null ? Countries.name(code) : now.serverless ? t("without_server") :
            now.server != null ? Lang.quoted(Flag.plain(now.server)) : now.others ? t("home_free") : Face.word("country");
        // Tor, WARP and a page without a server belong to nobody of whom the person has to know.
        Kind kind = weak || now.serverless || now.service != null || now.server == null && !now.others && !TunnelService.health.pair ? null : TunnelService.health.sealed ? Kind.SEALED : TunnelService.health.pair ? Kind.TWO : now.others ? Kind.FREE : Kind.OWN;
        // Beside the longer sign there is no place for the speed, which stands in the traffic card.
        if (weak || !ShieldScreen.route(app,ui,foot)) country(code,name,kind,weak ? t("home_weak_more") : unproven() ? t("home_unproven") : kind == Kind.FREE ? "" : Countries.Speed.of(now.ms).word());
        if (weak) {
            steps(12);
            return;
        }
        taskLine(TaskStore.get(app), true);
        // The answer to something that the person has just done. Further down nobody would find it.
        boolean answer = now.reason == Trouble.Reason.AVOIDED || now.reason == Trouble.Reason.PREVIOUS_SILENT;
        if (answer) reason();
        if (now.others) new Parts(this,false).risk(foot,t("way_risk"));
        if (!now.services.isEmpty()) services(); // these two only for whoever has chosen services or sites
        must();
        exit(code);
        quickActions();             // before the traffic card: on a usual phone its lower edge lay under the bar with the tabs
        graphs();
        if (shared() != null && !LocalPage.hotspot()) actionChip(foot, "tv", shared(), () -> app.open(new ShareVpnScreen())); // the card below has the same button
        if (LocalPage.hotspot()) {
            Parts p = new Parts(this, false);
            LinearLayout card = p.card(foot);
            p.hint(card, "wifi", t("home_hotspot"), Parts.AMBER);
            p.second(card, t("beside_title"), () -> app.open(new ShareVpnScreen()));
        }
        if (!offered.isEmpty()) letPast(offered);
        rotateLine();
        recentCountries(code);
        if (now.reason != null && !answer) reason();
        String notice = Safety.notice();
        if (notice != null) Face.action(ui,ui.pane(foot,12,58,() -> app.open(new SafetyScreen())),"lock",notice,true);
    }

    /** Why a wish was in vain, while the connection goes on. */
    private void reason() {
        ui.note(foot,Model.why(app,now.reason)).setTextColor(ui.warn());
        for (Trouble.Help help : now.help)
            ui.button(foot,help.text(),Ui.SECONDARY,() -> Model.take(app,help));
    }

    /** The words of the button that gives this VPN to a television, or null where there is nothing to give. A television has no use for it. */
    private String shared() {
        if (now.state != Model.State.CONNECTED || !TunnelService.canShare() || Remote.tv(app)) return null;
        Beside.Snapshot snap = TunnelService.beside();
        return t(!snap.asking.isEmpty() ? "beside_short_ask" : snap.phase == Beside.Phase.OFF ? "home_share" : "home_share_on");
    }

    /** Banks and accounts of sellers go past this server and see the phone. With "Only blocked ones" the page says that about all sites. */
    private boolean spared() { return now.others && Model.everything(app) && !PassingStore.sites(app, app.state()).isEmpty(); }

    /** A single question about what a VPN breaks. After any answer it never comes back, and the page of the apps keeps the switches. */
    private void letPast(java.util.List<Passing.Who> parts) {
        Parts p = new Parts(this, false);
        LinearLayout card = p.card(foot);
        Ui.heading(p.words(card, t("past_offer"), ui.large() || compact ? 17 : 18, 650, ui.text()));
        StringBuilder names = new StringBuilder();
        for (Passing.Who who : parts) names.append("• ").append(Passing.title(who)).append('\n');
        p.note(card, names.toString().trim());
        p.note(card, t("past_offer_more"));
        p.second(card, t("past_allow"), () -> answer(parts, Passing.Answer.YES));
        p.quiet(card, t("past_keep"), () -> answer(parts, Passing.Answer.NO));
    }

    private void answer(java.util.List<Passing.Who> parts, Passing.Answer answer) {
        if (app.starting()) return; // the page is drawn anew in a moment, and the card is still there
        for (Passing.Who who : parts) PassingStore.answer(app, app.state(), who, answer);
        PassingStore.changed(app);
    }

    private void pausedFoot(String code) {
        Button resume = ui.button(foot, t("quick_resume_now"), Ui.PRIMARY, () -> {
            PauseAlarm.cancel(app);
            press(app);
        });
        resume.setLayoutParams(Ui.wide(0));
        country(code, Face.word("country"), Shield.level(app) == Shield.Level.SEALED ? Kind.SEALED : Shield.level(app) == Shield.Level.TWO ? Kind.TWO : null,
            code == null ? Face.word("fastest") : Countries.name(code));
        taskLine(TaskStore.get(app), false);
        if (foot.getChildCount() > 1) {
            LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) foot.getChildAt(1).getLayoutParams();
            lp.topMargin = ui.dp(12);
        }
    }

    private void quickActions() {
        boolean switcher = canSwitch();
        boolean canPause = PauseTimer.canPause(TunnelService.active >= 0, TunnelService.openSession(), TunnelService.lockdown());
        if (switcher && canPause) {
            LinearLayout bar = ui.horizontal(foot, 8);
            if (ui.large()) bar.setOrientation(LinearLayout.VERTICAL);
            LinearLayout other = actionChip(bar, "swap", Face.word("other"), this::switchServer);
            LinearLayout pause = actionChip(bar, "clock", t("quick_pause"), () -> PauseSheet.show(app));
            if (ui.large()) {
                other.setLayoutParams(Ui.wide(0));
                pause.setLayoutParams(Ui.wide(ui.dp(8)));
            } else {
                LinearLayout.LayoutParams left = Ui.share();
                left.setMarginEnd(ui.dp(4));
                other.setLayoutParams(left);
                LinearLayout.LayoutParams right = Ui.share();
                right.setMarginStart(ui.dp(4));
                pause.setLayoutParams(right);
            }
        } else if (switcher) {
            otherServer();
        } else if (canPause) {
            actionChip(foot, "clock", t("quick_pause"), () -> PauseSheet.show(app));
        }
        if (AutoRun.previousLeft(app) > 0) actionChip(foot, "back", t("daily_back"), () -> AutoRun.goBack(app)).setTooltipText(t("daily_back_hint"));
        PauseTimer timer = PauseAlarm.current(app);
        if (timer.autoOff(System.currentTimeMillis())) {
            String text = PauseTimer.autoOffLabel(QuickStore.formatClock(app, timer.untilMs));
            TextView note = ui.type(foot, text, 14, 500);
            note.setTextColor(ui.ink());
            note.setGravity(Gravity.CENTER);
            note.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            lp.gravity = Gravity.CENTER_HORIZONTAL;
            lp.topMargin = ui.dp(4);
            note.setLayoutParams(lp);
            note.setContentDescription(Lang.join(text, t("quick_off_cancel")));
            ui.touch(note, () -> {
                PauseAlarm.cancel(app);
                refresh();
            });
        }
    }

    private LinearLayout actionChip(LinearLayout parent, String iconName, String text, Runnable action) {
        LinearLayout row = ui.pane(parent, parent == foot ? 12 : 0, 50, action);
        row.setGravity(Gravity.CENTER);
        row.setPadding(ui.dp(12), ui.dp(12), ui.dp(12), ui.dp(12));
        android.graphics.drawable.Drawable icon = ui.line(iconName);
        icon.setTint(ui.ink());
        icon.setAutoMirrored(iconName.equals("back")); // back is to the right where a line begins there
        ImageView view = new ImageView(app);
        view.setImageDrawable(icon);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(view, new LinearLayout.LayoutParams(ui.dp(18), ui.dp(18)));
        TextView label = ui.type(row, text, compact ? 15 : 16, 650);
        label.setTextColor(ui.text());
        label.setSingleLine(!ui.large());
        label.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMarginStart(ui.dp(7));
        label.setLayoutParams(lp);
        row.setContentDescription(text);
        row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        return row;
    }

    static void switchServer(MainActivity app) {
        if (TunnelService.health.pair) AutoRun.otherPair(app);
        else {
            String chosen = Model.country(app);
            if (chosen != null) Model.hunt(app, chosen, null, true);
            else AutoRun.hunt(app, null, null, true);
        }
    }

    private void switchServer() {
        switchServer(app);
    }

    private void recentCountries(String currentCode) {
        java.util.List<String> recent = QuickStore.visibleRecent(app, currentCode);
        if (recent.isEmpty()) return;
        LinearLayout row = ui.horizontal(foot, low ? 4 : 6);
        row.setGravity(Gravity.CENTER);
        int flagDp = low ? 34 : 38;
        for (int i = 0; i < recent.size(); i++) {
            String countryCode = recent.get(i);
            String countryName = Countries.name(countryCode);
            LinearLayout chip = new LinearLayout(app);
            chip.setGravity(Gravity.CENTER);
            Flags.add(chip, ui, countryCode, flagDp);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ui.dp(48), ui.dp(48));
            if (i > 0) lp.setMarginStart(ui.dp(8));
            row.addView(chip, lp);
            ui.touch(chip, () -> {
                PauseAlarm.clearPauseIfPaused(app);
                Model.hunt(app, countryCode, null, false);
            });
            chip.setOnLongClickListener(v -> {
                Ui.haptic(v, true);
                app.confirm(t("quick_recent_hide_ask"), t("quick_remove"), () -> {
                    QuickStore.hideRecent(app);
                    refresh();
                });
                return true;
            });
            chip.setContentDescription(t("quick_recent_connect", countryName));
            chip.setTooltipText(countryName);
            chip.setAccessibilityDelegate(new View.AccessibilityDelegate() {
                @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                    super.onInitializeAccessibilityNodeInfo(host, info);
                    info.setClassName(Button.class.getName());
                    info.addAction(new android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction(
                        android.view.accessibility.AccessibilityNodeInfo.ACTION_LONG_CLICK, t("quick_remove")));
                }
            });
        }
    }

    private void otherServer() {
        actionChip(foot, "swap", Face.word("other"), this::switchServer);
    }

    private void rotateLine() {
        int minutes = TunnelService.rotateMinutesLeft();
        if (minutes <= 0) return;
        String text = Rotate.homeLabel(minutes);
        TextView note = ui.type(foot, text, 14, 500);
        note.setTextColor(ui.ink());
        note.setGravity(Gravity.CENTER);
        note.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.gravity = Gravity.CENTER_HORIZONTAL;
        lp.topMargin = ui.dp(4);
        note.setLayoutParams(lp);
        note.setContentDescription(Lang.join(text + ".", t("rotate_title")));
        note.setTooltipText(t("rotate_title"));
        note.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
        ui.touch(note, () -> app.open(new RotateScreen()));
        Ui.hug(note);
    }

    private void taskLine(Task.Kind task, boolean connected) {
        String label = task == Task.Kind.ANY ? t("task_home_any") : t(task.connectedKey());
        int color = task == Task.Kind.ANY ? ui.ink() : ui.emerald();
        TextView line = ui.type(foot, label, compact ? 14 : 15, 550);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setTextColor(color);
        line.setPaddingRelative(ui.dp(13), ui.dp(low ? 5 : 7), ui.dp(11), ui.dp(low ? 5 : 7));
        // A small glass button: a plain line of text looked like a caption, and nobody presses a caption.
        boolean chosen = task != Task.Kind.ANY;
        line.setBackground(ui.box(ui.dark ? (chosen ? 0x2E1FE0A0 : 0x1A9FE8D2) : (chosen ? 0xFFE4F4ED : 0xF2FFFFFF),
            ui.dark ? (chosen ? 0x8036F1B0 : 0x3D9FE8D2) : (chosen ? 0x8008805A : 0x2E0C2C2A), 20));
        line.setCompoundDrawablePadding(ui.dp(7));
        android.graphics.drawable.Drawable sign = ui.line(task.icon());
        sign.setTint(color);
        sign.setBounds(0, 0, ui.dp(18), ui.dp(18));
        android.graphics.drawable.Drawable open = ui.line("next");
        open.setTint(color);
        open.setAlpha(170);
        open.setAutoMirrored(true);
        open.setBounds(0, 0, ui.dp(14), ui.dp(14));
        line.setCompoundDrawablesRelative(sign, null, open, null);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2, -2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(low ? 4 : 10);
        line.setLayoutParams(middle);
        ui.touch(line, () -> app.open(new TaskScreen()));
        line.setContentDescription(Lang.join(t("task_title") + ":", label));
        line.setTooltipText(t("task_title"));
        Ui.hug(line);
        if (connected && AutoRun.taskMissed(app)) {
            TextView fallback = ui.type(foot, t("task_fallback"), compact ? 13 : 14, 500);
            fallback.setTextColor(ui.warn());
            fallback.setGravity(Gravity.CENTER);
            fallback.setPadding(ui.dp(10), ui.dp(2), ui.dp(10), ui.dp(2));
            fallback.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            LinearLayout.LayoutParams fp = new LinearLayout.LayoutParams(-2, -2);
            fp.gravity = Gravity.CENTER_HORIZONTAL;
            fallback.setLayoutParams(fp);
        }
    }

    /** One quiet line below the country card when the app already knows this network. */
    private void networkLine(NetState.Kind net) {
        String words = NetState.homeLine(net);
        if (words.isEmpty()) return;
        boolean amber = net == NetState.Kind.APPROVED_ONLY;
        int color = amber ? ui.warn() : ui.ink();
        int before = foot.getChildCount();
        TextView line = ui.type(foot,words,compact ? 15 : 16,500);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setTextColor(color);
        line.setPadding(ui.dp(8),ui.dp(4),ui.dp(8),ui.dp(4));
        line.setCompoundDrawablePadding(ui.dp(8));
        android.graphics.drawable.Drawable sign = ui.line(amber ? "warned" : "wifi");
        sign.setTint(color);
        sign.setBounds(0,0,ui.dp(20),ui.dp(20));
        line.setCompoundDrawablesRelative(sign,null,null,null);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(low ? 4 : 8);
        line.setLayoutParams(middle);
        ui.touch(line,() -> app.open(new ClosedNetScreen()));
        line.setContentDescription(Lang.join(words + ".",t("closed_title")));
        line.setTooltipText(t("closed_title"));
        line.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
        Ui.hug(line);
        foot.removeView(line);
        // Directly below the country card, and below ShieldScreen.line() when that line is present.
        int at = Math.min(before,1);
        if (before > 1 && foot.getChildAt(1) instanceof TextView) at = 2;
        foot.addView(line,at);
    }

    /** A stranger's server has had time to show where it stands, and has not. */
    private boolean unproven() {
        return now.others && now.country == null && now.since > 0 && android.os.SystemClock.elapsedRealtime() - now.since > 8_000;
    }

    /** One-shot in-memory card shown after the person turns the VPN off during this app session. */
    private void sessionSummaryCard() {
        SessionSummary.Summary summary = Model.lastSummary();
        if (summary == null) return;
        LinearLayout card = ui.card(foot);
        card.setPadding(ui.dp(14), ui.dp(10), ui.dp(8), ui.dp(12));
        Runnable dismiss = () -> {
            Model.dismissSummary();
            refresh();
        };
        ui.touch(card, dismiss);
        card.setFocusable(false); // for a finger. The arrows would stop at the card and never reach the two buttons in it
        LinearLayout top = ui.horizontal(card, 0);
        if (summary.country != null) Flags.add(top, ui, summary.country, 28);
        else top.addView(ui.image("globe", 24, ui.emerald()), new LinearLayout.LayoutParams(ui.dp(28), ui.dp(28)));
        TextView words = ui.type(top, SessionSummary.text(summary), compact ? 15 : 16, 550);
        words.setTextColor(ui.text());
        words.setLineSpacing(0f, 1.15f);
        LinearLayout.LayoutParams wp = Ui.share();
        wp.setMarginStart(ui.dp(10));
        words.setLayoutParams(wp);
        ImageView close = new ImageView(app);
        android.graphics.drawable.Drawable cross = ui.line("close");
        cross.setTint(ui.muted());
        close.setImageDrawable(cross);
        close.setScaleType(ImageView.ScaleType.CENTER);
        close.setContentDescription(t("close"));
        close.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        ui.touch(close, dismiss);
        top.addView(close, new LinearLayout.LayoutParams(ui.dp(48), ui.dp(48)));
        Button again = ui.button(card, SessionSummary.actionText(summary), Ui.TONAL, () -> {
            Model.dismissSummary();
            if (summary.country != null) Model.hunt(app, summary.country, null, false);
            else press(app);
        });
        LinearLayout.LayoutParams bp = Ui.wide(ui.dp(10));
        bp.setMarginEnd(ui.dp(6));
        again.setLayoutParams(bp);
    }

    /** The AI services that the person has chosen, each with its own sign and state badge. */
    private void services() {
        boolean asking = Model.askingServices();
        java.util.List<String> names = new java.util.ArrayList<>();
        Services.Row wrong = null;
        boolean missing = false;
        for (Services.Row row : now.services) {
            names.add(row.name);
            if (row.answer == null) missing = true;
            else if (wrong == null && row.answer != Services.Answer.WORKS) wrong = row;
        }
        if (missing && !asking) return; // nobody has asked through this server yet
        LinearLayout box = ui.column(foot);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setMinimumHeight(ui.dp(48));
        box.setPadding(ui.dp(8), ui.dp(6), ui.dp(8), ui.dp(2));
        ui.touch(box, () -> app.open(new ServicesScreen()));

        Parts.Flow strip = new Parts(this, false).chips(box);
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2, -2);
        sp.gravity = Gravity.CENTER_HORIZONTAL;
        strip.setLayoutParams(sp);
        for (Services.Row row : now.services) {
            ServiceFace.Badge badge = ServiceFace.badge(row.answer, asking);
            ServiceBadgeView icon = new ServiceBadgeView(ui, ServiceFace.Sign.of(row.id), badge, true);
            strip.addView(icon, new android.view.ViewGroup.LayoutParams(ui.dp(24), ui.dp(24)));
        }

        String label = missing ? t("polish_checking")
            : wrong == null ? String.join(" \u00B7 ", names)
            : wrong.name + ": " + wrong.answer.text();
        TextView line = ui.type(box, label, compact ? 14 : 15, 500);
        line.setGravity(Gravity.CENTER);
        line.setTextColor(missing ? ui.muted() : wrong == null ? ui.good() : ui.warn());
        line.setPadding(0, ui.dp(4), 0, 0);
        if (missing) box.setContentDescription(Lang.join(t("polish_checking") + ":", String.join(", ", names)));
        else if (wrong == null) box.setContentDescription(Lang.join(t("ai_ready") + ":", String.join(", ", names)));
        else box.setContentDescription(label);
    }

    private void graphs() {
        traffic = new Traffic(ui, () -> app.open(new ConnectionScreen()));
        foot.addView(traffic, Ui.wide(ui.dp(8)));
    }

    /** Where sites see the person, or that they see the phone itself. */
    private void exit(String code) {
        boolean all = Model.everything(app) && Model.apart(app)==0 && TunnelService.apart()==0 && !now.serverless;
        boolean hidden = now.hidden && all;
        boolean partly = now.hidden && !all && Model.everything(app); // only because some apps were left out
        boolean but = Model.past(app) || spared(); // the person has sent some sites past the server
        String who = now.service == AutoWay.Way.WARP && all ? t("warp_address") : hidden ? code == null ? t(but ? "address_hidden_but" : "address_hidden")
                : but ? t("exit_but",Countries.name(code)) : Face.word("exit",Countries.name(code))
            : all && now.exit == null ? Face.word("unknown")
            // Nobody could compare it with the address of the phone, so nothing calls that one hidden.
            : all && now.exit.hidden == null ? t("home_sees",Lang.join(now.exit.country == null ? "" : Countries.name(now.exit.country) + ",",Lang.quoted(now.exit.address))) : t(partly ? "home_partly" : "address_visible");
        TextView line = ui.type(foot,who,compact ? 15 : 16,500);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(8);
        line.setLayoutParams(middle);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setCompoundDrawablePadding(ui.dp(8));
        line.setCompoundDrawablesRelative(ui.icon(hidden ? "shield" : "globe",24,hidden ? ui.emerald() : ui.ink()),null,null,null);
        line.setTooltipText(now.serverless ? t("bypass_hint") : Lang.join(Face.word(Model.everything(app) ? "route_all" : "route_blocked"),
            now.server == null ? "" : t("route_server",Lang.quoted(now.server))));
        if (partly) ui.touch(line,() -> app.open(new AppsScreen()));
        Ui.hug(line);
    }

    /** The sites that have to open: this server was asked before it was taken. */
    private void must() {
        java.util.List<String> sites = Model.mustOpen(app);
        String words = Must.text(sites, ServiceDesk.answers(app));
        if (words == null) return;
        boolean closed = Must.closed(sites, ServiceDesk.answers(app));
        ServiceFace.Sign sign = sites.isEmpty() ? null : ServiceFace.Sign.of(sites.get(0));
        if (sign != null && sign.id != null) {
            LinearLayout row = ui.horizontal(foot, 8);
            row.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-2, -2);
            rp.gravity = Gravity.CENTER_HORIZONTAL;
            rp.topMargin = ui.dp(8);
            row.setLayoutParams(rp);
            ServiceBadgeView icon = new ServiceBadgeView(ui, sign, closed ? ServiceFace.Badge.SLOW : ServiceFace.Badge.OPENED, true);
            row.addView(icon, new LinearLayout.LayoutParams(ui.dp(22), ui.dp(22)));
            TextView line = ui.type(row, words, compact ? 15 : 16, 500);
            line.setTextColor(closed ? ui.warn() : ui.text());
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(-2, -2);
            tp.setMarginStart(ui.dp(8));
            line.setLayoutParams(tp);
            Ui.hug(line);
        } else {
            fact("complete", words, closed);
        }
    }

    /** One measured line with a sign. */
    private void fact(String icon,String words,boolean warn) {
        TextView line = ui.type(foot,words,compact ? 15 : 16,500);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(8);
        line.setLayoutParams(middle);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setCompoundDrawablePadding(ui.dp(8));
        line.setCompoundDrawablesRelative(ui.icon(icon,24,warn ? ui.warn() : ui.emerald()),null,null,null);
        Ui.hug(line);
    }

    /** The usual servers were silent, and nobody has asked this person about Tor yet. The search goes on beside the question. */
    private boolean offer() {
        return now.state == Model.State.SEARCHING && Tor.here(app) && !Tor.on(app) && !Shield.doubled(app) && !AutoRun.wished()
            && AutoRun.view().mark(AutoWay.Way.PUBLIC) == AutoWay.Mark.FAILED;
    }

    private void searching() {
        steps(0);
        if (offer()) ui.button(foot,t("home_tor_offer"),Ui.SECONDARY,() -> Model.tor(app,this::refresh)).setLayoutParams(Ui.wide(ui.dp(12)));
        ui.button(foot,t("cancel"),Ui.SECONDARY,() -> Model.press(app)).setLayoutParams(Ui.wide(ui.dp(12)));
    }

    private void steps(int topDp) {
        stepTrack = new StepTrack(ui, compact);
        stepTrack.active(active);
        foot.addView(stepTrack, Ui.wide(ui.dp(topDp)));
    }

    /**
     * This app itself holds all traffic, because no server hides the address. Not true while ordinary sites go past the VPN, and
     * without a network it would be the wrong reason.
     */
    private boolean shut() {
        return now.on && !TunnelService.health.ordinary && now.reason != Trouble.Reason.NO_NETWORK && now.reason != Trouble.Reason.NO_INTERNET;
    }

    private static String services(java.util.List<Services.Row> rows) {
        StringBuilder text = new StringBuilder();
        for (Services.Row row : rows) text.append(row.id).append(row.answer);
        return text.toString();
    }

    private void halted() {
        Face.title(ui,foot,t("note_blocked"));
        ui.note(foot,Lang.join(TunnelService.blockedScope(), t("note_check_keys"))).setGravity(Gravity.CENTER);
        ui.button(foot,t("connect"),Ui.PRIMARY,app::reconnect);
        ui.button(foot,Face.word("home_own"),Ui.SECONDARY,() -> app.open(new KeysScreen()));
        ui.button(foot,t("home_turn_off"),Ui.SECONDARY,app::disconnect);
    }

    private void trouble() {
        foot.addView(Parts.picture(ui,"trouble"),new LinearLayout.LayoutParams(-1,ui.dp(landscape ? 96 : now.on ? (compact ? 104 : 128) : compact ? 112 : 140)));
        Face.title(ui,foot,Face.word("home_stopped"));
        TextView why = ui.type(foot,Model.why(app,now.reason),compact ? 16 : 17,400);
        why.setGravity(Gravity.CENTER);
        why.setTextColor(ui.ink());
        why.setPadding(ui.dp(4),ui.dp(8),ui.dp(4),ui.dp(shut() ? 4 : 12));
        why.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (shut()) {
            TextView held = ui.type(foot,t("home_closed"),compact ? 16 : 17,600);
            held.setGravity(Gravity.CENTER);
            held.setPadding(ui.dp(4),0,ui.dp(4),ui.dp(12));
        } else if (!now.on && !TunnelService.closed() && (now.reason == Trouble.Reason.NO_PAIR || now.reason == Trouble.Reason.NO_PAIR_CLOSED)) {
            // "We take no weaker way" does not mean that anything holds the traffic.
            TextView off = ui.type(foot,t("home_off_visible"),compact ? 16 : 17,600);
            off.setGravity(Gravity.CENTER);
            off.setPadding(ui.dp(4),0,ui.dp(4),ui.dp(12));
        }
        Trouble.Help bright = Trouble.bright(now.reason, now.help);
        java.util.List<Trouble.Help> answers = Trouble.answers(now.reason, now.help);
        ui.button(foot,bright.text(),Ui.PRIMARY,() -> Model.take(app,bright));
        for (Trouble.Help answer : answers) ui.button(foot,answer.text(),Ui.SECONDARY,() -> Model.take(app,answer));
        if (now.on) ui.button(foot,t("home_turn_off"),Ui.SECONDARY,app::disconnect);
        java.util.List<Trouble.Help> others = new java.util.ArrayList<>();
        for (Trouble.Help help : now.help) if (help != bright && !answers.contains(help)) others.add(help);
        if (!others.isEmpty()) {
            LinearLayout more = new Parts(this, false).details(foot, false, t("ui_other_ways"), t("ui_other_ways_hide"));
            for (Trouble.Help help : others) {
                String icon = help == Trouble.Help.OTHER_NETWORK ? "wifi" : help == Trouble.Help.FASTEST ? "bolt" :
                    help == Trouble.Help.SETTINGS || help == Trouble.Help.WARP ? "shield" : help == Trouble.Help.RESET ? "trash" : help == Trouble.Help.OWN_SERVER ? "server" : "globe";
                Face.action(ui,ui.pane(more,8,compact ? 58 : 62,() -> Model.take(app,help)),icon,help.text(),help == Trouble.Help.OWN_SERVER);
            }
            Face.action(ui,ui.pane(more,8,compact ? 58 : 62,() -> app.open(new HealthScreen())),"check",t("health_title"),false);
        }
        ui.quiet(foot,t("help_tree"),() -> app.open(HelpTreeScreen.about(app,"trouble_" + now.reason.name().toLowerCase(java.util.Locale.ROOT))));
        ui.quiet(foot,t("write_button"),() -> app.open(new WriteScreen(now.reason,"connect")));
    }
}
