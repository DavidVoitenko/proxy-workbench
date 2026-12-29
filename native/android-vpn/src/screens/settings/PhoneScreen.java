// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.PhoneOptions;
import org.proxyworkbench.vpn.TaskerControl;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Where;
import org.proxyworkbench.vpn.state.Phone;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;
import org.proxyworkbench.vpn.update.Delivery;

/** These choices belong to one phone, even when the server list is moved. */
public final class PhoneScreen extends Screen {
    private TextView actual, code, progress;
    private View lists;

    @Override public String title() { return t("phone_options"); }

    private void option(Parts p, String name, String hint, boolean on, Parts.Turn turn) {
        LinearLayout row = p.tall(p.bare(page, null));
        p.text(row, name, hint);
        p.toggle(row, on, turn);
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        option(p, t("phone_simple"), t("phone_simple_hint"), PhoneOptions.simple(app), on -> {
            PhoneOptions.simple(app, on);
            if (on) app.home("", Ui.IDLE);
            return true;
        });
        option(p, t("phone_network"), t("phone_network_hint"), Where.remember(app), on -> {
            Where.remember(app, on);
            return true;
        });
        p.section(page, t("phone_road"));
        p.note(page, t("phone_road_hint", Phone.names(Phone.ROAD.keySet())));
        option(p, t("phone_road_direct"), t("phone_road_guard"), PhoneOptions.road(app), on -> {
            if (!ready()) return false;
            PhoneOptions.road(app, on);
            PassingStore.changed(app);
            refresh();
            return true;
        });
        actual = p.note(page, "");
        actual.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (!app.below(AppsScreen.class))
            p.row(page, "apps", Parts.AZURE, t("more_apps"), () -> app.open(new AppsScreen()));

        p.section(page, t("phone_data"));
        option(p, t("phone_save"), t("phone_save_hint"), PhoneOptions.saving(app), on -> {
            if (!ready()) return false;
            PhoneOptions.saving(app, on);
            AutoUpdate.plan(app);
            TunnelService.refreshFilter();
            return true;
        });
        lists = p.row(page, "list", Parts.GREEN, t("phone_lists"), () -> {
            if (!AutoRun.strangers(app)) {
                app.consent(t("public_risk"), t("allow_public"), () -> {
                    AutoRun.strangers(app, true);
                    updateLists();
                });
            } else updateLists();
        });
        progress = p.note(page, "");
        progress.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (!Delivery.STORE) p.row(page, "update", Parts.AMBER, t("menu_update"), () -> app.open(new UpdateScreen()));

        p.section(page, "Tasker");
        TaskerControl.restore(app);
        option(p, t("phone_tasker"), t("phone_tasker_hint"), TaskerControl.enabled(app), on -> {
            if (!on) {
                TaskerControl.disable(app);
                hideCode();
            } else {
                String value = TaskerControl.enable(app);
                if (value == null) {
                    app.say(t("phone_tasker_missing"), Ui.WAIT);
                    return false;
                }
                code.setText(value);
                code.setVisibility(View.VISIBLE);
            }
            return true;
        });
        code = p.words(page, "", 18, 600, ui.text());
        code.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        code.setTextDirection(View.TEXT_DIRECTION_LTR);
        code.setSaveEnabled(false);
        Ui.secret(code);
        code.setVisibility(View.GONE);
        p.note(page, t("phone_tasker_use", TaskerControl.address(app).toString(), "key"));
    }

    private void hideCode() {
        if (code != null) {
            code.setText("");
            code.setVisibility(View.GONE);
        }
    }

    @Override public void paused() { hideCode(); }
    @Override public void leave() { hideCode(); super.leave(); }

    private boolean ready() {
        if (!app.readable()) return false;
        if (!app.starting() && !AutoRun.view().running()) return true;
        app.say(t("error_busy"), Ui.WAIT);
        return false;
    }

    private void updateLists() {
        if (!app.readable()) return;
        if (Known.loading() || AutoRun.view().running()) {
            app.say(t("error_busy"), Ui.WAIT);
            return;
        }
        if ((Shield.unseen(app) || app.state().tor() || Pairs.chosen(app.state())) && !TunnelService.openSession())
            app.confirm(t("shows_address"), t("check"), this::load);
        else load();
    }

    private void load() {
        Known.updateNow(app);
        refresh();
    }

    @Override public void refresh() {
        if (actual == null || lists == null) return;
        String names = TunnelService.roadNames();
        String note = !names.isEmpty() ? t("phone_outside", names) : "";
        if (note.isEmpty() && PhoneOptions.road(app)) {
            names = Phone.names(PhoneOptions.outside(app, app.state()));
            note = names.isEmpty() ? t("phone_road_none") : t("phone_road_next", names);
        }
        if (!note.contentEquals(actual.getText())) actual.setText(note);
        actual.setVisibility(note.isEmpty() ? View.GONE : View.VISIBLE);
        lists.setEnabled(!Known.loading());
        lists.setAlpha(lists.isEnabled() ? 1 : .5f);
        String outcome = Known.updateStatus();
        progress.setVisibility(outcome == null ? View.GONE : View.VISIBLE);
        if (outcome != null) Ui.put(progress, t(outcome));
    }
}
