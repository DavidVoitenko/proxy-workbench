// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.Button;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/** The saved keys. The person sees first which one is used and how it is chosen. */
final class KeysScreen extends Screen {
    private static final int PORTION = 40;
    private int shown;
    private boolean appeared;

    @Override String title() { return t("servers"); }

    @Override void build() {
        OpenNodes state = app.state();
        if (app.store == null) {
            app.readable();
            deleteAll(page);
            return;
        }
        if (state.nodes.isEmpty()) {
            ui.label(page, t("keys_empty"), 16);
            ui.button(page, t("add_key"), Ui.PRIMARY, () -> app.replace(new AddScreen()));
            return;
        }
        if (state.mode == OpenNodes.Mode.ALONE) ui.note(page, t("keys_not_used"));
        LinearLayout auto = option(page, state.mode == OpenNodes.Mode.AUTO, () -> {
            if (state.mode == OpenNodes.Mode.AUTO || app.save(app.state().choose(OpenNodes.Mode.AUTO, null))) app.onBackPressed();
        });
        if (app.getResources().getConfiguration().fontScale <= 1.4f)
            auto.addView(ui.image("auto", 26, ui.emerald()), new LinearLayout.LayoutParams(ui.dp(32), ui.dp(26)));
        name(auto, t("best_auto"));
        indicator(auto);
        if (!appeared) ui.enter(auto, 0, false);

        List<Integer> order = order(state);
        LinearLayout list = ui.column(page);
        Button more = ui.button(page, t("keys_show_more"), () -> { });
        ui.style(more, Ui.SECONDARY);
        Runnable next = () -> {
            int end = Math.min(order.size(), shown + PORTION);
            for (int i = shown; i < end; i++) row(list, state, order.get(i));
            shown = end;
            if (end == order.size()) more.setVisibility(android.view.View.GONE);
        };
        shown = 0;
        more.setOnClickListener(v -> next.run());
        next.run();
        appeared = true;
        Button add = ui.quiet(page, t("add_more"), () -> app.open(new AddScreen()));
        add.setTextColor(ui.accent());
        add.setCompoundDrawablesRelative(ui.icon("plus", 21, ui.emerald()), null, null, null);
        add.setCompoundDrawablePadding(ui.dp(8));
        add.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        LinearLayout tools = ui.column(null);
        tools.setVisibility(View.GONE);
        Button moreTools = ui.quiet(page, t("more"), () -> {
            tools.setVisibility(tools.getVisibility() == View.GONE ? View.VISIBLE : View.GONE);
            if (tools.getVisibility() == View.VISIBLE) tools.post(() -> tools.requestRectangleOnScreen(
                new android.graphics.Rect(0, 0, tools.getWidth(), tools.getHeight()), !Ui.motion()));
        });
        moreTools.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        moreTools.setCompoundDrawablePadding(ui.dp(8));
        moreTools.setCompoundDrawablesRelative(ui.icon("advanced", 21, ui.ink()), null, null, null);
        page.addView(tools, Ui.wide(0));
        ui.divider(tools);
        ui.quiet(tools, t("keys_check"), () -> app.open(new TestScreen(false, false)));
        if (state.subscription != null)
            ui.quiet(tools, t("subscription_refresh"), () -> app.open(new LoadScreen(state.subscription, true)));
        ui.quiet(tools, t("why_title"), () -> app.open(new WhyScreen()));
        List<String> dead = dead(state);
        ui.divider(tools);
        if (!dead.isEmpty()) ui.button(tools, t("keys_remove_dead", dead.size()), Ui.DANGER_OUTLINED,
            () -> app.confirm(t("keys_remove_ask", dead.size()), t("delete"), () -> remove(dead)));
        deleteAll(tools);
    }

    private void deleteAll(LinearLayout parent) {
        ui.button(parent, t("keys_delete_all"), Ui.DANGER_OUTLINED,
            () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> clear(app)));
    }

    private void remove(List<String> keys) {
        OpenNodes next = app.state();
        for (String key : keys) next = next.remove(key);
        if (app.save(next)) redraw();
    }

    /** Deletes the file and the key of Android Keystore that protects it. */
    static void clear(MainActivity app) {
        if (TunnelService.openSession()) {
            app.home(Lang.t("disconnect_first"), Ui.WAIT);
            return;
        }
        String text = Lang.t("keys_deleted");
        int tone = Ui.GOOD;
        try { OpenStore.clear(app); }
        catch (Exception failed) {
            text = Lang.t("error_storage");
            tone = Ui.BAD;
        }
        TestScreen.keys = null;
        TestScreen.tested = null;
        app.load();
        app.home(text, tone);
    }

    /** Time of the last check of a key, or null. 0 and below: it does not work. */
    static Integer delay(String key) {
        if (TestScreen.keys == null || TestScreen.tested == null) return null;
        for (int i = 0; i < TestScreen.tested.nodes.size(); i++)
            if (TestScreen.tested.nodes.get(i).key.equals(key)) return TestScreen.keys.delays.get(i);
        return null;
    }

    private static List<String> dead(OpenNodes state) {
        List<String> result = new ArrayList<>();
        for (OpenNodes.Node node : state.nodes) {
            Integer delay = delay(node.key);
            if (delay != null && delay <= 0) result.add(node.key);
        }
        return result.size() == state.nodes.size() ? new ArrayList<>() : result; // all silent: rather a network without a way out
    }

    /** The chosen key, then the fast ones, then those without a check, then the silent ones. */
    private static List<Integer> order(OpenNodes state) {
        List<Integer> result = new ArrayList<>();
        int picked = state.index();
        int[] rank = new int[state.nodes.size()];
        for (int i = 0; i < rank.length; i++) {
            Integer delay = delay(state.nodes.get(i).key);
            rank[i] = i == picked ? -1 : delay == null ? 1_000_000 : delay > 0 ? delay : 2_000_000;
            result.add(i);
        }
        result.sort(Comparator.comparingInt(i -> rank[i]));
        return result;
    }

    static String status(OpenNodes state, OpenNodes.Node node) {
        Integer delay = delay(node.key);
        String text = delay == null ? Lang.t("key_unchecked") : delay > 0 ? Lang.t("ms", delay) : Lang.t(delay == -2 ? "key_cut" : "key_dead");
        return state.strangers.contains(node.key) ? Lang.t("key_public") + " · " + text : text;
    }

    private LinearLayout option(LinearLayout list, boolean selected, Runnable action) {
        LinearLayout row = ui.horizontal(list, 7);
        row.setPaddingRelative(ui.dp(13), ui.dp(5), ui.dp(12), ui.dp(5));
        row.setSelected(selected);
        row.setBackground(ui.panel(selected));
        ui.touch(row, action);
        row.setMinimumHeight(ui.dp(56));
        return row;
    }

    private TextView name(LinearLayout row, String value) {
        TextView text = ui.label(row, value, 16);
        ui.medium(text);
        text.setPaddingRelative(ui.dp(10), ui.dp(6), ui.dp(8), ui.dp(6));
        text.setLayoutParams(Ui.share());
        return text;
    }

    private void indicator(LinearLayout row) {
        boolean picked = row.isSelected();
        ImageView radio = ui.image(picked ? "selected" : "radio", 22, picked ? ui.emerald() : ui.muted());
        row.addView(radio, new LinearLayout.LayoutParams(ui.dp(22), ui.dp(22)));
    }

    private void row(LinearLayout list, OpenNodes state, int index) {
        OpenNodes.Node node = state.nodes.get(index);
        boolean picked = node.key.equals(state.picked);
        LinearLayout row = option(list, picked, () -> app.open(new KeyScreen(node.key)));
        row.setOnLongClickListener(view -> {
            OpenNodes now = app.state();
            if (TunnelService.openSession() && now.mode != OpenNodes.Mode.ALONE && now.nodes.size() == 1) {
                app.say(t("disconnect_first"), Ui.WAIT);
            } else {
                app.confirm(t("key_delete_ask", Lang.quoted(node.name)), t("delete"), () -> {
                    if (app.save(app.state().remove(node.key))) redrawHere();
                });
            }
            return true;
        });
        String initial = node.name.isEmpty() ? "?" : node.name.substring(0, node.name.offsetByCodePoints(0, 1));
        TextView badge = ui.label(row, initial, 16);
        badge.setAllCaps(true);
        badge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        badge.setGravity(Gravity.CENTER);
        badge.setPadding(0, 0, 0, 0);
        badge.setTextColor(ui.accent());
        badge.setBackground(ui.box(ui.dark ? 0xFF13312F : 0xFFDCF6EB, 0, 11));
        int side = Math.max(ui.dp(32), badge.getLineHeight());
        badge.setLayoutParams(new LinearLayout.LayoutParams(side, side));
        Integer ms = delay(node.key);
        boolean compact = app.getResources().getConfiguration().fontScale > 1.25f || ms != null && ms <= 0;
        String label = Lang.quoted(node.name);
        if (compact || state.strangers.contains(node.key)) label += "\n" + status(state, node);
        name(row, label);
        if (!compact && !state.strangers.contains(node.key) && ms != null) {
            LinearLayout speed = ui.column(row);
            LinearLayout.LayoutParams slot = new LinearLayout.LayoutParams(-2, -2);
            slot.setMarginEnd(ui.dp(9));
            speed.setLayoutParams(slot);
            TextView value = ui.note(speed, status(state, node));
            LinearLayout.LayoutParams measure = new LinearLayout.LayoutParams(-2, -2);
            measure.gravity = Gravity.END;
            value.setLayoutParams(measure);
            value.setTextColor(ui.ink());
            value.setFontFeatureSettings("tnum");
            value.setGravity(Gravity.END);
            if (ms > 0) {
                View bar = new View(app);
                bar.setBackground(ui.box(ui.emerald(), 0, 2));
                LinearLayout.LayoutParams track = new LinearLayout.LayoutParams(ui.dp(Math.max(6, 42 - ms / 8)), ui.dp(2));
                track.gravity = Gravity.END;
                speed.addView(bar, track);
            }
        }
        indicator(row);
        if (!appeared && list.getChildCount() <= 12) ui.enter(row, 25 * list.getChildCount(), false);
    }
}
