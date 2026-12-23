// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;

/** Pure words and classification for the state of the network and the reserve of servers. */
public final class NetState {
    public enum Kind { UNKNOWN, ORDINARY, APPROVED_ONLY, NO_INTERNET }

    private NetState() { }

    /** Never guesses: returns UNKNOWN when nothing has measured this network yet. */
    public static Kind of(boolean hasLink, Health.State health, boolean openSession, boolean limited, Boolean allowedActive) {
        if (!hasLink || openSession && (health == Health.State.NO_NETWORK || health == Health.State.NO_INTERNET)) {
            return Kind.NO_INTERNET;
        }
        if (openSession && health == Health.State.ALLOWED_ONLY) return Kind.APPROVED_ONLY;
        if (allowedActive != null) return allowedActive.booleanValue() ? Kind.APPROVED_ONLY : Kind.ORDINARY;
        if (limited) return Kind.APPROVED_ONLY;
        return Kind.UNKNOWN;
    }

    /** Quiet line for Home. Empty string while UNKNOWN so nothing is shown. */
    public static String homeLine(Kind kind) {
        switch (kind) {
            case ORDINARY: return Lang.t("closed_net_ordinary");
            case APPROVED_ONLY: return Lang.t("closed_net_approved");
            case NO_INTERNET: return Lang.t("closed_net_offline");
            default: return "";
        }
    }

    /** Line for the Closed networks screen, including UNKNOWN. */
    public static String pageLine(Kind kind) {
        return kind == Kind.UNKNOWN ? Lang.t("closed_net_unknown") : homeLine(kind);
    }

    /** Short second line for the row in MoreScreen. */
    public static String moreSummary(Kind kind, int reserveCount, boolean preparing) {
        if (kind == Kind.APPROVED_ONLY) return Lang.t("closed_short_approved");
        if (kind == Kind.NO_INTERNET) return Lang.t("closed_short_offline");
        if (preparing) return Lang.t("closed_short_preparing");
        if (kind == Kind.ORDINARY) return Lang.t(reserveCount > 0 ? "closed_short_ordinary_ready" : "closed_short_ordinary_empty");
        return Lang.t(reserveCount > 0 ? "closed_short_ready" : "closed_short_empty");
    }

    /** Server count with proper singular/few/many wording for Slavic languages. */
    public static String servers(int count) {
        int abs = Math.abs(count);
        String code = Lang.t("language_code");
        String key;
        if ("ru".equals(code) || "uk".equals(code)) {
            int mod100 = abs % 100;
            int mod10 = abs % 10;
            if (mod100 >= 11 && mod100 <= 14) key = "closed_servers_many";
            else if (mod10 == 1) key = "closed_servers_one";
            else if (mod10 >= 2 && mod10 <= 4) key = "closed_servers_few";
            else key = "closed_servers_many";
        } else if ("pl".equals(code)) {
            int mod100 = abs % 100, mod10 = abs % 10;
            key = abs == 1 ? "closed_servers_one" : mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14) ? "closed_servers_few" : "closed_servers_many";
        } else {
            key = abs == 1 ? "closed_servers_one" : "closed_servers_many";
        }
        return Lang.t(key, count);
    }

    /** Relative update timestamp for the reserve, or empty string when unknown. */
    public static String updated(long atSeconds, long nowSeconds, TimeZone zone, String olderDate) {
        if (atSeconds <= 0) return "";
        TimeZone tz = zone == null ? TimeZone.getDefault() : zone;
        Calendar then = Calendar.getInstance(tz);
        then.setTimeInMillis(atSeconds * 1000L);
        Calendar now = Calendar.getInstance(tz);
        now.setTimeInMillis(nowSeconds * 1000L);
        String clock = Lang.number(String.format(Locale.ROOT, "%02d:%02d",
            then.get(Calendar.HOUR_OF_DAY), then.get(Calendar.MINUTE)));
        if (sameDay(then, now)) return Lang.t("closed_updated_today", clock);
        Calendar yesterday = (Calendar) now.clone();
        yesterday.add(Calendar.DAY_OF_YEAR, -1);
        if (sameDay(then, yesterday)) return Lang.t("closed_updated_yesterday", clock);
        String date = olderDate != null && !olderDate.isEmpty() ? olderDate
            : Lang.number(String.format(Locale.ROOT, "%02d.%02d %02d:%02d",
                then.get(Calendar.DAY_OF_MONTH), then.get(Calendar.MONTH) + 1,
                then.get(Calendar.HOUR_OF_DAY), then.get(Calendar.MINUTE)));
        return Lang.t("closed_updated_on", date);
    }

    private static boolean sameDay(Calendar a, Calendar b) {
        return a.get(Calendar.ERA) == b.get(Calendar.ERA)
            && a.get(Calendar.YEAR) == b.get(Calendar.YEAR)
            && a.get(Calendar.DAY_OF_YEAR) == b.get(Calendar.DAY_OF_YEAR);
    }

    /** Ready/empty summary line for the reserve card. */
    public static String reserveSummary(int count, long atSeconds, long nowSeconds, TimeZone zone, String olderDate) {
        if (count <= 0) return Lang.t("closed_reserve_empty");
        String when = updated(atSeconds, nowSeconds, zone, olderDate);
        if (when.isEmpty()) return Lang.t("closed_reserve_ready", servers(count));
        return Lang.t("closed_reserve_ready_at", servers(count), when);
    }

    /** Progress wording while preparing the reserve. */
    public static String progressText(boolean testing, int done, int total) {
        if (!testing) return Lang.t("closed_progress_lists");
        if (total > 0) return Lang.t("closed_progress_testing", done, total);
        return Lang.t("closed_progress_starting");
    }
}
