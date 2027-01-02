// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.TrafficStats;
import java.time.LocalDate;
import java.time.ZoneId;
import org.proxyworkbench.vpn.DiscreetStore;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.SessionSummary;

/**
 * The sums of Usage on this phone and the own limit. A look costs two numbers of Android. The service takes one whenever something
 * else has woken it, so the battery notices nothing. On the main thread.
 */
public final class UsageStore {
    private static final String FILE = "traffic", DAYS = "days", LIMIT = "limit", ALL = "limit_all", START = "limit_start", MONTH = "told_month", TOLD = "told";
    /** The names of the version that knew only today. */
    private static final String OLD_DAY = "day", OLD_TOTAL = "today_bytes", OLD_LAST = "last_uid_bytes";
    private static final String CHANNEL = "data";
    private static final int NOTICE = 8; // TunnelService has 1 to 3 and 9, AutoUpdate 4, Safety 6 and 7, AutoNetWatch 12
    private static Usage usage;

    private UsageStore() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences(FILE, Context.MODE_PRIVATE); }

    private static Usage of(Context context) {
        ZoneId zone = ZoneId.systemDefault();
        if (usage == null) {
            SharedPreferences memory = memory(context);
            usage = Usage.read(memory.getString(DAYS, ""), zone);
            LocalDate today = usage.today(System.currentTimeMillis());
            if (memory.contains(OLD_DAY)) {
                boolean same = memory.getInt(OLD_DAY, 0) == today.getYear() * 1000 + today.getDayOfYear();
                usage.adopt(today, same ? memory.getLong(OLD_TOTAL, 0) : 0, memory.getLong(OLD_LAST, -1));
                memory.edit().remove(OLD_DAY).remove(OLD_TOTAL).remove(OLD_LAST).putString(DAYS, usage.save()).apply();
            }
        }
        return usage.in(zone);
    }

    /** Whether the phone uses mobile data now, or null without a network or below another VPN. */
    private static Boolean mobile(Context context) {
        try {
            ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
            NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
            return caps == null || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) ? null : TunnelService.cellular(caps);
        } catch (RuntimeException unavailable) { return null; }
    }

    private static boolean sample(Context context, boolean save) {
        int uid = android.os.Process.myUid();
        long in = TrafficStats.getUidRxBytes(uid), out = TrafficStats.getUidTxBytes(uid);
        return in >= 0 && out >= 0 && of(context).look(in + out, mobile(context), System.currentTimeMillis(), save);
    }

    /** One look. `save`: the last one for a while, so everything goes into the file. */
    public static void look(Context context, boolean save) {
        if (!sample(context, save)) return;
        memory(context).edit().putString(DAYS, of(context).save()).apply();
        tell(context);
    }

    // ---- For the pages ----

    private static LocalDate now(Context context) { return of(context).today(System.currentTimeMillis()); }

    public static Usage.Sum today(Context context) { return of(context).since(now(context)); }

    public static Usage.Sum week(Context context) { return of(context).since(now(context).minusDays(6)); }

    public static LocalDate monthBegan(Context context) { return Usage.month(now(context), start(context)); }

    public static Usage.Sum month(Context context) { return of(context).since(monthBegan(context)); }

    public static java.util.List<Usage.Day> days(Context context) { return of(context).list(); }

    public static void erase(Context context) {
        sample(context, true); // what has just gone through belongs to the past as well
        of(context).clear();
        memory(context).edit().putString(DAYS, of(context).save()).remove(MONTH).remove(TOLD).apply();
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) manager.cancel(NOTICE);
    }

    public static String text(long bytes) {
        String text = SessionSummary.volume(bytes);
        return text.isEmpty() ? Lang.t("size_kb", 0).replace(' ', '\u00A0') : text;
    }

    // ---- The own limit. Without one nothing is told ----

    /** Android shows none of these notices, because the person has turned them off for this app or for this kind. */
    public static boolean silent(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return !manager.areNotificationsEnabled() || channel != null && channel.getImportance() == NotificationManager.IMPORTANCE_NONE;
    }

    /** Bytes in a month, or 0. */
    public static long limit(Context context) { return Math.max(0, memory(context).getLong(LIMIT, 0)); }

    /** Wi-Fi counts too. By default only mobile data does. */
    public static boolean all(Context context) { return memory(context).getBoolean(ALL, false); }

    public static int start(Context context) { return Math.max(1, Math.min(Usage.LAST_START, memory(context).getInt(START, 1))); }

    private static void changed(Context context, SharedPreferences.Editor edit) {
        edit.remove(MONTH).remove(TOLD).apply(); // the old notice was about another limit
        context.getSystemService(NotificationManager.class).cancel(NOTICE);
        tell(context);
    }

    public static void limit(Context context, long bytes) { changed(context, memory(context).edit().putLong(LIMIT, Math.max(0, bytes))); }

    public static void all(Context context, boolean on) { changed(context, memory(context).edit().putBoolean(ALL, on)); }

    public static void start(Context context, int day) { changed(context, memory(context).edit().putInt(START, day)); }

    /** What counts against the limit in this month. */
    public static long used(Context context) {
        Usage.Sum month = month(context);
        return all(context) ? month.all() : month.mobile;
    }

    /** "8.1 of 10 GB", for the card of the main page. Empty before 80 per cent and without a limit. */
    public static String warning(Context context) {
        long limit = limit(context), used = limit == 0 ? 0 : used(context);
        return Usage.percent(used, limit) < Usage.NEAR ? "" : Lang.t("daily_use_of", text(used), text(limit));
    }

    /** One notice at 80 per cent and one at 100 in every month. Nothing is switched off. */
    private static void tell(Context context) {
        long limit = limit(context);
        if (limit == 0) return;
        SharedPreferences memory = memory(context);
        long month = monthBegan(context).toEpochDay(), used = used(context);
        int told = memory.getLong(MONTH, 0) == month ? memory.getInt(TOLD, 0) : 0, due = Usage.due(used, limit, told);
        if (due == 0) return;
        memory.edit().putLong(MONTH, month).putInt(TOLD, due).apply();
        boolean quiet = DiscreetStore.disguised(context);
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(CHANNEL, Lang.t(quiet ? "discreet_channel" : "daily_use_title"), NotificationManager.IMPORTANCE_DEFAULT);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String title = quiet ? DiscreetStore.appLabel(context) : Lang.t(due == Usage.FULL ? "daily_use_full" : "daily_use_near");
        String more = quiet ? Lang.t("discreet_note_check") : Lang.join(Lang.t("daily_use_of", text(used), text(limit)) + ".", Lang.t("daily_use_goes_on"));
        Notification.Builder notice = new Notification.Builder(context, CHANNEL).setSmallIcon(TunnelService.icon(context)).setAutoCancel(true)
            .setContentTitle(title).setContentText(more).setStyle(new Notification.BigTextStyle().bigText(more))
            .setContentIntent(PendingIntent.getActivity(context, 0, new Intent(context, MainActivity.class), PendingIntent.FLAG_IMMUTABLE));
        if (quiet) notice.setVisibility(Notification.VISIBILITY_SECRET);
        manager.notify(NOTICE, notice.build());
    }
}
