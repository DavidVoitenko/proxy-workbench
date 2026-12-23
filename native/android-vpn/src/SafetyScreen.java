// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/** What this connection has proved, and what the app does about bad servers. How many servers there are is the page ShieldScreen. */
final class SafetyScreen extends Screen {
    private String shown;

    @Override String title() { return t("safe_now"); }

    @Override void build() {
        shown = Safety.version(app);
        Parts p = new Parts(this);
        p.head(title(), false, true);
        Guard.rows(app, page);
        p.calm();
    }

    @Override void refresh() {
        if (shown != null && !shown.equals(Safety.version(app)) && app.top() == this) page.post(() -> { if (!Safety.version(app).equals(shown)) redrawHere(); });
    }
}
