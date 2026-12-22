// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.text.SpannableStringBuilder;
import android.widget.Button;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/** The saved keys. The person sees first which one is used and how it is chosen. */
final class KeysScreen extends Screen {
    private static final int PORTION = 40;
    private int shown;

    @Override String title() { return t("keys_title"); }

    @Override void build() {
        OpenNodes state = app.state();
        if (app.store == null) {
            app.readable();
            deleteAll();
            return;
        }
        if (state.nodes.isEmpty()) {
            ui.label(page, t("keys_empty"), 16);
            ui.button(page, t("add_key"), Ui.PRIMARY, () -> app.replace(new AddScreen()));
            return;
        }
        int picked = state.index();
        ui.message(page, state.mode == OpenNodes.Mode.ALONE ? t("keys_not_used") : picked < 0 ? t("keys_automatic")
            : t("keys_only", Lang.quoted(state.nodes.get(picked).name)), Ui.IDLE);
        if (state.mode != OpenNodes.Mode.AUTO) ui.button(page, t("keys_auto"), Ui.TONAL, () -> {
            if (app.save(app.state().choose(OpenNodes.Mode.AUTO, null))) redraw();
        });
        ui.button(page, t("keys_check"), Ui.TONAL, () -> app.open(new TestScreen(false, false)));
        if (state.subscription != null)
            ui.button(page, t("subscription_refresh"), Ui.SECONDARY, () -> app.open(new LoadScreen(state.subscription, true)));
        ui.button(page, t("add_more"), Ui.SECONDARY, () -> app.open(new AddScreen()));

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

        List<String> dead = dead(state);
        ui.divider(page);
        if (!dead.isEmpty()) ui.button(page, t("keys_remove_dead", dead.size()), Ui.DANGER_OUTLINED,
            () -> app.confirm(t("keys_remove_ask", dead.size()), t("delete"), () -> remove(dead)));
        deleteAll();
    }

    private void deleteAll() {
        ui.button(page, t("keys_delete_all"), Ui.DANGER_OUTLINED,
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
        int[] rank = new int[state.nodes.size()];
        for (int i = 0; i < rank.length; i++) {
            Integer delay = delay(state.nodes.get(i).key);
            rank[i] = i == state.index() ? -1 : delay == null ? 1_000_000 : delay > 0 ? delay : 2_000_000;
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

    private void row(LinearLayout list, OpenNodes state, int index) {
        OpenNodes.Node node = state.nodes.get(index);
        SpannableStringBuilder text = new SpannableStringBuilder(Lang.quoted(node.name));
        ui.small(text, "\n" + node.detail() + "\n" + status(state, node));
        Button row = ui.row(list, "", "", () -> app.open(new KeyScreen(node.key)));
        row.setText(text);
        if (index == state.index()) ui.style(row, Ui.TONAL);
    }
}
