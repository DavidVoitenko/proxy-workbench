// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.os.SystemClock;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.FamilyAddress;
import org.proxyworkbench.vpn.servers.LastChange;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.ui.Parts;

/** The signed message about a new address of a shared server: what changes, and a button that changes it. */
public final class MovedScreen extends Screen {
    private final FamilyAddress change;

    public MovedScreen(FamilyAddress change) { this.change = change; }

    @Override public String saved() { return null; }

    @Override public String title() { return t("family_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (change.moved.isEmpty()) {
            p.hint(page, "check", t("family_known"), Parts.GREEN);
            p.main(page, t("servers"), () -> app.replace(new KeysScreen()));
            return;
        }
        p.lead(page, t("family_move", change.place), false);
        LinearLayout card = p.card(page);
        for (OpenNodes.Node old : change.back.values()) p.note(card, old.detail());
        for (OpenNodes.Node next : change.moved.values()) p.hint(card, "check", next.detail(), Parts.GREEN);
        p.main(page, t("family_move_apply"), this::apply);
        p.quiet(page, t("cancel"), app::onBackPressed);
    }

    private void apply() {
        OpenNodes now = app.state();
        int found = 0;
        for (OpenNodes.Node node : now.nodes) {
            if (change.back.containsKey(node.key)) {
                app.say(t("error_generic"), org.proxyworkbench.vpn.ui.Ui.BAD);
                return;
            }
            if (change.moved.containsKey(node.key)) found++;
        }
        if (found != change.moved.size()) {
            app.say(t("error_generic"), org.proxyworkbench.vpn.ui.Ui.BAD);
            return;
        }
        if (!app.save(now.moved(change.moved))) return;
        String file = OpenStore.secret(app, FamilyAddress.FILE);
        try { OpenStore.secret(app, FamilyAddress.FILE, change.remember(file)); }
        catch (Exception unwritable) { /* only the order of two messages is not kept then */ }
        LastChange.moved(change, file, SystemClock.elapsedRealtime());
        app.replace(new FamilyScreen(null)); // it says so and has the way back
    }
}
