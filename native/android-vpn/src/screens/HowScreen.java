// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;

/** Where the servers come from, why their list grows, and what a check is. Only words, no request. */
public final class HowScreen extends Screen {
    @Override public String title() { return Face.word("how_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        for (String part : new String[]{"from", "grow", "check", "numbers", "empty"}) {
            p.section(page, Face.word("how_" + part));
            p.note(page, Face.word("how_" + part + "_text"));
        }
        HelpTreeScreen.offer(p, p.group(page));
        p.quiet(page, t("risk_title"), () -> app.open(new RiskScreen()));
    }
}
