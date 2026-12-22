// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.widget.LinearLayout;

/** What was found in a text, a file or a code. Nothing is saved before the person agrees here. */
final class ReviewScreen extends Screen {
    private static final int SHOWN = 12;
    private final OpenNodes.Import list;
    private final String address;

    /** `address` is the subscription that the keys came from, or null. */
    ReviewScreen(OpenNodes.Import list, String address) {
        this.list = list;
        this.address = address != null ? address : list.subscription;
    }

    @Override String saved() { return null; }

    @Override String title() { return t(list.nodes.size() == 1 ? "review_one" : "review_title"); }

    @Override void build() {
        OpenNodes state = app.state();
        int known = 0, unverified = 0;
        for (OpenNodes.Node node : list.nodes) {
            if (node.unverified()) unverified++;
            for (OpenNodes.Node old : state.nodes) if (old.key.equals(node.key)) known++;
        }
        LinearLayout card = ui.card(page);
        for (OpenNodes.Node node : list.nodes.subList(0, Math.min(SHOWN, list.nodes.size()))) {
            ui.heading(card, Lang.quoted(node.name), 16).setAccessibilityHeading(false);
            ui.note(card, node.detail());
        }
        if (list.nodes.size() > SHOWN) ui.label(card, t("review_more", list.nodes.size() - SHOWN), 15);
        if (list.skipped > 0) ui.note(page, t("review_skipped", list.skipped));
        if (!list.strangers.isEmpty()) ui.message(page, t("public_risk"), Ui.WAIT);
        else ui.note(page, t("review_owner"));
        if (unverified > 0) ui.message(page, t(list.nodes.size() == 1 ? "key_unverified" : "review_unverified", unverified), Ui.WAIT);
        if (address != null) ui.note(page, t("review_subscription", String.valueOf(Uri.parse(address).getHost())));
        boolean nothing = known == list.nodes.size() && address == null;
        if (nothing) ui.message(page, t("review_known"), Ui.IDLE);
        else ui.button(page, t("add"), Ui.PRIMARY, this::add);
        ui.button(page, t(nothing ? "keys_title" : "cancel"), Ui.SECONDARY,
            () -> { if (nothing) app.replace(new KeysScreen()); else app.onBackPressed(); });
    }

    private void add() {
        OpenNodes state = app.state();
        OpenNodes next;
        try { next = address == null ? state.add(list) : state.subscribe(list, address); }
        catch (OpenNodes.Failure failure) {
            app.say(Problem.text(failure.code), Ui.BAD);
            return;
        }
        // Whoever adds a key wants to use it, also after trying to go without one.
        if (next.mode == OpenNodes.Mode.ALONE) next = next.choose(OpenNodes.Mode.AUTO, null);
        if (!app.save(next)) return;
        int count = list.nodes.size(), picked = app.state().index();
        String done = !app.idle() ? t("review_added", count) : count == 1 ? t("review_ready_one") : t("review_ready", count);
        // The choice of one key stays, so the new ones wait. Nobody should take that for a broken key.
        if (picked >= 0) app.home(Lang.join(done, t("keys_only", Lang.quoted(app.state().nodes.get(picked).name))), Ui.WAIT);
        else app.home(done, Ui.GOOD);
    }
}
