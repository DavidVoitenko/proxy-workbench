// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.os.SystemClock;
import android.text.format.DateUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.AddressCheck;
import org.proxyworkbench.vpn.check.Checkup;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.SpeedTest;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.ResultCard;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Gauge;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.StepMark;
import org.proxyworkbench.vpn.ui.Ui;

/** One press, three answers: how fast, how sites see the address, and whether anything goes past the VPN. */
final class ConnectionScreen extends Screen {
    private Gauge gauge;
    private TextView numbers;
    private final Card[] cards = new Card[3];
    private final Runnable onChanged = this::refresh;
    private long began;         // the clock of the last start
    private Object drawn;       // what the page shows, so that a step of the speed moves only the scale

    /** The glass of one question. It keeps its place, and only its words and colours change. */
    private final class Card {
        final TextView word, advice;
        final LinearLayout row;
        final StepMark wheel;
        private final Parts p;
        private final String icon;
        private android.widget.ImageView tile;

        Card(Parts p, String icon, String title) {
            this.p = p;
            this.icon = icon;
            row = p.tall(p.bare(page, null));
            row.setMinimumHeight(p.dp(72));
            LinearLayout text = new LinearLayout(app);
            text.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams place = Ui.share();
            place.setMarginStart(p.dp(12));
            TextView name = p.words(text, title, 15, 500, ui.muted());
            Ui.heading(name);
            word = p.words(text, "", p.narrow() ? 18 : 20, 700, ui.text());
            word.setFontFeatureSettings("tnum");
            word.setPadding(0, p.dp(4), 0, 0);
            word.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            advice = p.words(text, "", 15, 400, ui.ink());
            advice.setPadding(0, p.dp(4), 0, 0);
            advice.setLineSpacing(0, 1.15f);
            row.addView(text, place);
            wheel = new StepMark(ui, 0);
            wheel.active(true);
            LinearLayout.LayoutParams wp = new LinearLayout.LayoutParams(p.dp(24), p.dp(24));
            wp.setMarginStart(p.dp(12));
            row.addView(wheel, wp);
        }

        private boolean wasRunning;

        void show(String said, String more, int tone, boolean runs) {
            Ui.put(word, said);
            Ui.put(advice, more);
            advice.setVisibility(more.isEmpty() ? View.GONE : View.VISIBLE);
            word.setTextColor(tone == Ui.IDLE ? runs ? ui.text() : ui.muted() : ui.tone(tone));
            wheel.setVisibility(runs ? View.VISIBLE : View.GONE);
            boolean completed = wasRunning && !runs && tone != Ui.IDLE;
            wasRunning = runs;
            if (tile != null) row.removeView(tile);
            // The tick on the shield is an answer, so nothing but a good one has it.
            String sign = !icon.equals("shield") || tone == Ui.GOOD ? icon : tone == Ui.BAD || tone == Ui.WAIT ? "warned" : "guard";
            tile = p.tile(row, sign, tone == Ui.BAD ? Parts.RED : tone == Ui.WAIT ? Parts.AMBER : tone == Ui.GOOD || runs ? Parts.GREEN : Parts.AZURE, p.large() ? 36 : Parts.TILE);
            row.removeView(tile);
            row.addView(tile, 0);
            if (completed && Ui.motion()) {
                tile.setScaleX(.85f);
                tile.setScaleY(.85f);
                tile.animate().scaleX(1f).scaleY(1f).setDuration(200).setInterpolator(Ui.EASE); // starts on next frame
            }
        }
    }

    @Override public String title() { return t("check_title"); }

    @Override public void build() {
        drawn = null;
        Checkup.changed = onChanged;
        Parts p = new Parts(this);
        p.head(title(), false, true);
        Checkup.Result result = Checkup.result(app);
        boolean on = Checkup.possible(), runs = Checkup.stage() != null;
        if (!on && result == null) {
            p.lead(page, t("check_first"), false);
            LinearLayout preview = p.group(page);
            previewRow(p, preview, "gauge", Parts.GREEN, t("check_speed"));
            previewRow(p, preview, "globe", Parts.AZURE, t("check_clean"));
            previewRow(p, preview, "shield", Parts.GREEN, t("check_leaks"));
            connecting(p);
            return;
        }
        int high = app.getResources().getConfiguration().screenHeightDp;
        gauge = new Gauge(ui, high < 700 ? 156 : high < 830 ? 176 : 212);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, -2);
        place.topMargin = p.dp(4);
        page.addView(gauge, place);
        numbers = p.words(page, "", 15, 500, ui.ink());
        numbers.setGravity(Gravity.CENTER);
        numbers.setMinLines(2);
        numbers.setLineSpacing(0, 1.15f);
        numbers.setFontFeatureSettings("tnum");
        numbers.setPadding(0, p.dp(4), 0, p.dp(8));
        // Before the first check there is nothing to read, so its button stands above the empty rows and not below them.
        boolean first = on && !runs && result == null;
        if (first) {
            buttons(p, null, true);
            p.note(page, t("check_hint", SpeedTest.MEGABYTES));
        }
        cards[0] = new Card(p, "gauge", t("check_speed"));
        cards[1] = new Card(p, "globe", t("check_clean"));
        cards[2] = new Card(p, "shield", t("check_leaks"));
        Model.Now now = Model.now(app);
        String calls = on && !runs ? Calls.text(now.calls, AutoRun.callsMissed()) : null;
        if (calls != null) p.hint(page, "call", calls, now.calls < 0 || now.calls > Calls.LAG_MS ? Parts.AMBER : Parts.GREEN);
        if (on && now.cut) p.hint(page, "help", Face.word("cut"), Parts.AMBER);
        if (on && LocalPage.hotspot()) p.hint(page, "wifi", t("home_hotspot"), Parts.AMBER); // Android sends those devices past every VPN app
        Boolean checked = on && !TunnelService.alone() ? Safety.serverChecked() : null;
        if (checked != null) p.hint(page, checked ? "check" : "warned", t(checked ? "seal_id_checked" : "seal_id_unchecked"), checked ? Parts.GREEN : Parts.AMBER);
        if (runs) p.second(page, t("check_stop"), () -> {
            if (SystemClock.uptimeMillis() - began < 700) return; // the second tap of a quick finger, on the place of the button before
            Checkup.stop();
            redraw();
        });
        else if (!first) buttons(p, result, on);
        if (on && !runs) p.row(p.group(page), "globe", Parts.AZURE, t("opens_title"), t("opens_hint"), "", () -> app.open(new OpensScreen()));
        if (!runs) p.row(p.group(page), "down", Parts.GREEN, t("daily_use_title"), () -> app.open(new TrafficScreen()));
        ResultCard card = runs || result == null ? null : card(result);
        if (card != null) CardScreen.offer(p, card);
        boolean own = result != null && result.clean != null && result.clean.verdict == AddressCheck.Clean.Verdict.OWN;
        if (calls != null && now.calls < 0 && (Model.others(app) || Model.ownServers(app) > 1)) p.second(page, t("calls_find"), () -> {
            app.home("", Ui.IDLE);
            AutoRun.forCalls(app);
        });
        if (!runs && result != null && !own) { // about an own address nobody was asked
            LinearLayout more = p.details(page, false);
            String facts = "";
            if (result.clean != null) facts = result.clean.facts() + "\n";
            if (result.leaks != null && result.leaks.verdict != AddressCheck.Leaks.Verdict.OWN) facts += result.leaks.facts() + "\n";
            if (!facts.isEmpty()) p.note(more, facts.trim()).setTextIsSelectable(!ui.tv);
            p.note(more, t("check_asked"));
        }
        drawn = state();
        fill();
    }

    private void previewRow(Parts p, LinearLayout group, String icon, int tint, String label) {
        LinearLayout row = p.bare(group, null);
        p.tile(row, icon, tint, p.large() ? 36 : Parts.TILE);
        p.text(row, label, "");
    }

    /** One bright button: what helps now. */
    private void buttons(Parts p, Checkup.Result result, boolean on) {
        if (!on) {
            connecting(p);
            return;
        }
        boolean other = result != null && result.here() && result.bad();
        if (other) {
            if (HomeScreen.canSwitch(app, TunnelService.alone())) p.main(page, t("check_other"), () -> {
                app.home("", Ui.IDLE);
                HomeScreen.switchServer(app);
            });
            else p.main(page, t("health_btn_countries"), () -> app.tab(1));
        }
        if (other) p.second(page, t("again"), this::ask);
        else p.main(page, t(result == null ? "check_start" : "again"), this::ask);
    }

    /**
     * A picture of this new result, or null. Only of a server that works well and through which nothing leaks, and with its
     * country only when the check has seen that the address of the person is hidden.
     */
    private ResultCard card(Checkup.Result result) {
        SpeedTest.Level level = result.speed == null ? null : result.speed.level();
        AddressCheck.Leaks.Verdict leaks = result.leaks == null ? AddressCheck.Leaks.Verdict.UNKNOWN : result.leaks.verdict;
        AddressCheck.Clean.Verdict clean = result.clean == null ? AddressCheck.Clean.Verdict.UNKNOWN : result.clean.verdict;
        if (!ResultCard.fresh(result.at, System.currentTimeMillis()) || !result.here() || TunnelService.alone() || level == null || level == SpeedTest.Level.WEAK || clean == AddressCheck.Clean.Verdict.OWN
            || leaks == AddressCheck.Leaks.Verdict.OPEN || leaks == AddressCheck.Leaks.Verdict.OWN) return null;
        boolean hidden = leaks == AddressCheck.Leaks.Verdict.NONE;
        return ResultCard.line(result.speed.down, SpeedTest.part(result.speed.down), result.speed.delay, hidden ? result.country : null,
            clean == AddressCheck.Clean.Verdict.CLEAN || clean == AddressCheck.Clean.Verdict.QUIET, hidden, app.state().strangers.contains(TunnelService.lastKey()));
    }

    /** The big button ends what runs, so this one presses it only while nothing does. The main page shows the rest. */
    private void connecting(Parts p) {
        p.main(page, t(resting() ? "connect" : "face_home"), () -> {
            boolean rests = resting();
            app.home("", Ui.IDLE);
            if (rests) HomeScreen.press(app);
        });
    }

    private boolean resting() { return app.idle() && !AutoRun.view().running(); }

    private void ask() {
        if (!Checkup.possible()) {
            redraw();
            return;
        }
        // A leak is found by comparing what is seen through the server and past it, so this check also asks from the phone itself.
        if (app.state().hide) app.confirm(t("shows_address"), t("check_start"), this::data);
        else data();
    }

    private void data() {
        // The files come through the VPN, and the network below it counts them.
        if (ReserveKeeper.metered(app)) app.confirm(t("check_data", SpeedTest.MEGABYTES), t("check_start"), this::start);
        else start();
    }

    private void start() {
        began = SystemClock.uptimeMillis();
        Checkup.start(app);
        if (Checkup.stage() == null) return; // the page has said why
        redraw();
        app.place(0);
    }

    private Object state() {
        Checkup.Result result = Checkup.result(app);
        return java.util.Arrays.asList(Model.now(app).calls, AutoRun.callsMissed(), Checkup.stage() != null, Checkup.possible(), result == null ? 0L : result.at, result == null || result.here(), Safety.serverChecked());
    }

    @Override public void refresh() {
        Checkup.watch(app);
        if (app.top() != this) return;
        if (Checkup.broken()) {
            Checkup.seen();
            redraw();
            app.say(t("check_changed"), Ui.WAIT);
            return;
        }
        if (drawn != null && !drawn.equals(state()) || drawn == null && Checkup.possible()) redrawHere();
        else if (drawn != null) fill();
        app.keepAwake();
    }

    private void fill() {
        Checkup.Result result = Checkup.result(app);
        Checkup.Stage stage = Checkup.stage();
        SpeedTest live = Checkup.live(), speed = result == null ? null : result.speed;
        boolean measuring = stage == Checkup.Stage.SPEED;
        if (measuring) {
            boolean up = live != null && live.step.equals("up"), moves = live != null && live.now > 0;
            gauge.show(moves ? SpeedTest.part(live.now) : 0, moves ? SpeedTest.digits(live.now) : "", t("check_unit"), t(up ? "check_upload" : "check_download"));
        } else {
            boolean known = speed != null && speed.down > 0;
            gauge.show(known ? SpeedTest.part(speed.down) : 0, known ? SpeedTest.digits(speed.down) : "", t("check_unit"), known ? t("check_download") : "");
        }
        SpeedTest row = measuring ? live : speed;
        String text = "";
        if (row != null && row.up > 0) text = t("check_up", SpeedTest.text(row.up));
        if (row != null && row.delay > 0) text += (text.isEmpty() ? "" : " · ") + t("check_delay", t("ms", row.delay).replace(' ', '\u00A0'));
        if (stage == null && result != null) text += (text.isEmpty() ? "" : "\n") + when(result);
        Ui.put(numbers, text);
        numbers.setVisibility(text.isEmpty() && stage == null ? View.INVISIBLE : View.VISIBLE);

        SpeedTest.Level level = speed == null ? null : speed.level();
        card(0, stage, speed != null, level == null ? t("check_unknown") : level.word(), level == null ? t("check_speed_unknown_more") : level.advice(),
            level == null ? Ui.IDLE : level == SpeedTest.Level.SLOW || level == SpeedTest.Level.WEAK ? Ui.WAIT : Ui.GOOD);
        AddressCheck.Clean clean = result == null ? null : result.clean;
        card(1, stage, clean != null, clean == null ? "" : clean.word(), clean == null ? "" : clean.advice(), clean == null ? Ui.IDLE : tone(clean.verdict));
        AddressCheck.Leaks leaks = result == null ? null : result.leaks;
        card(2, stage, leaks != null, leaks == null ? "" : leaks.word(), leaks == null ? "" : leaks.advice(), leaks == null ? Ui.IDLE : tone(leaks.verdict));
    }

    private void card(int at, Checkup.Stage stage, boolean known, String word, String advice, int tone) {
        if (known) cards[at].show(word, advice, tone, false);
        else if (stage != null && stage.ordinal() == at) cards[at].show(t("check_running"), "", Ui.IDLE, true);
        else cards[at].show(t(stage == null ? "check_not_yet" : "check_waits"), "", Ui.IDLE, false);
    }

    private static int tone(AddressCheck.Clean.Verdict verdict) {
        switch (verdict) {
            case CLEAN: case QUIET: return Ui.GOOD;
            case SEEN: case OWN: return Ui.WAIT;
            case LISTED: return Ui.BAD;
            default: return Ui.IDLE;
        }
    }

    private static int tone(AddressCheck.Leaks.Verdict verdict) {
        switch (verdict) {
            case NONE: return Ui.GOOD;
            case PART: case OWN: return Ui.WAIT;
            case OPEN: return Ui.BAD;
            default: return Ui.IDLE;
        }
    }

    /** The time, the country, and whether it was another server than the one in use. */
    private String when(Checkup.Result result) {
        int parts = DateUtils.FORMAT_SHOW_TIME | (DateUtils.isToday(result.at) ? 0 : DateUtils.FORMAT_SHOW_DATE | DateUtils.FORMAT_NO_YEAR | DateUtils.FORMAT_ABBREV_MONTH);
        String text = t("check_when", DateUtils.formatDateTime(app, result.at, parts));
        if (result.country != null) text += " · " + Countries.name(result.country);
        return Checkup.possible() && !result.here() ? text + "\n" + t("check_other_was") : text;
    }

    @Override public boolean working() { return Checkup.stage() != null; }

    @Override public void paused() {
        if (Checkup.changed == onChanged) Checkup.changed = null;
        super.paused();
    }

    @Override public void leave() {
        Checkup.stop();
        if (Checkup.changed == onChanged) Checkup.changed = null;
        super.leave();
    }

    @Override public void closed() {
        if (Checkup.changed == onChanged) Checkup.changed = null;
        super.closed();
    }

    @Override public void resumed() {
        Checkup.changed = onChanged;
        redrawHere();
    }
}
