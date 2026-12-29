// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.net.Uri;
import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;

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
        Intent page = new Intent(Intent.ACTION_VIEW, Uri.parse(address));
        try {
            if (Remote.opens(app, page)) {
                app.startActivity(page);
                return;
            }
        } catch (RuntimeException none) { /* the address itself, as below */ }
        app.open(new AddressScreen(title, address));
    }

    /**
     * The same for every other page of the web. Google puts a program on its televisions that takes each link and only says that
     * there is no app for it, so nobody there would see where the button leads. A longer address, such as one with a whole report
     * inside, makes no code for a camera.
     */
    public static boolean instead(MainActivity app, Intent intent) {
        Uri page = intent.getData();
        if (page == null || !Intent.ACTION_VIEW.equals(intent.getAction()) || !"https".equals(page.getScheme())
            || page.toString().length() > Television.ADDRESS || Remote.opens(app, intent)) return false;
        app.open(new AddressScreen(page.getHost(), page.toString()));
        return true;
    }
}
