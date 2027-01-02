// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.text.InputFilter;
import android.view.View;
import android.widget.EditText;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OvpnFile;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** A file of OpenVPN that wants a name and a password, or that may lead only into a closed network. ReviewScreen comes next. */
public final class OvpnScreen extends Screen {
    private final OvpnFile file;
    private EditText name, word;
    private String typed = "";

    public OvpnScreen(OvpnFile file) { this.file = file; }

    @Override public String saved() { return null; }

    @Override public String title() { return t("ovpn_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t(file.login ? "ovpn_ask" : "ovpn_inside"), false);
        p.note(page, (file.title().isEmpty() ? "" : Lang.quoted(file.title()) + "\n") + Lang.quoted(file.place()));
        if (file.login) {
            name = field(p, "people", "ovpn_name", false);
            name.setText(typed);
            word = field(p, "lock", "ovpn_password", true);
            if (file.inside) p.note(page, t("ovpn_inside"));
        }
        p.main(page, t("ovpn_next"), this::next);
    }

    private EditText field(Parts p, String sign, String text, boolean secret) {
        Parts.Field field = p.new Field(page, sign, t(text), t(text), false);
        if (secret) field.password();
        field.edit.setFilters(new InputFilter[]{new InputFilter.LengthFilter(1024)});
        field.edit.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        return field.edit;
    }

    private void next() {
        String user = "", password = "";
        if (file.login) {
            if (name.getText().toString().trim().isEmpty()) { Ui.missing(name); return; }
            if (word.length() == 0) { Ui.missing(word); return; }
            user = typed = name.getText().toString().trim();
            password = word.getText().toString();
        }
        try { app.replace(new ReviewScreen(OpenNodes.own(file.nodes(user, password)), null)); }
        catch (OpenNodes.Failure broken) { app.say(Problem.text(broken.code), Ui.BAD); }
    }

    /** The name and the password belong to this page only. */
    @Override public void closed() { typed = ""; }
}
