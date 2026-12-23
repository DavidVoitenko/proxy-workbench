// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.graphics.Outline;
import android.graphics.drawable.Drawable;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.widget.ImageView;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.AppLock;
import org.proxyworkbench.vpn.DiscreetStore;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Home screen sign and name, platform app lock, and full local erase. */
public final class QuietScreen extends Screen {
    @Override public String title() { return t("discreet_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("discreet_lead"), false);

        Discreet.Appearance current = DiscreetStore.appearance(app);
        p.section(page, t("discreet_icon_section"));
        LinearLayout icons = p.group(page);
        for (Discreet.Appearance item : Discreet.Appearance.values()) {
            boolean chosen = item == current;
            LinearLayout row = p.bare(icons, () -> selectAppearance(item));
            if (chosen) row.setBackground(new Parts.Pane(p, Parts.Pane.SELECTED, Ui.RADIUS_CARD, null));
            previewIcon(p, row, item);
            LinearLayout words = p.text(row, t(item.labelKey), "");
            if (chosen) p.bright(words);
            View mark = new View(app);
            if (chosen) mark.setBackground(new Parts.Mark(p, true));
            else mark.setBackground(ui.box(0, p.dark ? 0x999DB5AF : 0xC4527168, Parts.MARK / 2));
            LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(p.dp(Parts.MARK), p.dp(Parts.MARK));
            mp.setMarginStart(p.dp(12));
            row.addView(mark, mp);
            Parts.radio(row, chosen);
        }
        p.note(page, t("discreet_limits_short"));
        LinearLayout more = p.details(page, false);
        p.note(more, t("discreet_limits_note"));
        p.note(more, t("discreet_tile_widget_note"));

        p.section(page, t("discreet_lock_section"));
        boolean secure = AppLock.isDeviceSecure(app);
        boolean lockOn = DiscreetStore.lockEnabled(app);
        LinearLayout lockGroup = p.group(page);
        LinearLayout lockRow = p.bare(lockGroup, null);
        p.tile(lockRow, "lock", Parts.PURPLE, p.large() ? 36 : Parts.TILE);
        p.text(lockRow, t("discreet_lock_title"), secure ? t("discreet_lock_hint") : t("discreet_no_screen_lock"));
        p.toggle(lockRow, lockOn, wanted -> {
            if (wanted) {
                if (!Discreet.canEnableLock(AppLock.isDeviceSecure(app))) {
                    app.say(t("discreet_no_screen_lock"), Ui.WAIT);
                    return false;
                }
                app.verifyLock(t("discreet_lock_enable_ask"), ok -> {
                    if (!ok || app.isFinishing() || app.isDestroyed()) return;
                    DiscreetStore.setLock(app, true);
                    AppLock.markUnlocked();
                    if (app.top() == this) redrawHere();
                });
                return false;
            }
            if (!AppLock.isDeviceSecure(app)) {
                DiscreetStore.setLock(app, false);
                AppLock.markUnlocked();
                if (app.top() == this) page.post(this::redrawHere);
                return true;
            }
            app.verifyLock(t("discreet_lock_disable_ask"), ok -> {
                if (!ok || app.isFinishing() || app.isDestroyed()) return;
                DiscreetStore.setLock(app, false);
                AppLock.markUnlocked();
                if (app.top() == this) redrawHere();
            });
            return false;
        });
        if (lockOn) {
            p.section(page, t("discreet_delay_section"));
            Discreet.LockDelay currentDelay = DiscreetStore.lockDelay(app);
            LinearLayout delays = p.group(page);
            for (Discreet.LockDelay delay : Discreet.LockDelay.values()) {
                p.choice(delays, t(delay.labelKey), delay == currentDelay, () -> {
                    if (delay == DiscreetStore.lockDelay(app)) return;
                    DiscreetStore.setLockDelay(app, delay);
                    redrawHere();
                });
            }
        }
        p.note(page, t("discreet_lock_note"));

        p.section(page, t("discreet_erase_section"));
        p.note(page, t("discreet_erase_hint"));
        p.danger(page, t("discreet_erase_button"), () ->
            app.confirm(t("discreet_erase_ask"), t("discreet_erase_yes"), () -> DiscreetStore.eraseAll(app)));
    }

    private void selectAppearance(Discreet.Appearance next) {
        if (next == DiscreetStore.appearance(app)) return;
        if (DiscreetStore.setAppearance(app, next)) redrawHere();
        else app.say(t("discreet_switch_failed"), Ui.BAD);
    }

    private void previewIcon(Parts p, LinearLayout row, Discreet.Appearance item) {
        int sideDp = p.large() ? 36 : Parts.TILE;
        int side = p.dp(sideDp);
        ImageView view = new ImageView(app);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        view.setScaleType(ImageView.ScaleType.CENTER_CROP);
        String mipmapName = item.disguised() ? "discreet_" + item.id : "workbench";
        int id = app.getResources().getIdentifier(mipmapName, "mipmap", app.getPackageName());
        Drawable drawable = id != 0 ? app.getDrawable(id) : null;
        if (drawable != null) view.setImageDrawable(drawable);
        final float radius = p.dp(Ui.RADIUS_TILE);
        view.setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View v, Outline outline) {
                outline.setRoundRect(0, 0, v.getWidth(), v.getHeight(), radius);
            }
        });
        view.setClipToOutline(true);
        row.addView(view, new LinearLayout.LayoutParams(side, side));
    }

    @Override public void resumed() {
        redrawHere();
    }
}
