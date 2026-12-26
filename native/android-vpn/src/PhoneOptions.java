// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.state.Phone;

/** Opt-in settings of this phone. They do not travel with a server list. */
public final class PhoneOptions {
    private PhoneOptions() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("phone", Context.MODE_PRIVATE);
    }

    public static boolean simple(Context context) {
        try { return prefs(context).getBoolean("simple", false); }
        catch (ClassCastException damaged) { return false; }
    }
    public static void simple(Context context, boolean on) { prefs(context).edit().putBoolean("simple", on).apply(); }
    public static boolean road(Context context) {
        try { return prefs(context).getBoolean("road", false); }
        catch (ClassCastException damaged) { return false; }
    }
    public static void road(Context context, boolean on) { prefs(context).edit().putBoolean("road", on).apply(); }
    public static boolean saving(Context context) {
        try { return prefs(context).getBoolean("saving", false); }
        catch (ClassCastException damaged) { return false; }
    }
    public static void saving(Context context, boolean on) { prefs(context).edit().putBoolean("saving", on).apply(); }

    private static Set<String> installed(Context context) {
        AndroidApps apps = new AndroidApps(context);
        Set<String> found = new LinkedHashSet<>();
        for (String name : Phone.ROAD.keySet()) {
            try { if (apps.find(name) != null) found.add(name); }
            catch (Exception missing) { /* Missing apps and shared UIDs stay inside. */ }
        }
        return found;
    }

    public static Set<String> outside(Context context, OpenNodes state) {
        if (!road(context) || !Phone.allowed(PassingStore.mode(context, state), state.only, state.tor())
                || state.mode == OpenNodes.Mode.ALONE || Pairs.chosen(state)) return Collections.emptySet();
        return installed(context);
    }

    /** An unknown link may cost money too. */
    public static boolean defer(Context context) {
        if (!saving(context)) return false;
        try {
            ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
            NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
            return caps == null || Phone.defer(true, caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI),
                caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR), caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN));
        } catch (RuntimeException unavailable) { return true; }
    }

    public static void cleared(Context context) {
        prefs(context).edit().clear().apply();
        TaskerControl.disable(context);
    }
}
