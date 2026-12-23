// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.animation.Animator;
import android.animation.AnimatorListenerAdapter;
import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.view.Gravity;
import android.view.View;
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
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.PlacesScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Warp;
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
    private boolean playRoute = true;

    @Override public String title() { return t("seal_page"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        Shield.Level level = Shield.level(app);
        boolean sealed = level == Shield.Level.SEALED, two = level == Shield.Level.TWO;
        boolean animateNow = playRoute;
        playRoute = false;
        shown = version();
        String[] route = Shield.route();
        String[] sealedRoute = Shield.sealedRoute();
        if ((Shield.single(app) || Shield.bare(app)) && !AutoRun.view().running()) {
            p.hint(page, "help", t(Shield.bare(app) ? "guard_bare_hint" : "guard_lowered_hint"), Parts.AMBER);
            p.second(page, t("guard_search_again"), () -> {
                Shield.again();
                Shield.renew(app);
                app.home("", Ui.IDLE);
            });
        } else if ((two || sealed) && !Model.everything(app)) p.hint(page, "help", t(sealed ? "seal_all_sites" : "guard_some_sites"), Parts.AMBER);
        else if (sealed && TunnelService.health.sealed && sealedRoute == null) p.hint(page, "help", t("seal_route_unknown"), Parts.AMBER);
        else if (two && TunnelService.health.pair && route == null) p.hint(page, "help", t("guard_route_unknown"), Parts.AMBER);
        if (sealed && Warp.registeredDirectly(app)) {
            p.hint(page, "warned", t("seal_direct_reg"), Parts.AMBER);
            p.second(page, t("seal_reregister"), this::reregister);
        }
        p.answer(page, "server", null, t("guard_one"), t("guard_one_hint"), t("polish_shield_one_for"), level == Shield.Level.ONE, animateNow && level == Shield.Level.ONE, () -> choose(Shield.Level.ONE));
        p.answer(page, "guard", null, t("seal_name"), t("seal_hint"), t("polish_shield_sealed_for"), sealed, animateNow && sealed, () -> choose(Shield.Level.SEALED));
        p.answer(page, "double", null, t("guard_two"), t("guard_two_hint"), t("polish_shield_two_for"), two, animateNow && two, () -> choose(Shield.Level.TWO));
        LinearLayout who = p.card(page);
        TextView whoTitle = p.words(who, t("seal_who_title"), 16, 650, ui.text());
        whoTitle.setPadding(0, 0, 0, p.dp(8));
        whoTitle.setAccessibilityHeading(true);
        Route preview = Route.preview(ui, who, level, animateNow);
        String whoText = t(sealed ? "seal_who_sealed" : two ? "seal_who_two" : "seal_who_one");
        preview.setContentDescription(whoText);
        TextView whoLine = p.note(who, whoText);
        whoLine.setPadding(0, p.dp(4), 0, 0);
        if (sealed && TunnelService.health.sealed) {
            LinearLayout card = sealedRoute == null ? null : p.card(page);
            if (sealedRoute != null) {
                Route view = new Route(ui, card, sealedRoute, true);
                view.setContentDescription(sealedWords(sealedRoute));
                TextView line = p.words(card, sealedWords(sealedRoute), 18, 600, ui.text());
                line.setGravity(Gravity.CENTER);
                line.setPadding(0, p.dp(8), 0, 0);
            }
            p.second(sealedRoute != null ? card : page, t("seal_other"), () -> {
                AutoRun.otherPair(app);
                app.home("", Ui.IDLE);
            });
        } else if (two && TunnelService.health.pair) {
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
        if (sealed) firstServer(p);
        else if (two) servers(p);
        LinearLayout more = p.details(page, false);
        p.section(more, t("guard_limits"));
        p.note(more, t(sealed ? "seal_limits" : two ? "guard_two_limits" : "guard_one_limits"));
        if (two && Model.ownServers(app) > 0) p.note(more, t("guard_two_own_limits"));
    }

    private void firstServer(Parts p) {
        LinearLayout choice = p.group(page);
        place(p, choice, "guard_first", Shield.first(app), this::first);
        p.note(page, t("seal_exit_note"));
    }

    private void reregister() {
        OpenNodes state = app.state();
        Look.Download network = new Look.Download(app, state, 60_000, null);
        run(() -> {
            Warp.reregisterThrough(app, state, network);
            return true;
        }, network::cancel, new Look.Answer<Boolean>() {
            @Override public void done(Boolean ok) {
                Shield.renew(app);
                redraw();
                app.say(t("seal_reregistered"), Ui.GOOD);
            }
            @Override public void failed(String code) {
                String link = Look.link(app);
                app.say(link == null || link.equals("vpn") ? unreachable("") : t("seal_reregister_fail"), Ui.BAD);
            }
        });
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

    /** The country of the first server. In double mode two servers never share one country. */
    private void first() {
        String other = Shield.level(app) == Shield.Level.SEALED ? null : Model.country(app);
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
        if (level == Shield.Level.SEALED && !Warp.accepted(app)) {
            app.open(new WarpScreen(true));
            return;
        }
        if (level == Shield.Level.SEALED && (Model.asked(app) || !app.idle()) && !Model.others(app) && Model.ownServers(app) < 1) {
            app.consent(t("seal_need_others"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                Shield.choose(app, level);
                playRoute = true;
                redrawHere();
            });
            return;
        }
        // One server of the person needs a second one, and that belongs to a stranger.
        if (level == Shield.Level.TWO && (Model.asked(app) || !app.idle()) && !Model.others(app) && Model.ownServers(app) < 2) {
            app.consent(t("guard_need_others"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                Shield.choose(app, level);
                playRoute = true;
                redrawHere();
            });
            return;
        }
        Shield.choose(app, level);
        playRoute = true;
        if (app.top() == this) redrawHere();
    }

    private String version() { return Shield.version(app) + AutoRun.view().running() + TunnelService.health.pair + TunnelService.health.sealed; }

    @Override public void refresh() {
        if (shown != null && !shown.equals(version()) && app.top() == this) page.post(() -> { if (!version().equals(shown)) redrawHere(); });
    }

    // ---- For the main page ----

    private static String words(String[] route) { return Lang.t("guard_route", Countries.name(route[0]), Countries.name(route[1])); }

    private static String sealedWords(String[] route) { return Lang.t("seal_route", Countries.name(route[0]), Countries.name(route[1])); }

    /** Only when a stronger level is wanted and the connection is less than that. One server is the usual case, and two in use have a card. */
    public static void line(MainActivity app, Ui ui, LinearLayout foot) {
        if (Shield.route() != null || Shield.sealedRoute() != null) return;
        boolean bare = Shield.bare(app), single = bare || Shield.single(app);
        boolean sealedUnknown = Shield.level(app) == Shield.Level.SEALED && TunnelService.health.sealed;
        boolean twoUnknown = Shield.level(app) == Shield.Level.TWO && TunnelService.health.pair;
        if (!single && !(twoUnknown || sealedUnknown)) return;
        TextView line = ui.type(foot, Lang.t(bare ? "guard_line_bare" : single ? "guard_line_lowered" : sealedUnknown ? "seal_route_unknown" : "guard_route_unknown"), 16, 500);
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
        String[] sealed = Shield.sealedRoute();
        String[] route = sealed != null ? sealed : Shield.route();
        if (route == null) return false;
        boolean isSealed = sealed != null;
        LinearLayout pane = ui.pane(foot, 0, 91, () -> app.open(new ShieldScreen()));
        pane.setOrientation(LinearLayout.VERTICAL);
        pane.setGravity(Gravity.CENTER);
        pane.setPadding(ui.dp(14), ui.dp(9), ui.dp(14), ui.dp(9));
        new Route(ui, pane, route, isSealed);
        String text = isSealed ? sealedWords(route) : words(route);
        TextView line = ui.type(pane, text, ui.large() || ui.compact() ? 17 : 19, 650);
        line.setGravity(Gravity.CENTER);
        line.setPadding(0, ui.dp(3), 0, ui.dp(1));
        TextView sign = ui.type(pane, "", ui.compact() ? 15 : 16, 400);
        sign.setText((isSealed ? Kind.SEALED : Kind.TWO).before(ui.dark, ""));
        sign.setGravity(Gravity.CENTER);
        pane.setContentDescription(Lang.join(Lang.t("seal_page") + ":", text));
        pane.setTooltipText(Lang.t("seal_page"));
        return true;
    }

    /**
     * From this phone through one or two glass spheres to the sites. A point of light goes that way every few seconds, and stands
     * still when motion is reduced or the page is covered.
     */
    static final class Route extends FrameLayout {
        private static final int SIDE = 34, HEIGHT = 43;
        private static final long PASS_MS = 1_100;
        private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Ui ui;
        private final int glow;
        private final int slots;
        private final Shader light;
        private final boolean shouldPlay;
        private boolean played;
        private ValueAnimator walk;
        private float at = -1;

        Route(Ui ui, LinearLayout parent, String[] codes) { this(ui, parent, codes, false); }

        Route(Ui ui, LinearLayout parent, String[] codes, boolean sealed) {
            this(ui, parent, 4, true, (places) -> {
                places.get(0).addView(iconStatic(ui, "phone"), new LinearLayout.LayoutParams(ui.dp(26), ui.dp(26)));
                Flags.add(places.get(1), ui, codes[0], SIDE);
                if (sealed) places.get(2).addView(iconStatic(ui, "guard", glowColor(ui)), new LinearLayout.LayoutParams(ui.dp(24), ui.dp(24)));
                else Flags.add(places.get(2), ui, codes[1], SIDE);
                places.get(3).addView(iconStatic(ui, "globe"), new LinearLayout.LayoutParams(ui.dp(26), ui.dp(26)));
            });
        }

        static Route preview(Ui ui, LinearLayout parent, Shield.Level level, boolean playOnce) {
            int count = level == Shield.Level.ONE ? 3 : 4;
            return new Route(ui, parent, count, playOnce, (places) -> {
                places.get(0).addView(iconStatic(ui, "phone"), new LinearLayout.LayoutParams(ui.dp(24), ui.dp(24)));
                places.get(1).addView(iconStatic(ui, "server"), new LinearLayout.LayoutParams(ui.dp(22), ui.dp(22)));
                if (level == Shield.Level.SEALED) places.get(2).addView(iconStatic(ui, "guard", glowColor(ui)), new LinearLayout.LayoutParams(ui.dp(22), ui.dp(22)));
                else if (level == Shield.Level.TWO) places.get(2).addView(iconStatic(ui, "server"), new LinearLayout.LayoutParams(ui.dp(22), ui.dp(22)));
                places.get(count - 1).addView(iconStatic(ui, "globe"), new LinearLayout.LayoutParams(ui.dp(24), ui.dp(24)));
            });
        }

        private interface Fill { void accept(List<LinearLayout> places); }

        private static int glowColor(Ui ui) { return ui.dark ? 0xFF6FFFC9 : 0xFF00A56B; }

        private static ImageView iconStatic(Ui ui, String name) { return iconStatic(ui, name, ui.text()); }

        private static ImageView iconStatic(Ui ui, String name, int tint) {
            ImageView view = new ImageView(ui.activity);
            view.setImageResource(ui.activity.getResources().getIdentifier("line_" + name, "drawable", ui.activity.getPackageName()));
            view.setColorFilter(tint);
            return view;
        }

        private Route(Ui ui, LinearLayout parent, int slots, boolean shouldPlay, Fill fill) {
            super(ui.activity);
            this.ui = ui;
            this.slots = slots;
            this.shouldPlay = shouldPlay;
            glow = glowColor(ui);
            light = new RadialGradient(0, 0, ui.dp(15), new int[]{glow, glow & 0x66FFFFFF, glow & 0x00FFFFFF}, new float[]{0, .28f, 1}, Shader.TileMode.CLAMP);
            setWillNotDraw(false);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            LinearLayout row = new LinearLayout(getContext());
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setClipChildren(false);
            addView(row, new LayoutParams(-1, -1));
            List<LinearLayout> places = new ArrayList<>();
            for (int i = 0; i < slots; i++) {
                LinearLayout place = new LinearLayout(getContext());
                place.setGravity(Gravity.CENTER);
                place.setClipChildren(false);
                row.addView(place, new LinearLayout.LayoutParams(0, -1, 1));
                places.add(place);
            }
            fill.accept(places);
            parent.addView(this, new LinearLayout.LayoutParams(-1, ui.dp(HEIGHT)));
        }

        private float dp(float value) { return value * getResources().getDisplayMetrics().density; }

        private float centre(int place) { return getWidth() * (2 * place + 1) / (slots * 2f); }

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
            for (int i = 0; i < slots - 1; i++) {
                float from = centre(i) + (i == 0 ? icon : sphere) + gap, to = centre(i + 1) - (i == slots - 2 ? icon : sphere) - gap;
                if (to > from) c.drawLine(from, y, to, y, pen);
            }
            pen.setStrokeWidth(dp(1.4f));
            pen.setColor(glow & 0x00FFFFFF | 0x80000000);
            for (int i = 1; i < slots - 1; i++) c.drawCircle(centre(i), y, sphere + ui.dp(4), pen);
            c.restore();
        }

        @Override protected void dispatchDraw(Canvas c) {
            super.dispatchDraw(c);
            if (at < 0) return;
            float from = centre(0) + ui.dp(18), to = centre(slots - 1) - ui.dp(18);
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
            if (!visible || !shouldPlay || played || !Ui.motion()) return;
            played = true;
            walk = ValueAnimator.ofFloat(0f, 1f);
            walk.setDuration(PASS_MS);
            walk.setInterpolator(Ui.EASE);
            walk.addUpdateListener(now -> {
                at = (float) now.getAnimatedValue();
                invalidate();
            });
            walk.addListener(new AnimatorListenerAdapter() {
                @Override public void onAnimationEnd(Animator animation) {
                    at = -1;
                    walk = null;
                    invalidate();
                }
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
