// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.net.Uri;
import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** "My own proxy": what the person has added, and one field that takes a line of a seller, a link or a whole list. */
public final class AddScreen extends Screen {
    private static final int SHOWN = 4;

    /** True from a tap here until the page is left, so ReviewScreen knows that the person and no other app has given the text. */
    public static boolean given;
    /** The tap was on "check and connect", so a server that answers needs no second one. */
    public static boolean direct;
    /** The person has chosen this very server, so others that are saved already do not carry the connection. */
    public static boolean alone;

    private String typed = "";

    @Override public String title() { return t("help_own_server"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (app.store == null) {
            app.readable();
            p.danger(page, t("keys_delete_all"), () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> KeysScreen.clear(app)));
            return;
        }
        OpenNodes state = app.state();
        List<OpenNodes.Node> own = KeysScreen.own(state);
        if (own.isEmpty()) {
            p.lead(page, t("own_lead"), false);
        } else {
            LinearLayout mine = p.group(page);
            for (OpenNodes.Node node : own.subList(0, Math.min(SHOWN, own.size())))
                KeysScreen.server(p, mine, state, node, () -> app.open(new KeyScreen(node.key)));
            p.row(mine, "list", Parts.AZURE, t("own_all"), "", Lang.number(own.size()), () -> app.open(new KeysScreen()));
        }
        if (ui.tv) { // a line of a server has sixty signs and more, and a remote control needs several presses for each
            LinearLayout phone = p.row(page, "phone", Parts.GREEN, t("tv_phone"), t("tv_phone_hint"), "", () -> app.open(new TypeScreen()));
            phone.setFocusedByDefault(true);
        }
        p.section(page, t("own_line"));
        Parts.Field line = p.new Field(page, "link", t("own_line"), "vless://\u2026  \u00B7  203.0.113.7:8000:user:pass", true);
        line.edit.setText(typed);
        line.edit.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(android.text.Editable text) { typed = text.toString(); }
        });
        line.paste(() -> app.clipboard(line.edit::setText));
        p.pair(page, t("own_check"), () -> {
            String text = line.text();
            if (text.isEmpty()) Ui.missing(line.edit);
            else {
                given = direct = true;
                app.take(text, true);
            }
        }, "scan", t("add_scan"), () -> app.open(new ScanScreen(null)));
        p.quiet(page, t("pool_open_file"), () -> app.pick("*/*"));
        p.note(page, t("own_file_hint")).setGravity(android.view.Gravity.CENTER);
    }

    /** Whatever was copied. The next page says what it is before anything is saved. */
    public static void paste(MainActivity app) {
        app.clipboard(text -> {
            given = true;
            app.take(text, true);
        });
    }

    @Override public void leave() {
        given = direct = alone = false;
        super.leave();
    }

    /** The line holds a password. */
    @Override public void closed() { typed = ""; }

    @Override public void picked(Uri document) { app.openFile(document); }
}
