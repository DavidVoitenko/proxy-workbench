// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.res.Configuration;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.Locale;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.screens.settings.SafetyScreen;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Kind;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Invite;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.ConnectView;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Flags;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Scene;
import org.proxyworkbench.vpn.ui.StateText;
import org.proxyworkbench.vpn.ui.StepMark;
import org.proxyworkbench.vpn.ui.Traffic;
import org.proxyworkbench.vpn.ui.Ui;

/** A single lens stays mounted between states. The service, through Model, owns the facts. */
public final class HomeScreen extends Screen {
    private Scene night, aurora;
    private LinearLayout body, foot, pair;
    private StateText heading, timer;
    private ConnectView lens;
    private Traffic down, up;
    private Model.Now now;
    private TextView count;
    private StepMark mark;
    private boolean compact, low, active, watching, landscape;
    private LinearLayout control;
    private String content;
    private final Runnable tick = this::tick;

    @Override public String title() { return "Workbench VPN"; }

    @Override public void build() {
        stop();
        active = app.top() == this;
        compact = ui.compact() || app.getResources().getConfiguration().screenHeightDp < 730;
        low = app.getResources().getConfiguration().screenHeightDp < 700;
        now = null;
        content = null;
        FrameLayout stage = new FrameLayout(app);
        stage.setClipChildren(false);
        page.addView(stage,new LinearLayout.LayoutParams(-1,-2,1));
        night = ui.dark ? new Scene(ui,"night") : null; // by day the paper and the ribbons of the shell are the scene
        if (night != null) stage.addView(night);
        aurora = new Scene(ui,"aurora");
        stage.addView(aurora);
        LinearLayout column = ui.column(null);
        column.setGravity(Gravity.CENTER_HORIZONTAL);
        column.setClipChildren(false);
        stage.addView(column,new FrameLayout.LayoutParams(-1,-1));
        int width = app.getResources().getConfiguration().screenWidthDp;
        landscape = app.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE && width >= 568 && !ui.large();
        int pad = ui.dp(landscape ? Math.max(12,(width-940)/2) : Math.max(16,(width-500)/2));
        column.setPadding(pad,ui.top(),pad,ui.dp(12));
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
        ui.space(body,compact ? 8 : 14,.55f);
        heading = new StateText(ui,compact ? 30 : 34,800,ui.text(),true);
        body.addView(heading,Ui.wide(0));
        timer = new StateText(ui,compact ? 35 : 41,750,ui.text(),false);
        timer.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        body.addView(timer,Ui.wide(ui.dp(4)));
        lens = new ConnectView(ui,() -> press(app));
        (landscape ? control : body).addView(lens,Ui.wide(0));
        lens.active(active);
        foot = ui.column(body);
        foot.setClipChildren(false);
        ui.space(body,4,.58f);
    }

    static void press(MainActivity app) {
        if (!app.readable()) return;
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
        if (mark != null) mark.active(false);
        if (lens != null) lens.active(false);
        if (timer != null) timer.removeCallbacks(tick);
        if (aurora != null) aurora.animate().cancel();
        if (down != null) { down.stop(); up.stop(); }
        if (watching) { Model.unwatch(); watching = false; }
    }

    @Override public void resumed() {
        active = true;
        if (mark != null) mark.active(true);
        lens.active(true);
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
        if (!active || pair == null) return;
        Rate rate = Model.rate();
        pair.setVisibility(rate.known() ? View.VISIBLE : View.GONE);
        if (!rate.known()) return;
        down.sample(rate.downText(),rate.down(),rate.peak());
        up.sample(rate.upText(),rate.up(),rate.peak());
    }

    @Override public void refresh() {
        if (lens == null) return;
        Model.Now next = Model.now(app);
        boolean changed = now == null || now.state != next.state;
        boolean animate = now != null && changed && active && Ui.motion() && body.isLaidOut();
        now = next;
        boolean weak = now.state == Model.State.WEAK;
        boolean on = now.state == Model.State.CONNECTED;
        boolean search = now.state == Model.State.SEARCHING;
        boolean trouble = now.state == Model.State.FAILED || app.store == null;
        boolean pool = TunnelService.active >= 0 && !TunnelService.openSession();
        if (watching && (!on || pool)) { Model.unwatch(); watching = false; }
        if (night != null) night.setVisibility(trouble ? View.INVISIBLE : View.VISIBLE);
        if (changed) aurora.animate().cancel();
        float alpha = trouble || pool ? 0 : on ? 1 : weak ? .46f : 0;
        boolean sky = night != null && !trouble || alpha > 0;
        if (animate) {
            // By day the ribbons stay until the sky has covered them.
            if (!sky || night != null) app.sky(sky);
            aurora.animate().alpha(alpha).setDuration(on ? 700 : 220).setInterpolator(Ui.EASE).withEndAction(() -> { if (app.top() == this) app.sky(sky); }).start();
        } else if (changed || !active || !Ui.motion() || !aurora.hasTransientState()) {
            aurora.setAlpha(alpha);
            app.sky(sky);
        }
        timer.setVisibility(on && !pool && now.since > 0 ? View.VISIBLE : View.GONE);
        if (changed) {
            timer.animate().cancel();
            timer.setAlpha(1);
            timer.setTranslationY(0);
            if (on && animate) ui.enter(timer,100,false);
        }
        if (on && !pool && now.since > 0) tick();
        else timer.removeCallbacks(tick);
        if (search || trouble) {
            heading.setVisibility(View.GONE);
            heading.show("",ui.text());
        } else heading.setVisibility(View.VISIBLE);
        lens.setVisibility(trouble || pool ? View.GONE : View.VISIBLE);
        if (landscape) control.setVisibility(trouble || pool ? View.GONE : View.VISIBLE);
        NetState.Kind net = ClosedNetScreen.networkState(app);
        if (!trouble && !pool) {
            if (!search && animate && heading.getVisibility()==View.VISIBLE) ui.enter(heading,0,false);
            if (!search) heading.show(on ? t("health_connected") : weak ? Face.word("home_weak") : Face.word("off"),
                weak ? ui.warn() : ui.text());
            int idleLow = net != NetState.Kind.UNKNOWN ? 176 : 192;
            lens.show(now.state,now.fraction,landscape ? 230 : on || weak ? (low ? 150 : compact ? 176 : 219) : low ? idleLow : compact ? 244 : 284);
        }
        String code = on ? now.country : Model.country(app);
        String key = (pool ? TunnelService.status() : "") + Safety.notice() + now.state + ":" + code + ":" + now.step + now.proving + ":" + now.reason + ":" + now.help + ":" +
            (now.exit == null ? null : now.exit.address + now.exit.hidden) + ":" + Model.apart(app) + ":" + Model.past(app) + ":" + TunnelService.apart() + ":" + now.hidden + ":" + now.server + ":" + now.serverless + ":" + now.others + ":" + now.cut + ":" +
            Countries.Speed.of(now.ms) + ":" + Shield.version(app) + ":" + Calls.text(now.calls,AutoRun.callsMissed()) + ":" + Must.text(Model.mustOpen(app),ServiceDesk.answers(app)) + ":" + pool + ":" + (app.store == null) + ":" + now.on + ":" + shut() + ":" + services(now.services) + ":" + offer() + ":" + now.service + ":" + unproven() + ":" + net;
        if (!key.equals(content)) {
            content = key;
            if (mark != null) mark.active(false);
            mark = null;
            foot.removeAllViews();
            pair = null;
            down = up = null;
            count = null;
            if (pool) {
                heading.setVisibility(View.GONE);
                Face.title(ui,foot,t("pool_title"));
                ui.note(foot,TunnelService.status()).setGravity(Gravity.CENTER);
                ui.button(foot,t("pool_open"),Ui.PRIMARY,() -> app.open(new PoolScreen()));
            } else if (app.store == null) {
                Face.title(ui,foot,Face.word("home_stopped"));
                ui.note(foot,t("keys_unreadable"));
                ui.button(foot,Face.word("home_own"),Ui.SECONDARY,() -> app.open(new KeysScreen()));
            } else if (trouble) trouble();
            else if (search) searching();
            else if (on || weak) connected(code,weak);
            else {
                country(code,Face.word("country"),Shield.level(app) == Shield.Level.TWO ? Kind.TWO : null,code == null ? Face.word("fastest") : Countries.name(code));
            }
            if (!pool && !trouble && !weak) ShieldScreen.line(app,ui,foot);
            if (!pool && app.store != null && !trouble && !search && !weak && net != NetState.Kind.UNKNOWN) networkLine(net);
            Invite.below(app,ui,foot,now);
            if (animate) ui.enter(foot,0,false);
            if (changed && active && body.isLaidOut()) app.place(0);
        }
        if (count != null) {
            boolean tor = AutoRun.view().current() == AutoWay.Way.TOR;
            Ui.put(count,now.total > 0 ? tor ? t("home_tor",now.done+"%") : Face.word("progress",now.done,now.total) : "");
            boolean reserve = AutoRun.view().current() == AutoWay.Way.RESERVE;
            if (now.total>0 && !tor) count.setContentDescription(t(reserve ? "home_reserve_progress" : "home_progress",now.done,now.total));
            else count.setContentDescription(null);
        }
        if (pair != null && active && !watching) {
            watching = true;
            Model.watch(app,this::rates);
            rates();
        } else if (pair != null) rates();
    }

    private void country(String code,String name,Kind kind,String hint) {
        LinearLayout row = ui.pane(foot,0,compact ? 78 : 91,() -> app.tab(1));
        int side = ui.large() ? 38 : compact ? 48 : 58;
        Flags.add(row,ui,code,side);
        LinearLayout text = Face.words(ui,row);
        ui.type(text,name,ui.large() ? 19 : compact ? 20 : 23,730);
        if (kind != null || !hint.isEmpty()) {
            TextView detail = ui.type(text,hint,compact ? 16 : 18,400);
            if (kind != null) detail.setText(kind.before(ui.dark,hint));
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
        Kind kind = weak || now.serverless || now.service != null || now.server == null && !now.others && !TunnelService.health.pair ? null : TunnelService.health.pair ? Kind.TWO : now.others ? Kind.FREE : Kind.OWN;
        // Beside the longer sign there is no place for the speed, which stands in the graphs.
        if (weak || !ShieldScreen.route(app,ui,foot)) country(code,name,kind,weak ? t("home_weak_more") : unproven() ? t("home_unproven") : kind == Kind.FREE ? "" : Countries.Speed.of(now.ms).word());
        if (weak) {
            steps();
            return;
        }
        if (now.others) new Parts(this,false).risk(foot,t("way_risk"));
        if (!now.services.isEmpty()) services(); // these two only for whoever has chosen services or sites
        must();
        exit(code);
        graphs();
        if (now.reason != null) {
            ui.note(foot,Model.why(app,now.reason)).setTextColor(ui.warn());
            for (Trouble.Help help : now.help)
                ui.button(foot,help.text(),Ui.SECONDARY,() -> Model.take(app,help));
        }
        String notice = Safety.notice();
        if (notice != null) Face.action(ui,ui.pane(foot,13,compact ? 68 : 76,() -> app.open(new SafetyScreen())),"lock",notice,true);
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
        line.setPadding(ui.dp(10),ui.dp(low ? 4 : 6),ui.dp(10),ui.dp(low ? 4 : 6));
        line.setCompoundDrawablePadding(ui.dp(8));
        android.graphics.drawable.Drawable sign = ui.line(amber ? "warned" : "wifi");
        sign.setTint(color);
        sign.setBounds(0,0,ui.dp(20),ui.dp(20));
        line.setCompoundDrawablesRelative(sign,null,null,null);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(low ? 2 : 6);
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

    /** The AI services that the person has chosen: all of them work, or the first one that does not and why. */
    private void services() {
        java.util.List<String> names = new java.util.ArrayList<>();
        Services.Row wrong = null;
        for (Services.Row row : now.services) {
            names.add(row.name);
            if (wrong == null && row.answer != null && row.answer != Services.Answer.WORKS) wrong = row;
            if (row.answer == null) return; // nobody has asked through this server yet
        }
        // Names with a tick need no verb, which would have to agree with their number in most languages.
        TextView line = ui.type(foot,wrong == null ? String.join(" \u00B7 ",names) : wrong.name + ": " + wrong.answer.text(),compact ? 15 : 16,500);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setTextColor(wrong == null ? ui.good() : ui.warn());
        line.setPadding(ui.dp(8),ui.dp(compact ? 9 : 12),ui.dp(8),0);
        line.setCompoundDrawablePadding(ui.dp(9));
        android.graphics.drawable.Drawable sign = ui.line(wrong == null ? "check" : "spark");
        sign.setTint(wrong == null ? ui.good() : ui.warn());
        sign.setBounds(0,0,ui.dp(22),ui.dp(22));
        line.setCompoundDrawablesRelative(sign,null,null,null);
        if (wrong == null) line.setContentDescription(Lang.join(t("ai_ready") + ":",String.join(", ",names)));
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        line.setLayoutParams(middle);
        ui.touch(line,() -> app.open(new ServicesScreen()));
        line.setMinimumHeight(ui.dp(48));
    }

    private void graphs() {
        pair = ui.horizontal(foot,compact ? 10 : 13);
        pair.setClipChildren(false);
        boolean vertical = ui.large() || app.getResources().getConfiguration().fontScale>1.13f;
        if (vertical) pair.setOrientation(LinearLayout.VERTICAL);
        down = new Traffic(ui,pair,false,vertical);
        up = new Traffic(ui,pair,true,vertical);
        for (int i=0;i<pair.getChildCount();i++) { // who looks at the speed wants to know more
            View card = pair.getChildAt(i);
            int tall = card.getMinimumHeight();
            ui.touch(card,() -> app.open(new ConnectionScreen()));
            card.setMinimumHeight(tall);
            card.setForeground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(ui.dark ? 0x2234D399 : 0x18059669),
                null,ui.box(0xFFFFFFFF,0,24)));
        }
    }

    /** Where sites see the person, or that they see the phone itself. */
    private void exit(String code) {
        boolean all = Model.everything(app) && Model.apart(app)==0 && TunnelService.apart()==0 && !now.serverless;
        boolean hidden = now.hidden && all;
        boolean partly = now.hidden && !all && Model.everything(app); // only because some apps were left out
        boolean but = Model.past(app); // the person has sent some sites past the server
        String who = now.service == AutoWay.Way.WARP && all ? t("warp_address") : hidden ? code == null ? t(but ? "address_hidden_but" : "address_hidden")
                : but ? t("exit_but",Countries.name(code)) : Face.word("exit",Countries.name(code))
            : all && now.exit == null ? Face.word("unknown")
            // Nobody could compare it with the address of the phone, so nothing calls that one hidden.
            : all && now.exit.hidden == null ? t("home_sees",Lang.join(now.exit.country == null ? "" : Countries.name(now.exit.country) + ",",Lang.quoted(now.exit.address))) : t(partly ? "home_partly" : "address_visible");
        TextView line = ui.type(foot,who,compact ? 15 : 16,500);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(compact ? 11 : 16);
        line.setLayoutParams(middle);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setCompoundDrawablePadding(ui.dp(10));
        line.setCompoundDrawablesRelative(ui.icon(hidden ? "shield" : "globe",28,hidden ? ui.emerald() : ui.ink()),null,null,null);
        line.setTooltipText(now.serverless ? t("bypass_hint") : Lang.join(Face.word(Model.everything(app) ? "route_all" : "route_blocked"),
            now.server == null ? "" : t("route_server",Lang.quoted(now.server))));
        if (partly) ui.touch(line,() -> app.open(new AppsScreen()));
        Ui.hug(line);
    }

    /** The sites that have to open: this server was asked before it was taken. */
    private void must() {
        String words = Must.text(Model.mustOpen(app),ServiceDesk.answers(app));
        if (words != null) fact("complete",words,Must.closed(Model.mustOpen(app),ServiceDesk.answers(app)));
    }

    /** One measured line with a sign. */
    private void fact(String icon,String words,boolean warn) {
        TextView line = ui.type(foot,words,compact ? 15 : 16,500);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2,-2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(compact ? 8 : 12);
        line.setLayoutParams(middle);
        line.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        line.setCompoundDrawablePadding(ui.dp(10));
        line.setCompoundDrawablesRelative(ui.icon(icon,26,warn ? ui.warn() : ui.emerald()),null,null,null);
        Ui.hug(line);
    }

    /** The usual servers were silent, and nobody has asked this person about Tor yet. The search goes on beside the question. */
    private boolean offer() {
        return now.state == Model.State.SEARCHING && Tor.here(app) && !Tor.on(app) && !Shield.doubled(app) && !AutoRun.wished()
            && AutoRun.view().mark(AutoWay.Way.PUBLIC) == AutoWay.Mark.FAILED;
    }

    private void searching() {
        steps();
        if (offer()) ui.button(foot,t("home_tor_offer"),Ui.SECONDARY,() -> Model.tor(app,this::refresh)).setLayoutParams(Ui.wide(ui.dp(13)));
        ui.button(foot,t("cancel"),Ui.SECONDARY,() -> Model.press(app)).setLayoutParams(Ui.wide(ui.dp(13)));
    }

    private void steps() {
        LinearLayout card = ui.card(foot);
        card.setLayoutParams(Ui.wide(ui.dp(now.state == Model.State.WEAK ? 12 : 0)));
        card.setPadding(ui.dp(compact ? 12 : 17),ui.dp(4),ui.dp(compact ? 12 : 17),ui.dp(4));
        int current = now.step == null ? 0 : now.step.ordinal();
        for (int i=0;i<3;i++) {
            if (i>0) {
                View line = new View(app);
                line.setBackgroundColor(ui.line());
                card.addView(line,new LinearLayout.LayoutParams(-1,Math.max(1,ui.dp(1))));
            }
            LinearLayout row = ui.horizontal(card,0);
            row.setMinimumHeight(ui.dp(compact ? 50 : 56));
            row.setPadding(0,ui.dp(6),0,ui.dp(6));
            StepMark indicator = new StepMark(ui,i-current);
            if (i == current) {
                mark = indicator;
                mark.active(active);
            }
            int side = ui.dp(compact ? 24 : 28);
            row.addView(indicator,new LinearLayout.LayoutParams(side,side));
            LinearLayout text = Face.words(ui,row);
            TextView word = ui.type(text,i == current && now.proving ? t("home_proving") : Moment.Step.values()[i].text(),compact ? 16 : 17,600);
            if (i>current) word.setTextColor(ui.muted());
            if (i==current) {
                word.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
                AutoWay.Way way = AutoRun.view().current();
                if (way == AutoWay.Way.RESERVE) word.setTooltipText(t("home_reserve"));
                if (way == AutoWay.Way.PUBLIC) word.setTooltipText(t("home_public"));
                if (way == AutoWay.Way.WITHOUT_SERVER) word.setTooltipText(t("home_alone"));
            }
            if (i==1 && current == 1) {
                boolean stack = compact || ui.large();
                count = ui.type(stack ? text : row,"",15,400);
                count.setTextColor(ui.ink());
                count.setFontFeatureSettings("tnum");
                if (!stack) count.setLayoutParams(new LinearLayout.LayoutParams(-2,-2));
            }
        }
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

    private void trouble() {
        foot.addView(Parts.picture(ui,"trouble"),new LinearLayout.LayoutParams(-1,ui.dp(landscape ? 124 : now.on ? (compact ? 132 : 176) : compact ? 171 : 224)));
        Face.title(ui,foot,Face.word("home_stopped"));
        TextView why = ui.type(foot,Model.why(app,now.reason),compact ? 17 : 19,400);
        why.setGravity(Gravity.CENTER);
        why.setTextColor(ui.ink());
        why.setPadding(ui.dp(4),ui.dp(11),ui.dp(4),ui.dp(shut() ? 5 : 15));
        if (shut()) {
            TextView held = ui.type(foot,t("home_closed"),compact ? 17 : 19,600);
            held.setGravity(Gravity.CENTER);
            held.setPadding(ui.dp(4),0,ui.dp(4),ui.dp(15));
        } else if (!now.on && !TunnelService.closed() && (now.reason == Trouble.Reason.NO_PAIR || now.reason == Trouble.Reason.NO_PAIR_CLOSED)) {
            // "We take no weaker way" does not mean that anything holds the traffic.
            TextView off = ui.type(foot,t("home_off_visible"),compact ? 17 : 19,600);
            off.setGravity(Gravity.CENTER);
            off.setPadding(ui.dp(4),0,ui.dp(4),ui.dp(15));
        }
        Trouble.Help bright = Trouble.bright(now.reason);
        ui.button(foot,bright.text(),Ui.PRIMARY,() -> Model.take(app,bright));
        if (now.on) ui.button(foot,t("home_turn_off"),Ui.SECONDARY,app::disconnect);
        for (Trouble.Help help : now.help) { // in this order, without the bright one above
            if (help == bright) continue;
            String icon = help == Trouble.Help.OTHER_NETWORK ? "wifi" : help == Trouble.Help.FASTEST ? "bolt" :
                help == Trouble.Help.SETTINGS || help == Trouble.Help.WARP ? "shield" : help == Trouble.Help.RESET ? "trash" : help == Trouble.Help.OWN_SERVER ? "server" : "globe";
            Face.action(ui,ui.pane(foot,13,compact ? 68 : 79,() -> Model.take(app,help)),icon,help.text(),help == Trouble.Help.OWN_SERVER);
        }
    }
}
