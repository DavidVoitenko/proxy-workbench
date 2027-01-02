// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.screens.keys.LoadScreen;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.ServiceBadgeView;

/**
 * "Share" in a browser: a site that does not open, or a list of servers. Only the person knows which. Nothing is asked, saved or
 * connected before a tap, and what goes on from here is the name of the site. Only a list needs the whole address.
 */
public final class SharedSiteScreen extends Screen {
    private final String site, list;

    /** `list`: the whole address where it can be one of a list, or null. */
    public SharedSiteScreen(String site, String list) {
        this.site = site;
        this.list = list;
    }

    @Override public String title() { return t("daily_share_title"); }

    /** Not kept over a restart of the app: the address belongs to the person. */
    @Override public String saved() { return null; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        LinearLayout name = p.bare(page, null);
        int side = p.dp(p.large() ? 36 : Parts.TILE);
        name.addView(new ServiceBadgeView(ui, ServiceFace.Sign.of(site), null, false), new LinearLayout.LayoutParams(side, side));
        p.text(name, site, "");
        p.section(page, t("daily_share_choose"));
        p.tall(p.row(page, "globe", Parts.AMBER, t("daily_share_why"), t("daily_share_why_hint"), "", () -> app.replace(new WhyScreen(site))));
        if (WhyScreen.spared(app, site)) p.note(page, t("daily_share_spared"));
        else p.tall(p.row(page, "search", Parts.GREEN, t("daily_share_find"), t(app.idle() ? "daily_share_find_idle" : "daily_share_find_hint"), "",
            () -> WhyScreen.seek(app, site)));
        if (list != null) p.tall(p.row(page, "list", Parts.AZURE, t("daily_share_list"), t("daily_share_list_hint"), "",
            () -> app.replace(new LoadScreen(list, true))));
        p.note(page, t("daily_share_note"));
    }
}
