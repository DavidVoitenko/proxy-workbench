// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.update.Delivery;

/** Pure decisions and safe plain-text report for the self-check screen. No Android here. */
public final class SelfCheck {
    public enum Level { OK, ATTENTION, PROBLEM }

    /** Exact order shown on the screen and in the plain-text report. */
    public enum Item {
        INTERNET,
        CLOCK,
        NETWORK,
        OTHER_VPN,
        VPN_PERMISSION,
        LISTS,
        RESERVE,
        ENGINE,
        CONNECTION,
        BATTERY,
        NOTIFICATIONS,
        FREE_SPACE,
        UPDATE,
        CRASH
    }

    public enum Action {
        NONE,
        OPEN_NETWORKS,
        OPEN_SIGN_IN,
        OPEN_DATE,
        OPEN_CLOSED_NET,
        CHECK_NETWORK,
        OPEN_VPN_SETTINGS,
        CONNECT,
        OPEN_KEYS,
        OPEN_COUNTRIES,
        OPEN_ADD_SERVER,
        OPEN_CHECK,
        GO_HOME,
        OPEN_BATTERY,
        OPEN_AUTO,
        OPEN_NOTIFICATIONS,
        OPEN_STORAGE,
        OPEN_UPDATE,
        SHOW_CRASH
    }

    public static final long MIN_VALID_CLOCK_MS = 1735689600_000L; // 2025-01-01 UTC
    public static final long MAX_VALID_CLOCK_MS = 4102444800_000L; // 2100-01-01 UTC
    public static final long LISTS_STALE_MS = 3L * 86_400_000L;
    public static final long RESERVE_STALE_SECONDS = 7L * 86_400L;
    public static final long SPACE_PROBLEM_BYTES = 20L << 20;
    public static final long SPACE_ATTENTION_BYTES = 100L << 20;

    static final String REPORT_HEADER = "Workbench VPN self-check 1";

    private SelfCheck() { }

    /** Raw facts collected from Android before evaluation. */
    public static final class Input {
        public long nowMs;
        public String appVersion;
        public String androidRelease;
        public String link;
        public boolean validated;
        public boolean portal;
        public NetState.Kind netKind = NetState.Kind.UNKNOWN;
        public boolean allowedProbed;
        public boolean allowedClockWrong;
        public boolean allowedHasAnswer;
        public boolean directSkippedForPrivacy;
        public boolean vpnActive;
        public boolean openSession;
        public Health.State healthState = Health.State.OFF;
        public boolean healthCut;
        public boolean poolWorks;
        public boolean starting;
        public boolean lastFailed;
        public boolean checkupBadHere;
        public boolean vpnPermitted;
        public boolean vpnLocked;
        public boolean vpnRefused;
        public boolean storeReadable = true;
        public boolean catalogReadable = true;
        public boolean othersAllowed;
        public int ownServers;
        public int listsCount;
        public long listsUpdatedAtMs;
        public int reserveCount;
        public long reserveAtSeconds;
        public boolean reserveRunning;
        public boolean doubled;
        public boolean engineOk;
        public boolean ignoringBattery = true;
        public boolean powerSave;
        public boolean restrictedBackground;
        public boolean notificationsEnabled = true;
        public long freeBytes = -1L;
        public String updateReady;
        public String updateKnown;
        public boolean autoUpdateOn = true;
        public String listsSource;
        public String updateSource;
        public boolean hasCrash;
    }

    public static final class Row {
        public final Item item;
        public final Level level;
        public final String title;
        public final String message;
        public final Action action;
        public final String actionLabel;
        public final String code;

        Row(Item item, Level level, String title, String message, Action action, String actionLabel, String code) {
            this.item = item;
            this.level = level;
            this.title = title;
            this.message = message;
            this.action = action;
            this.actionLabel = actionLabel;
            this.code = code;
        }
    }

    public static final class Report {
        public final List<Row> rows;
        public final Level overall;
        public final Row firstIssue;
        public final String summary;
        public final String plainText;

        Report(List<Row> rows, Level overall, Row firstIssue, String summary, String plainText) {
            this.rows = Collections.unmodifiableList(rows);
            this.overall = overall;
            this.firstIssue = firstIssue;
            this.summary = summary;
            this.plainText = plainText;
        }
    }

    public static Report evaluate(Input in) {
        List<Row> rows = new ArrayList<Row>(Item.values().length);
        for (Item item : Item.values()) {
            if (item != Item.UPDATE || !Delivery.STORE) rows.add(row(item, in)); // a store looks for updates itself
        }

        Row firstProblem = null;
        Row firstAttention = null;
        for (Row row : rows) {
            if (row.level == Level.PROBLEM && firstProblem == null) firstProblem = row;
            else if (row.level == Level.ATTENTION && firstAttention == null) firstAttention = row;
        }
        Row first = firstProblem != null ? firstProblem : firstAttention;
        Level overall = firstProblem != null ? Level.PROBLEM : firstAttention != null ? Level.ATTENTION : Level.OK;
        String summary = first == null ? Lang.t("health_summary_ok") : firstAdvice(first);
        return new Report(rows, overall, first, summary, plainText(in, rows, overall, first));
    }

    private static Row row(Item item, Input in) {
        switch (item) {
            case INTERNET: return internet(in);
            case CLOCK: return clock(in);
            case NETWORK: return network(in);
            case OTHER_VPN: return otherVpn(in);
            case VPN_PERMISSION: return vpnPermission(in);
            case LISTS: return lists(in);
            case RESERVE: return reserve(in);
            case ENGINE: return engine(in);
            case CONNECTION: return connection(in);
            case BATTERY: return battery(in);
            case NOTIFICATIONS: return notifications(in);
            case FREE_SPACE: return freeSpace(in);
            case UPDATE: return update(in);
            case CRASH: return crash(in);
            default: throw new AssertionError(item);
        }
    }

    private static Row make(Item item, Level level, String msg, Action action, String code) {
        return new Row(item, level, itemTitle(item), msg, action, actionLabel(action), code);
    }

    private static Row internet(Input in) {
        if (in.link == null || in.openSession && in.healthState == Health.State.NO_NETWORK) {
            return make(Item.INTERNET, Level.PROBLEM, Lang.t("health_msg_internet_no_network"), Action.OPEN_NETWORKS, "no_network");
        }
        if (in.portal) {
            return make(Item.INTERNET, Level.PROBLEM, Lang.t("health_msg_internet_sign_in"), Action.OPEN_SIGN_IN, "sign_in");
        }
        if ("vpn".equals(in.link)) {
            return make(Item.INTERNET, Level.ATTENTION, Lang.t("health_msg_internet_other_vpn"), Action.OPEN_VPN_SETTINGS, "other_vpn");
        }
        if (in.openSession && in.healthState == Health.State.NO_INTERNET || in.allowedProbed && !in.allowedHasAnswer && !in.validated) {
            return make(Item.INTERNET, Level.PROBLEM, Lang.t("health_msg_internet_no_internet"), Action.OPEN_NETWORKS, "no_internet");
        }
        if (!in.validated && !in.allowedHasAnswer && !(in.openSession && (in.healthState == Health.State.CONNECTED
                || in.healthState == Health.State.BYPASS || in.healthState == Health.State.ALLOWED_ONLY
                || in.healthState == Health.State.CLOCK))) {
            return make(Item.INTERNET, Level.ATTENTION, Lang.t("health_msg_internet_unconfirmed"), Action.OPEN_NETWORKS, "unconfirmed");
        }
        return make(Item.INTERNET, Level.OK, Lang.t("health_msg_internet_ok"), Action.NONE, "ok");
    }

    private static Row clock(Input in) {
        if (in.nowMs < MIN_VALID_CLOCK_MS || in.nowMs > MAX_VALID_CLOCK_MS
                || in.openSession && in.healthState == Health.State.CLOCK || in.allowedClockWrong) {
            return make(Item.CLOCK, Level.PROBLEM, Lang.t("health_msg_clock_wrong"), Action.OPEN_DATE, "wrong");
        }
        if (in.allowedProbed && !in.allowedClockWrong
                || in.openSession && (in.healthState == Health.State.CONNECTED || in.healthState == Health.State.BYPASS)) {
            return make(Item.CLOCK, Level.OK, Lang.t("health_msg_clock_ok"), Action.NONE, "ok");
        }
        if (in.directSkippedForPrivacy) {
            return make(Item.CLOCK, Level.ATTENTION, Lang.t("health_msg_clock_skipped"), Action.CHECK_NETWORK, "skipped_hidden");
        }
        return make(Item.CLOCK, Level.ATTENTION, Lang.t("health_msg_clock_unverified"), Action.OPEN_DATE, "unverified");
    }

    private static Row network(Input in) {
        NetState.Kind kind = in.netKind == null ? NetState.Kind.UNKNOWN : in.netKind;
        if (in.portal) {
            return make(Item.NETWORK, Level.PROBLEM, Lang.t("health_msg_network_sign_in"), Action.OPEN_SIGN_IN, "sign_in");
        }
        if (kind == NetState.Kind.NO_INTERNET || in.link == null) {
            return make(Item.NETWORK, Level.PROBLEM, Lang.t("health_msg_network_offline"), Action.OPEN_NETWORKS, "no_internet");
        }
        if ("vpn".equals(in.link)) {
            return make(Item.NETWORK, Level.ATTENTION, Lang.t("health_msg_network_other_vpn"), Action.OPEN_VPN_SETTINGS, "other_vpn");
        }
        if (kind == NetState.Kind.APPROVED_ONLY) {
            return make(Item.NETWORK, Level.ATTENTION, Lang.t("health_msg_network_approved"), Action.OPEN_CLOSED_NET, "approved_only");
        }
        if (kind == NetState.Kind.ORDINARY) {
            return make(Item.NETWORK, Level.OK, Lang.t("health_msg_network_ordinary"), Action.NONE, "ordinary");
        }
        if (in.directSkippedForPrivacy) {
            return make(Item.NETWORK, Level.ATTENTION, Lang.t("health_msg_network_skipped"), Action.CHECK_NETWORK, "skipped_hidden");
        }
        return make(Item.NETWORK, Level.ATTENTION, Lang.t("health_msg_network_unknown"), Action.CHECK_NETWORK, "unknown");
    }

    private static Row otherVpn(Input in) {
        if ("vpn".equals(in.link)) {
            return make(Item.OTHER_VPN, Level.PROBLEM, Lang.t("health_msg_other_vpn_active"), Action.OPEN_VPN_SETTINGS, "active");
        }
        return make(Item.OTHER_VPN, Level.OK, Lang.t("health_msg_other_vpn_ok"), Action.NONE, "ok");
    }

    private static Row vpnPermission(Input in) {
        if (in.vpnLocked) {
            return make(Item.VPN_PERMISSION, Level.PROBLEM, Lang.t("health_msg_perm_locked"), Action.OPEN_VPN_SETTINGS, "locked");
        }
        if (in.vpnRefused && !in.vpnActive) {
            return make(Item.VPN_PERMISSION, Level.PROBLEM, Lang.t("health_msg_perm_refused"), Action.OPEN_VPN_SETTINGS, "refused");
        }
        if (in.vpnActive || in.vpnPermitted && !"vpn".equals(in.link)) {
            return make(Item.VPN_PERMISSION, Level.OK, Lang.t("health_msg_perm_ok"), Action.NONE, "ok");
        }
        if ("vpn".equals(in.link)) {
            return make(Item.VPN_PERMISSION, Level.ATTENTION, Lang.t("health_msg_perm_other_vpn"), Action.OPEN_VPN_SETTINGS, "other_vpn");
        }
        return make(Item.VPN_PERMISSION, Level.ATTENTION, Lang.t("health_msg_perm_not_yet"), Action.CONNECT, "not_yet");
    }

    private static Row lists(Input in) {
        if (!in.storeReadable) {
            return make(Item.LISTS, Level.PROBLEM, Lang.t("health_msg_lists_store_bad"), Action.OPEN_KEYS, "store_unreadable");
        }
        if (!in.catalogReadable) {
            return make(Item.LISTS, Level.PROBLEM, Lang.t("health_msg_lists_catalog_bad"), Action.OPEN_UPDATE, "catalog_unreadable");
        }
        if (!in.othersAllowed && in.ownServers > 0) {
            return make(Item.LISTS, Level.OK, Lang.t("health_msg_lists_own_only"), Action.NONE, "own_only");
        }
        if (!in.othersAllowed) {
            return make(Item.LISTS, Level.ATTENTION, Lang.t("health_msg_lists_none"), Action.OPEN_ADD_SERVER, "none_enabled");
        }
        if (in.listsUpdatedAtMs <= 0 || in.listsCount <= 0) {
            return make(Item.LISTS, Level.ATTENTION, Lang.t("health_msg_lists_not_loaded"), Action.OPEN_COUNTRIES, "not_loaded");
        }
        if (in.nowMs < in.listsUpdatedAtMs) {
            return make(Item.LISTS, Level.ATTENTION, Lang.t("health_msg_lists_future"), Action.OPEN_DATE, "future_date");
        }
        long ageMs = in.nowMs - in.listsUpdatedAtMs;
        if (ageMs > LISTS_STALE_MS) {
            return make(Item.LISTS, Level.ATTENTION, withSource(Lang.t("health_msg_lists_stale", age(ageMs)), in.listsSource), Action.OPEN_COUNTRIES, "stale");
        }
        return make(Item.LISTS, Level.OK, withSource(Lang.t("health_msg_lists_fresh", age(ageMs)), in.listsSource), Action.NONE, "fresh");
    }

    private static Row reserve(Input in) {
        if (in.reserveRunning) {
            return make(Item.RESERVE, Level.ATTENTION, Lang.t("health_msg_reserve_preparing"), Action.OPEN_CLOSED_NET, "preparing");
        }
        if (in.reserveCount <= 0 && in.doubled) {
            return make(Item.RESERVE, Level.ATTENTION, Lang.t("health_msg_reserve_empty_doubled"), Action.OPEN_CLOSED_NET, "empty_doubled");
        }
        if (in.reserveCount <= 0) {
            return make(Item.RESERVE, Level.ATTENTION, Lang.t("health_msg_reserve_empty"), Action.OPEN_CLOSED_NET, "empty");
        }
        long nowSec = in.nowMs / 1000L;
        if (in.reserveAtSeconds > 0 && nowSec - in.reserveAtSeconds > RESERVE_STALE_SECONDS) {
            return make(Item.RESERVE, Level.ATTENTION, Lang.t("health_msg_reserve_stale", NetState.servers(in.reserveCount)),
                Action.OPEN_CLOSED_NET, "stale");
        }
        return make(Item.RESERVE, Level.OK, Lang.t("health_msg_reserve_ready", NetState.servers(in.reserveCount)), Action.NONE, "ready");
    }

    private static Row engine(Input in) {
        if (in.engineOk) {
            return make(Item.ENGINE, Level.OK, Lang.t("health_msg_engine_ok"), Action.NONE, "ok");
        }
        return make(Item.ENGINE, Level.PROBLEM, Lang.t("health_msg_engine_failed"),
            in.hasCrash ? Action.SHOW_CRASH : Action.OPEN_UPDATE, "failed");
    }

    private static Row connection(Input in) {
        if (in.vpnActive && !in.openSession) {
            return in.poolWorks
                ? make(Item.CONNECTION, Level.OK, Lang.t("health_msg_conn_pool_ok"), Action.NONE, "pool_ok")
                : make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_pool_waiting"), Action.NONE, "pool_waiting");
        }
        if (in.vpnActive) {
            if (in.healthState == Health.State.CONNECTED) {
                if (in.checkupBadHere) {
                    return make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_check_issue"), Action.OPEN_CHECK, "check_issue");
                }
                if (in.healthCut) {
                    return make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_cut"), Action.OPEN_CHECK, "cut");
                }
                return make(Item.CONNECTION, Level.OK, Lang.t("health_msg_conn_ok"), Action.NONE, "connected");
            }
            if (in.healthState == Health.State.BYPASS) {
                return make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_bypass"), Action.OPEN_CHECK, "bypass");
            }
            if (in.healthState == Health.State.STARTING || in.healthState == Health.State.SEARCHING || in.starting) {
                return make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_busy"), Action.NONE, "busy");
            }
            return make(Item.CONNECTION, Level.PROBLEM, Lang.t("health_msg_conn_no_data"), Action.GO_HOME, "no_data");
        }
        if (in.starting) {
            return make(Item.CONNECTION, Level.ATTENTION, Lang.t("health_msg_conn_busy"), Action.NONE, "busy");
        }
        if (in.lastFailed) {
            return make(Item.CONNECTION, Level.PROBLEM, Lang.t("health_msg_conn_failed"), Action.GO_HOME, "failed");
        }
        return make(Item.CONNECTION, Level.OK, Lang.t("health_msg_conn_off"), Action.NONE, "off");
    }

    private static Row battery(Input in) {
        if (!in.ignoringBattery) {
            return make(Item.BATTERY, Level.ATTENTION, Lang.t("health_msg_battery_optimized"), Action.OPEN_BATTERY, "optimized");
        }
        if (in.powerSave) {
            return make(Item.BATTERY, Level.ATTENTION, Lang.t("health_msg_battery_power_save"), Action.OPEN_BATTERY, "power_save");
        }
        if (in.restrictedBackground) {
            return make(Item.BATTERY, Level.ATTENTION, Lang.t("health_msg_battery_data_saver"), Action.OPEN_AUTO, "data_saver");
        }
        return make(Item.BATTERY, Level.OK, Lang.t("health_msg_battery_ok"), Action.NONE, "ok");
    }

    private static Row notifications(Input in) {
        if (!in.notificationsEnabled) {
            return make(Item.NOTIFICATIONS, Level.ATTENTION, Lang.t("health_msg_notif_off"), Action.OPEN_NOTIFICATIONS, "off");
        }
        return make(Item.NOTIFICATIONS, Level.OK, Lang.t("health_msg_notif_ok"), Action.NONE, "ok");
    }

    private static Row freeSpace(Input in) {
        if (in.freeBytes < 0) {
            return make(Item.FREE_SPACE, Level.ATTENTION, Lang.t("health_msg_space_unknown"), Action.OPEN_STORAGE, "unknown");
        }
        String shown = formatSpace(in.freeBytes);
        if (in.freeBytes < SPACE_PROBLEM_BYTES) {
            return make(Item.FREE_SPACE, Level.PROBLEM, Lang.t("health_msg_space_critical", shown), Action.OPEN_STORAGE, "critical");
        }
        if (in.freeBytes < SPACE_ATTENTION_BYTES) {
            return make(Item.FREE_SPACE, Level.ATTENTION, Lang.t("health_msg_space_low", shown), Action.OPEN_STORAGE, "low");
        }
        return make(Item.FREE_SPACE, Level.OK, Lang.t("health_msg_space_ok", shown), Action.NONE, "ok");
    }

    private static Row update(Input in) {
        if (notEmpty(in.updateReady)) {
            return make(Item.UPDATE, Level.ATTENTION, withSource(Lang.t("health_msg_update_ready", in.updateReady.trim()), in.updateSource), Action.OPEN_UPDATE, "ready");
        }
        if (notEmpty(in.updateKnown)) {
            return make(Item.UPDATE, Level.ATTENTION, withSource(Lang.t("health_msg_update_available", in.updateKnown.trim()), in.updateSource), Action.OPEN_UPDATE, "available");
        }
        if (!in.autoUpdateOn) {
            return make(Item.UPDATE, Level.ATTENTION, Lang.t("health_msg_update_auto_off"), Action.OPEN_UPDATE, "auto_off");
        }
        return make(Item.UPDATE, Level.OK, withSource(Lang.t("health_msg_update_ok"), in.updateSource), Action.NONE, "ok");
    }

    private static Row crash(Input in) {
        if (in.hasCrash) {
            return make(Item.CRASH, Level.ATTENTION, Lang.t("health_msg_crash_recorded"), Action.SHOW_CRASH, "recorded");
        }
        return make(Item.CRASH, Level.OK, Lang.t("health_msg_crash_none"), Action.NONE, "none");
    }

    private static String itemTitle(Item item) {
        switch (item) {
            case INTERNET: return Lang.t("health_item_internet");
            case CLOCK: return Lang.t("health_item_clock");
            case NETWORK: return Lang.t("health_item_network");
            case OTHER_VPN: return Lang.t("health_item_other_vpn");
            case VPN_PERMISSION: return Lang.t("health_item_vpn_permission");
            case LISTS: return Lang.t("health_item_lists");
            case RESERVE: return Lang.t("health_item_reserve");
            case ENGINE: return Lang.t("health_item_engine");
            case CONNECTION: return Lang.t("health_item_connection");
            case BATTERY: return Lang.t("health_item_battery");
            case NOTIFICATIONS: return Lang.t("health_item_notifications");
            case FREE_SPACE: return Lang.t("health_item_free_space");
            case UPDATE: return Lang.t("health_item_update");
            case CRASH: return Lang.t("health_item_crash");
            default: throw new AssertionError(item);
        }
    }

    private static String actionLabel(Action action) {
        switch (action) {
            case OPEN_NETWORKS: return Lang.t("health_btn_networks");
            case OPEN_SIGN_IN: return Lang.t("health_btn_sign_in");
            case OPEN_DATE: return Lang.t("health_btn_date");
            case OPEN_CLOSED_NET: return Lang.t("health_btn_closed_net");
            case CHECK_NETWORK: return Lang.t("health_btn_check_net");
            case OPEN_VPN_SETTINGS: return Lang.t("health_btn_vpn_settings");
            case CONNECT: return Lang.t("health_btn_connect");
            case OPEN_KEYS: return Lang.t("health_btn_keys");
            case OPEN_COUNTRIES: return Lang.t("health_btn_countries");
            case OPEN_ADD_SERVER: return Lang.t("health_btn_add_server");
            case OPEN_CHECK: return Lang.t("health_btn_check");
            case GO_HOME: return Lang.t("health_btn_home");
            case OPEN_BATTERY: return Lang.t("health_btn_battery");
            case OPEN_AUTO: return Lang.t("health_btn_auto");
            case OPEN_NOTIFICATIONS: return Lang.t("health_btn_notifications");
            case OPEN_STORAGE: return Lang.t("health_btn_storage");
            case OPEN_UPDATE: return Lang.t("health_btn_update");
            case SHOW_CRASH: return Lang.t("health_btn_crash");
            default: return "";
        }
    }

    public static String levelLabel(Level level) {
        switch (level) {
            case OK: return Lang.t("health_level_ok");
            case ATTENTION: return Lang.t("health_level_attention");
            case PROBLEM: return Lang.t("health_level_problem");
            default: throw new AssertionError(level);
        }
    }

    private static String firstAdvice(Row first) {
        switch (first.item) {
            case INTERNET:
                if ("sign_in".equals(first.code)) return Lang.t("health_first_internet_sign_in");
                if ("other_vpn".equals(first.code)) return Lang.t("health_first_internet_other_vpn");
                return Lang.t("health_first_internet_offline");
            case CLOCK:
                if ("wrong".equals(first.code)) return Lang.t("health_first_clock_wrong");
                return Lang.t("health_first_clock_check");
            case NETWORK:
                if ("sign_in".equals(first.code)) return Lang.t("health_first_network_sign_in");
                if ("no_internet".equals(first.code)) return Lang.t("health_first_network_offline");
                if ("approved_only".equals(first.code)) return Lang.t("health_first_network_approved");
                if ("other_vpn".equals(first.code)) return Lang.t("health_first_network_other_vpn");
                return Lang.t("health_first_network_check");
            case OTHER_VPN: return Lang.t("health_first_other_vpn");
            case VPN_PERMISSION:
                if ("not_yet".equals(first.code)) return Lang.t("health_first_perm_ask");
                return Lang.t("health_first_perm_fix");
            case LISTS:
                if ("store_unreadable".equals(first.code)) return Lang.t("health_first_lists_store");
                if ("catalog_unreadable".equals(first.code)) return Lang.t("health_first_lists_catalog");
                if ("none_enabled".equals(first.code)) return Lang.t("health_first_lists_none");
                return Lang.t("health_first_lists_refresh");
            case RESERVE: return Lang.t("health_first_reserve");
            case ENGINE: return Lang.t("health_first_engine");
            case CONNECTION:
                if (first.level == Level.PROBLEM) return Lang.t("health_first_conn_problem");
                return Lang.t("health_first_conn_attention");
            case BATTERY: return Lang.t("health_first_battery");
            case NOTIFICATIONS: return Lang.t("health_first_notifications");
            case FREE_SPACE: return Lang.t("health_first_space");
            case UPDATE: return Lang.t("health_first_update");
            case CRASH: return Lang.t("health_first_crash");
            default: return Lang.t("health_summary_ok");
        }
    }

    private static String age(long ageMs) {
        long hours = Math.max(0L, ageMs / 3_600_000L);
        if (hours < 1L) return Lang.t("health_age_now");
        if (hours < 48L) return Lang.t("health_age_hours", hours);
        return Lang.t("health_age_days", hours / 24L);
    }

    private static String formatSpace(long bytes) {
        long gib = 1L << 30;
        if (bytes >= gib) {
            long tenths = (bytes * 10L + gib / 2L) / gib;
            String value = (tenths / 10L) + "." + (tenths % 10L);
            return Lang.t("health_size_gb", Lang.number(value));
        }
        return Lang.size(bytes);
    }

    private static boolean notEmpty(String text) {
        return text != null && !text.trim().isEmpty();
    }

    private static String sanitize(String raw, String allowedPattern, int maxLen) {
        if (raw == null) return "unknown";
        String clean = raw.trim();
        if (clean.isEmpty() || clean.length() > maxLen || !clean.matches(allowedPattern)) return "unknown";
        return clean;
    }

    private static String safeSource(String raw) {
        if (raw == null) return "";
        String code = raw.trim().toLowerCase(Locale.ROOT);
        if ("github".equals(code) || "github_raw".equals(code) || "jsdelivr".equals(code)
                || "proxyworkbench".equals(code) || "custom".equals(code) || "mirror".equals(code)) {
            return code;
        }
        return "";
    }

    private static String sourceLabel(String raw) {
        String code = safeSource(raw);
        if ("github".equals(code)) return "GitHub";
        if ("github_raw".equals(code)) return "GitHub raw";
        if ("jsdelivr".equals(code)) return "jsDelivr";
        if ("proxyworkbench".equals(code)) return "proxyworkbench.com";
        if ("custom".equals(code)) return Lang.t("health_source_custom");
        if ("mirror".equals(code)) return Lang.t("health_source_mirror");
        return "";
    }

    private static String withSource(String message, String sourceCode) {
        String label = sourceLabel(sourceCode);
        return label.isEmpty() ? message : Lang.join(message, Lang.t("health_source_from", label));
    }

    private static String plainText(Input in, List<Row> rows, Level overall, Row first) {
        StringBuilder out = new StringBuilder(REPORT_HEADER);
        out.append("\nversion = ").append(sanitize(in.appVersion, "[0-9A-Za-z._-]+", 24));
        out.append("\nandroid = ").append(sanitize(in.androidRelease, "[0-9.]+", 12));
        out.append("\nweek = ").append(FieldReport.week(in.nowMs));
        for (Row row : rows) {
            String level = row.level.name().toLowerCase(Locale.ROOT);
            out.append('\n').append(row.item.name().toLowerCase(Locale.ROOT)).append(" = ").append(level);
            if (!level.equals(row.code)) out.append(" (").append(row.code).append(')');
        }
        String listsSource = safeSource(in.listsSource);
        if (!listsSource.isEmpty()) out.append("\nlists_source = ").append(listsSource);
        String updateSource = safeSource(in.updateSource);
        if (!updateSource.isEmpty()) out.append("\nupdate_source = ").append(updateSource);
        out.append("\nsummary = ").append(overall.name().toLowerCase(Locale.ROOT));
        if (first != null) out.append(" (").append(first.item.name().toLowerCase(Locale.ROOT)).append(')');
        out.append('\n');
        return out.toString();
    }
}
