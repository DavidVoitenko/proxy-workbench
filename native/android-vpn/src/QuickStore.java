// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.Calendar;
import java.util.List;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.RecentCountries;

/** Local storage for pause timer state and recently connected countries. */
public final class QuickStore {
    private static final String FILE = "quick";
    private static final String TIMER_KIND = "timerKind";
    private static final String TIMER_UNTIL = "timerUntil";
    private static final String RECENT = "recent";
    private static final String RECENT_HIDDEN = "recentHidden";

    private QuickStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static PauseTimer timer(Context context) {
        SharedPreferences p = prefs(context);
        return PauseTimer.ofName(p.getString(TIMER_KIND, null), p.getLong(TIMER_UNTIL, 0L));
    }

    public static void timer(Context context, PauseTimer value) {
        if (value == null || value.kind == PauseTimer.Kind.NONE || value.untilMs <= 0L) {
            clearTimer(context);
            return;
        }
        prefs(context).edit()
            .putString(TIMER_KIND, value.kind.name())
            .putLong(TIMER_UNTIL, value.untilMs)
            .apply();
    }

    public static void clearTimer(Context context) {
        prefs(context).edit().remove(TIMER_KIND).remove(TIMER_UNTIL).apply();
    }

    public static void cleared(Context context) {
        prefs(context).edit().clear().apply();
    }

    public static List<String> recent(Context context) {
        return RecentCountries.parse(prefs(context).getString(RECENT, ""));
    }

    public static boolean recentHidden(Context context) {
        return prefs(context).getBoolean(RECENT_HIDDEN, false);
    }

    public static List<String> visibleRecent(Context context, String currentCode) {
        return RecentCountries.visible(recent(context), currentCode, recentHidden(context));
    }

    public static void recordCountry(Context context, String code) {
        if (recentHidden(context)) return;
        List<String> before = recent(context);
        List<String> after = RecentCountries.record(before, code);
        String next = RecentCountries.format(after);
        if (!next.equals(RecentCountries.format(before))) {
            prefs(context).edit().putString(RECENT, next).apply();
        }
    }

    public static void hideRecent(Context context) {
        prefs(context).edit().putBoolean(RECENT_HIDDEN, true).remove(RECENT).apply();
    }

    public static String recentKey(Context context, String currentCode) {
        return RecentCountries.format(visibleRecent(context, currentCode));
    }

    public static String formatClock(Context context, long untilMs) {
        Calendar cal = Calendar.getInstance();
        cal.setTimeInMillis(untilMs);
        return PauseTimer.clock(cal.get(Calendar.HOUR_OF_DAY), cal.get(Calendar.MINUTE));
    }
}
