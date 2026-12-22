// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.widget.EditText;

/** A key from the clipboard, a QR code, a file or the keyboard. */
final class AddScreen extends Screen {
    private EditText typed;

    @Override String title() { return t("add_key"); }

    @Override void build() {
        ui.label(page, t("add_hint"), 16);
        ui.button(page, t("add_paste"), Ui.PRIMARY, () -> {
            String text = app.clipboard();
            if (text.trim().isEmpty()) app.say(t("clipboard_empty"), Ui.WAIT);
            else app.take(text, true);
        });
        ui.button(page, t("add_scan"), Ui.TONAL, () -> app.open(new ScanScreen(null)));
        ui.button(page, t("add_file"), Ui.TONAL, () -> app.pick("*/*"));
        ui.divider(page);
        typed = ui.field(page, t("add_typed"), "vless://…", 2);
        ui.button(page, t("add"), Ui.SECONDARY, () -> {
            String text = typed.getText().toString();
            if (text.trim().isEmpty()) typed.requestFocus();
            else app.take(text, true);
        });
        ui.divider(page);
        ui.button(page, t("no_key"), Ui.SECONDARY, () -> app.open(new NoKeyScreen()));
    }

    @Override void picked(Uri document) { app.openFile(document); }
}
