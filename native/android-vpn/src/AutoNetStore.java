// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.List;
import org.proxyworkbench.vpn.state.AutoNet;

/** Local storage for automatic network VPN rules and remembered home prints. */
public final class AutoNetStore {
    private static final String FILE = "autonet";
    private static final String WIFI_STRANGE = "wifiStrange";
    private static final String MOBILE = "mobile";
    private static final String HOME_ACTION = "homeAction";
    private static final String HOMES = "homes";
    private static final String AUTO_STARTED = "autoStarted";
    private static final String MANUAL_OFF = "manualOffNetId";
    private static final String NOTIFIED = "notifiedNetId";

    private AutoNetStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static AutoNet.Config load(Context context) {
        SharedPreferences p = prefs(context);
        return new AutoNet.Config(
            p.getBoolean(WIFI_STRANGE, false),
            p.getBoolean(MOBILE, false),
            AutoNet.HomeAction.actionOf(p.getString(HOME_ACTION, null)),
            AutoNet.parseHomes(p.getString(HOMES, ""))
        );
    }

    public static void setWifiStrange(Context context, boolean on) {
        prefs(context).edit().putBoolean(WIFI_STRANGE, on).apply();
    }

    public static void setMobile(Context context, boolean on) {
        prefs(context).edit().putBoolean(MOBILE, on).apply();
    }

    public static void setHomeAction(Context context, AutoNet.HomeAction action) {
        AutoNet.HomeAction safe = action == null ? AutoNet.HomeAction.NOTHING : action;
        prefs(context).edit().putString(HOME_ACTION, safe.name()).apply();
    }

    public static void addHome(Context context, String id, long nowMs) {
        SharedPreferences p = prefs(context);
        List<AutoNet.Home> before = AutoNet.parseHomes(p.getString(HOMES, ""));
        List<AutoNet.Home> after = AutoNet.addHome(before, id, nowMs);
        p.edit().putString(HOMES, AutoNet.formatHomes(after)).apply();
    }

    public static void forgetHome(Context context, String id) {
        SharedPreferences p = prefs(context);
        List<AutoNet.Home> before = AutoNet.parseHomes(p.getString(HOMES, ""));
        List<AutoNet.Home> after = AutoNet.forgetHome(before, id);
        p.edit().putString(HOMES, AutoNet.formatHomes(after)).apply();
    }

    public static boolean autoStarted(Context context) {
        return prefs(context).getBoolean(AUTO_STARTED, false);
    }

    public static void setAutoStarted(Context context, boolean on) {
        prefs(context).edit().putBoolean(AUTO_STARTED, on).apply();
    }

    public static String manualOffNetId(Context context) {
        return prefs(context).getString(MANUAL_OFF, null);
    }

    public static void setManualOffNetId(Context context, String id) {
        SharedPreferences.Editor edit = prefs(context).edit();
        if (id == null || id.isEmpty()) edit.remove(MANUAL_OFF);
        else edit.putString(MANUAL_OFF, id);
        edit.apply();
    }

    public static String notifiedNetId(Context context) {
        return prefs(context).getString(NOTIFIED, null);
    }

    public static void setNotifiedNetId(Context context, String id) {
        SharedPreferences.Editor edit = prefs(context).edit();
        if (id == null || id.isEmpty()) edit.remove(NOTIFIED);
        else edit.putString(NOTIFIED, id);
        edit.apply();
    }

    public static void cleared(Context context) {
        prefs(context).edit().clear().apply();
    }
}
