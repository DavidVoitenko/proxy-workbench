// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.view.Gravity;
import android.view.View;
import android.view.animation.LinearInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.PlacesScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.Kind;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Flags;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** How many servers stand between this phone and the sites, and what each choice does not protect from. */
public final class ShieldScreen extends Screen {
    private String shown;

    @Override public String title() { return t("guard_two_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        Shield.Level level = Shield.level(app);
        boolean two = level == Shield.Level.TWO;
        shown = version();
        String[] route = Shield.route();
        if ((Shield.single(app) || Shield.bare(app)) && !AutoRun.view().running()) {
            p.hint(page, "help", t(Shield.bare(app) ? "guard_bare_hint" : "guard_lowered_hint"), Parts.AMBER);
            p.second(page, t("guard_search_again"), () -> {
                Shield.again();
                Shield.renew(app);
                app.home("", Ui.IDLE);
            });
        } else if (two && !Model.everything(app)) p.hint(page, "help", t("guard_some_sites"), Parts.AMBER);
        else if (two && TunnelService.health.pair && route == null) p.hint(page, "help", t("guard_route_unknown"), Parts.AMBER);
        p.answer(page, "server", null, t("guard_one"), t("guard_one_hint"), !two, () -> choose(Shield.Level.ONE));
        p.answer(page, "double", null, t("guard_two"), t("guard_two_hint"), two, () -> choose(Shield.Level.TWO));
        if (two && TunnelService.health.pair) {
            LinearLayout card = route == null ? null : p.card(page);
            if (route != null) {
                Route view = new Route(ui, card, route);
                view.setContentDescription(words(route));
                TextView line = p.words(card, words(route), 18, 600, ui.text());
                line.setGravity(Gravity.CENTER);
                line.setPadding(0, p.dp(8), 0, 0);
            }
            p.second(route != null ? card : page, t("guard_other"), () -> {
                AutoRun.otherPair(app);
                app.home("", Ui.IDLE);
            });
        }
        if (two) servers(p);
        LinearLayout more = p.details(page, false);
        p.section(more, t("guard_limits"));
        p.note(more, t(two ? "guard_two_limits" : "guard_one_limits"));
        if (two && Model.ownServers(app) > 0) p.note(more, t("guard_two_own_limits"));
    }

    /** Whoever wants two servers may choose where each one stands. */
    private void servers(Parts p) {
        LinearLayout choice = p.group(page);
        place(p, choice, "guard_first", Shield.first(app), this::first);
        place(p, choice, "guard_second", Model.country(app), () -> app.tab(1));
        if (Model.ownServers(app) == 0) return;
        LinearLayout own = p.bare(choice, null);
        p.tile(own, "server", Parts.GREEN, p.large() ? 36 : Parts.TILE);
        boolean able = false;
        for (OpenNodes.Node node : app.state().nodes)
            able |= !app.state().strangers.contains(node.key) && !Pairs.pair(node) && Pairs.sealed(node.options, true);
        boolean later = able && Shield.ownLater(app);
        p.text(own, t(later ? "guard_own_second" : "guard_own_first"), t(!able ? "guard_own_only_first" : later ? "guard_own_second_hint" : "guard_own_first_hint"));
        if (able) p.toggle(own, later, on -> {
            Shield.ownLater(app, on);
            if (app.top() == this) page.post(this::redrawHere);
            return true;
        });
    }

    private void place(Parts p, LinearLayout list, String name, String code, Runnable action) {
        LinearLayout row = p.bare(list, action);
        p.flag(row, code, p.large() ? 36 : Parts.TILE);
        p.text(row, t(name), code == null ? t("proxies_any") : Countries.name(code));
        p.arrow(row);
    }

    /** The country of the first server. The second one has the country of the main page, and two in one country are no pair. */
    private void first() {
        String other = Model.country(app);
        Map<String, String> known = new LinkedHashMap<>();
        List<String> rest = new ArrayList<>();
        for (Countries.Country item : Model.countries(app)) {
            if (item.code.equals(other)) continue;
            if (item.checked()) known.put(item.code, item.speed().word());
            else rest.add(item.code);
        }
        app.open(new PlacesScreen(t("guard_first"), t("proxies_any"), known, rest, Shield.first(app), code -> Shield.first(app, code)));
    }

    private void choose(Shield.Level level) {
        if (level == Shield.level(app)) return;
        // One server of the person needs a second one, and that belongs to a stranger.
        if (level == Shield.Level.TWO && (Model.asked(app) || !app.idle()) && !Model.others(app) && Model.ownServers(app) < 2) {
            app.consent(t("guard_need_others"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                Shield.choose(app, level);
                redrawHere();
            });
            return;
        }
        Shield.choose(app, level);
        if (app.top() == this) redrawHere();
    }

    private String version() { return Shield.version(app) + AutoRun.view().running() + TunnelService.health.pair; }

    @Override public void refresh() {
        if (shown != null && !shown.equals(version()) && app.top() == this) page.post(() -> { if (!version().equals(shown)) redrawHere(); });
    }

    // ---- For the main page ----

    private static String words(String[] route) { return Lang.t("guard_route", Countries.name(route[0]), Countries.name(route[1])); }

    /** Only when two servers are wanted and the connection is less than that. One server is the usual case, and two in use have a card. */
    public static void line(MainActivity app, Ui ui, LinearLayout foot) {
        if (Shield.route() != null) return;
        boolean bare = Shield.bare(app), single = bare || Shield.single(app);
        if (!single && !(Shield.level(app) == Shield.Level.TWO && TunnelService.health.pair)) return;
        TextView line = ui.type(foot, Lang.t(bare ? "guard_line_bare" : single ? "guard_line_lowered" : "guard_route_unknown"), 16, 500);
        line.setTextColor(ui.warn());
        line.setGravity(Gravity.CENTER);
        line.setMinHeight(ui.dp(48));
        line.setPadding(ui.dp(14), 0, ui.dp(14), 0);
        line.setCompoundDrawablePadding(ui.dp(8));
        android.graphics.drawable.Drawable sign = ui.line("help");
        sign.setTint(ui.warn());
        sign.setBounds(0, 0, ui.dp(22), ui.dp(22));
        line.setCompoundDrawablesRelative(sign, null, null, null);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
        place.gravity = Gravity.CENTER_HORIZONTAL;
        line.setLayoutParams(place);
        ui.touch(line, () -> app.open(new ShieldScreen()));
        foot.removeView(line);
        foot.addView(line, Math.min(1, foot.getChildCount())); // directly below the country
    }

    /** The way of the connection in the place of the row with one country. False when one server carries it. */
    public static boolean route(MainActivity app, Ui ui, LinearLayout foot) {
        String[] route = Shield.route();
        if (route == null) return false;
        LinearLayout pane = ui.pane(foot, 0, 91, () -> app.open(new ShieldScreen()));
        pane.setOrientation(LinearLayout.VERTICAL);
        pane.setGravity(Gravity.CENTER);
        pane.setPadding(ui.dp(14), ui.dp(9), ui.dp(14), ui.dp(9));
        new Route(ui, pane, route);
        TextView line = ui.type(pane, words(route), ui.large() || ui.compact() ? 17 : 19, 650);
        line.setGravity(Gravity.CENTER);
        line.setPadding(0, ui.dp(3), 0, ui.dp(1));
        TextView sign = ui.type(pane, "", ui.compact() ? 15 : 16, 400);
        sign.setText(Kind.TWO.before(ui.dark, ""));
        sign.setGravity(Gravity.CENTER);
        pane.setContentDescription(Lang.join(Lang.t("guard_two_title") + ":", words(route)));
        pane.setTooltipText(Lang.t("guard_two_title"));
        return true;
    }

    /**
     * From this phone through two glass spheres to the sites. A point of light goes that way every few seconds, and stands
     * still when motion is reduced or the page is covered.
     */
    static final class Route extends FrameLayout {
        private static final int SIDE = 34, HEIGHT = 43;
        private static final long PASS_MS = 4_200;
        private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Ui ui;
        private final int glow;
        private final Shader light;
        private ValueAnimator walk;
        private float at = -1;

        Route(Ui ui, LinearLayout parent, String[] codes) {
            super(ui.activity);
            this.ui = ui;
            glow = ui.dark ? 0xFF6FFFC9 : 0xFF00A56B;
            light = new RadialGradient(0, 0, ui.dp(15), new int[]{glow, glow & 0x66FFFFFF, glow & 0x00FFFFFF}, new float[]{0, .28f, 1}, Shader.TileMode.CLAMP);
            setWillNotDraw(false);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            LinearLayout row = new LinearLayout(getContext());
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setClipChildren(false);
            addView(row, new LayoutParams(-1, -1));
            List<LinearLayout> places = new ArrayList<>();
            for (int i = 0; i < 4; i++) {
                LinearLayout place = new LinearLayout(getContext());
                place.setGravity(Gravity.CENTER);
                place.setClipChildren(false);
                row.addView(place, new LinearLayout.LayoutParams(0, -1, 1));
                places.add(place);
            }
            places.get(0).addView(icon("phone"), new LinearLayout.LayoutParams(ui.dp(26), ui.dp(26)));
            Flags.add(places.get(1), ui, codes[0], SIDE);
            Flags.add(places.get(2), ui, codes[1], SIDE);
            places.get(3).addView(icon("globe"), new LinearLayout.LayoutParams(ui.dp(26), ui.dp(26)));
            parent.addView(this, new LinearLayout.LayoutParams(-1, ui.dp(HEIGHT)));
        }

        private ImageView icon(String name) {
            ImageView view = new ImageView(getContext());
            view.setImageResource(getResources().getIdentifier("line_" + name, "drawable", getContext().getPackageName()));
            view.setColorFilter(ui.text());
            return view;
        }

        private float dp(float value) { return value * getResources().getDisplayMetrics().density; }

        private float centre(int place) { return getWidth() * (2 * place + 1) / 8f; }

        /** The way goes as the language is read, and so do the flags. */
        private void turn(Canvas c) { if (getLayoutDirection() == LAYOUT_DIRECTION_RTL) c.scale(-1, 1, getWidth() / 2f, 0); }

        @Override protected void onDraw(Canvas c) {
            c.save();
            turn(c);
            float y = getHeight() / 2f, gap = ui.dp(7), icon = ui.dp(13), sphere = ui.dp(SIDE) / 2f;
            pen.setShader(null);
            pen.setStyle(Paint.Style.STROKE);
            pen.setStrokeCap(Paint.Cap.ROUND);
            pen.setStrokeWidth(ui.dp(2));
            pen.setColor(glow & 0x00FFFFFF | 0x59000000);
            for (int i = 0; i < 3; i++) {
                float from = centre(i) + (i == 0 ? icon : sphere) + gap, to = centre(i + 1) - (i == 2 ? icon : sphere) - gap;
                if (to > from) c.drawLine(from, y, to, y, pen);
            }
            pen.setStrokeWidth(dp(1.4f));
            pen.setColor(glow & 0x00FFFFFF | 0x80000000);
            for (int i = 1; i < 3; i++) c.drawCircle(centre(i), y, sphere + ui.dp(4), pen);
            c.restore();
        }

        @Override protected void dispatchDraw(Canvas c) {
            super.dispatchDraw(c);
            if (at < 0) return;
            float from = centre(0) + ui.dp(18), to = centre(3) - ui.dp(18);
            float edge = Math.min(1, Math.min(at, 1 - at) * 9);
            c.save();
            turn(c);
            c.translate(from + (to - from) * at, getHeight() / 2f);
            pen.setStyle(Paint.Style.FILL);
            pen.setShader(light);
            pen.setAlpha(Math.round(235 * edge));
            c.drawCircle(0, 0, ui.dp(15), pen);
            pen.setShader(null);
            pen.setColor(0xFFFFFFFF);
            pen.setAlpha(Math.round(255 * edge));
            c.drawCircle(0, 0, dp(2.6f), pen);
            pen.setAlpha(255);
            c.restore();
        }

        @Override public void onVisibilityAggregated(boolean visible) {
            super.onVisibilityAggregated(visible);
            if (walk != null) walk.cancel();
            walk = null;
            at = -1;
            if (!visible || !Ui.motion()) return;
            walk = ValueAnimator.ofFloat(0, 1.5f); // a third of the time nothing moves
            walk.setDuration(PASS_MS);
            walk.setInterpolator(new LinearInterpolator());
            walk.setRepeatCount(ValueAnimator.INFINITE);
            walk.addUpdateListener(now -> {
                float value = (float) now.getAnimatedValue();
                float next = value > 1 ? -1 : value;
                if (next < 0 && at < 0) return;
                at = next;
                invalidate();
            });
            walk.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (walk != null) {
                walk.cancel();
                walk = null;
            }
            at = -1;
            super.onDetachedFromWindow();
        }
    }
}
