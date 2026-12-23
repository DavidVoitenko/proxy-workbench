// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.widget.TextView;

/** Shares the address of the project, so that the other person gets the newest version from GitHub. Without internet: GiveScreen. */
final class LinkScreen extends Screen {
    @Override String title() { return t("share_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        TextView needs = p.note(p.code(page, Project.PAGE, t("share_code"), t("share_scan"), true), t("share_scan_hint") + "\n" + Project.ADDRESS);
        needs.setTextSize(15);
        needs.setGravity(Gravity.CENTER_HORIZONTAL);
        p.main(page, t("project_send"), () -> app.shareText(Project.message()));
        p.row(page, "help", Parts.AMBER, t("project_closed"), t("project_closed_hint"), "", () -> app.open(new GiveScreen(null)));
        p.calm();
    }
}
