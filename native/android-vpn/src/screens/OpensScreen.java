// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** What people use a VPN for: which of it opens through the server in use, and one tap to a server that opens the rest. */
public final class OpensScreen extends Screen {
    private String drawn;       // what the page shows, to draw it again only after a change

    @Override public String title() { return t("opens_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        List<Services.Row> people = ServiceDesk.usual(app), minds = Model.services(app);
        drawn = state(people, minds);
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices(), closed = false, known = false;
        for (Services.Row row : people) {
            known |= row.answer != null;
            closed |= through && shut(row);
        }
        p.lead(page, t(closed ? "opens_tip" : "opens_lead"), false);
        p.section(page, t(through ? "ai_through" : "ai_from"));
        LinearLayout list = p.group(page);
        for (Services.Row row : people)
            ServicesScreen.answer(p, ui, list, row, asking, through && !asking && shut(row) ? () -> seek(row) : null);
        if (asking) p.busy(page, t("ai_asking"), () -> {
            ServiceDesk.stop();
            redrawHere();
        });
        else p.main(page, t(known ? "again" : "opens_start"), () -> {
            ServiceDesk.askAll(app);
            redrawHere();
        });
        p.section(page, t("ai_title"));
        LinearLayout more = p.group(page);
        for (Services.Row row : minds)
            ServicesScreen.answer(p, ui, more, row, asking, through && !asking && shut(row) ? () -> app.open(new ServicesScreen()) : null);
    }

    private static boolean shut(Services.Row row) { return row.answer != null && row.answer != Services.Answer.WORKS; }

    /** The present connection goes on until the other server is found. */
    private void seek(Services.Row row) {
        app.confirm(t("opens_find", row.name), t("opens_find_yes"), () -> {
            Model.seekSite(app, row.id);
            app.home("", Ui.IDLE); // the search and its end are there
        });
    }

    private String state(List<Services.Row> people, List<Services.Row> minds) {
        StringBuilder text = new StringBuilder().append(Model.servicesThroughServer(app)).append(Model.askingServices());
        for (Services.Row row : people) text.append(row.answer);
        for (Services.Row row : minds) text.append(row.answer);
        return text.toString();
    }

    @Override public void refresh() {
        if (drawn != null && !drawn.equals(state(ServiceDesk.usual(app), Model.services(app)))) page.post(this::redrawHere);
    }
}
