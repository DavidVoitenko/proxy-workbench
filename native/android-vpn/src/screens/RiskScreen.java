// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** How safe is it: who sees what with every kind of server, what nobody can promise, and what to do afterwards. Only words, no request. */
public final class RiskScreen extends Screen {
    private Parts p;

    @Override public String title() { return t("risk_title"); }

    @Override public void build() {
        p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("risk_lead"), false);
        // Whoever reads this about the bank wants to pay a bill now, without losing the VPN for the rest.
        p.row(page, "apps", Parts.GREEN, t("home_bank"), t("apps_lead"), "", () -> app.open(new AppsScreen()));

        p.section(page, t("risk_who"));
        way("people", Parts.AMBER, t("risk_free"), t("risk_free_sees"), t("risk_free_good"), t("risk_free_never"));
        way("swap", Parts.AMBER, t("risk_proxy"), t("risk_proxy_sees"), t("risk_proxy_good"), t("risk_free_never"));
        way("star", Parts.BLUE, t("risk_paid"), t("risk_paid_sees"), t("risk_paid_good"), t("risk_paid_never"));
        way("server", Parts.GREEN, t("risk_own"), t("risk_own_sees"), t("risk_own_good"), t("risk_own_never"));
        way("direct", Parts.AZURE, t("risk_none"), t("risk_none_sees"), t("risk_none_good"), t("risk_none_never"));
        p.note(page, t("risk_who_note"));
        p.second(page, t("help_own_server"), () -> app.open(new AddScreen()));

        p.section(page, t("risk_protects"));
        p.row(p.group(page), "guard", Parts.GREEN, t("seal_risk"), t("seal_risk_hint"), "", () -> app.open(new ShieldScreen()));
        shield("lock", t("risk_lock"), t("risk_lock_text"));
        shield("close", t("risk_plain"), t("risk_plain_text"));
        shield("double", t("risk_two"), t("risk_two_text"));
        shield("check", t("risk_forged"), t("risk_forged_text"));

        p.section(page, t("risk_limits"));
        list(t("risk_limits_owner"), t("risk_limits_sites"), t("risk_limits_copied"), t("risk_limits_account"), t("risk_limits_files"), t("risk_limits_vpn"));

        p.section(page, t("risk_after"));
        LinearLayout steps = p.group(page);
        String[] after = {t("risk_after_1"), t("risk_after_2"), t("risk_after_3"), t("risk_after_4"), t("risk_after_5")};
        for (int i = 0; i < after.length; i++) p.step(steps, i + 1, after[i]);
        p.note(page, t("risk_after_note"));

        p.section(page, t("risk_rules"));
        list(t("risk_rules_law"), t("risk_rules_fair"), t("risk_rules_licence"));
    }

    /** One kind of server with three answers. */
    private void way(String icon, int tint, String name, String sees, String good, String never) {
        LinearLayout card = p.card(page), head = new LinearLayout(app);
        head.setGravity(android.view.Gravity.CENTER_VERTICAL);
        card.addView(head, Ui.wide(0));
        p.tile(head, icon, tint, p.large() ? 36 : Parts.TILE);
        p.text(head, name, "");
        fact(card, t("risk_sees"), sees, ui.text());
        fact(card, t("risk_good"), good, ui.text());
        fact(card, t("risk_never"), never, ui.warn());
    }

    private void fact(LinearLayout card, String question, String answer, int color) {
        p.words(card, question, 15, 500, ui.muted()).setPadding(0, p.dp(12), 0, p.dp(4));
        TextView view = p.words(card, answer, 16, 450, color);
        view.setLineSpacing(0, 1.15f);
        view.setContentDescription(question + ": " + answer);
    }

    private void shield(String icon, String name, String text) {
        LinearLayout row = p.tall(p.bare(page, null));
        p.tile(row, icon, Parts.GREEN, p.large() ? 36 : Parts.TILE);
        p.text(row, name, text);
    }

    private void list(String... sentences) {
        LinearLayout card = p.card(page);
        for (int i = 0; i < sentences.length; i++) {
            TextView view = p.words(card, sentences[i], 16, 400, ui.text());
            view.setLineSpacing(0, 1.15f);
            view.setPadding(0, p.dp(i == 0 ? 0 : 12), 0, 0);
        }
    }
}
