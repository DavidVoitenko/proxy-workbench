// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.widget.LinearLayout;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;

/** The page SafetyScreen: what is protected now, by measurements of this connection, and the protections one by one. */
public final class Guard {
    private Guard() { }

    public static void rows(MainActivity app, LinearLayout page) {
        Screen screen = app.top();
        Parts p = new Parts(screen, false);
        boolean stranger = stranger();
        long connection = Safety.connection();
        java.util.List<Safety.Line> lines = Safety.lines(app, Model.everything(app));
        if (lines.isEmpty()) p.note(page, Lang.t(app.idle() ? "safe_now_off" : "safe_now_none"));
        else {
            LinearLayout list = p.group(page);
            for (Safety.Line line : lines) {
                LinearLayout row = p.bare(list, null);
                p.tile(row, line.kind == Safety.Line.GOOD ? "check" : line.kind == Safety.Line.WAIT ? "clock" : "close",
                    line.kind == Safety.Line.GOOD ? Parts.GREEN : line.kind == Safety.Line.WAIT ? Parts.AZURE : Parts.AMBER, Parts.TILE);
                p.text(row, line.title, line.hint);
            }
        }

        p.section(page, Lang.t("safe_strangers"));
        LinearLayout plain = p.tall(p.bare(page, null));
        p.tile(plain, "lock", Safety.plain() ? Parts.AMBER : Parts.GREEN, Parts.TILE);
        int stopped = Safety.stopped(), raised = Safety.raised();
        String count = Lang.join(stopped > 0 ? Lang.t("safe_plain_stopped", stopped) : "", raised > 0 ? Lang.t("safe_plain_raised", raised) : "");
        p.text(plain, Lang.t("safe_plain"), Lang.join(Lang.t(Safety.plain() ? "safe_plain_off_hint" : "safe_plain_hint"), count));
        if (stranger) p.toggle(plain, !Safety.plain(), on -> {
            if (on) {
                Safety.plain(false);
                again(app, screen);
            } else app.confirm(Lang.t("safe_plain_ask"), Lang.t("safe_plain_open_now"), () -> {
                if (stranger() && connection == Safety.connection()) Safety.plain(true);
                again(app, screen);
            });
            return on;
        });

        LinearLayout watch = p.tall(p.bare(page, null));
        p.tile(watch, "guard", Parts.AZURE, Parts.TILE);
        int gone = Safety.condemned(app);
        p.text(watch, Lang.t("safe_watch"), Lang.join(Lang.t("safe_watch_hint"), gone > 0 ? Lang.t("safe_watch_gone", gone) : ""));

        LinearLayout checked = p.tall(p.bare(page, null));
        p.tile(checked, "shield", Safety.checkedOnly(app) ? Parts.GREEN : Parts.AZURE, Parts.TILE);
        p.text(checked, Lang.t("seal_checked_only"), Lang.t("seal_checked_only_hint"));
        p.toggle(checked, Safety.checkedOnly(app), on -> {
            Safety.checkedOnly(app, on);
            if (on && Boolean.FALSE.equals(Safety.serverChecked())) Shield.renew(app);
            again(app, screen);
            return true;
        });

        if (Model.ownServers(app) > 0 && Model.others(app)) {
            LinearLayout ask = p.tall(p.bare(page, null));
            p.tile(ask, "server", Parts.BLUE, Parts.TILE);
            p.text(ask, Lang.t("safe_own"), Lang.t(Model.everything(app) ? "safe_own_hint" : "health_ordinary_open"));
            p.toggle(ask, Safety.asking(app), on -> {
                Safety.asking(app, on);
                return true;
            });
        }

        p.section(page, Lang.t("safe_closing"));
        Boolean locked = Safety.lockdown(); // Android tells only a VPN that has been started
        if (Boolean.TRUE.equals(locked)) {
            LinearLayout row = p.tall(p.bare(page, null));
            p.tile(row, "check", Parts.GREEN, Parts.TILE);
            p.text(row, Lang.t("safe_locked"), Lang.t("safe_locked_hint"));
        } else if (!TunnelService.tellsLockdown()) p.tall(p.row(page, "power", Parts.AMBER, Lang.t("old_title"), Lang.t("old_block"), "", app::vpnSettings));
        else p.tall(p.row(page, "power", Parts.AMBER, Lang.t(locked == null ? "safe_unlocked_perhaps" : "safe_unlocked"), Lang.t("safe_unlocked_hint"), "", app::vpnSettings));

        LinearLayout more = p.details(page, false);
        p.section(more, Lang.t("safe_limits"));
        p.note(more, Lang.t("safe_limits_hint"));
    }

    private static boolean stranger() { return TunnelService.health.state == Health.State.CONNECTED && TunnelService.health.stranger; }

    private static void again(MainActivity app, Screen screen) { if (app.top() == screen) screen.redrawHere(); }
}
