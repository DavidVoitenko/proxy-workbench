// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.ServiceBadgeView;
import org.proxyworkbench.vpn.ui.Ui;

/** AI services such as ChatGPT: which ones the person needs, a server with which they work, and what each one says now. */
public final class ServicesScreen extends Screen {
    private String drawn;
    private String structKey;
    private boolean asked;
    private TextView summaryView;
    private final List<ServiceRow> rowViews = new ArrayList<>();

    @Override public String title() { return t("ai_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        rowViews.clear();
        List<Services.Row> rows = Model.services(app);
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices();
        drawn = state(rows);
        structKey = structure(rows, through, asking);
        p.lead(page, t("ai_few"), false);
        Parts.Flow chips = p.chips(page);
        int needed = 0, works = 0;
        for (Services.Row row : rows) {
            if (row.needed) needed++;
            if (row.needed && row.answer == Services.Answer.WORKS) works++;
            Drawable icon = ServiceBadgeView.drawable(ui, ServiceFace.Sign.of(row.id),
                row.needed ? ServiceFace.Badge.OPENED : null, 22);
            p.chip(chips, icon, row.name, row.needed, () -> {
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
                p.note(page, t("polish_ai_pick_first"));
            }
        }
        p.note(page, t("ai_free"));

        summaryView = summaryHeader(p, ui, page, t(through ? "ai_through" : "ai_from"),
            ServiceFace.summarize(rows, asking).text());
        LinearLayout list = p.group(page);
        for (Services.Row row : rows) rowViews.add(ServiceRow.add(p, ui, list, row, asking, null));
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

    /** Section title paired with a calm live summary such as "6 of 8 open". */
    public static TextView summaryHeader(Parts p, Ui ui, LinearLayout parent, String title, String summary) {
        if (p.large()) {
            p.section(parent, title);
            TextView count = p.words(parent, summary, 14, 600, ui.muted());
            count.setFontFeatureSettings("tnum");
            count.setPadding(0, p.dp(2), 0, p.dp(4));
            count.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            count.setVisibility(summary.isEmpty() ? View.GONE : View.VISIBLE);
            return count;
        }
        LinearLayout header = new LinearLayout(p.app);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBaselineAligned(false);
        header.setPadding(0, p.dp(20), 0, p.dp(4));
        TextView heading = p.words(header, title, 17, 700, p.dark ? 0xFFD9E6E3 : 0xFF23443A);
        heading.setAccessibilityHeading(true);
        heading.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        heading.setLayoutParams(Ui.share());
        TextView count = p.words(header, summary, 14, 600, ui.muted());
        count.setFontFeatureSettings("tnum");
        count.setGravity(Gravity.END);
        count.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        count.setPaddingRelative(p.dp(12), 0, 0, 0);
        count.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        count.setVisibility(summary.isEmpty() ? View.GONE : View.VISIBLE);
        parent.addView(header, Ui.wide(0));
        return count;
    }

    public static void updateSummary(TextView view, Ui ui, ServiceFace.Summary summary) {
        if (view == null) return;
        String text = summary.text();
        Ui.put(view, text);
        view.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        int color = summary.checked > 0 && summary.opened == summary.total ? ui.good() : ui.muted();
        view.setTextColor(color);
    }

    /** One service row with its own sign, corner badge, and calm in-place updates. */
    public static final class ServiceRow {
        public final LinearLayout line;
        public final ServiceBadgeView badgeView;
        public final TextView detailView;
        private ImageView arrowView;
        public final String id;

        private ServiceRow(LinearLayout line, ServiceBadgeView badgeView, TextView detailView, ImageView arrowView, String id) {
            this.line = line;
            this.badgeView = badgeView;
            this.detailView = detailView;
            this.arrowView = arrowView;
            this.id = id;
        }

        public static ServiceRow add(Parts p, Ui ui, LinearLayout list, Services.Row row, boolean asking, Runnable tap) {
            LinearLayout line = p.bare(list, tap);
            line.setMinimumHeight(p.dp(64));
            ServiceFace.Badge badge = ServiceFace.badge(row.answer, asking);
            int tileDp = p.large() ? 36 : Parts.TILE;
            ServiceBadgeView icon = new ServiceBadgeView(ui, ServiceFace.Sign.of(row.id), badge, false);
            line.addView(icon, new LinearLayout.LayoutParams(p.dp(tileDp), p.dp(tileDp)));
            String detail = ServiceFace.statusText(row.answer, asking);
            LinearLayout text = p.text(line, row.name, detail);
            TextView detailView = (TextView) text.getChildAt(1);
            detailView.setTextColor(detailColor(ui, badge));
            ImageView arrow = null;
            if (tap != null) {
                p.arrow(line);
                arrow = (ImageView) line.getChildAt(line.getChildCount() - 1);
            }
            return new ServiceRow(line, icon, detailView, arrow, row.id);
        }

        public void update(Ui ui, Services.Row row, boolean asking) {
            ServiceFace.Badge badge = ServiceFace.badge(row.answer, asking);
            badgeView.setBadge(badge);
            Ui.put(detailView, ServiceFace.statusText(row.answer, asking));
            detailView.setTextColor(detailColor(ui, badge));
        }

        private static int detailColor(Ui ui, ServiceFace.Badge badge) {
            switch (badge) {
                case OPENED: return ui.good();
                case SLOW: return ui.warn();
                case CLOSED: return ui.tone(Ui.BAD);
                default: return ui.muted();
            }
        }
    }

    /** Kept for compatibility with any caller wanting a standalone service row. */
    public static void answer(Parts p, Ui ui, LinearLayout list, Services.Row row, boolean asking, Runnable tap) {
        ServiceRow.add(p, ui, list, row, asking, tap);
    }

    private void seek() {
        if (!app.readable()) return;
        if (app.idle() && !Model.asked(app)) {
            app.open(new FirstScreen());
            return;
        }
        Model.seekServices(app);
        app.home("", Ui.IDLE);
    }

    private String structure(List<Services.Row> rows, boolean through, boolean asking) {
        int needed = 0, works = 0;
        StringBuilder sb = new StringBuilder().append(through).append(':').append(asking).append(':').append(TunnelService.active >= 0);
        for (Services.Row row : rows) {
            sb.append(row.id).append(row.needed ? 1 : 0);
            if (row.needed) needed++;
            if (row.needed && row.answer == Services.Answer.WORKS) works++;
        }
        boolean ready = needed > 0 && works == needed && through;
        return sb.append(':').append(ready).toString();
    }

    private String state(List<Services.Row> rows) {
        StringBuilder text = new StringBuilder().append(Model.servicesThroughServer(app)).append(Model.askingServices()).append(TunnelService.active >= 0);
        for (Services.Row row : rows) text.append(row.id).append(row.needed).append(row.answer);
        return text.toString();
    }

    @Override public void refresh() {
        if (drawn == null) return;
        List<Services.Row> rows = Model.services(app);
        String next = state(rows);
        if (drawn.equals(next)) return;
        boolean through = Model.servicesThroughServer(app), asking = Model.askingServices();
        String nextStruct = structure(rows, through, asking);
        if (nextStruct.equals(structKey) && rowViews.size() == rows.size()) {
            drawn = next;
            for (int i = 0; i < rows.size(); i++) rowViews.get(i).update(ui, rows.get(i), asking);
            updateSummary(summaryView, ui, ServiceFace.summarize(rows, asking));
            return;
        }
        page.post(this::redrawHere);
    }
}
