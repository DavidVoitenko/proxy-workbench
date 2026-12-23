// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.widget.LinearLayout;

/** One server: where it stands, how fast it is, and three things to do with it. */
final class KeyScreen extends Screen {
    private final String key;

    KeyScreen(String key) { this.key = key; }

    private OpenNodes.Node node() {
        for (OpenNodes.Node node : app.state().nodes) if (node.key.equals(key)) return node;
        return null;
    }

    @Override String saved() { return null; }

    @Override String title() {
        OpenNodes.Node node = node();
        return node == null ? t("servers") : Lang.quoted(Flag.plain(node.name));
    }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        OpenNodes.Node node = node();
        if (node == null) return;
        OpenNodes state = app.state();
        LinearLayout flag = new LinearLayout(app);
        flag.setGravity(Gravity.CENTER);
        flag.setPadding(0, p.dp(18), 0, p.dp(14));
        page.addView(flag, Ui.wide(0));
        p.flag(flag, Flag.code(node.name), 104);
        if (state.strangers.contains(key) && Flag.code(node.name) != null && Known.finds().of(key) == null) p.lead(page, t("key_claimed"), true);
        String status = KeysScreen.status(state, node);
        if (!status.isEmpty()) p.lead(page, status, true);
        if (state.strangers.contains(key)) p.hint(page, "people", t("public_short"), Parts.AMBER);
        if (node.unverified()) p.hint(page, "shield", t("key_unverified"), Parts.AMBER);
        boolean picked = state.index() >= 0 && state.nodes.get(state.index()).key.equals(key);
        p.main(page, t(picked ? "keys_auto" : "key_use"), () -> choose(picked ? OpenNodes.Mode.AUTO : OpenNodes.Mode.PICKED));
        LinearLayout actions = p.group(page);
        ((LinearLayout.LayoutParams) actions.getLayoutParams()).topMargin = p.dp(18);
        p.row(actions, "share", Parts.GREEN, t("share"), () -> app.open(new GiveScreen(key)));
        p.row(actions, "trash", Parts.RED, t("delete"), () -> KeysScreen.delete(app, node, app::onBackPressed));
        LinearLayout more = p.details(page, false);
        p.note(more, t(state.strangers.contains(key) ? "key_use_stranger" : "key_use_hint"));
        p.note(more, node.detail());
        p.calm();
    }

    private void choose(OpenNodes.Mode mode) {
        if (!app.save(app.state().choose(mode, mode == OpenNodes.Mode.PICKED ? key : null))) return;
        app.home(!app.idle() ? "" : t(mode == OpenNodes.Mode.PICKED ? "key_chosen" : "keys_automatic"), Ui.GOOD);
    }
}
