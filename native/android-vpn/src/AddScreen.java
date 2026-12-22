// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;

/** A key from the clipboard, a QR code, a file or the keyboard. */
final class AddScreen extends Screen {
    private EditText typed;

    @Override String title() { return t("add_key"); }

    @Override void build() {
        LinearLayout tiles = ui.horizontal(page, 8);
        android.content.res.Configuration config = app.getResources().getConfiguration();
        boolean stack = config.fontScale > 1.2f || config.screenWidthDp < 350;
        if (stack) tiles.setOrientation(LinearLayout.VERTICAL);
        tile(tiles, "paste", "tile_paste", "add_paste", 0, () -> {
            String text = app.clipboard();
            if (text.trim().isEmpty()) app.say(t("clipboard_empty"), Ui.WAIT);
            else app.take(text, true);
        });
        tile(tiles, "scan", "tile_scan", "add_scan", 1, () -> app.open(new ScanScreen(null)));
        tile(tiles, "file", "tile_file", "add_file", 2, () -> app.pick("*/*"));
        typed = ui.field(page, "", t("add_typed"), 2);
        ((LinearLayout.LayoutParams) typed.getLayoutParams()).topMargin = ui.dp(24);
        typed.setTooltipText(t("add_hint"));
        typed.setMinLines(1);
        typed.setMinimumHeight(ui.dp(58));
        typed.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        Button add = ui.button(page, t("add"), Ui.PRIMARY, () -> {
            String text = typed.getText().toString();
            if (text.trim().isEmpty()) Ui.missing(typed);
            else app.take(text, true);
        });
        add.setVisibility(View.GONE);
        typed.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                add.setVisibility(s.length() == 0 ? View.GONE : View.VISIBLE);
            }
            @Override public void afterTextChanged(Editable text) { }
        });
        ui.quiet(page, t("no_key"), () -> app.open(new NoKeyScreen()));
    }

    private void tile(LinearLayout tiles, String icon, String name, String description, int index, Runnable action) {
        boolean stack = tiles.getOrientation() == LinearLayout.VERTICAL;
        Button b = ui.quiet(tiles, t(name), action);
        b.setContentDescription(t(description));
        b.setBackground(ui.panel(false));
        b.setTextColor(ui.text());
        b.setTextSize(14);
        b.setPadding(ui.dp(4), ui.dp(12), ui.dp(4), ui.dp(12));
        b.setCompoundDrawablePadding(ui.dp(12));
        LinearLayout.LayoutParams place = stack ? Ui.wide(ui.dp(6)) : Ui.share();
        if (stack) {
            b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
            b.setPaddingRelative(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(14));
            b.setCompoundDrawablesRelative(ui.icon(icon, 26, ui.emerald()), null, null, null);
        } else {
            b.setCompoundDrawables(null, ui.icon(icon, 34, ui.emerald()), null, null);
            b.setMinHeight(ui.dp(112));
            if (index > 0) place.setMarginStart(ui.dp(8));
        }
        b.setLayoutParams(place);
        ui.enter(b, index * 25, false);
    }

    @Override void picked(Uri document) { app.openFile(document); }
}
