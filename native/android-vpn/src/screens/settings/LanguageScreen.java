// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.LinearLayout;
import java.util.Locale;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Theme;

/** Every language in its own words, so it is found by those who need it. */
public final class LanguageScreen extends Screen {
    @Override public String title() { return t("look_title"); }

    /** Null is the language of the phone: `shown` is the one that it gives. */
    static String name(String code, String shown) {
        if ("in".equals(code == null ? shown : code)) return "Bahasa Indonesia"; // Android says only the name of the country
        Locale locale = Locale.forLanguageTag(code == null ? shown : code);
        String name = locale.getDisplayLanguage(locale);
        return name.substring(0, 1).toUpperCase(locale) + name.substring(1);
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        String now = Locales.chosen(app);
        p.section(page, t("theme"));
        LinearLayout looks = p.group(page);
        for (String choice : Theme.NAMES)
            p.choice(looks, t(choice.equals("dark") ? "theme_dark" : choice.equals("light") ? "theme_light" : "language_phone"), choice.equals(Theme.chosen(app)), () -> {
                Theme.choose(app, choice);
                app.recreate();
            });
        p.section(page, t("language"));
        LinearLayout list = p.group(page);
        row(p, list, null, now == null);
        for (String code : Locales.CODES) row(p, list, code, code.equals(now));
    }

    private void row(Parts p, LinearLayout list, String code, boolean chosen) {
        p.choice(list, code == null ? t("language_phone") : name(code, null), chosen, () -> {
            Locales.choose(app, code);
            app.recreate();
        });
    }
}
