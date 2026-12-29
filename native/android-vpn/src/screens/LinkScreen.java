// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.widget.TextView;
import org.proxyworkbench.vpn.screens.keys.GiveScreen;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.state.Project;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.ui.Parts;

/** Shares the address of the project, so that the other person gets the newest version from GitHub. Without internet: GiveScreen. */
public final class LinkScreen extends Screen {
    @Override public String title() { return t("share_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        TextView needs = p.note(p.code(page, Project.PAGE, t("share_code"), t("share_scan"), true), t("share_scan_hint") + "\n" + Project.ADDRESS);
        needs.setTextSize(Television.letters(14, ui.tv));
        needs.setGravity(Gravity.CENTER_HORIZONTAL);
        p.main(page, t("project_send"), () -> app.shareText(Project.message()));
        p.row(page, "help", Parts.AMBER, t("project_closed"), t("project_closed_hint"), "", () -> app.open(new GiveScreen(null)));
        p.section(page, t("links_iphone"));
        Pages.rows(p, app, p.group(page), Links.FOR_IPHONE);
    }
}
