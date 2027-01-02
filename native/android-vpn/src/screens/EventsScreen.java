// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.text.format.DateUtils;
import android.widget.LinearLayout;
import java.time.Instant;
import java.time.ZoneId;
import java.util.List;
import org.proxyworkbench.vpn.state.Events;
import org.proxyworkbench.vpn.state.EventsStore;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** "What happened": the VPN of the last days, hour by hour. No line of it names a site, an address, a server or a network. */
public final class EventsScreen extends Screen {
    private static final int AT_ONCE = 60;
    private String shown;
    private boolean all;

    @Override public String title() { return t("daily_ev_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        List<Events.Event> rows = EventsStore.latest(app);
        shown = version(rows);
        boolean quiet = EventsStore.quiet(app);
        p.lead(page, t(quiet ? "daily_ev_quiet" : rows.isEmpty() ? "daily_ev_empty" : "daily_ev_lead"), false);
        if (quiet) return;
        LinearLayout keep = p.tall(p.bare(page, null));
        p.text(keep, t("daily_ev_keep"), t("daily_ev_keep_hint"));
        p.toggle(keep, EventsStore.keeps(app), on -> {
            EventsStore.keep(app, on);
            return true;
        });
        String day = "";
        int most = all ? rows.size() : Math.min(AT_ONCE, rows.size());
        LinearLayout group = null;
        for (Events.Event row : rows.subList(0, most)) {
            String date = DateUtils.isToday(row.at) ? t("ui_today") : TrafficScreen.date(Instant.ofEpochMilli(row.at).atZone(ZoneId.systemDefault()).toLocalDate());
            if (!date.equals(day)) {
                p.section(page, day = date);
                group = p.group(page);
            }
            line(p, group, row);
        }
        if (most < rows.size()) p.second(page, t("daily_ev_more"), () -> {
            all = true;
            redrawHere();
        });
        if (!rows.isEmpty()) p.quiet(page, t("daily_erase"), () -> app.confirm(t("daily_ev_erase_ask"), t("daily_erase"), () -> {
            EventsStore.erase(app);
            redraw();
        }));
    }

    private void line(Parts p, LinearLayout group, Events.Event row) {
        LinearLayout line = p.bare(group, null);
        p.tile(line, icon(row.what), tint(row.what), p.large() ? 36 : Parts.TILE);
        String time = DateUtils.formatDateTime(app, row.at, DateUtils.FORMAT_SHOW_TIME), more = row.more();
        p.text(line, row.title(), more.isEmpty() ? time : (ui.rtl() ? "\u200F" + Lang.quoted(time) : time) + " \u00B7 " + more); // "AM" would turn the line around
        line.setContentDescription(Lang.join(time + ".", row.title() + ".", more));
        line.setFocusable(true); // the arrows of a remote control move through the list, and a screen reader reads one line at a time
    }

    private static String icon(Events.What what) {
        switch (what) {
            case CHANGED: return "swap";
            case LOST: case CLOSED: case ENDED: return "warned";
            case NETWORK: case NO_NETWORK: return "wifi";
            case OPEN: return "globe";
            case HIDDEN: return "guard";
            case PAUSED: return "clock";
            case OFF: return "power";
            default: return "check";
        }
    }

    private static int tint(Events.What what) {
        switch (what) {
            case CONNECTED: case WORKS: case HIDDEN: return Parts.GREEN;
            case LOST: case CLOSED: case ENDED: return Parts.RED;
            case OPEN: case NO_NETWORK: return Parts.AMBER;
            default: return Parts.AZURE;
        }
    }

    private static String version(List<Events.Event> rows) { return rows.size() + (rows.isEmpty() ? "" : rows.get(0).toString()); }

    /** A new line while the page is open. Nobody wants the rows to move under a finger, so only at the top of the page. */
    @Override public void refresh() {
        if (shown != null && !shown.equals(version(EventsStore.latest(app))) && app.place() < ui.dp(40)) page.post(this::redrawHere);
    }

    @Override public void resumed() { refresh(); }
}
