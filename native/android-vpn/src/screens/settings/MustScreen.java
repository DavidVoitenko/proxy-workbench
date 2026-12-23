// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** The sites that have to open. Only a server that opens all of them is taken. */
public final class MustScreen extends Screen {
    @Override public String title() { return t("must_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("must_lead"), false);
        Parts.Field sites = p.new Field(page, "globe", t("routes_sites_list"), "example.org", true);
        sites.edit.setText(String.join("\n", OpenNodes.spoken(Model.mustOpen(app))));
        p.main(page, t("must_find"), () -> save(sites));
        if (Model.mustOpen(app).isEmpty()) p.note(page, t("polish_must_next"));
    }

    private void save(Parts.Field field) {
        List<String> list;
        try { list = OpenNodes.typed(field.edit.getText().toString()); }
        catch (OpenNodes.Failure invalid) {
            wrong(field, t("error_site"));
            return;
        }
        if (list.size() > Must.MOST) wrong(field, t("must_many"));
        else if (list.isEmpty() && Model.mustOpen(app).isEmpty()) wrong(field, t("error_site"));
        else {
            Model.mustOpen(app, list);
            if (list.isEmpty()) app.say(t("saved"), Ui.GOOD);
            else seek(app);
        }
    }

    private static void wrong(Parts.Field field, String words) {
        field.edit.setError(words);
        field.edit.requestFocus();
    }

    /** What runs goes on until a server is found that opens them. */
    static void seek(MainActivity app) {
        app.home("", Ui.IDLE);
        if (Model.asked(app)) Model.seekServices(app);
        else app.open(new FirstScreen()); // the answer starts the search
    }
}
