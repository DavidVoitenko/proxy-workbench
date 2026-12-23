// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.Button;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** All sites through the server, or only the blocked ones. */
public final class RoutesScreen extends Screen {
    @Override public String title() { return t("menu_sites"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        OpenNodes state = app.state();
        // Without a server no choice here hides anybody.
        if (state.mode == OpenNodes.Mode.ALONE) p.hint(page, "help", t("routes_alone"), Parts.AMBER);
        p.answer(page, "globe", "open", t("routes_all"), t("routes_all_hint"), state.everything, () -> choose(true));
        p.answer(page, "lock", "blocked", t("routes_blocked"), t("routes_blocked_hint"), !state.everything, () -> choose(false));
        LinearLayout hide = p.tall(p.bare(page, null));
        p.tile(hide, "shield", Parts.AZURE, 46);
        p.text(hide, t("routes_hide"), t("routes_hide_hint"));
        p.toggle(hide, Model.alwaysHide(app), on -> {
            if (!Model.alwaysHide(app, on)) return false;
            if (app.top() == this) page.post(this::redrawHere); // it also takes all sites through the server
            return true;
        });
        // The app can close the internet only while it runs itself.
        if (Model.alwaysHide(app) && !TunnelService.lockdown()) p.row(page, "power", Parts.AZURE, t("routes_lock"), t("routes_lock_hint"), "", () -> app.open(new AutoScreen()));

        LinearLayout more = p.details(page, !state.sites.isEmpty());
        p.section(more, t("routes_sites"));
        p.note(more, t("routes_sites_hint"));
        Parts.Field sites = p.new Field(more, "globe", t("routes_sites_list"), "example.com", true);
        sites.edit.setText(String.join("\n", state.sites));
        Button save = p.second(more, t("save"), () -> {
            OpenNodes next;
            try { next = app.state().details(sites.edit.getText().toString(), app.state().outside); }
            catch (OpenNodes.Failure invalid) {
                sites.edit.setError(t("error_site"));
                sites.edit.requestFocus();
                return;
            }
            if (app.save(next)) app.say(t("saved"), Ui.GOOD);
        });
        save.setTextColor(ui.accent());
    }

    private void choose(boolean everything) {
        if (everything != Model.everything(app) && Model.everything(app, everything) && app.top() == this) redrawHere();
    }
}
