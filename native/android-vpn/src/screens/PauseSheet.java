// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.app.AlertDialog;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.ui.Ui;

/** Small bottom sheet for timed pause and one-hour auto turn-off. */
public final class PauseSheet {
    private PauseSheet() { }

    public static void show(MainActivity app) {
        if (!PauseTimer.canPause(TunnelService.active >= 0, TunnelService.openSession(), TunnelService.lockdown()))
            return;
        Ui ui = new Ui(app);
        LinearLayout root = new LinearLayout(app);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(ui.dp(18), ui.dp(18), ui.dp(18), ui.dp(16));
        root.setBackground(ui.box(ui.dark ? 0xFF0C1518 : 0xFFFFFFFF, ui.dark ? 0xFF263546 : 0xFFD2E3DC, 24));

        TextView title = ui.heading(root, Lang.t("quick_pause"), 20);
        title.setTextColor(ui.text());
        TextView hint = ui.note(root, Lang.t("quick_pause_hint"));
        hint.setPadding(0, ui.dp(2), 0, ui.dp(8));

        AlertDialog dialog = app.window(new AlertDialog.Builder(app).setView(root));
        dialog.setCanceledOnTouchOutside(true);
        Window win = dialog.getWindow();
        if (win != null) {
            win.setBackgroundDrawableResource(android.R.color.transparent);
            win.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            if (ui.tv) { // the lower edge of the picture may be cut off
                WindowManager.LayoutParams place = win.getAttributes();
                place.y = ui.dp(Television.SAFE_Y);
                win.setAttributes(place);
            }
            win.setLayout(Math.min(ui.dp(520), app.getResources().getDisplayMetrics().widthPixels - ui.dp(16)),
                WindowManager.LayoutParams.WRAP_CONTENT);
        }

        option(ui, root, Lang.t("quick_pause_5"), false, () -> pickPause(app, PauseTimer.FIVE_MIN_MS));
        option(ui, root, Lang.t("quick_pause_15"), false, () -> pickPause(app, PauseTimer.FIFTEEN_MIN_MS));
        option(ui, root, Lang.t("quick_pause_60"), false, () -> pickPause(app, PauseTimer.ONE_HOUR_MS));
        ui.divider(root);
        option(ui, root, Lang.t("quick_off_hour"), true, () -> {
            app.dismissPreview();
            PauseAlarm.autoOff(app, PauseTimer.ONE_HOUR_MS);
            app.top().refresh();
        });
        if (!root.isInTouchMode()) root.requestFocus(); // the window was shown before it had anything to choose
    }

    private static boolean protectPause(MainActivity app) {
        return PauseTimer.needsWarning(app.state().hide) || app.state().tor()
            || Shield.level(app) != Shield.Level.ONE || TunnelService.protectsSession(app);
    }

    /** Handles notification pause tap when "always hide my address" requires confirmation. */
    public static void askNotificationPause(MainActivity app) {
        if (!PauseTimer.canPause(TunnelService.active >= 0, TunnelService.openSession(), TunnelService.lockdown()))
            return;
        if (protectPause(app)) {
            app.confirm(Lang.t("quick_pause_hide_ask"), Lang.t("quick_pause"), () -> {
                PauseAlarm.pause(app, PauseTimer.FIFTEEN_MIN_MS);
                app.top().refresh();
            });
        } else {
            show(app);
        }
    }

    private static void pickPause(MainActivity app, long durationMs) {
        app.dismissPreview();
        if (protectPause(app)) {
            app.confirm(Lang.t("quick_pause_hide_ask"), Lang.t("quick_pause"), () -> {
                PauseAlarm.pause(app, durationMs);
                app.top().refresh();
            });
        } else {
            PauseAlarm.pause(app, durationMs);
            app.top().refresh();
        }
    }

    private static void option(Ui ui, LinearLayout parent, String label, boolean quiet, Runnable action) {
        TextView row = ui.type(parent, label, 17, quiet ? 500 : 600);
        row.setTextColor(quiet ? ui.ink() : ui.text());
        row.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        row.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        row.setBackground(ui.box(ui.dark ? 0xFF132026 : 0xFFF4F7F8, ui.dark ? 0xFF263546 : 0xFFDAE3E4, 16));
        row.setLayoutParams(Ui.wide(ui.dp(8)));
        ui.touch(row, action);
        row.setMinimumHeight(ui.dp(52));
        row.setContentDescription(label);
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }
}
