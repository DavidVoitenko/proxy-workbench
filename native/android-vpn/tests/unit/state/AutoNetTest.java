// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Collections;
import java.util.List;
import java.util.TimeZone;

/** Pure JVM checks for AutoNet: defaults, strange/home Wi-Fi, mobile, portal, loops, homes list, and labels. */
public final class AutoNetTest {
    private static final String HOME_A = "0123456789abcdef01234567";
    private static final String HOME_B = "fedcba9876543210fedcba98";
    private static final String STRANGE_1 = "aaaaaaaaaaaaaaaaaaaaaaaa";
    private static final String STRANGE_2 = "bbbbbbbbbbbbbbbbbbbbbbbb";
    private static final String MOB_1 = "cccccccccccccccccccccccc";
    private static final String MOB_2 = "dddddddddddddddddddddddd";

    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(Object actual, Object expected, String msg) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError(msg + ": expected " + expected + ", got " + actual);
        }
    }

    private static AutoNet.Input input(AutoNet.NetKind kind, String netId, boolean portal,
                                       boolean vpnRunning, boolean poolActive, boolean alwaysOn,
                                       boolean lockdown, boolean paused, boolean vpnPrepared,
                                       boolean asked, boolean startable, boolean autoStarted,
                                       String manualOff, String notified) {
        return new AutoNet.Input(kind, netId, portal, vpnRunning, poolActive, alwaysOn, lockdown,
            paused, vpnPrepared, asked, startable, autoStarted, manualOff, notified);
    }

    public static void main(String[] args) throws Exception {
        // Defaults are off
        expect(!AutoNet.Config.DEFAULT.wifiStrange, "wifiStrange default off");
        expect(!AutoNet.Config.DEFAULT.mobile, "mobile default off");
        expect(!AutoNet.Config.DEFAULT.enabled(), "default disabled");
        same(AutoNet.Config.DEFAULT.homeAction, AutoNet.HomeAction.NOTHING, "default home action");
        same(AutoNet.HomeAction.actionOf(null), AutoNet.HomeAction.NOTHING, "null actionOf");
        same(AutoNet.HomeAction.actionOf("unknown"), AutoNet.HomeAction.NOTHING, "unknown actionOf");
        same(AutoNet.HomeAction.actionOf("TURN_OFF_AUTO"), AutoNet.HomeAction.TURN_OFF_AUTO, "TURN_OFF_AUTO actionOf");

        // Disabled config does nothing and clears tracking IDs
        AutoNet.Decision d = AutoNet.decide(AutoNet.Config.DEFAULT,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, true, false, STRANGE_1, STRANGE_1));
        same(d.action, AutoNet.Action.NONE, "disabled action");
        expect(d.nextManualOffNetId == null && d.nextNotifiedNetId == null, "disabled clears ids");

        // Strange Wi-Fi connects when ready
        List<AutoNet.Home> homes = AutoNet.addHome(Collections.<AutoNet.Home>emptyList(), HOME_A, 1_700_000_000_000L);
        AutoNet.Config wifiOn = new AutoNet.Config(true, false, AutoNet.HomeAction.NOTHING, homes);
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.CONNECT, "strange wifi connects");
        expect(!d.clearAutoStarted, "connect does not clear autoStarted");

        // Missing permission / consent / startable notifies once instead of connecting
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, false, true, true, false, null, null));
        same(d.action, AutoNet.Action.NOTIFY_CONNECT, "unprepared notifies");
        same(d.nextNotifiedNetId, STRANGE_1, "notified records netId");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, false, true, false, null, null));
        same(d.action, AutoNet.Action.NOTIFY_CONNECT, "unasked notifies");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, false, false, null, null));
        same(d.action, AutoNet.Action.NOTIFY_CONNECT, "not startable notifies");

        // Anti-loop for notification in same network, reset on change
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, false, true, true, false, null, STRANGE_1));
        same(d.action, AutoNet.Action.NONE, "same notified network does not re-notify");
        same(d.nextNotifiedNetId, STRANGE_1, "notified kept on same network");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_2, false, false, false, false, false, false, false, true, true, false, null, STRANGE_1));
        same(d.action, AutoNet.Action.NOTIFY_CONNECT, "new network notifies again");
        same(d.nextNotifiedNetId, STRANGE_2, "notified updated to new network");

        // Incomplete Wi-Fi print never treated as strange Wi-Fi
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, null, false, false, false, false, false, false, true, true, true, false, HOME_A, STRANGE_1));
        same(d.action, AutoNet.Action.NONE, "null wifi netId waits");
        same(d.nextManualOffNetId, HOME_A, "brief null keeps manualOff");
        same(d.nextNotifiedNetId, STRANGE_1, "brief null keeps notified");

        // Captive portal waits without setting notified, connects after sign-in
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, true, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "portal waits");
        expect(d.nextNotifiedNetId == null, "portal does not set notified");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, true, false, null, d.nextNotifiedNetId));
        same(d.action, AutoNet.Action.CONNECT, "after portal connects");

        // Manual off prevents loop on same network and survives brief NONE drop
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, true, false, STRANGE_1, null));
        same(d.action, AutoNet.Action.NONE, "manual off stays off in same wifi");
        same(d.nextManualOffNetId, STRANGE_1, "manual off kept");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.NONE, null, false, false, false, false, false, false, true, true, true, false, STRANGE_1, null));
        same(d.action, AutoNet.Action.NONE, "brief drop does nothing");
        same(d.nextManualOffNetId, STRANGE_1, "brief drop preserves manual off");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_2, false, false, false, false, false, false, true, true, true, false, STRANGE_1, null));
        same(d.action, AutoNet.Action.CONNECT, "network change clears manual off and connects");
        expect(d.nextManualOffNetId == null, "manual off cleared on change");

        // Home Wi-Fi with NOTHING does nothing even if autoStarted
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, false, false, false, true, true, true, true, null, STRANGE_1));
        same(d.action, AutoNet.Action.NONE, "home NOTHING keeps auto VPN");
        expect(d.nextNotifiedNetId == null, "home clears notified");

        // Home Wi-Fi with TURN_OFF_AUTO turns off only auto-started VPN when not always-on/lockdown
        AutoNet.Config homeOff = new AutoNet.Config(true, false, AutoNet.HomeAction.TURN_OFF_AUTO, homes);
        expect(AutoNet.canStopAtHome(homeOff, HOME_A, true, false), "same home when the command arrives");
        expect(!AutoNet.canStopAtHome(homeOff, null, true, false), "mobile default, old home still visible");
        expect(!AutoNet.canStopAtHome(homeOff, STRANGE_1, true, false), "left home before delivery");
        expect(!AutoNet.canStopAtHome(homeOff, HOME_A, true, true), "protection enabled before delivery");
        expect(!AutoNet.canStopAtHome(homeOff, HOME_A, false, false), "manual session replaced automatic one");
        expect(!AutoNet.canStopAtHome(wifiOn, HOME_A, true, false), "turning the rule off cancels a queued stop");
        d = AutoNet.decide(homeOff,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, false, false, false, true, true, true, true, null, null));
        same(d.action, AutoNet.Action.DISCONNECT_AUTO, "home disconnects auto VPN");
        expect(d.clearAutoStarted, "disconnect clears autoStarted");

        d = AutoNet.decide(homeOff,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "home keeps manual VPN");

        d = AutoNet.decide(homeOff,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, true, false, false, true, true, true, true, null, null));
        same(d.action, AutoNet.Action.NONE, "always-on prevents home disconnect");

        d = AutoNet.decide(homeOff,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, false, true, false, true, true, true, true, null, null));
        same(d.action, AutoNet.Action.NONE, "lockdown prevents home disconnect");

        // Mobile toggle is independent of Wi-Fi
        AutoNet.Config mobileOnly = new AutoNet.Config(false, true, AutoNet.HomeAction.TURN_OFF_AUTO, homes);
        d = AutoNet.decide(mobileOnly,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "mobile-only ignores strange wifi");

        d = AutoNet.decide(mobileOnly,
            input(AutoNet.NetKind.WIFI, HOME_A, false, true, false, false, false, false, true, true, true, true, null, null));
        same(d.action, AutoNet.Action.NONE, "mobile-only does not disconnect at home");

        d = AutoNet.decide(mobileOnly,
            input(AutoNet.NetKind.MOBILE, MOB_1, false, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.CONNECT, "mobile-only connects on mobile");

        d = AutoNet.decide(mobileOnly,
            input(AutoNet.NetKind.MOBILE, MOB_1, false, false, false, false, false, false, true, true, true, false, MOB_1, null));
        same(d.action, AutoNet.Action.NONE, "mobile respects manual off");

        d = AutoNet.decide(mobileOnly,
            input(AutoNet.NetKind.MOBILE, MOB_2, false, false, false, false, false, false, true, true, true, false, MOB_1, null));
        same(d.action, AutoNet.Action.CONNECT, "new mobile operator connects");

        // Foreign VPN, private pool, paused, and OTHER guards
        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.FOREIGN_VPN, STRANGE_1, false, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "foreign vpn ignored");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, true, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "private pool ignored");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.WIFI, STRANGE_1, false, false, false, false, false, true, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "paused waits");

        d = AutoNet.decide(wifiOn,
            input(AutoNet.NetKind.OTHER, STRANGE_1, false, false, false, false, false, false, true, true, true, false, null, null));
        same(d.action, AutoNet.Action.NONE, "other transport ignored");

        // Home list add, dedupe, max 32, forget, parse/format, malformed lines
        expect(AutoNet.validId(HOME_A), "validId accepts 24 hex");
        expect(!AutoNet.validId("short"), "validId rejects short");
        expect(!AutoNet.validId("ABCDEF0123456789"), "validId rejects uppercase");
        expect(!AutoNet.validId("zzzzzzzzzzzzzzzz"), "validId rejects non-hex");

        List<AutoNet.Home> list = Collections.emptyList();
        list = AutoNet.addHome(list, HOME_A, 1000L);
        list = AutoNet.addHome(list, HOME_B, 2000L);
        list = AutoNet.addHome(list, HOME_A, 3000L); // dedupe and move to front
        same(list.size(), 2, "dedupe keeps size 2");
        same(list.get(0).id, HOME_A, "re-added home moves to front");
        same(list.get(0).addedMs, 3000L, "re-added home updates timestamp");

        String saved = AutoNet.formatHomes(list);
        List<AutoNet.Home> parsed = AutoNet.parseHomes("badline\n" + HOME_A + " notnum\n" + saved + HOME_A + " 9999\n");
        same(parsed.size(), 2, "parse skips invalid and duplicate");
        same(parsed.get(0).id, HOME_A, "parsed first");
        same(parsed.get(1).id, HOME_B, "parsed second");

        list = AutoNet.forgetHome(list, HOME_A);
        expect(!AutoNet.isHome(list, HOME_A) && AutoNet.isHome(list, HOME_B), "forget removes only target");

        List<AutoNet.Home> many = Collections.emptyList();
        for (int i = 0; i < AutoNet.MAX_HOMES + 5; i++) {
            String id = String.format(java.util.Locale.ROOT, "%024x", i);
            many = AutoNet.addHome(many, id, 1000L + i);
        }
        same(many.size(), AutoNet.MAX_HOMES, "capped at MAX_HOMES");

        // UI eligibility helpers
        expect(AutoNet.canMarkHome(AutoNet.NetKind.WIFI, STRANGE_1, false, list), "canMarkHome strange wifi");
        expect(!AutoNet.canMarkHome(AutoNet.NetKind.WIFI, HOME_B, false, list), "cannot mark existing home");
        expect(!AutoNet.canMarkHome(AutoNet.NetKind.WIFI, STRANGE_1, true, list), "cannot mark portal wifi");
        expect(!AutoNet.canMarkHome(AutoNet.NetKind.MOBILE, MOB_1, false, list), "cannot mark mobile");
        expect(AutoNet.canForgetCurrent(AutoNet.NetKind.WIFI, HOME_B, list), "canForgetCurrent home wifi");
        expect(!AutoNet.canForgetCurrent(AutoNet.NetKind.WIFI, STRANGE_1, list), "cannot forget strange wifi");

        // Localized labels (en, ru, fa digits)
        TimeZone utc = TimeZone.getTimeZone("UTC");
        long sample = 1_700_000_000_000L; // 14.11.2023

        Texts.use("en");
        same(AutoNet.currentLabel(AutoNet.NetKind.WIFI, false, false), "Now: strange network", "en strange");
        same(AutoNet.currentLabel(AutoNet.NetKind.WIFI, true, false), "Now: home network", "en home");
        same(AutoNet.currentLabel(AutoNet.NetKind.WIFI, false, true), "Now: Wi-Fi waiting for sign in", "en portal");
        same(AutoNet.summary(AutoNet.Config.DEFAULT), "Off", "en off");
        same(AutoNet.summary(wifiOn), "On", "en on");
        same(AutoNet.homeRowTitle(1), "Home network 1", "en home row");
        same(AutoNet.homeRowHint(sample, false, utc), "Saved 14.11.2023", "en date");
        same(AutoNet.homeRowHint(sample, true, utc), "Saved 14.11.2023 · now", "en date now");

        Texts.use("ru");
        same(AutoNet.currentLabel(AutoNet.NetKind.WIFI, false, false), "Сейчас: чужая сеть", "ru strange");
        same(AutoNet.currentLabel(AutoNet.NetKind.WIFI, true, false), "Сейчас: домашняя сеть", "ru home");
        same(AutoNet.summary(AutoNet.Config.DEFAULT), "Выкл", "ru off");
        same(AutoNet.summary(wifiOn), "Вкл", "ru on");
        same(AutoNet.homeRowTitle(2), "Домашняя сеть 2", "ru home row");
        same(AutoNet.homeRowHint(sample, true, utc), "Добавлена 14.11.2023 · сейчас", "ru date now");

        Texts.use("fa");
        expect(AutoNet.formatDate(sample, utc).contains("۱۴.۱۱.۲۰۲۳"), "fa digits in date");

        System.out.println("AutoNet OK");
    }
}
