// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.LinearLayout;

/** One key: what it is, and what can be done with it. */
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
        return node == null ? t("keys_title") : Lang.quoted(node.name);
    }

    @Override void build() {
        OpenNodes.Node node = node();
        if (node == null) return;
        OpenNodes state = app.state();
        LinearLayout card = ui.card(page);
        ui.label(card, node.detail(), 15);
        ui.note(card, KeysScreen.status(state, node));
        if (state.strangers.contains(key)) ui.message(page, t("public_risk"), Ui.WAIT);
        if (node.unverified()) ui.message(page, t("key_unverified"), Ui.WAIT);
        boolean picked = state.index() >= 0 && state.nodes.get(state.index()).key.equals(key);
        if (picked) ui.button(page, t("keys_auto"), Ui.TONAL, () -> choose(OpenNodes.Mode.AUTO));
        else ui.button(page, t("key_use"), Ui.PRIMARY, () -> choose(OpenNodes.Mode.PICKED));
        ui.note(page, t("key_use_hint"));
        ui.button(page, t("key_give"), Ui.SECONDARY, () -> app.open(new GiveScreen(key)));
        ui.button(page, t("delete"), Ui.DANGER_OUTLINED, () -> {
            OpenNodes now = app.state();
            // Without its last key a running session would go on without a server, and sites would see the person's address.
            if (TunnelService.openSession() && now.mode != OpenNodes.Mode.ALONE && now.nodes.size() == 1) {
                app.say(t("disconnect_first"), Ui.WAIT);
                return;
            }
            app.confirm(t("key_delete_ask", Lang.quoted(node.name)), t("delete"), () -> {
                if (app.save(app.state().remove(key))) app.onBackPressed();
            });
        });
    }

    private void choose(OpenNodes.Mode mode) {
        if (!app.save(app.state().choose(mode, mode == OpenNodes.Mode.PICKED ? key : null))) return;
        app.home(!app.idle() ? "" : t(mode == OpenNodes.Mode.PICKED ? "key_chosen" : "keys_automatic"), Ui.GOOD);
    }
}
