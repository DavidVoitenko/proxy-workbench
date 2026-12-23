// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.LinearLayout;

/** The country of the first server. The second one has the country of the main page. */
final class FirstServerScreen extends Screen {
    @Override String title() { return t("guard_first"); }
    @Override String saved() { return null; }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("guard_first_hint"), false);
        String now = Shield.first(app), other = Model.country(app);
        LinearLayout list = p.group(page);
        p.choice(list, t("guard_any"), now == null, () -> take(null));
        for (Countries.Country item : Model.countries(app))
            if (!item.code.equals(other)) p.choice(list, item.name(), item.code.equals(now), () -> take(item.code));
    }

    private void take(String code) {
        Shield.first(app, code);
        app.onBackPressed();
    }
}
