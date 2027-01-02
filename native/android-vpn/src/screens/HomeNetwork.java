// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.app.AppOpsManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Process;
import android.provider.Settings;
import java.util.WeakHashMap;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;

/**
 * Android 17 has a permission for the devices of the home network, "Nearby devices" in the settings of an app. This app has it without
 * a question, and the person can take it away there. The VPN goes on without it. The pages that talk to a device in the same Wi-Fi,
 * and the sign-in page of a hotel, would only wait in vain, so they say what is missing.
 */
public final class HomeNetwork {
    private static final int SINCE = 37;
    private static final String PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK";
    private static final WeakHashMap<Screen, Boolean> SHOWN = new WeakHashMap<>();

    private HomeNetwork() { }

    /**
     * Whether the person has closed the home network to this app. For an app that aims at an older Android the permission itself goes
     * on to count as granted, and only the operation behind it is switched off. That is what the settings do after "Don't allow anyway".
     */
    public static boolean closed(Context context) {
        if (Build.VERSION.SDK_INT < SINCE) return false;
        if (context.checkSelfPermission(PERMISSION) != PackageManager.PERMISSION_GRANTED) return true;
        String operation = AppOpsManager.permissionToOp(PERMISSION);
        if (operation == null) return false;
        int mode = context.getSystemService(AppOpsManager.class).unsafeCheckOpNoThrow(operation, Process.myUid(), context.getPackageName());
        return mode == AppOpsManager.MODE_IGNORED || mode == AppOpsManager.MODE_ERRORED;
    }

    /** Below the head of such a page. Nothing where the network is open, and that is everywhere before Android 17. */
    public static void warn(Parts p) {
        boolean off = closed(p.app);
        SHOWN.put(p.screen, off);
        if (!off) return;
        p.hint(p.page, "wifi", Lang.t("home_network_closed"), Parts.AMBER);
        p.second(p.page, Lang.t("auto_open"), () -> p.app.launch(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", p.app.getPackageName(), null)), -1, "error_generic"));
    }

    /** Redraws when the permission changed while the person was in the settings of Android. True when it did. */
    public static boolean resumed(Screen screen) {
        if (screen == null || screen.app == null) return false;
        Boolean before = SHOWN.get(screen);
        boolean now = closed(screen.app);
        if (before == null || before == now) return false;
        screen.redraw();
        return true;
    }
}
