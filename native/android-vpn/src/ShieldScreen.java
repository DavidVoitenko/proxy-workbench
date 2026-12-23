// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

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
import java.util.List;

/** How many servers stand between this phone and the sites, and what each choice does not protect from. */
final class ShieldScreen extends Screen {
    private boolean open;
    private String shown;

    @Override String title() { return t("guard_title"); }

    @Override void build() {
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
            LinearLayout card = p.card(page);
            if (route != null) {
                Route view = new Route(ui, card, route);
                view.setContentDescription(words(route));
                TextView line = p.words(card, words(route), 18, 600, ui.text());
                line.setGravity(Gravity.CENTER);
                line.setPadding(0, p.dp(8), 0, 0);
            }
            p.second(page, t("guard_other"), () -> {
                AutoRun.otherPair(app);
                app.home("", Ui.IDLE);
            });
        }
        Guard.rows(app, ui, page);
        LinearLayout more = p.details(page, open);
        if (two) {
            LinearLayout choice = p.group(more);
            String first = Shield.first(app), second = Model.country(app);
            p.row(choice, "server", Parts.BLUE, t("guard_first"), t("guard_first_hint"), name(first), () -> app.open(new FirstServerScreen()));
            p.row(choice, "globe", Parts.AZURE, t("guard_second"), t("guard_second_hint"), name(second), () -> app.tab(1));
            if (Model.ownServers(app) > 0) {
                LinearLayout own = p.tall(p.bare(more, null));
                p.tile(own, "people", Parts.GREEN, 46);
                boolean able = false;
                for (OpenNodes.Node node : app.state().nodes)
                    able |= !app.state().strangers.contains(node.key) && !Pairs.pair(node) && Pairs.sealed(node.options, true);
                boolean later = able && Shield.ownLater(app);
                p.text(own, t(later ? "guard_own_second" : "guard_own_first"), t(!able ? "guard_own_only_first" : later ? "guard_own_second_hint" : "guard_own_first_hint"));
                if (able) p.toggle(own, later, on -> {
                    Shield.ownLater(app, on);
                    if (app.top() == this) page.post(this::again);
                    return true;
                });
            }
        }
        p.section(more, t("guard_limits"));
        p.note(more, t(two ? "guard_two_limits" : "guard_one_limits"));
        if (two && Model.ownServers(app) > 0) p.note(more, t("guard_two_own_limits"));
    }

    private void again() {
        open = true;
        redrawHere();
    }

    private String name(String code) { return code == null ? t("guard_any") : Countries.name(code); }

    private void choose(Shield.Level level) {
        if (level == Shield.level(app)) return;
        // One server of the person needs a second one, and that belongs to a stranger.
        if (level == Shield.Level.TWO && (Model.asked(app) || !app.idle()) && !Model.others(app) && Model.ownServers(app) < 2) {
            app.confirm(t("guard_need_others"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                Shield.choose(app, level);
                redrawHere();
            });
            return;
        }
        Shield.choose(app, level);
        if (app.top() == this) redrawHere();
    }

    private String version() { return Shield.version(app) + AutoRun.view().running() + Safety.version(app); }

    @Override void refresh() {
        if (shown != null && !shown.equals(version()) && app.top() == this) page.post(() -> { if (!version().equals(shown)) redrawHere(); });
    }

    // ---- For the main page ----

    private static String words(String[] route) { return Lang.t("guard_route", Countries.name(route[0]), Countries.name(route[1])); }

    /** The present level in one quiet line below the big button. A pair in use has a card of its own. */
    static void line(MainActivity app, Ui ui, LinearLayout foot) {
        if (Shield.route() != null) return;
        boolean two = Shield.level(app) == Shield.Level.TWO, bare = Shield.bare(app), single = bare || Shield.single(app);
        boolean unknown = two && TunnelService.health.pair;
        TextView line = ui.type(foot, Lang.t(bare ? "guard_line_bare" : single ? "guard_line_lowered" : unknown ? "guard_route_unknown" : two ? "guard_line_two" : "guard_line_one"), 16, 500);
        line.setTextColor(single || unknown ? ui.warn() : ui.ink());
        line.setGravity(Gravity.CENTER);
        line.setMinHeight(ui.dp(48));
        line.setPadding(ui.dp(14), 0, ui.dp(14), 0);
        line.setCompoundDrawablePadding(ui.dp(8));
        // The shield has a tick, and a choice proves nothing: first sites have to see a server and not this phone.
        boolean proven = !single && TunnelService.openSession() && !two && !TunnelService.health.pair
            && Model.everything(app) && Model.apart(app) == 0 && TunnelService.apart() == 0 && TunnelService.health.state == Health.State.CONNECTED
            && TunnelService.exit != null && Boolean.TRUE.equals(TunnelService.exit.hidden);
        android.graphics.drawable.Drawable sign = proven ? ui.icon("shield", 22, ui.emerald()) : ui.line(single || unknown ? "help" : two ? "double" : "server");
        if (!proven) {
            sign.setTint(single || unknown ? ui.warn() : ui.ink());
            sign.setBounds(0, 0, ui.dp(22), ui.dp(22));
        }
        line.setCompoundDrawablesRelative(sign, null, null, null);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
        place.gravity = Gravity.CENTER_HORIZONTAL;
        place.bottomMargin = ui.dp(4);
        line.setLayoutParams(place);
        ui.touch(line, () -> app.open(new ShieldScreen()));
        foot.removeView(line);
        foot.addView(line, 0);
    }

    /** The way of the connection in the place of the row with one country. False when one server carries it. */
    static boolean route(MainActivity app, Ui ui, LinearLayout foot) {
        String[] route = Shield.route();
        if (route == null) return false;
        LinearLayout pane = ui.pane(foot, 0, 91, () -> app.open(new ShieldScreen()));
        pane.setOrientation(LinearLayout.VERTICAL);
        pane.setGravity(Gravity.CENTER);
        pane.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        new Route(ui, pane, route);
        TextView title = ui.type(pane, Lang.t("guard_two_title"), 15, 500);
        title.setTextColor(ui.ink());
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, ui.dp(8), 0, 0);
        TextView line = ui.type(pane, words(route), ui.large() ? 18 : 20, 700);
        line.setGravity(Gravity.CENTER);
        line.setPadding(0, ui.dp(2), 0, 0);
        pane.setContentDescription(Lang.join(Lang.t("guard_two_title") + ":", words(route)));
        pane.setTooltipText(Lang.t("guard_title"));
        return true;
    }

    /**
     * From this phone through two glass spheres to the sites. A point of light goes that way every few seconds, and stands
     * still when motion is reduced or the page is covered.
     */
    static final class Route extends FrameLayout {
        private static final int SIDE = 42, HEIGHT = 58;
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
            row.setLayoutDirection(LAYOUT_DIRECTION_LTR); // the way goes as it is written, "from → to"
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

        @Override protected void onDraw(Canvas c) {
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
        }

        @Override protected void dispatchDraw(Canvas c) {
            super.dispatchDraw(c);
            if (at < 0) return;
            float from = centre(0) + ui.dp(18), to = centre(3) - ui.dp(18);
            float edge = Math.min(1, Math.min(at, 1 - at) * 9);
            c.save();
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
    }
}
