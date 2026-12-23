// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.view.View;
import org.proxyworkbench.vpn.screens.NoKeyScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.TestScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.usb.UsbPanel;

/** Tools of the earlier versions and settings that most people never need. */
public final class ExpertScreen extends Screen {
    private UsbPanel mobile;
    private View usb;

    @Override public String title() { return t("expert_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        android.widget.LinearLayout servers = p.group(page);
        p.row(servers, "list", Parts.BLUE, t("servers"), "", Lang.number(app.state().nodes.size()), () -> app.open(new KeysScreen()));
        p.row(servers, "pool", Parts.PURPLE, t("pool_title"), t("pool_hint"), "", () -> app.open(new PoolScreen()));
        mobile = new UsbPanel(app);
        usb = p.row(servers, "usb", Parts.AZURE, t("usb_title"), t("usb_hint"), "", () -> { if (app.idle()) mobile.open(); });
        p.row(servers, "share", Parts.GREEN, t("help_ask_friend"), () -> app.open(new NoKeyScreen()));
        p.row(servers, "direct", Parts.GREEN, t("bypass_test"), String.join(", ", Health.SITES), "", () -> app.open(new TestScreen(true, false)));
        android.widget.LinearLayout options = p.group(page);
        android.widget.LinearLayout strangers = p.bare(options, null);
        p.tile(strangers, "people", Parts.AMBER, 46);
        p.text(strangers, t("menu_public"), t("menu_public_hint"));
        Parts.Toggle[] others = new Parts.Toggle[1];
        others[0] = p.toggle(strangers, Model.others(app), on -> {
            if (!on) {
                Model.agree(app, false);
                return true;
            }
            app.confirm(t("public_risk"), t("allow_public"), () -> {
                Model.agree(app, true);
                others[0].set(true);
            });
            return false; // the window decides
        });
        android.widget.LinearLayout quic = p.bare(options, null);
        p.tile(quic, "bolt", Parts.GREEN, 46);
        p.text(quic, "QUIC (UDP 443)", t("quic"));
        p.toggle(quic, app.state().quic, on -> app.save(app.state().rules(app.state().everything, on)));
    }

    @Override public void refresh() {
        if (usb == null) return;
        usb.setEnabled(app.idle());
        usb.setAlpha(app.idle() ? 1 : .5f);
        if (!app.idle()) mobile.stop();
    }

    /** The proxy must never outlive a visible screen. */
    @Override public void paused() { if (mobile != null) mobile.stop(); }
}
