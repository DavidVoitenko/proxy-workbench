// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** The Tor network: whether a search may end with it, the way through it at once, and bridges of the person's own. */
public final class TorScreen extends Screen {
    private String typed; // null until the saved lines are read

    @Override public String title() { return t("help_tor"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "globe", Parts.PURPLE);
        p.lead(page, t("tor_hint"), true);
        p.risk(page, t("way_risk"));
        LinearLayout allow = p.bare(page, null);
        p.tile(allow, "globe", Parts.PURPLE, 46);
        p.text(allow, t("tor_allow"), "");
        p.toggle(allow, Tor.on(app), on -> {
            Tor.on(app, on);
            if (!on) AutoRun.withdrawn(app);
            return true;
        });
        p.main(page, t("tor_now"), () -> Model.first(app, AutoWay.Way.TOR));
        LinearLayout more = p.details(page, typed != null && !typed.isEmpty());
        p.note(more, t("tor_ask_more"));
        p.section(more, t("tor_bridges"));
        p.note(more, t("tor_bridges_hint"));
        Parts.Field lines = p.new Field(more, "link", t("tor_bridges"), "webtunnel …", true);
        if (typed != null) lines.edit.setText(typed);
        else new Thread(() -> { // the file is sealed and slow to open
            String saved = Tor.bridges(app);
            page.post(() -> {
                if (typed != null || app == null || app.top() != this) return;
                typed = saved;
                if (!saved.isEmpty()) redrawHere();
            });
        }, "bridges").start();
        p.second(more, t("save"), () -> {
            String text;
            try {
                text = Tor.tidy(lines.edit.getText().toString());
                Tor.bridges(app, text);
            } catch (OpenNodes.Failure invalid) {
                lines.edit.setError(Problem.text(invalid.code));
                lines.edit.requestFocus();
                return;
            } catch (Exception full) {
                app.say(Problem.text("not_saved"), Ui.BAD);
                return;
            }
            typed = text;
            redrawHere();
            app.say(t("saved"), Ui.GOOD);
        });
        p.calm();
    }
}
