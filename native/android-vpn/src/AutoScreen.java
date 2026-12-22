// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.widget.LinearLayout;

/** The VPN comes back by itself after a restart of the phone. Android can do more, and has a page of its own for it. */
final class AutoScreen extends Screen {
    @Override String title() { return t("auto_title"); }

    static boolean on(Context context) { return context.getSharedPreferences("screen", Context.MODE_PRIVATE).getBoolean("restart", false); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "power", Parts.GREEN);
        LinearLayout row = p.tall(p.bare(page, null));
        p.tile(row, "phone", Parts.GREEN, 46);
        p.text(row, t("auto_restart"), t("auto_restart_hint"));
        p.toggle(row, on(app), on -> {
            app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putBoolean("restart", on).apply();
            return true;
        });
        p.tall(p.row(page, "shield", Parts.AZURE, t("auto_android"), t("auto_android_hint"), "", app::vpnSettings));
        p.calm();
    }
}
