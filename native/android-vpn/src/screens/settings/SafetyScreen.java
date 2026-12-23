// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.ui.Guard;
import org.proxyworkbench.vpn.ui.Parts;

/** What this connection has proved, and what the app does about bad servers. How many servers there are is the page ShieldScreen. */
public final class SafetyScreen extends Screen {
    private String shown;

    @Override public String title() { return t("safe_now"); }

    @Override public void build() {
        shown = Safety.version(app);
        Parts p = new Parts(this);
        p.head(title(), false, true);
        Guard.rows(app, page);
        p.calm();
    }

    @Override public void refresh() {
        if (shown != null && !shown.equals(Safety.version(app)) && app.top() == this) page.post(() -> { if (!Safety.version(app).equals(shown)) redrawHere(); });
    }
}
