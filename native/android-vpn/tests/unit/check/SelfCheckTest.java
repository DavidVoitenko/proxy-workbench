// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Texts;

/** Pure JVM checks for SelfCheck: order, every state, first advice, and safe plain-text report. */
public final class SelfCheckTest {
    private static final long NOW_MS = 1798038000_000L; // 2026-12-23T15:00:00Z

    private static void same(Object actual, Object expected, String label) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError(label + ": expected " + expected + ", received " + actual);
        }
    }

    private static void expect(boolean ok, String label) {
        if (!ok) throw new AssertionError(label);
    }

    private static SelfCheck.Input cleanInput() {
        SelfCheck.Input in = new SelfCheck.Input();
        in.nowMs = NOW_MS;
        in.appVersion = "4.1.0";
        in.androidRelease = "14";
        in.link = "wifi";
        in.validated = true;
        in.portal = false;
        in.netKind = NetState.Kind.ORDINARY;
        in.allowedProbed = true;
        in.allowedClockWrong = false;
        in.allowedHasAnswer = true;
        in.directSkippedForPrivacy = false;
        in.vpnActive = true;
        in.openSession = true;
        in.healthState = Health.State.CONNECTED;
        in.healthCut = false;
        in.poolWorks = false;
        in.starting = false;
        in.lastFailed = false;
        in.checkupBadHere = false;
        in.vpnPermitted = true;
        in.vpnLocked = false;
        in.vpnRefused = false;
        in.storeReadable = true;
        in.catalogReadable = true;
        in.othersAllowed = true;
        in.ownServers = 1;
        in.listsCount = 50;
        in.listsUpdatedAtMs = NOW_MS - 2L * 3_600_000L;
        in.reserveCount = 12;
        in.reserveAtSeconds = NOW_MS / 1000L - 3600L;
        in.reserveRunning = false;
        in.doubled = false;
        in.engineOk = true;
        in.ignoringBattery = true;
        in.powerSave = false;
        in.restrictedBackground = false;
        in.notificationsEnabled = true;
        in.freeBytes = 2L << 30;
        in.updateReady = null;
        in.updateKnown = null;
        in.autoUpdateOn = true;
        in.hasCrash = false;
        return in;
    }

    private static SelfCheck.Row find(SelfCheck.Report report, SelfCheck.Item item) {
        for (SelfCheck.Row row : report.rows) {
            if (row.item == item) return row;
        }
        throw new AssertionError("Missing item " + item);
    }

    private static void checkOrderAndAllOk() {
        List<SelfCheck.Item> expectedOrder = Arrays.asList(
            SelfCheck.Item.INTERNET,
            SelfCheck.Item.CLOCK,
            SelfCheck.Item.NETWORK,
            SelfCheck.Item.OTHER_VPN,
            SelfCheck.Item.VPN_PERMISSION,
            SelfCheck.Item.LISTS,
            SelfCheck.Item.RESERVE,
            SelfCheck.Item.ENGINE,
            SelfCheck.Item.CONNECTION,
            SelfCheck.Item.BATTERY,
            SelfCheck.Item.NOTIFICATIONS,
            SelfCheck.Item.FREE_SPACE,
            SelfCheck.Item.UPDATE,
            SelfCheck.Item.CRASH
        );
        SelfCheck.Report report = SelfCheck.evaluate(cleanInput());
        same(report.rows.size(), expectedOrder.size(), "row count");
        for (int i = 0; i < expectedOrder.size(); i++) {
            same(report.rows.get(i).item, expectedOrder.get(i), "order[" + i + "]");
            same(report.rows.get(i).level, SelfCheck.Level.OK, "all ok " + expectedOrder.get(i));
            same(report.rows.get(i).action, SelfCheck.Action.NONE, "no action when ok " + expectedOrder.get(i));
        }
        same(report.overall, SelfCheck.Level.OK, "overall ok");
        expect(report.firstIssue == null, "no first issue");
        same(report.summary, "Everything is all right", "en summary ok");
        same(SelfCheck.levelLabel(SelfCheck.Level.OK), "OK", "level ok");
        same(SelfCheck.levelLabel(SelfCheck.Level.ATTENTION), "Attention", "level attention");
        same(SelfCheck.levelLabel(SelfCheck.Level.PROBLEM), "Problem", "level problem");
    }

    private static void checkEveryState() {
        // INTERNET
        SelfCheck.Input in = cleanInput();
        in.link = null;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).code, "no_network", "internet null link");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).action, SelfCheck.Action.OPEN_NETWORKS, "internet action");

        in = cleanInput();
        in.portal = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).code, "sign_in", "internet portal");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).action, SelfCheck.Action.OPEN_SIGN_IN, "internet portal action");

        in = cleanInput();
        in.link = "vpn";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).level, SelfCheck.Level.ATTENTION, "internet vpn level");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).code, "other_vpn", "internet vpn code");

        in = cleanInput();
        in.healthState = Health.State.NO_INTERNET;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).code, "no_internet", "internet no_internet");

        in = cleanInput();
        in.validated = false;
        in.allowedProbed = false;
        in.allowedHasAnswer = false;
        in.healthState = Health.State.OFF;
        in.openSession = false;
        in.vpnActive = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).level, SelfCheck.Level.ATTENTION, "internet unconfirmed");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.INTERNET).code, "unconfirmed", "internet unconfirmed code");

        // CLOCK
        in = cleanInput();
        in.nowMs = 1000L;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).level, SelfCheck.Level.PROBLEM, "clock too old");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).action, SelfCheck.Action.OPEN_DATE, "clock action");

        in = cleanInput();
        in.allowedClockWrong = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).code, "wrong", "clock allowed wrong");

        in = cleanInput();
        in.allowedProbed = false;
        in.openSession = false;
        in.vpnActive = false;
        in.directSkippedForPrivacy = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).code, "skipped_hidden", "clock skipped");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).action, SelfCheck.Action.CHECK_NETWORK, "clock skipped action");

        in = cleanInput();
        in.allowedProbed = false;
        in.openSession = false;
        in.vpnActive = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CLOCK).code, "unverified", "clock unverified");

        // NETWORK
        in = cleanInput();
        in.portal = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).code, "sign_in", "network portal");

        in = cleanInput();
        in.netKind = NetState.Kind.NO_INTERNET;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).code, "no_internet", "network offline");

        in = cleanInput();
        in.link = "vpn";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).code, "other_vpn", "network vpn");

        in = cleanInput();
        in.netKind = NetState.Kind.APPROVED_ONLY;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).level, SelfCheck.Level.ATTENTION, "network approved level");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).action, SelfCheck.Action.OPEN_CLOSED_NET, "network approved action");

        in = cleanInput();
        in.netKind = NetState.Kind.UNKNOWN;
        in.directSkippedForPrivacy = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).code, "skipped_hidden", "network skipped");

        in = cleanInput();
        in.netKind = NetState.Kind.UNKNOWN;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NETWORK).code, "unknown", "network unknown");

        // OTHER_VPN
        in = cleanInput();
        in.link = "vpn";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.OTHER_VPN).level, SelfCheck.Level.PROBLEM, "other vpn active");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.OTHER_VPN).action, SelfCheck.Action.OPEN_VPN_SETTINGS, "other vpn action");

        // VPN_PERMISSION
        in = cleanInput();
        in.vpnLocked = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.VPN_PERMISSION).code, "locked", "perm locked");

        in = cleanInput();
        in.vpnRefused = true;
        in.vpnActive = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.VPN_PERMISSION).code, "refused", "perm refused");

        in = cleanInput();
        in.vpnActive = false;
        in.vpnPermitted = false;
        in.link = "vpn";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.VPN_PERMISSION).code, "other_vpn", "perm vpn");

        in = cleanInput();
        in.vpnActive = false;
        in.vpnPermitted = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.VPN_PERMISSION).code, "not_yet", "perm not_yet");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.VPN_PERMISSION).action, SelfCheck.Action.CONNECT, "perm connect");

        // LISTS
        in = cleanInput();
        in.storeReadable = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "store_unreadable", "lists store bad");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).action, SelfCheck.Action.OPEN_KEYS, "lists store action");

        in = cleanInput();
        in.catalogReadable = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "catalog_unreadable", "lists catalog bad");

        in = cleanInput();
        in.othersAllowed = false;
        in.ownServers = 2;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "own_only", "lists own only");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).level, SelfCheck.Level.OK, "lists own only ok");

        in = cleanInput();
        in.othersAllowed = false;
        in.ownServers = 0;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "none_enabled", "lists none enabled");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).action, SelfCheck.Action.OPEN_ADD_SERVER, "lists add action");

        in = cleanInput();
        in.listsCount = 0;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "not_loaded", "lists not loaded");

        in = cleanInput();
        in.listsUpdatedAtMs = NOW_MS + 3_600_000L;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "future_date", "lists future");

        in = cleanInput();
        in.listsUpdatedAtMs = NOW_MS - 5L * 86_400_000L;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).code, "stale", "lists stale");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.LISTS).level, SelfCheck.Level.ATTENTION, "lists stale level");

        // RESERVE
        in = cleanInput();
        in.reserveRunning = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.RESERVE).code, "preparing", "reserve preparing");

        in = cleanInput();
        in.reserveCount = 0;
        in.doubled = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.RESERVE).code, "empty_doubled", "reserve empty doubled");

        in = cleanInput();
        in.reserveCount = 0;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.RESERVE).code, "empty", "reserve empty");

        in = cleanInput();
        in.reserveAtSeconds = NOW_MS / 1000L - 8L * 86_400L;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.RESERVE).code, "stale", "reserve stale");

        // ENGINE
        in = cleanInput();
        in.engineOk = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.ENGINE).level, SelfCheck.Level.PROBLEM, "engine fail");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.ENGINE).action, SelfCheck.Action.OPEN_UPDATE, "engine update action");

        in.hasCrash = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.ENGINE).action, SelfCheck.Action.SHOW_CRASH, "engine crash action");

        // CONNECTION
        in = cleanInput();
        in.openSession = false;
        in.poolWorks = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "pool_ok", "conn pool ok");

        in.poolWorks = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "pool_waiting", "conn pool waiting");

        in = cleanInput();
        in.checkupBadHere = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "check_issue", "conn check issue");

        in = cleanInput();
        in.healthCut = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "cut", "conn cut");

        in = cleanInput();
        in.healthState = Health.State.BYPASS;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "bypass", "conn bypass");

        in = cleanInput();
        in.healthState = Health.State.SEARCHING;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "busy", "conn busy");

        in = cleanInput();
        in.healthState = Health.State.NO_KEY;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "no_data", "conn no_data");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).level, SelfCheck.Level.PROBLEM, "conn problem");

        in = cleanInput();
        in.vpnActive = false;
        in.starting = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "busy", "conn starting");

        in = cleanInput();
        in.vpnActive = false;
        in.lastFailed = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "failed", "conn failed");

        in = cleanInput();
        in.vpnActive = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).code, "off", "conn off");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CONNECTION).level, SelfCheck.Level.OK, "conn off ok");

        // BATTERY
        in = cleanInput();
        in.ignoringBattery = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.BATTERY).code, "optimized", "battery optimized");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.BATTERY).action, SelfCheck.Action.OPEN_BATTERY, "battery action");

        in = cleanInput();
        in.powerSave = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.BATTERY).code, "power_save", "battery power_save");

        in = cleanInput();
        in.restrictedBackground = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.BATTERY).code, "data_saver", "battery data_saver");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.BATTERY).action, SelfCheck.Action.OPEN_AUTO, "battery auto action");

        // NOTIFICATIONS
        in = cleanInput();
        in.notificationsEnabled = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NOTIFICATIONS).code, "off", "notifications off");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.NOTIFICATIONS).action, SelfCheck.Action.OPEN_NOTIFICATIONS, "notifications action");

        // FREE_SPACE
        in = cleanInput();
        in.freeBytes = -1L;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.FREE_SPACE).code, "unknown", "space unknown");

        in = cleanInput();
        in.freeBytes = 10L << 20;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.FREE_SPACE).code, "critical", "space critical");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.FREE_SPACE).level, SelfCheck.Level.PROBLEM, "space critical level");

        in = cleanInput();
        in.freeBytes = 50L << 20;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.FREE_SPACE).code, "low", "space low");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.FREE_SPACE).level, SelfCheck.Level.ATTENTION, "space low level");

        // UPDATE
        in = cleanInput();
        in.updateReady = "4.2.0";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.UPDATE).code, "ready", "update ready");

        in = cleanInput();
        in.updateKnown = "4.2.0";
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.UPDATE).code, "available", "update available");

        in = cleanInput();
        in.autoUpdateOn = false;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.UPDATE).code, "auto_off", "update auto_off");

        // CRASH
        in = cleanInput();
        in.hasCrash = true;
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CRASH).code, "recorded", "crash recorded");
        same(find(SelfCheck.evaluate(in), SelfCheck.Item.CRASH).action, SelfCheck.Action.SHOW_CRASH, "crash action");
    }

    private static void checkFirstAdvicePriority() {
        // Attention earlier (RESERVE) must lose to Problem later (ENGINE).
        SelfCheck.Input in = cleanInput();
        in.reserveCount = 0;
        in.engineOk = false;
        SelfCheck.Report report = SelfCheck.evaluate(in);
        same(report.overall, SelfCheck.Level.PROBLEM, "problem beats attention");
        same(report.firstIssue.item, SelfCheck.Item.ENGINE, "engine is first problem");
        same(report.summary, "First, update or reinstall the app so the engine starts.", "engine first advice en");

        // Two attentions: earlier wins (RESERVE before NOTIFICATIONS).
        in = cleanInput();
        in.reserveCount = 0;
        in.notificationsEnabled = false;
        report = SelfCheck.evaluate(in);
        same(report.overall, SelfCheck.Level.ATTENTION, "attention overall");
        same(report.firstIssue.item, SelfCheck.Item.RESERVE, "earlier attention wins");
        same(report.summary, "Prepare a reserve in closed networks.", "reserve first advice en");

        // Two problems: earlier wins (INTERNET before FREE_SPACE).
        in = cleanInput();
        in.link = null;
        in.freeBytes = 5L << 20;
        report = SelfCheck.evaluate(in);
        same(report.firstIssue.item, SelfCheck.Item.INTERNET, "earlier problem wins");
        same(report.summary, "First, check Wi-Fi or mobile data.", "internet first advice en");
    }

    private static void checkRussianTexts() throws Exception {
        Texts.use("ru");
        SelfCheck.Report ok = SelfCheck.evaluate(cleanInput());
        same(ok.summary, "Всё в порядке", "ru summary ok");
        same(SelfCheck.levelLabel(SelfCheck.Level.OK), "В порядке", "ru level ok");
        same(SelfCheck.levelLabel(SelfCheck.Level.ATTENTION), "Внимание", "ru level attention");
        same(SelfCheck.levelLabel(SelfCheck.Level.PROBLEM), "Проблема", "ru level problem");

        SelfCheck.Input bad = cleanInput();
        bad.nowMs = 1000L;
        SelfCheck.Report clockBad = SelfCheck.evaluate(bad);
        same(clockBad.firstIssue.item, SelfCheck.Item.CLOCK, "ru clock first");
        same(clockBad.summary, "Сначала исправьте дату и время на телефоне.", "ru clock advice");
    }

    private static void checkPlainTextSanitization() {
        SelfCheck.Input in = cleanInput();
        in.appVersion = "4.1.0 192.0.2.1";
        in.androidRelease = "14 secret-wifi";
        in.updateReady = "4.2.0";
        in.engineOk = false;
        SelfCheck.Report report = SelfCheck.evaluate(in);
        String text = report.plainText;
        expect(text.startsWith("Workbench VPN self-check 1\n"), "header");
        expect(text.contains("version = unknown\n"), "bad version sanitized");
        expect(text.contains("android = unknown\n"), "bad android sanitized");
        expect(text.contains("week = " + FieldReport.week(NOW_MS) + "\n"), "week present");
        expect(text.contains("engine = problem (failed)\n"), "engine line");
        expect(text.contains("summary = problem (engine)\n"), "summary line");
        expect(!text.contains("192.0.2.1"), "no ip leaked");
        expect(!text.contains("secret-wifi"), "no wifi leaked");
        expect(!text.contains("4.2.0"), "no version string in status line");
    }

    private static void checkSourceReporting() throws Exception {
        Texts.use("en");
        SelfCheck.Input in = cleanInput();
        in.listsSource = "jsdelivr";
        in.updateSource = "proxyworkbench";
        SelfCheck.Report report = SelfCheck.evaluate(in);
        expect(find(report, SelfCheck.Item.LISTS).message.contains("jsDelivr"), "lists source shown");
        expect(find(report, SelfCheck.Item.UPDATE).message.contains("proxyworkbench.com"), "update source shown");
        expect(report.plainText.contains("lists_source = jsdelivr\n"), "lists source in report");
        expect(report.plainText.contains("update_source = proxyworkbench\n"), "update source in report");

        in.listsSource = "https://private.example/secret";
        in.updateSource = "custom";
        report = SelfCheck.evaluate(in);
        expect(!report.plainText.contains("private.example"), "no raw custom url in report");
        expect(report.plainText.contains("update_source = custom\n"), "custom label in report");
        Texts.use("zh");
        expect(!find(SelfCheck.evaluate(in), SelfCheck.Item.UPDATE).message.contains("。 "), "no space between Chinese sentences");
        Texts.use("en");
    }

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        checkOrderAndAllOk();
        checkEveryState();
        checkFirstAdvicePriority();
        checkPlainTextSanitization();
        checkSourceReporting();
        checkRussianTexts();
        System.out.println("SelfCheck OK");
    }
}
