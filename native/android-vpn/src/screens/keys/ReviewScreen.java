// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.net.Uri;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.HashSet;
import java.util.Set;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.TestScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.LastChange;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** What was found in a text, a file or a code: name, country, works or not. Nothing is saved before the person agrees here. */
public final class ReviewScreen extends Screen {
    private static final int SHOWN = 4;
    private final OpenNodes.Import list;
    private final String address;
    private final boolean given, direct, alone;
    private final Set<String> tested = new HashSet<>(), alive = new HashSet<>(); // keys
    private int fastest;            // of all answers, in ms
    private CoreSession session;
    private boolean asked, checking, answered;
    private TextView state;

    /** `address` is the subscription that the servers came from, or null. */
    public ReviewScreen(OpenNodes.Import list, String address) {
        this.list = list;
        this.address = address != null ? address : list.subscription;
        given = AddScreen.given;
        direct = AddScreen.direct;
        alone = AddScreen.alone && list.nodes.size() == 1;
    }

    @Override public String saved() { return null; }

    @Override public String title() { return list.nodes.size() == 1 ? t("review_one") : t("review_title", list.nodes.size()); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        int known = 0, unverified = 0;
        for (OpenNodes.Node node : list.nodes) {
            if (node.unverified()) unverified++;
            for (OpenNodes.Node old : app.state().nodes) if (old.key.equals(node.key)) known++;
        }
        if (list.nodes.size() == 1) one(p, list.nodes.get(0));
        else many(p);
        if (!list.strangers.isEmpty() || alone) p.risk(page, t("way_risk"));
        boolean nothing = known == list.nodes.size() && address == null && !alone; // a proxy that was used before may be wanted again
        if (nothing) p.hint(page, "check", t("review_known"), Parts.GREEN);
        if (list.over() > 0) p.hint(page, "help", t("review_over", OpenNodes.MAX_NODES, list.over()), Parts.AMBER);
        // Somebody with hundreds of proxies wants those that work. The others would only slow the search down.
        int works = checking || address != null || list.nodes.size() == 1 ? 0 : list.alive(alive);
        boolean some = !nothing && works > 0 && works < list.nodes.size();
        p.main(page, some ? t("review_add_alive", works) : t(nothing ? "servers" : "review_add"), () -> {
            if (nothing) app.replace(new KeysScreen());
            else add(some ? list.only(alive) : list.settled(alive));
        });
        if (some) p.quiet(page, t("review_add_all", list.nodes.size()), () -> add(list.settled(alive)));
        LinearLayout more = p.details(page, false);
        p.note(more, t("review_owner"));
        if (list.nodes.stream().anyMatch(OpenNodes.Node::open)) p.note(more, t("proxy_open"));
        if (address != null) p.note(more, t("review_subscription", Lang.quoted(String.valueOf(Uri.parse(address).getHost()))));
        if (unverified > 0) p.note(more, t(list.nodes.size() == 1 ? "key_unverified" : "review_unverified", unverified));
        if (list.skipped > 0) p.note(more, t("review_skipped", list.skipped));
        for (OpenNodes.Node node : list.nodes.subList(0, Math.min(12, list.nodes.size()))) p.note(more, node.detail());
        // The person has pasted or scanned it here. A text of another app is not contacted before the tap on the button.
        if (given && !asked && !nothing) {
            asked = true;
            page.post(this::check);
        }
        tell();
    }

    private void one(Parts p, OpenNodes.Node node) {
        LinearLayout card = p.card(page);
        card.setBackground(new Parts.Pane(p, Parts.Pane.FRESH, Ui.RADIUS_CARD, null));
        LinearLayout head = new LinearLayout(app);
        head.setGravity(Gravity.CENTER_VERTICAL);
        String code = Flag.code(node.name);
        p.flag(head, code, p.large() ? 36 : Parts.TILE);
        p.text(head, Lang.quoted(Flag.plain(node.name)), code == null ? "" : Countries.name(code));
        card.addView(head, Ui.wide(0));
        state = badge(p, card, true);
    }

    private void many(Parts p) {
        LinearLayout card = p.group(page);
        OpenNodes shown = OpenNodes.EMPTY.add(list);
        for (OpenNodes.Node node : list.nodes.subList(0, Math.min(SHOWN, list.nodes.size()))) {
            LinearLayout row = p.bare(card, null);
            String code = Flag.code(node.name);
            p.flag(row, code, p.large() ? 36 : Parts.TILE);
            p.text(row, Lang.quoted(Flag.plain(node.name)), code == null ? "" : Countries.name(code));
        }
        if (shown.nodes.size() > SHOWN) p.note(card, t("review_more", list.nodes.size() - SHOWN)).setPadding(p.dp(16), p.dp(8), p.dp(16), p.dp(12));
        state = badge(p, page, false);
    }

    /** One status line about whether it works; inside a card it uses colour only, with no nested frame. */
    private TextView badge(Parts p, LinearLayout parent, boolean inside) {
        TextView badge = p.words(parent, "", 15, 600, ui.text());
        badge.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        badge.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        badge.setMinHeight(p.dp(24));
        badge.setPadding(inside ? 0 : p.dp(16), inside ? p.dp(12) : p.dp(8), inside ? 0 : p.dp(16), inside ? 0 : p.dp(8));
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(inside ? -1 : -2, -2);
        place.topMargin = inside ? 0 : p.dp(12);
        badge.setLayoutParams(place);
        badge.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        badge.setTag(new Object[]{p, inside});
        return badge;
    }

    private void tell() {
        if (state == null) return;
        int alive = list.alive(this.alive), all = list.nodes.size();
        String text = checking && alive == 0 ? t("review_checking") : !answered ? ""
            : all > 1 ? t("review_works_of", alive, all) : alive > 0 ? t("review_works") : t("review_silent");
        if (all == 1 && alive > 0) text += " · " + Countries.Speed.of(fastest).word();
        state.setVisibility(text.isEmpty() ? (given && !answered ? View.INVISIBLE : View.GONE) : View.VISIBLE);
        Ui.put(state, text);
        Object[] meta = (Object[]) state.getTag();
        Parts p = (Parts) meta[0];
        boolean inside = (Boolean) meta[1];
        int[] colours = p.tints()[checking && alive == 0 ? Parts.BLUE : alive > 0 ? Parts.GREEN : Parts.AMBER];
        state.setTextColor(colours[2]);
        state.setBackground(inside ? null : new Parts.Pane(p, Parts.Pane.TINTED, Ui.RADIUS_CARD, colours));
    }

    /** In parts, because a list of proxies in both readings can be twice as long as a list may be. */
    private void check() {
        if (app.top() != this || session != null) return;
        OpenNodes part = list.untested(tested, alive);
        if (part == null) return;
        OpenNodes.Report[] latest = new OpenNodes.Report[1];
        CoreSession[] mine = new CoreSession[1];
        mine[0] = session = TestScreen.probe(app, part, fresh -> {
            if (session != mine[0]) return;
            latest[0] = fresh;
            answered = true;
            alive.addAll(fresh.alive(part));
            for (int ms : fresh.delays.values()) if (ms > 0 && (fastest == 0 || ms < fastest)) fastest = ms;
            tell();
        }, code -> {
            if (session != mine[0]) return;
            session = null;
            if (code == null) {
                for (OpenNodes.Node node : part.nodes) tested.add(node.key);
                if (TestScreen.tested == null || latest[0].alive() > 0 || TestScreen.keys.alive() == 0) {
                    TestScreen.keys = latest[0];
                    TestScreen.tested = part;
                }
                check(); // the second reading, if there is one
                if (session != null) return;
            }
            checking = false;
            app.keepAwake();
            if (code != null && alive.isEmpty()) answered = false; // an interrupted check is no answer
            // The person has asked for both steps. Whatever deserves a second look still waits for a tap on the button.
            if (code == null && direct && list.nodes.size() == 1 && list.alive(alive) == 1 && address == null
                && list.strangers.isEmpty() && !list.nodes.get(0).unverified()) add(list.settled(alive));
            else if (list.nodes.size() > 1) redrawHere(); // the button names how many work
            else tell();
        });
        if (session == null) return; // no network, or a VPN is on: the connection itself will tell
        checking = true;
        app.keepAwake();
        new Thread(session, "test").start();
        tell();
    }

    @Override public boolean working() { return checking || super.working(); }

    @Override public void leave() {
        checking = false;
        if (session != null) session.cancel();
        session = null;
        super.leave();
    }

    private void add(OpenNodes.Import list) {
        OpenNodes state = app.state();
        OpenNodes next;
        try { next = address == null ? state.add(list) : state.subscribe(list, address); }
        catch (OpenNodes.Failure failure) {
            app.say(Problem.text(failure.code), Ui.BAD);
            return;
        }
        // Whoever adds a server wants to use it, also after trying to go without one and after a search that has pinned another.
        if (next.mode == OpenNodes.Mode.PICKED && next.strangers.contains(next.picked) && !AutoRun.strangers(app)) next = next.remove(next.picked);
        // A pair in use goes on until one with the new server has opened a page.
        boolean two = Shield.doubled(app), beside = two && Pairs.chosen(next);
        if (next.mode == OpenNodes.Mode.ALONE || next.mode == OpenNodes.Mode.PICKED && !AutoRun.pinnedByHand(app, next) && !beside)
            next = next.choose(OpenNodes.Mode.AUTO, null);
        // Neither the person's other servers nor a country chosen for the search take the place of a proxy that was just tapped.
        boolean only = alone && !two && (next.nodes.size() - next.strangers.size() > 1 || AutoRun.country(app) != null);
        if (only) next = next.choose(OpenNodes.Mode.PICKED, this.list.nodes.get(0).key);
        if (!app.save(next, !beside)) return;
        if (address == null) LastChange.added(state, app.state(), android.os.SystemClock.elapsedRealtime());
        int count = 0, picked = app.state().index();
        for (OpenNodes.Node node : app.state().nodes) for (OpenNodes.Node added : list.nodes) if (added.key.equals(node.key)) count++;
        String done = t("review_added", count);
        if (count < list.nodes.size()) done = Lang.join(done, t("review_over", OpenNodes.MAX_NODES, list.nodes.size() - count));
        if (picked >= 0 && !only && !two) { // the choice of one server stays, so the new ones wait
            app.home(Lang.join(done, t("keys_only", Lang.quoted(app.state().nodes.get(picked).name))), Ui.WAIT);
            return;
        }
        boolean idle = app.idle();
        app.home(idle && count == list.nodes.size() ? "" : done, Ui.GOOD);
        if (idle || two) Shield.connect(app);
    }
}
