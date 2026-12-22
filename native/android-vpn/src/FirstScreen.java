// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The only question before the first connection. A tap on an answer connects. Nothing is written when it is dismissed. */
final class FirstScreen extends Screen {
    @Override String title() { return t("way_title"); }

    @Override void build() {
        if (!app.permitted()) {
            TextView note = ui.note(page, t("vpn_permission"));
            note.setPadding(ui.dp(4), 0, ui.dp(4), ui.dp(6));
        }
        card("people", t("way_fast"), t("way_risk"), true);
        card("key", t("way_own"), "", false);
    }

    private void card(String icon, String title, String hint, boolean strangers) {
        android.text.SpannableStringBuilder text = new android.text.SpannableStringBuilder(title);
        if (!hint.isEmpty()) ui.small(text, "\n" + hint);
        Button card = ui.button(page, "", () -> choose(strangers));
        card.setText(text);
        card.setTextColor(ui.text());
        card.setTextSize(17);
        ui.medium(card);
        card.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        card.setPaddingRelative(ui.dp(16), ui.dp(18), ui.dp(12), ui.dp(18));
        card.setMinHeight(ui.dp(84));
        card.setCompoundDrawablePadding(ui.dp(14));
        boolean large = app.getResources().getConfiguration().fontScale > 1.4f;
        card.setCompoundDrawablesRelative(large ? null : ui.icon(icon, 31, ui.emerald()), null, ui.icon("next", 20, ui.muted()), null);
        card.setBackground(new RippleDrawable(ColorStateList.valueOf(ui.dark ? 0x3334D399 : 0x24059669), ui.panel(false), null));
        ((LinearLayout.LayoutParams) card.getLayoutParams()).topMargin = ui.dp(12);
    }

    private void choose(boolean strangers) {
        if (!app.idle() || !app.readable()) {
            if (!app.idle()) app.home(t("error_busy"), Ui.WAIT);
            return;
        }
        AutoRun.strangers(app, strangers);
        app.home("", Ui.IDLE);
        AutoRun.start(app, strangers);
    }
}
