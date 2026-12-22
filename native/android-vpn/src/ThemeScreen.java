// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.LinearLayout;

/** Dark, light, or as the phone. */
final class ThemeScreen extends Screen {
    @Override String title() { return t("theme"); }

    static String name(String choice) { return Lang.t(choice.equals("dark") ? "theme_dark" : choice.equals("light") ? "theme_light" : "language_phone"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        LinearLayout list = p.group(page);
        for (String choice : Theme.NAMES) p.choice(list, name(choice), choice.equals(Theme.chosen(app)), () -> {
            Theme.choose(app, choice);
            app.recreate();
        });
    }
}
