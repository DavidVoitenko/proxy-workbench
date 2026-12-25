// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Passing;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** One line about something that a VPN breaks: where it goes now, why, and a switch. The rules are in Passing. */
public final class PassingLine {
    private PassingLine() { }

    public static String title(Passing.Who who) {
        return Lang.t(who == Passing.Who.CAR ? "past_car" : who == Passing.Who.PHONE ? "past_phone" : "past_sites");
    }

    /**
     * On the page of the apps a switch that is on sends the line through the VPN, like every other switch there. The line about
     * the sites stands among choices, and there "on" means that they go past.
     */
    public static void add(Screen screen, Parts p, LinearLayout parent, Passing.Who who) {
        MainActivity app = screen.app;
        boolean sites = who == Passing.Who.SITES;
        Passing.Place place = PassingStore.place(app, app.state(), who);
        boolean past = place == Passing.Place.PAST;
        LinearLayout row = p.tall(p.bare(parent, null));
        p.tile(row, sites ? "direct" : who == Passing.Who.CAR ? "car" : "call", sites ? Parts.GREEN : Parts.AZURE, p.large() ? 36 : Parts.TILE);
        p.text(row, title(who), hint(app, who, place));
        p.toggle(row, sites == past, on -> {
            if (app.starting()) {
                app.say(Lang.t("error_busy"), Ui.WAIT);
                return false;
            }
            if (sites != on) {
                answer(screen, who, Passing.Answer.NO);
                return true;
            }
            // Nothing of the app can help here, and a switch that turns without an effect would be a false promise.
            if (sites && app.state().hide || !sites && TunnelService.lockdown()) {
                app.notice(Lang.t(sites ? "past_sites_hide" : "apps_locked"));
                return false;
            }
            Passing.Mode mode = PassingStore.mode(app, app.state());
            if (!mode.strict()) {
                answer(screen, who, Passing.yes(mode));
                return true;
            }
            app.confirm(Lang.t("past_ask"), Lang.t("past_allow"), () -> answer(screen, who, Passing.yes(mode)));
            return false;
        });
    }

    private static String hint(MainActivity app, Passing.Who who, Passing.Place place) {
        if (who == Passing.Who.SITES) return Lang.t(app.state().hide ? "past_sites_hide" : place == Passing.Place.PAST ? "past_sites_on" : "past_sites_off");
        boolean car = who == Passing.Who.CAR;
        if (place == Passing.Place.PAST) return Lang.t(car ? "past_car_on" : "past_phone_on");
        String inside = Lang.t(car ? "past_car_off" : "past_phone_off");
        boolean kept = (place == Passing.Place.KEPT || place == Passing.Place.WAITS) && !TunnelService.lockdown(); // that one stands above
        return kept ? Lang.join(Lang.t("past_strict"), inside) : inside;
    }

    private static void answer(Screen screen, Passing.Who who, Passing.Answer answer) {
        MainActivity app = screen.app;
        PassingStore.answer(app, who, answer);
        PassingStore.changed(app);
        if (app.top() == screen) screen.page.post(screen::redrawHere);
    }
}
