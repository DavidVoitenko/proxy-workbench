// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.widget.LinearLayout;
import java.util.List;

/** "Own server": the servers that the person has brought, and three ways to bring one. */
final class AddScreen extends Screen {
    private static final int SHOWN = 4;

    /** True from a tap here until the page is left, so ReviewScreen knows that the person and no other app has given the text. */
    static boolean given;

    @Override String title() { return t("own_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        if (app.store == null) {
            app.readable();
            p.art(page, "server", 190);
            p.danger(page, t("keys_delete_all"), () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> KeysScreen.clear(app)));
            p.calm();
            return;
        }
        OpenNodes state = app.state();
        List<OpenNodes.Node> own = KeysScreen.own(state);
        p.art(page, "server", own.isEmpty() ? p.narrow() ? 176 : 214 : 130);
        if (own.isEmpty()) {
            p.lead(page, t("own_lead"), true);
        } else {
            LinearLayout mine = p.group(page);
            for (OpenNodes.Node node : own.subList(0, Math.min(SHOWN, own.size())))
                KeysScreen.server(p, mine, state, node, () -> app.open(new KeyScreen(node.key)));
            p.row(mine, "list", Parts.AZURE, t("own_all"), "", String.valueOf(own.size()), () -> app.open(new KeysScreen()));
            p.section(page, t("own_add"));
        }
        LinearLayout ways = p.group(page);
        p.row(ways, "mail", Parts.GREEN, t("own_bought"), t("own_bought_hint"), "", () -> app.open(new LinkScreen(false)));
        p.row(ways, "code", Parts.GREEN, t("own_friend"), t("own_friend_hint"), "", () -> app.open(new ScanScreen(null)));
        p.row(ways, "link", Parts.GREEN, t("own_proxy"), t("own_proxy_hint"), "", () -> app.open(new LinkScreen(true)));
        p.pair(page, t("own_paste"), () -> paste(app), "scan", t("add_scan"), () -> app.open(new ScanScreen(null)));
        if (own.isEmpty()) p.calm();
    }

    /** Whatever was copied. The next page says what it is before anything is saved. */
    static void paste(MainActivity app) {
        app.clipboard(text -> {
            given = true;
            app.take(text, true);
        });
    }

    @Override void leave() {
        given = false;
        super.leave();
    }

    @Override void picked(Uri document) { app.openFile(document); }
}
