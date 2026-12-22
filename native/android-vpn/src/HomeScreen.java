// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;

/** One button and one state in plain words. Everything else is behind "More". */
final class HomeScreen extends Screen {
    private Button first, second, third;
    private Runnable firstAction, secondAction, thirdAction;
    private LinearLayout card;
    private TextView title, detail, route;

    @Override String title() { return "Workbench VPN"; }

    @Override void build() {
        first = ui.button(page, "", () -> firstAction.run());
        ui.large(first);
        card = ui.card(page);
        title = ui.heading(card, "", 20);
        title.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        detail = ui.label(card, "", 16);
        route = ui.note(card, "");
        second = ui.button(page, "", () -> secondAction.run());
        third = ui.button(page, "", () -> thirdAction.run());
        ui.divider(page);
        ui.button(page, t("why_title"), Ui.SECONDARY, () -> app.open(new WhyScreen()));
        ui.button(page, t("more"), Ui.SECONDARY, () -> app.open(new MoreScreen()));
        TextView footer = ui.note(page, "Workbench VPN " + app.version());
        footer.setGravity(Gravity.CENTER_HORIZONTAL);
        refresh();
    }

    private void main(String name, int style, Runnable action) {
        set(first, name, style);
        firstAction = action;
    }

    private void more(String name, Runnable action) {
        set(second, name, Ui.TONAL);
        secondAction = action;
    }

    private void also(String name, Runnable action) {
        set(third, name, Ui.SECONDARY);
        thirdAction = action;
    }

    private void take(Offer offer) {
        switch (offer) {
            case ADD_KEY: addKey(); break;
            case NO_KEY: app.open(new NoKeyScreen()); break;
            case USE_KEYS: case AUTOMATIC: useKeys(); break;
            case REFRESH: app.open(new LoadScreen(app.state().subscription, true)); break;
            case OTHER_ADDRESS: keys(); break;
            default: app.networks();
        }
    }

    private void set(Button button, String name, int style) {
        String text = t(name);
        button.setVisibility(View.VISIBLE);
        button.setEnabled(true);
        if (!text.contentEquals(button.getText())) button.setText(text);
        ui.style(button, style);
    }

    private void state(int tone, String heading, String text, String more) {
        ui.paint(card, tone);
        // An unchanged live region stays silent.
        if (!heading.contentEquals(title.getText())) title.setText(heading);
        title.setTextColor(ui.tone(tone));
        put(detail, text);
        put(route, more);
    }

    private static void put(TextView view, String text) {
        view.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        if (!text.contentEquals(view.getText())) view.setText(text);
    }

    private void addKey() { app.open(new AddScreen()); }
    private void keys() { app.open(new KeysScreen()); }

    private void bypass() {
        if (app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) app.connect();
    }

    private void useKeys() {
        if (app.save(app.state().choose(OpenNodes.Mode.AUTO, null)) && app.idle()) app.connect();
        refresh();
    }

    @Override void refresh() {
        if (first == null) return;
        second.setVisibility(View.GONE);
        third.setVisibility(View.GONE);
        OpenNodes state = app.state();
        boolean keys = !state.nodes.isEmpty(), alone = state.mode == OpenNodes.Mode.ALONE;
        if (app.starting()) {
            main("disconnect", Ui.DANGER, app::disconnect);
            first.setEnabled(TunnelService.starting()); // before that Android's own window is in front
            ui.style(first, Ui.DANGER);
            state(Ui.WAIT, t("home_connecting"), t(app.permitted() ? "health_starting_more" : "vpn_permission"), "");
        } else if (TunnelService.openSession() && TunnelService.active >= 0) {
            running(state);
        } else if (TunnelService.active >= 0) {
            main("disconnect", Ui.DANGER, app::disconnect);
            state(PoolScreen.tone(), t("pool_title"), TunnelService.status(), "");
            more("pool_open", () -> app.open(new PoolScreen()));
        } else if (app.store == null) {
            main("keys_delete_all", Ui.DANGER, () -> app.confirm(t("keys_delete_all_ask"), t("delete"), () -> KeysScreen.clear(app)));
            state(Ui.BAD, t("keys_unreadable"), t("keys_unreadable_more"), "");
        } else {
            stopped(state, keys, alone);
        }
    }

    private void stopped(OpenNodes state, boolean keys, boolean alone) {
        boolean trouble = !app.failure.isEmpty() || TunnelService.broke();
        // Without a permission nothing has started, so nothing has stopped either.
        String heading = t(trouble && app.failure.isEmpty() ? "home_stopped" : "health_off");
        String reason = !app.failure.isEmpty() ? app.failure : trouble ? TunnelService.status() : "";
        // The first start is interrupted by a window of Android. A word about it prevents a refusal.
        String permission = trouble || app.permitted() ? "" : t("vpn_permission");
        if (!keys && !app.bare()) {
            main("add_key", Ui.PRIMARY, this::addKey);
            more("no_key", () -> app.open(new NoKeyScreen()));
            state(trouble ? Ui.BAD : Ui.IDLE, heading, trouble ? reason : t("home_no_keys"), "");
        } else if (alone) {
            main("bypass_on", Ui.PRIMARY, this::bypass);
            if (keys) more("use_keys", this::useKeys);
            else more("add_key", this::addKey);
            state(trouble ? Ui.BAD : Ui.IDLE, heading, trouble ? reason : t("bypass_hint"), permission);
        } else {
            main("connect", Ui.PRIMARY, app::connect);
            more("keys_title", this::keys);
            int index = state.index();
            state(trouble ? Ui.BAD : Ui.IDLE, heading, trouble ? reason : index < 0 ? t("home_ready", state.nodes.size())
                : t("route_server", Lang.quoted(state.nodes.get(index).name)), permission);
        }
        if (app.locked) also("scan_settings", app::vpnSettings);
    }

    private void running(OpenNodes state) {
        Health health = TunnelService.health;
        main("disconnect", health.good() ? Ui.TONAL : Ui.SECONDARY, app::disconnect);
        int tone = health.good() ? health.cut ? Ui.WAIT : Ui.GOOD : health.busy() || health.state == Health.State.NO_NETWORK ? Ui.WAIT : Ui.BAD;
        state(tone, health.title(), health.detail(), route(state, health));
        List<Offer> offers = Offer.running(state, health);
        if (!offers.isEmpty()) more(offers.get(0).label, () -> take(offers.get(0)));
        if (offers.size() > 1) also(offers.get(1).label, () -> take(offers.get(1)));
    }

    /** Which sites see which address. Somebody who hides must not take the default for more than it is. */
    private String route(OpenNodes state, Health health) {
        if (health.state != Health.State.CONNECTED) return "";
        String through = t("route_server", Lang.quoted(health.server)) + " · " + t("ms", health.ms);
        // The words about a cut network take the place of this warning in the state itself.
        String warning = health.stranger && health.cut ? t("health_stranger") + "\n" : "";
        return warning + through + "\n" + t(state.everything ? "route_all" : "route_blocked");
    }
}
