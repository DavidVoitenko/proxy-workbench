// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;
import java.util.Locale;

/** The lens always occupies the same place. Only a verified connection gets the green light. */
final class HomeScreen extends Screen {
    private ConnectView lens;
    private StateText heading, detail, timer;
    private TextView address, warning;
    private LinearLayout actions;
    private boolean landscape, active;
    private long since;
    private String footer = "";
    private final Runnable tick = this::tick;

    @Override String title() { return "Workbench VPN"; }

    @Override void build() {
        if (timer != null) timer.removeCallbacks(tick);
        Configuration config = app.getResources().getConfiguration();
        landscape = config.orientation == Configuration.ORIENTATION_LANDSCAPE;
        boolean small = config.screenHeightDp < 750 || config.fontScale > 1.25f;
        active = app.top() == this;
        footer = "";
        if (!ui.dark) page.setBackground(new Waves());
        LinearLayout bar = ui.horizontal(page, landscape ? 2 : 12);
        bar.setPaddingRelative(ui.dp(22), ui.dp(4), ui.dp(10), ui.dp(4));
        bar.addView(ui.image("layers", 36, ui.emerald()), new LinearLayout.LayoutParams(ui.dp(36), ui.dp(36)));
        TextView brand = ui.heading(bar, "Workbench", 17);
        brand.setPaddingRelative(ui.dp(11), 0, 0, 0);
        brand.setLayoutParams(Ui.share());
        ui.tool(bar, "gear", t("settings"), () -> app.open(new MoreScreen()));

        LinearLayout body = ui.column(page);
        body.setLayoutParams(new LinearLayout.LayoutParams(-1, -2, 1));
        body.setGravity(Gravity.CENTER);
        if (landscape) {
            body.setOrientation(LinearLayout.HORIZONTAL);
            body.setBaselineAligned(false);
        }
        lens = new ConnectView(ui, this::press);
        int height = landscape ? Math.max(184, Math.min(316, config.screenHeightDp - 96))
            : config.fontScale > 1.4f ? 224 : small ? Math.max(226, Math.min(292, config.screenHeightDp * 39 / 100)) : 332;
        LinearLayout.LayoutParams lensPlace = new LinearLayout.LayoutParams(landscape ? 0 : -1, ui.dp(height), landscape ? 1 : 0);
        lensPlace.topMargin = landscape ? 0 : ui.dp(small ? 12 : Math.min(90, config.screenHeightDp / 19));
        body.addView(lens, lensPlace);
        LinearLayout words = ui.column(body);
        words.setGravity(Gravity.CENTER_HORIZONTAL);
        words.setPadding(ui.dp(12), 0, ui.dp(12), ui.dp(landscape ? 8 : small ? 22 : 56));
        words.setLayoutParams(new LinearLayout.LayoutParams(landscape ? 0 : -1, -2, 1));
        heading = new StateText(ui, 34, 700, ui.text(), true);
        words.addView(heading, Ui.wide(ui.dp(landscape ? 0 : 6)));
        detail = new StateText(ui, 17, 400, ui.ink(), true);
        detail.setPadding(ui.dp(11), 0, ui.dp(11), 0);
        words.addView(detail, Ui.wide(ui.dp(landscape ? 8 : 15)));
        timer = new StateText(ui, 17, 400, ui.ink(), false);
        timer.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        words.addView(timer, Ui.wide(ui.dp(7)));
        address = ui.label(words, "", 14);
        address.setGravity(Gravity.CENTER);
        address.setCompoundDrawablePadding(ui.dp(7));
        LinearLayout.LayoutParams wrap = new LinearLayout.LayoutParams(-2, -2);
        wrap.topMargin = ui.dp(landscape ? 4 : 10);
        address.setLayoutParams(wrap);
        warning = ui.note(words, "");
        warning.setTextColor(ui.warn());
        warning.setGravity(Gravity.CENTER);
        if (!landscape) words.addView(new View(app), new LinearLayout.LayoutParams(1, ui.dp(12), 1));
        actions = ui.column(words);
        actions.setGravity(Gravity.CENTER_HORIZONTAL);
        lens.active(active);
    }

    @Override void turned() { app.show(this); }

    @Override void leave() {
        super.leave();
        active = false;
        if (lens != null) lens.active(false);
        if (timer != null) timer.removeCallbacks(tick);
    }

    @Override void resumed() {
        active = true;
        lens.active(true);
    }

    private void tick() {
        timer.removeCallbacks(tick);
        if (!active || timer.getVisibility() != View.VISIBLE) return;
        long ms = Math.max(0, SystemClock.elapsedRealtime() - since);
        long seconds = ms / 1000;
        timer.show(String.format(Locale.ROOT, "%02d:%02d:%02d", seconds / 3600, seconds / 60 % 60, seconds % 60), ui.ink());
        timer.postDelayed(tick, 1000 - ms % 1000);
    }

    private void press() {
        if (AutoRun.view().running()) AutoRun.cancel(app);
        else if (!app.idle()) app.disconnect();
        else connect();
    }

    private void connect() {
        if (!app.readable()) return;
        if (!app.getSharedPreferences("screen", MainActivity.MODE_PRIVATE).contains("strangers")) {
            app.open(new FirstScreen());
            return;
        }
        app.say("", Ui.IDLE);
        AutoRun.start(app, AutoRun.strangers(app));
    }

    private void addKey() { app.open(new AddScreen()); }
    private void keys() { app.open(new KeysScreen()); }
    private void why() { app.open(new WhyScreen()); }

    private void take(Offer offer) {
        switch (offer) {
            case ADD_KEY: addKey(); break;
            case NO_KEY: app.open(new NoKeyScreen()); break;
            case USE_KEYS: case AUTOMATIC:
                if (app.save(app.state().choose(OpenNodes.Mode.AUTO, null)) && app.idle()) app.connect();
                break;
            case REFRESH: app.open(new LoadScreen(app.state().subscription, true)); break;
            case OTHER_ADDRESS: keys(); break;
            default: app.networks();
        }
    }

    private void state(int mode, String title, String text) {
        lens.show(mode, AutoRun.view());
        String action = t(AutoRun.view().running() ? "cancel" : app.idle() ? "connect" : "disconnect");
        if (!action.equals(lens.getContentDescription())) lens.setContentDescription(action);
        heading.show(title, mode == ConnectView.ON && !ui.dark ? ui.good() : ui.text());
        detail.show(text, mode == ConnectView.ON ? ui.text() : ui.ink());
        if (mode != ConnectView.ON || !TunnelService.openSession()) {
            timer.removeCallbacks(tick);
            timer.setVisibility(View.GONE);
            address.setVisibility(View.GONE);
            warning.setVisibility(View.GONE);
        }
    }

    private boolean footer(String key) {
        if (footer.equals(key)) return false;
        boolean fade = !footer.isEmpty() && actions.isLaidOut();
        footer = key;
        actions.removeAllViews();
        if (fade) ui.enter(actions, 0, false);
        return true;
    }

    private Button shortcut(String name, Runnable action) {
        Button button = ui.quiet(actions, t(name), action);
        button.setTextSize(17);
        button.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        button.setPaintFlags(button.getPaintFlags() | Paint.UNDERLINE_TEXT_FLAG);
        return button;
    }

    private void pair(String label, String icon, Runnable action) {
        Button button = ui.quiet(actions, t(label), action);
        button.setTextSize(14);
        button.setPadding(ui.dp(5), ui.dp(6), ui.dp(5), ui.dp(6));
        button.setTextColor(ui.text());
        button.setCompoundDrawablePadding(ui.dp(10));
        if (actions.getOrientation() == LinearLayout.VERTICAL) {
            button.setCompoundDrawablesRelative(ui.icon(icon, 23, ui.ink()), null, null, null);
            button.setLayoutParams(Ui.wide(0));
        } else {
            int size = ui.dp(landscape ? 40 : 60);
            GradientDrawable disc = ui.panel(false);
            disc.setShape(GradientDrawable.OVAL);
            disc.setStroke(Math.max(1, ui.dp(1)), ui.dark ? 0xFF415768 : 0xFFACD5C4);
            LayerDrawable badge = new LayerDrawable(new Drawable[]{disc, ui.icon(icon, 26, ui.ink())});
            badge.setLayerSize(1, ui.dp(26), ui.dp(26));
            badge.setLayerGravity(1, Gravity.CENTER);
            badge.setBounds(0, 0, size, size);
            button.setCompoundDrawables(null, badge, null, null);
            button.setLayoutParams(Ui.share());
        }
    }

    private void trouble(String why, String label, Runnable action) {
        state(ConnectView.TROUBLE, t("home_stopped"), why);
        if (!footer("!" + label)) return;
        actions.setOrientation(LinearLayout.VERTICAL);
        Button step = ui.button(actions, t(label), Ui.PRIMARY, action);
        step.setTextSize(17);
        step.setMinHeight(ui.dp(55));
        LinearLayout.LayoutParams place = Ui.wide(ui.dp(8));
        place.leftMargin = place.rightMargin = ui.dp(16);
        step.setLayoutParams(place);
        if (label.equals("keys_delete_all")) ui.style(step, Ui.DANGER_OUTLINED);
        else if (!label.equals("add_key")) shortcut("add_key", this::addKey);
        else shortcut("home_site", this::why);
    }

    private void searching(AutoWay search, OpenNodes nodes) {
        AutoWay.Way way = search.current();
        String line;
        if (way == AutoWay.Way.PUBLIC) {
            int total = AutoRun.total();
            line = total > 0 ? t("home_progress", AutoRun.done(), total) : t("home_public");
        } else if (way == AutoWay.Way.WITHOUT_SERVER || way == null && nodes.mode == OpenNodes.Mode.ALONE)
            line = t("home_alone");
        else line = t("home_own");
        state(ConnectView.SEARCH, t("home_connecting"), line);
        if (footer("search")) {
            actions.setOrientation(LinearLayout.VERTICAL);
            shortcut("cancel", this::press);
        }
    }

    private void connected(OpenNodes nodes, Health health) {
        boolean server = health.state == Health.State.CONNECTED;
        String name = server ? Lang.quoted(health.server) : t("without_server");
        state(ConnectView.ON, t("health_connected"), name + ", " + t("ms", health.ms));
        since = health.since;
        boolean wasHidden = timer.getVisibility() == View.GONE;
        timer.setVisibility(View.VISIBLE);
        if (wasHidden && timer.isLaidOut()) ui.enter(timer, 0, false);
        tick();
        boolean hidden = server && nodes.everything && nodes.outside.isEmpty() && !health.ordinary;
        address.setVisibility(View.VISIBLE);
        if (wasHidden && address.isLaidOut()) ui.enter(address, 0, false);
        Ui.put(address, t(hidden ? "address_hidden" : "address_visible"));
        address.setTooltipText(server ? t(nodes.everything ? "route_all" : "route_blocked") : t("bypass_hint"));
        address.setCompoundDrawablesRelative(ui.icon(hidden ? "shield" : "globe", 22, hidden ? ui.emerald() : ui.ink()), null, null, null);
        warning.setVisibility(health.stranger || health.cut ? View.VISIBLE : View.GONE);
        if (health.stranger || health.cut) Ui.put(warning, t(health.stranger ? "way_risk" : "health_cut"));
        if (footer("on")) {
            boolean large = app.getResources().getConfiguration().fontScale > 1.4f;
            actions.setOrientation(large ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
            actions.setGravity(Gravity.TOP | Gravity.CENTER_HORIZONTAL);
            actions.setBaselineAligned(false);
            pair("home_site", "site", this::why);
            pair("home_change", "swap", this::keys);
        }
    }

    private void off(OpenNodes nodes) {
        state(ConnectView.OFF, t("health_off"), t("home_no_keys"));
        if (nodes.nodes.isEmpty()) {
            if (footer("empty")) {
                actions.setOrientation(LinearLayout.VERTICAL);
                shortcut("home_key", this::addKey);
            }
        } else {
            int index = nodes.index();
            String name = index < 0 ? t("best_auto") : Lang.quoted(nodes.nodes.get(index).name);
            if (!footer("server:" + name)) return;
            actions.setOrientation(LinearLayout.VERTICAL);
            Button chip = ui.quiet(actions, name, this::keys);
            chip.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
            chip.setTextSize(14);
            if (index >= 0) chip.setContentDescription(t("route_server", name));
            chip.setCompoundDrawablesRelative(ui.icon(index < 0 ? "auto" : "globe", 20, ui.emerald()),
                null, ui.icon("next", 16, ui.muted()), null);
            chip.setCompoundDrawablePadding(ui.dp(9));
            chip.setBackground(ui.box(ui.surface(), ui.border(), 26));
        }
    }

    @Override void refresh() {
        if (lens == null) return;
        OpenNodes nodes = app.state();
        AutoWay search = AutoRun.view();
        Health health = TunnelService.health;
        if (search.running() || app.starting()) {
            searching(search, nodes);
        } else if (TunnelService.active >= 0 && !TunnelService.openSession()) {
            int tone = PoolScreen.tone();
            state(tone == Ui.GOOD ? ConnectView.ON : tone == Ui.BAD ? ConnectView.TROUBLE : ConnectView.SEARCH,
                t("pool_title"), TunnelService.status());
            if (footer("pool")) {
                actions.setOrientation(LinearLayout.VERTICAL);
                shortcut("pool_open", () -> app.open(new PoolScreen()));
            }
        } else if (TunnelService.active >= 0) {
            if (health.good()) connected(nodes, health);
            else if (health.busy() || health.state == Health.State.OFF) searching(search, nodes);
            else {
                List<Offer> offers = Offer.running(nodes, health);
                if (offers.isEmpty()) trouble(health.title(), "home_retry", this::connect);
                else trouble(health.title(), offers.get(0).label, () -> take(offers.get(0)));
            }
        } else if (app.store == null) {
            trouble(t("keys_unreadable"), "keys_delete_all", () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> KeysScreen.clear(app)));
        } else if (!app.failure.isEmpty()) {
            if (app.locked) trouble(app.failure, "scan_settings", app::vpnSettings);
            else trouble(app.failure, "home_retry", this::connect);
        } else if (search.failed()) {
            String reason = search.reason();
            Health.State cause;
            try { cause = Health.State.valueOf(reason.toUpperCase(Locale.ROOT)); }
            catch (IllegalArgumentException other) { cause = Health.State.OFF; }
            if (cause == Health.State.NO_NETWORK || cause == Health.State.NO_INTERNET)
                trouble(t("health_" + reason), "give_hotspot", app::networks);
            else if (cause == Health.State.ALLOWED_ONLY || cause == Health.State.NO_KEY || cause == Health.State.BYPASS_FAILS)
                trouble(t("health_" + reason), "add_key", this::addKey);
            else trouble(reason.equals("unclear") ? t("health_unclear") : Problem.text(reason), "home_retry", this::connect);
        } else if (TunnelService.broke()) trouble(TunnelService.status(), "home_retry", this::connect);
        else off(nodes);
    }

    /** The paper theme ends in two translucent tides. They do not run an animation. */
    private static final class Waves extends Drawable {
        private final Path front = new Path(), back = new Path();
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        @Override protected void onBoundsChange(Rect r) {
            float w = r.width(), h = r.height();
            back.rewind();
            back.moveTo(0, h * .74f);
            back.cubicTo(w * .30f, h * .71f, w * .39f, h * .91f, w * .78f, h * .77f);
            back.quadTo(w * .94f, h * .71f, w, h * .73f);
            back.lineTo(w, h); back.lineTo(0, h); back.close();
            front.rewind();
            front.moveTo(0, h * .84f);
            front.cubicTo(w * .42f, h * .72f, w * .46f, h * .94f, w * .84f, h * .81f);
            front.quadTo(w * .93f, h * .78f, w, h * .80f);
            front.lineTo(w, h); front.lineTo(0, h); front.close();
            paint.setShader(new LinearGradient(0, h * .76f, 0, h, 0x420DC783, 0x080DC783, Shader.TileMode.CLAMP));
        }

        @Override public void draw(Canvas canvas) {
            paint.setAlpha(95); canvas.drawPath(back, paint);
            paint.setAlpha(160); canvas.drawPath(front, paint);
        }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter colorFilter) { }
    }
}
