// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;

/** An address that no app of the device could open: its letters to copy or type, and on a television a code for a phone. */
final class AddressScreen extends Screen {
    private final String name, address;

    AddressScreen(String name, String address) {
        this.name = name;
        this.address = address;
    }

    @Override public String title() { return name; }

    /** The address is not a thing to come back to after Android has stopped the app. */
    @Override public String saved() { return null; }

    @Override public void build() {
        Parts p = new Parts(this);
        boolean tv = Remote.tv(app);
        p.head(title(), false, true);
        p.lead(page, t(tv ? "links_closed_tv" : "links_closed"), false);
        if (tv) p.code(page, address, name, address.replaceFirst("^https://", ""), false);
        p.row(page, "copy", Parts.GREEN, address.replaceFirst("^https://", ""), t("links_copy"), "", () -> app.copy(address));
    }
}
