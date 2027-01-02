// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Checkup;
import org.proxyworkbench.vpn.check.SpeedTest;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.TestScreen;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Kind;
import org.proxyworkbench.vpn.servers.LastChange;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Undo;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** All saved servers: who is chosen, what works, and the tools for a long list. */
public final class KeysScreen extends Screen {
    private static final int PORTION = 40;
    private int shown;

    @Override public String title() { return t("servers"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        OpenNodes state = app.state();
        if (app.store == null) {
            app.readable();
            deleteAll(p, page);
            return;
        }
        if (state.nodes.isEmpty()) {
            Parts.fit(page, p.art(page, "server", 156), p.dp(88));
            p.lead(page, t("own_lead"), true);
            p.main(page, t("help_own_server"), () -> app.replace(new AddScreen()));
            p.calm();
            return;
        }
        if (state.mode == OpenNodes.Mode.ALONE) p.hint(page, "help", t("keys_not_used"), Parts.AMBER);
        p.answer(page, "bolt", null, t("best_auto"), t("best_auto_hint"), state.mode == OpenNodes.Mode.AUTO, () -> {
            if (state.mode == OpenNodes.Mode.AUTO || app.save(app.state().choose(OpenNodes.Mode.AUTO, null))) app.onBackPressed();
        });

        List<Integer> order = order(state);
        LinearLayout list = p.column(page);
        Button more = p.second(page, t("keys_show_more"), () -> { });
        Runnable next = () -> {
            int end = Math.min(order.size(), shown + PORTION);
            for (int i = shown; i < end; i++) row(p, list, state, state.nodes.get(order.get(i)));
            shown = end;
            if (end == order.size()) more.setVisibility(View.GONE);
        };
        shown = 0;
        more.setOnClickListener(v -> {
            int from = list.getChildCount();
            next.run();
            app.more(list, from);
        });
        next.run();

        LastChange last = Undo.last(app);
        if (last != null) p.row(page, "people", Parts.GREEN, t("family_title"), t(last.address ? "family_move_undo" : "family_undo"), "",
            () -> app.open(new FamilyScreen(null)));
        LinearLayout tools = p.details(page, false);
        p.row(tools, "check", Parts.GREEN, t("keys_check"), () -> app.open(new TestScreen(false, false)));
        if (state.subscription != null)
            p.row(tools, "update", Parts.BLUE, t("subscription_refresh"), () -> app.open(new LoadScreen(state.subscription, true)));
        List<String> dead = dead(state);
        if (!dead.isEmpty()) p.row(tools, "close", Parts.AMBER, t("keys_remove_dead", dead.size()),
            () -> app.confirm(t("keys_remove_ask", dead.size()), t("delete"), () -> remove(dead)));
        deleteAll(p, tools);
    }

    private void row(Parts p, LinearLayout list, OpenNodes state, OpenNodes.Node node) {
        LinearLayout row = server(p, list, state, node, () -> app.open(new KeyScreen(node.key)));
        row.setOnLongClickListener(view -> {
            delete(app, node, this::redrawHere);
            return true;
        });
    }

    private void deleteAll(Parts p, LinearLayout parent) {
        p.row(parent, "trash", Parts.RED, t("keys_delete_all"),
            () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> clear(app)));
    }

    /** Asks and deletes one server. The last one of a running session stays: sites would see the person's address. */
    static void delete(MainActivity app, OpenNodes.Node node, Runnable then) {
        OpenNodes now = app.state();
        if (TunnelService.openSession() && now.mode != OpenNodes.Mode.ALONE && Pairs.forget(now.without(node), node.key).nodes.isEmpty()) {
            app.say(Lang.t("disconnect_first"), Ui.WAIT);
            return;
        }
        app.confirm(Lang.t("key_delete_ask", Lang.quoted(node.name)), Lang.t("delete"), () -> {
            if (app.save(Pairs.forget(app.state().without(node), node.key))) then.run();
        });
    }

    private void remove(List<String> keys) {
        OpenNodes next = app.state();
        for (String key : keys) next = Pairs.forget(next, key);
        if (app.save(next)) redrawHere();
    }

    /** Deletes the file and the key of Android Keystore that protects it. */
    public static void clear(MainActivity app) {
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

    // ---- One server in a list ----

    /** Those of the person, without the ones that other people have opened and without found pairs, which hold them once more. */
    public static List<OpenNodes.Node> own(OpenNodes state) {
        List<OpenNodes.Node> result = new ArrayList<>();
        for (int i : order(state)) if (!state.strangers.contains(state.nodes.get(i).key) && !Pairs.pair(state.nodes.get(i))) result.add(state.nodes.get(i));
        return result;
    }

    /** One word about the last check, or nothing. */
    private static String speed(OpenNodes.Node node) {
        Integer delay = delay(node.key);
        return delay == null ? "" : delay > 0 ? Countries.Speed.of(delay).word() : Lang.t(delay == -2 ? "key_cut" : "key_dead");
    }

    /** The country and one word about the speed. */
    static String status(OpenNodes.Node node) {
        String place = Flag.code(node.name), speed = speed(node);
        place = place == null ? "" : Countries.name(place);
        return place.isEmpty() || speed.isEmpty() ? place + speed : place + " · " + speed;
    }

    static LinearLayout server(Parts p, LinearLayout list, OpenNodes state, OpenNodes.Node node, Runnable action) {
        LinearLayout row = p.bare(list, action);
        boolean picked = node.key.equals(state.picked);
        if (picked && list.getTag() == p.page) row.setBackground(new Parts.Pane(p, Parts.Pane.SELECTED, Ui.RADIUS_CARD, null));
        row.setSelected(picked);
        p.flag(row, Flag.code(node.name), p.large() ? 36 : Parts.TILE);
        String status = speed(node); // the flag says the country
        double measured = Checkup.rate(p.app, node.key); // of the page "check the connection", through this very server
        if (measured > 0) status = (status.isEmpty() ? "" : status + " · ") + SpeedTest.text(measured);
        Kind kind = Kind.of(state, node);
        LinearLayout words = p.text(row, Lang.quoted(Flag.plain(node.name)), kind.text());
        boolean lit = picked && list.getTag() == p.page; // no second colour on the bright glass
        ((TextView) words.getChildAt(1)).setText(Ui.tidy(lit ? kind.before(p.dark, status).toString() : kind.before(p.dark, status)));
        String countryCode = Flag.code(node.name);
        String spoken = countryCode == null ? status : status.isEmpty() ? Countries.name(countryCode) : Countries.name(countryCode) + " · " + status;
        row.setContentDescription(Lang.join(Flag.plain(node.name), Lang.join(kind.text() + ".", spoken)));
        if (picked) {
            View mark = new View(p.app);
            boolean bright = list.getTag() == p.page;
            if (bright) p.bright(words);
            mark.setBackground(new Parts.Mark(p, bright));
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(p.dp(Parts.MARK), p.dp(Parts.MARK));
            place.setMarginStart(p.dp(12));
            row.addView(mark, place);
        }
        p.arrow(row);
        return row;
    }

    private static OpenNodes indexedTested;
    private static OpenNodes.Report indexedKeys;
    private static Map<String, Integer> indexedDelays;

    /** Time of the last check of a server, or null. 0 and below: it does not work. */
    public static Integer delay(String key) {
        if (TestScreen.keys == null || TestScreen.tested == null) return null;
        if (indexedTested != TestScreen.tested || indexedKeys != TestScreen.keys || indexedDelays == null) {
            indexedDelays = OpenNodes.delayIndex(TestScreen.tested.nodes, TestScreen.keys.delays);
            indexedTested = TestScreen.tested;
            indexedKeys = TestScreen.keys;
        }
        return indexedDelays.get(key);
    }

    private static List<String> dead(OpenNodes state) {
        List<String> result = new ArrayList<>();
        for (OpenNodes.Node node : state.nodes) {
            Integer delay = delay(node.key);
            if (delay != null && delay <= 0) result.add(node.key);
        }
        return result.size() == state.nodes.size() ? new ArrayList<>() : result; // all silent: rather a network without a way out
    }

    /** The chosen one, then the fast ones, then those without a check, then the silent ones. A proxy in two readings is one. */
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
        Set<List<Object>> proxies = new HashSet<>();
        result.removeIf(i -> state.nodes.get(i).proxy() && !proxies.add(state.nodes.get(i).account()));
        return result;
    }
}
