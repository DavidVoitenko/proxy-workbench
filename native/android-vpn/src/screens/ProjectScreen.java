// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.state.Invite;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.state.Project;
import org.proxyworkbench.vpn.ui.Parts;

/** The project behind the app, and every way to take part in it. What needs an account stands below the words about it. None gives anything back in the app. */
final class ProjectScreen extends Screen {
    @Override public String title() { return t("project_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("project_lead"), false);

        p.section(page, t("project_open"));
        LinearLayout open = p.group(page);
        p.row(open, "share", Parts.GREEN, t("project_tell"), () -> app.open(new LinkScreen()));
        door(p, open, "update", Parts.AZURE, "project_versions", "", Project.VERSIONS);
        door(p, open, "link", Parts.BLUE, "project_code", "", Project.PAGE);

        p.section(page, t("links_title"));
        Pages.rows(p, app, p.group(page), Links.ALL);

        p.section(page, t("project_account"));
        p.note(page, Lang.join(t("project_public"), t("project_safer"))); // before the first tap
        LinearLayout account = p.group(page);
        door(p, account, "star", Parts.AMBER, "project_star", "project_star_hint", Project.PAGE);
        p.row(account, "report", Parts.PURPLE, t("menu_report"), t("project_report"), "", () -> app.open(new ReportScreen()));
        door(p, account, "check", Parts.GREEN, "project_vote", "project_vote_hint", Project.IDEAS);
        door(p, account, "language", Parts.PINK, "project_words", "project_words_hint", Project.WORDS);
        door(p, account, "list", Parts.AZURE, "project_list", "project_list_hint", Project.LIST);
        door(p, account, "help", Parts.RED, "project_bug", "", Project.bugOf(app.version()));

        TextView about = p.note(page, "Workbench VPN " + app.version() + "\n" + t("license"));
        about.setGravity(Gravity.START);
        about.setTextAlignment(android.view.View.TEXT_ALIGNMENT_VIEW_START);
        about.setPadding(0, p.dp(16), 0, 0);
    }

    private void door(Parts p, LinearLayout group, String icon, int tint, String title, String hint, String address) {
        p.row(group, icon, tint, t(title), hint.isEmpty() ? "" : t(hint), "", () -> Invite.open(app, address));
    }
}
