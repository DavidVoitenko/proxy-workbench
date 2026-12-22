// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.Button;
import android.widget.CheckBox;

/** Tools of the earlier versions and settings that most people never need. */
final class ExpertScreen extends Screen {
    private UsbPanel mobile;
    private Button usb;

    @Override String title() { return t("expert_title"); }

    @Override void build() {
        ui.row(page, t("pool_title"), t("pool_hint"), () -> app.open(new PoolScreen()));
        mobile = new UsbPanel(app);
        usb = ui.row(page, t("usb_title"), t("usb_hint"), () -> { if (app.idle()) mobile.open(); });
        ui.row(page, t("bypass_test"), t("bypass_test_hint"), () -> app.open(new TestScreen(true, false)));
        CheckBox quic = ui.check(page, t("quic"), app.state().quic);
        quic.setOnCheckedChangeListener((box, on) -> {
            if (on != app.state().quic && !app.save(app.state().rules(app.state().everything, on))) box.setChecked(app.state().quic);
        });
    }

    @Override void refresh() {
        if (usb == null) return;
        usb.setEnabled(app.idle());
        ui.style(usb, Ui.SECONDARY);
        if (!app.idle()) mobile.stop();
    }

    /** The proxy must never outlive a visible screen. */
    @Override void paused() { if (mobile != null) mobile.stop(); }
}
