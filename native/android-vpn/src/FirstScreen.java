// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;

/** No preference is written when this question is dismissed. */
final class FirstScreen extends Screen {
    private boolean fast = true;

    @Override String title() { return t("way_title"); }

    @Override void build() {
        RadioGroup choices = ui.choices(page);
        RadioButton quick = card(choices, t("way_fast"), t("way_risk"));
        RadioButton own = card(choices, t("way_own"), "");
        choices.check(fast ? quick.getId() : own.getId());
        choices.setOnCheckedChangeListener((group, id) -> {
            fast = id == quick.getId();
            paint(quick, "people");
            paint(own, "key");
        });
        paint(quick, "people");
        paint(own, "key");
        if (!app.permitted()) {
            android.widget.TextView note = ui.note(page, t("vpn_permission"));
            note.setGravity(Gravity.CENTER);
            note.setPadding(0, ui.dp(20), 0, ui.dp(6));
        }
        Button go = ui.button(page, t("way_go"), Ui.PRIMARY, () -> {
            if (!app.idle() || !app.readable()) {
                if (!app.idle()) app.home(t("error_busy"), Ui.WAIT);
                return;
            }
            AutoRun.strangers(app, fast);
            app.home("", Ui.IDLE);
            AutoRun.start(app, fast);
        });
        go.setTextSize(19);
        go.setMinimumHeight(ui.dp(56));
        go.setMinHeight(ui.dp(56));
    }

    private RadioButton card(RadioGroup group, String title, String hint) {
        android.text.SpannableStringBuilder text = new android.text.SpannableStringBuilder(title);
        if (!hint.isEmpty()) ui.small(text, "\n" + hint);
        RadioButton button = ui.choice(group, View.generateViewId(), text);
        button.setButtonDrawable(null);
        button.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        button.setTextSize(17);
        ui.medium(button);
        button.setCompoundDrawablePadding(ui.dp(10));
        button.setPaddingRelative(ui.dp(14), ui.dp(17), ui.dp(12), ui.dp(17));
        button.setMinHeight(ui.dp(82));
        ((RadioGroup.LayoutParams) button.getLayoutParams()).bottomMargin = ui.dp(10);
        return button;
    }

    private void paint(RadioButton option, String icon) {
        boolean on = option.isChecked();
        int color = on ? ui.emerald() : ui.muted();
        option.setBackground(ui.panel(on));
        boolean large = app.getResources().getConfiguration().fontScale > 1.4f;
        option.setCompoundDrawablesRelative(large ? null : ui.icon(icon, 31, color), null,
            ui.icon(on ? "selected" : "radio", 23, color), null);
    }
}
