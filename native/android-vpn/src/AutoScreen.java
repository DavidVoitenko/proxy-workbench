// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Only Android itself can keep a VPN on, also after a restart. This page leads to its switch in two steps, and to the button in the quick settings. */
final class AutoScreen extends Screen {
    private boolean byHand; // Android has not added the button, so the steps for the finger are shown

    @Override String title() { return t("auto_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "power", Parts.GREEN);
        p.lead(page, t("auto_lead"), true);
        LinearLayout steps = p.group(page);
        p.step(steps, 1, t("auto_step_gear"));
        p.step(steps, 2, t("auto_step_switch"));
        p.main(page, t("auto_open"), app::vpnSettings);
        if (byHand) {
            p.section(page, t("tile_add"));
            LinearLayout hand = p.group(page);
            p.step(hand, 1, t("tile_step_open"));
            p.step(hand, 2, t("tile_step_drag"));
        } else {
            p.second(page, t("tile_add"), this::add);
            TextView hint = p.note(page, t("tile_hint"));
            hint.setGravity(Gravity.CENTER);
        }
        p.calm();
    }

    private void add() {
        boolean asked = QuickTile.offer(app, added -> {
            if (app.isDestroyed() || app.top() != this) return;
            if (added) app.say(t("tile_added"), Ui.GOOD);
            else hand(); // refused, or Android no longer asks
        });
        if (!asked) hand();
    }

    /** Every phone lets the person do it, also one that has removed the button by itself. */
    private void hand() {
        if (byHand) return;
        byHand = true;
        redrawHere();
    }
}
