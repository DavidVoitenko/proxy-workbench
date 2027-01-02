// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.graphics.Typeface;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.keys.GiveScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Shares the phone VPN over the local Wi-Fi or hotspot with a TV, console or tablet. */
public final class ShareVpnScreen extends Screen {
    private String drawn;

    @Override public String title() { return t("beside_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        HomeNetwork.warn(p);
        p.lead(page, t("beside_lead"), false);

        // First offer the better option for Android TV / TV boxes: install this app directly.
        p.row(page, "share", Parts.GREEN, t("beside_android_tv"), t("beside_android_tv_hint"), "", () -> app.open(new GiveScreen(null)));

        boolean canShare = TunnelService.canShare();
        boolean open = TunnelService.openSession();
        boolean pool = TunnelService.active >= 0 && !open;
        boolean busy = app.starting() || AutoRun.view().running() || (open && TunnelService.health.busy());
        boolean idle = app.idle() && !AutoRun.view().running();
        boolean alone = open && TunnelService.alone();
        List<String> addresses = TunnelService.localAddresses();
        Beside.Snapshot snap = TunnelService.beside();

        if (snap.waiting) {
            p.busy(page, t("phone_share_wait"), TunnelService::stopBeside);
        } else if (!canShare) {
            LinearLayout card = p.card(page);
            if (pool) {
                p.hint(card, "warned", t("disconnect_first"), Parts.AMBER);
            } else if (alone) {
                p.hint(card, "warned", t("beside_need_server"), Parts.AMBER);
            } else if (busy) {
                p.hint(card, "clock", t("beside_vpn_starting"), Parts.AZURE);
            } else {
                p.hint(card, "wifi", t("beside_need_vpn"), Parts.AMBER);
                if (idle) p.main(card, t("connect"), () -> HomeScreen.press(app));
                else p.second(card, t("disconnect"), app::disconnect);
            }
        } else if (snap.phase == Beside.Phase.STARTING) {
            p.busy(page, t("beside_starting"), TunnelService::stopBeside);
        } else if (snap.phase == Beside.Phase.ON) {
            showAsking(p, snap);
            showCode(p, snap);
            showEndpoint(p, snap);
            showSteps(p);
            showAllowed(p, snap);
            p.danger(page, t("beside_turn_off"), TunnelService::stopBeside);
        } else if (addresses.isEmpty()) {
            LinearLayout card = p.card(page);
            p.hint(card, "wifi", t("beside_no_wifi"), Parts.AMBER);
            String err = Beside.errorText(snap.error);
            if (!err.isEmpty()) p.note(card, err);
            p.main(card, t("beside_open_network"), app::networks);
        } else {
            LinearLayout card = p.card(page);
            p.hint(card, "wifi", t("beside_ready_hint"), Parts.AZURE);
            String err = Beside.errorText(snap.error);
            if (!err.isEmpty()) p.hint(card, "warned", err, Parts.RED);
            String chosen = addresses.get(0);
            p.main(card, t("beside_turn_on"), () -> TunnelService.startBeside(chosen));
        }

        // Honest limitations, summary visible first and full details expandable.
        p.section(page, t("beside_honest_title"));
        LinearLayout honest = p.card(page);
        p.note(honest, t("polish_beside_short"));
        LinearLayout more = p.details(honest, false);
        p.note(more, t("beside_honest_text"));
        p.note(more, t("beside_honest_off"));

        // Another kind of device: an iPhone is set up from the bot or from a page of the website, not from this phone.
        p.section(page, t("links_iphone"));
        Pages.rows(p, app, p.group(page), Links.FOR_IPHONE);

        drawn = state(canShare, pool, busy, idle, alone, addresses, snap);
    }

    private void showAsking(Parts p, Beside.Snapshot snap) {
        for (int i = 0; i < snap.asking.size(); i++) {
            String addr = snap.asking.get(i);
            LinearLayout card = p.card(page);
            p.hint(card, "warned", Beside.askText(addr), Parts.AMBER);
            if (i == 0) p.main(card, t("beside_allow"), () -> TunnelService.allowBeside(addr, snap));
            else p.second(card, t("beside_allow"), () -> TunnelService.allowBeside(addr, snap));
            p.quiet(card, t("beside_deny"), () -> TunnelService.denyBeside(addr));
        }
    }

    private void showCode(Parts p, Beside.Snapshot snap) {
        String url = Beside.setupUrl(snap);
        if (!url.isEmpty()) p.code(page, url, t("beside_qr_desc"), t("beside_qr_hint"), false);
    }

    private void showEndpoint(Parts p, Beside.Snapshot snap) {
        LinearLayout group = p.group(page);
        copyRow(p, group, t("beside_address"), snap.host, false);
        copyRow(p, group, t("beside_port"), String.valueOf(snap.port), false);
        String pac = Beside.pacUrl(snap);
        if (!pac.isEmpty()) copyRow(p, group, t("beside_pac"), pac, true);
    }

    private void copyRow(Parts p, LinearLayout group, String label, String value, boolean compact) {
        LinearLayout row = p.bare(group, () -> app.copy(value));
        LinearLayout text = new LinearLayout(app);
        text.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams place = Ui.share();
        place.setMarginEnd(p.dp(10));
        row.addView(text, place);
        p.words(text, label, 15, 500, ui.muted());
        int size = compact ? (p.narrow() ? 15 : 17) : (p.narrow() ? 22 : 26);
        TextView big = p.words(text, value, size, 700, ui.text());
        big.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        big.setTextDirection(View.TEXT_DIRECTION_LTR);
        big.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        big.setFontFeatureSettings("tnum");
        big.setPadding(0, p.dp(2), 0, p.dp(2));
        big.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        p.words(text, t("beside_copy_hint"), 14, 400, ui.accent());
        p.tile(row, "copy", Parts.GREEN, p.narrow() ? 40 : 44);
        row.setContentDescription(Lang.join(label + ": " + value, t("beside_copy_hint")));
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }

    private void showSteps(Parts p) {
        p.section(page, t("beside_steps_title"));
        LinearLayout steps = p.group(page);
        p.step(steps, 1, t("beside_step_one"));
        p.step(steps, 2, t("beside_step_two"));
        p.step(steps, 3, t("beside_step_three"));
    }

    private void showAllowed(Parts p, Beside.Snapshot snap) {
        p.section(page, t("beside_allowed_title"));
        LinearLayout box = p.group(page);
        if (snap.allowed.isEmpty()) {
            LinearLayout row = p.bare(box, null);
            p.words(row, t("beside_allowed_empty"), 16, 400, ui.muted());
            return;
        }
        for (String addr : snap.allowed) {
            LinearLayout row = p.bare(box, null);
            p.tile(row, "check", Parts.GREEN, p.narrow() ? 38 : 42);
            LinearLayout words = new LinearLayout(app);
            words.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams place = Ui.share();
            place.setMarginStart(p.dp(12));
            place.setMarginEnd(p.dp(8));
            row.addView(words, place);
            TextView ip = p.words(words, addr, 18, 600, ui.text());
            ip.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            ip.setTextDirection(View.TEXT_DIRECTION_LTR);
            ip.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            ip.setFontFeatureSettings("tnum");
            Button drop = p.quiet(row, t("beside_disconnect"), () -> TunnelService.revokeBeside(addr));
            drop.setTextColor(ui.tone(Ui.BAD));
            drop.setGravity(Gravity.CENTER);
            drop.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
            drop.setMinimumHeight(p.dp(48));
            drop.setContentDescription(t("beside_disconnect") + " " + addr);
        }
    }

    private static String state(boolean canShare, boolean pool, boolean busy, boolean idle, boolean alone, List<String> addresses, Beside.Snapshot snap) {
        return canShare + ":" + pool + ":" + busy + ":" + idle + ":" + alone + ":" + addresses + ":" + snap.phase
            + ":" + snap.host + ":" + snap.port + ":" + snap.allowed + ":" + snap.asking + ":" + snap.error + ":" + snap.waiting + ":" + snap.generation;
    }

    @Override public void refresh() {
        if (drawn == null || app == null || app.top() != this) return;
        boolean open = TunnelService.openSession();
        boolean pool = TunnelService.active >= 0 && !open;
        boolean busy = app.starting() || AutoRun.view().running() || (open && TunnelService.health.busy());
        String next = state(TunnelService.canShare(), pool, busy, app.idle() && !AutoRun.view().running(),
            open && TunnelService.alone(), TunnelService.localAddresses(), TunnelService.beside());
        if (!next.equals(drawn)) redrawHere();
    }

    @Override public void resumed() {
        TunnelService.checkBeside();
        if (!HomeNetwork.resumed(this)) refresh();
    }

    @Override public void turned() { redraw(); }
}
