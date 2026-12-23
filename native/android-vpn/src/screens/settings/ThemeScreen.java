// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Theme;

/** Dark, light, or as the phone. */
public final class ThemeScreen extends Screen {
    @Override public String title() { return t("theme"); }

    public static String name(String choice) { return Lang.t(choice.equals("dark") ? "theme_dark" : choice.equals("light") ? "theme_light" : "language_phone"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        LinearLayout list = p.group(page);
        for (String choice : Theme.NAMES) p.choice(list, name(choice), choice.equals(Theme.chosen(app)), () -> {
            Theme.choose(app, choice);
            app.recreate();
        });
    }
}
