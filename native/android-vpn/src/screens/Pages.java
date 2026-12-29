// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.net.Uri;
import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.ui.Parts;

/** The rows that lead to the pages of the project. A tap hands the address to Android as any other link. Where nothing can open it, AddressScreen shows it. */
public final class Pages {
    private static final int[] TINTS = {Parts.GREEN, Parts.AZURE, Parts.BLUE, Parts.PURPLE, Parts.PINK, Parts.AMBER, Parts.RED};

    private Pages() { }

    /** A row for each address, in the usual colours of the other rows. */
    public static void rows(Parts p, MainActivity app, LinearLayout group, List<Links.Link> links) {
        for (int i = 0; i < links.size(); i++) row(p, app, group, links.get(i), TINTS[i % TINTS.length]);
    }

    public static void row(Parts p, MainActivity app, LinearLayout group, Links.Link link, int tint) {
        String title = Lang.t(link.title), address = Links.address(link, Lang.t("language_code"));
        p.row(group, link.icon, tint, title, Lang.t(link.hint), "", () -> open(app, title, address));
    }

    /** Only by a tap. Without a browser or a Telegram on the device the address is shown, with a code on a television. */
    public static void open(MainActivity app, String title, String address) {
        try {
            app.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(address)));
        } catch (RuntimeException none) {
            app.open(new AddressScreen(title, address));
        }
    }
}
