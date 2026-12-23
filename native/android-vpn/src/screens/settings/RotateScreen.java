// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.RotateStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.state.Rotate;
import org.proxyworkbench.vpn.ui.Parts;

/** Choose how often the app looks for another server beside the running connection. */
public final class RotateScreen extends Screen {
    private int shownMinutes = -1;
    private String shownState = "";

    @Override public String title() { return t("rotate_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("rotate_lead"), false);
        int current = RotateStore.minutes(app);
        shownMinutes = current;
        shownState = statusKey();
        if (PauseAlarm.current(app).paused(System.currentTimeMillis())) {
            p.hint(page, "clock", t("rotate_waits_pause"), Parts.AMBER);
        } else if (TunnelService.beside().phase != Beside.Phase.OFF) {
            p.hint(page, "help", t("rotate_waits_tv"), Parts.AMBER);
        } else if (AutoRun.pinnedByHand(app, app.state())) {
            p.hint(page, "help", t("rotate_waits_own"), Parts.AMBER);
        } else if (TunnelService.rotateMinutesLeft() > 0) {
            p.hint(page, "clock", Rotate.homeLabel(TunnelService.rotateMinutesLeft()), Parts.GREEN);
        }
        LinearLayout list = p.group(page);
        for (int minutes : Rotate.INTERVALS) {
            String label = minutes == Rotate.OFF ? t("rotate_off") : t("rotate_every", minutes);
            p.choice(list, label, current == minutes, () -> choose(minutes));
        }
        p.note(page, t("rotate_note"));
    }

    private void choose(int minutes) {
        if (minutes == RotateStore.minutes(app)) return;
        RotateStore.minutes(app, minutes);
        TunnelService.rotateChanged(app);
        redrawHere();
    }

    private String statusKey() {
        return RotateStore.minutes(app) + ":" + TunnelService.rotateMinutesLeft() + ":"
            + TunnelService.beside().phase + ":" + AutoRun.pinnedByHand(app, app.state()) + ":"
            + PauseAlarm.current(app).paused(System.currentTimeMillis());
    }

    @Override public void refresh() {
        if (shownMinutes >= 0 && !shownState.equals(statusKey()) && app.top() == this) {
            page.post(() -> { if (!shownState.equals(statusKey())) redrawHere(); });
        }
    }
}
