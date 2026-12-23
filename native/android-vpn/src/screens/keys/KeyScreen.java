// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.view.Gravity;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Kind;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** One server: where it stands, how fast it is, and three things to do with it. */
public final class KeyScreen extends Screen {
    private final String key;

    public KeyScreen(String key) { this.key = key; }

    private OpenNodes.Node node() {
        for (OpenNodes.Node node : app.state().nodes) if (node.key.equals(key)) return node;
        return null;
    }

    @Override public String saved() { return null; }

    @Override public String title() {
        OpenNodes.Node node = node();
        return node == null ? t("servers") : Lang.quoted(Flag.plain(node.name));
    }

    @Override public void build() {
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
        Kind.of(state, node).chip(p, page);
        String status = KeysScreen.status(node);
        if (!status.isEmpty()) p.lead(page, status, true);
        boolean picked = state.index() >= 0 && state.nodes.get(state.index()).key.equals(key);
        p.main(page, t(picked ? "keys_auto" : "key_use"), () -> choose(picked ? OpenNodes.Mode.AUTO : OpenNodes.Mode.PICKED));
        LinearLayout actions = p.group(page);
        ((LinearLayout.LayoutParams) actions.getLayoutParams()).topMargin = p.dp(18);
        p.row(actions, "share", Parts.GREEN, t("share"), () -> app.open(new GiveScreen(key)));
        p.row(actions, "trash", Parts.RED, t("delete"), () -> KeysScreen.delete(app, node, app::onBackPressed));
        LinearLayout more = p.details(page, false);
        boolean stranger = state.strangers.contains(key);
        p.note(more, t(stranger ? "key_use_stranger" : "key_use_hint"));
        if (stranger && Flag.code(node.name) != null && Known.finds().of(key) == null) p.note(more, t("key_claimed"));
        if (node.unverified()) p.note(more, t("key_unverified"));
        p.note(more, node.detail());
        p.calm();
    }

    private void choose(OpenNodes.Mode mode) {
        if (mode == OpenNodes.Mode.PICKED && app.state().strangers.contains(key)) Safety.agree(); // the question before a stranger's server is answered with this
        if (!app.save(app.state().choose(mode, mode == OpenNodes.Mode.PICKED ? key : null))) return;
        app.home(!app.idle() ? "" : t(mode == OpenNodes.Mode.PICKED ? "key_chosen" : "keys_automatic"), Ui.GOOD);
    }
}
