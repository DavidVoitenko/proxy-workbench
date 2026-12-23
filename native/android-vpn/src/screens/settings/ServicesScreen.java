// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.graphics.drawable.Drawable;
import android.widget.Button;
import android.widget.LinearLayout;
import java.util.List;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.StepMark;
import org.proxyworkbench.vpn.ui.Ui;

/** AI services such as ChatGPT: which ones the person needs, a server with which they work, and what each one says now. */
public final class ServicesScreen extends Screen {
    private String drawn;       // what the page shows, to draw it again only after a change
    private boolean asked;

    @Override public String title() { return t("ai_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        List<Services.Row> rows = Model.services(app);
        drawn = state(rows);
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices();
        p.lead(page, t("ai_few"), false);
        Parts.Flow chips = p.chips(page);
        int needed = 0, works = 0;
        for (Services.Row row : rows) {
            if (row.needed) needed++;
            if (row.needed && row.answer == Services.Answer.WORKS) works++;
            Drawable tick = row.needed ? p.line("check", 24, p.tints()[Parts.GREEN][2]) : null;
            p.chip(chips, tick, row.name, row.needed, () -> {
                Model.need(app, row.id, !row.needed);
                redrawHere();
            });
        }
        if (needed > 0 && works == needed && through) {
            p.hint(page, "check", t("ai_ready"), Parts.GREEN);
        } else {
            Button seek = p.main(page, t(TunnelService.active >= 0 ? "ai_move" : "ai_seek"), this::seek);
            if (needed == 0) {
                seek.setEnabled(false);
                p.style(seek, Ui.PRIMARY);
            }
        }
        p.note(page, t("ai_free"));

        p.section(page, t(through ? "ai_through" : "ai_from"));
        LinearLayout list = p.group(page);
        for (Services.Row row : rows) answer(p, ui, list, row, asking, null);
        Button again = p.quiet(page, t(asking ? "ai_asking" : "again"), () -> {
            Model.askServices(app);
            redrawHere();
        });
        again.setEnabled(!asking);

        LinearLayout more = p.details(page, false);
        p.note(more, t("ai_means"));
        p.note(more, t("ai_account"));

        // Not by itself where the question would show an address that the person always hides.
        if (!asked && !asking && !Model.servicesWouldShow(app)) page.post(() -> { if (app.top() == this) Model.askServices(app); });
        asked = true;
    }

    /** One service and what it has said. Fixed 2-line height prevents rows from jumping while checking. */
    public static void answer(Parts p, Ui ui, LinearLayout list, Services.Row row, boolean asking, Runnable tap) {
        LinearLayout line = p.bare(list, tap);
        line.setMinimumHeight(p.dp(64));
        Services.Answer said = row.answer;
        boolean works = said == Services.Answer.WORKS;
        boolean checking = said == null && asking;
        boolean silent = said == Services.Answer.SILENT;
        boolean human = said == Services.Answer.HUMAN;
        int tileDp = p.large() ? 36 : Parts.TILE;
        if (checking) {
            StepMark mark = new StepMark(ui, 0);
            mark.active(true);
            int side = p.dp(24);
            android.widget.FrameLayout slot = new android.widget.FrameLayout(p.app);
            slot.addView(mark, new android.widget.FrameLayout.LayoutParams(side, side, android.view.Gravity.CENTER));
            int tileSize = p.dp(tileDp);
            line.addView(slot, new LinearLayout.LayoutParams(tileSize, tileSize));
        } else {
            String icon = works ? "check" : silent ? "warned" : said == null ? "clock" : human ? "help" : "close";
            int tint = works ? Parts.GREEN : silent || human ? Parts.AMBER : said == null ? Parts.BLUE : Parts.RED;
            p.tile(line, icon, tint, tileDp);
        }
        String detail = said != null ? said.text() : asking ? "\u2026" : Lang.t("check_not_yet");
        LinearLayout text = p.text(line, row.name, detail.isEmpty() ? " " : detail);
        if (detail.isEmpty()) text.getChildAt(1).setVisibility(android.view.View.INVISIBLE);
        if (tap != null) p.arrow(line);
    }

    private void seek() {
        if (!app.readable()) return;
        if (app.idle() && !Model.asked(app)) { // the only question of the first connection comes first, and its answer connects with the ticks
            app.open(new FirstScreen());
            return;
        }
        Model.seekServices(app);
        app.home("", Ui.IDLE); // the search and its end are there
    }

    private String state(List<Services.Row> rows) {
        StringBuilder text = new StringBuilder().append(Model.servicesThroughServer(app)).append(Model.askingServices()).append(TunnelService.active >= 0);
        for (Services.Row row : rows) text.append(row.id).append(row.needed).append(row.answer);
        return text.toString();
    }

    @Override public void refresh() {
        if (drawn != null && !drawn.equals(state(Model.services(app)))) page.post(this::redrawHere);
    }
}
