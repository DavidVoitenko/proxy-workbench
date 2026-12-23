// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** What people use a VPN for: which of it opens through the server in use, and one tap to a server that opens the rest. */
public final class OpensScreen extends Screen {
    private String drawn;
    private String structKey;
    private TextView usualSummary, aiSummary;
    private final List<ServicesScreen.ServiceRow> usualViews = new ArrayList<>();
    private final List<ServicesScreen.ServiceRow> aiViews = new ArrayList<>();

    @Override public String title() { return t("opens_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        usualViews.clear();
        aiViews.clear();
        List<Services.Row> people = ServiceDesk.usual(app), minds = Model.services(app);
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices(), closed = false, known = false;
        for (Services.Row row : people) {
            known |= row.answer != null;
            closed |= through && shut(row);
        }
        drawn = state(people, minds);
        structKey = structure(through, asking, closed, known, people, minds);

        p.lead(page, t(closed ? "opens_tip" : "opens_lead"), false);
        usualSummary = ServicesScreen.summaryHeader(p, ui, page, t(through ? "ai_through" : "ai_from"),
            ServiceFace.summarize(people, asking).text());
        LinearLayout list = p.group(page);
        for (Services.Row row : people) {
            usualViews.add(ServicesScreen.ServiceRow.add(p, ui, list, row, asking,
                through && !asking && shut(row) ? () -> seek(row) : null));
        }
        ServicesScreen.updateSummary(usualSummary, ui, ServiceFace.summarize(people, asking));

        if (asking) {
            LinearLayout bar = p.bare(page, null);
            bar.setMinimumHeight(p.dp(56));
            bar.addView(new Parts.Ring(p), new LinearLayout.LayoutParams(p.dp(36), p.dp(36)));
            TextView words = p.words(bar, t("ai_asking"), 16, 600, ui.text());
            words.setAccessibilityLiveRegion(android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE);
            LinearLayout.LayoutParams lp = Ui.share();
            lp.setMarginStart(p.dp(12));
            words.setLayoutParams(lp);
            p.iconButton(bar, "close", t("cancel"), () -> {
                ServiceDesk.stop();
                redrawHere();
            });
        } else p.main(page, t(known ? "again" : "opens_start"), () -> {
            ServiceDesk.askAll(app);
            redrawHere();
        });

        aiSummary = ServicesScreen.summaryHeader(p, ui, page, t("ai_title"),
            ServiceFace.summarize(minds, asking).text());
        LinearLayout more = p.group(page);
        for (Services.Row row : minds) {
            aiViews.add(ServicesScreen.ServiceRow.add(p, ui, more, row, asking,
                through && !asking && shut(row) ? () -> app.open(new ServicesScreen()) : null));
        }
        ServicesScreen.updateSummary(aiSummary, ui, ServiceFace.summarize(minds, asking));
    }

    private static boolean shut(Services.Row row) { return row.answer != null && row.answer != Services.Answer.WORKS; }

    /** The present connection goes on until the other server is found. */
    private void seek(Services.Row row) {
        app.confirm(t("opens_find", row.name), t("opens_find_yes"), () -> {
            Model.seekSite(app, row.id);
            app.home("", Ui.IDLE);
        });
    }

    private String structure(boolean through, boolean asking, boolean closed, boolean known,
            List<Services.Row> people, List<Services.Row> minds) {
        StringBuilder sb = new StringBuilder().append(through).append(':').append(asking).append(':').append(closed).append(':').append(known);
        for (Services.Row row : people) sb.append(':').append(through && !asking && shut(row) ? 1 : 0);
        for (Services.Row row : minds) sb.append(':').append(through && !asking && shut(row) ? 1 : 0);
        return sb.toString();
    }

    private String state(List<Services.Row> people, List<Services.Row> minds) {
        StringBuilder text = new StringBuilder().append(Model.servicesThroughServer(app)).append(Model.askingServices());
        for (Services.Row row : people) text.append(row.answer);
        for (Services.Row row : minds) text.append(row.answer);
        return text.toString();
    }

    @Override public void refresh() {
        if (drawn == null) return;
        List<Services.Row> people = ServiceDesk.usual(app), minds = Model.services(app);
        String next = state(people, minds);
        if (drawn.equals(next)) return;
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices(), closed = false, known = false;
        for (Services.Row row : people) {
            known |= row.answer != null;
            closed |= through && shut(row);
        }
        String nextStruct = structure(through, asking, closed, known, people, minds);
        if (nextStruct.equals(structKey) && usualViews.size() == people.size() && aiViews.size() == minds.size()) {
            drawn = next;
            for (int i = 0; i < people.size(); i++) usualViews.get(i).update(ui, people.get(i), asking);
            for (int i = 0; i < minds.size(); i++) aiViews.get(i).update(ui, minds.get(i), asking);
            ServicesScreen.updateSummary(usualSummary, ui, ServiceFace.summarize(people, asking));
            ServicesScreen.updateSummary(aiSummary, ui, ServiceFace.summarize(minds, asking));
            return;
        }
        page.post(this::redrawHere);
    }
}
