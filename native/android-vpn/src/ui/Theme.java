// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.app.Activity;
import android.content.Context;
import android.content.res.Configuration;
import android.os.Build;
import java.util.Arrays;
import java.util.List;

/** The look of the app: dark for everybody, until the person chooses the light one or the one of the phone. */
public final class Theme {
    public static final List<String> NAMES = Arrays.asList("dark", "light", "phone");

    private Theme() { }

    public static String chosen(Context context) {
        String saved = context.getSharedPreferences("screen", Context.MODE_PRIVATE).getString("theme", "dark");
        return NAMES.contains(saved) ? saved : "dark";
    }

    public static void choose(Context context, String name) {
        context.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("theme", name).apply();
    }

    /** The part of a configuration that says it, or nothing for the look of the phone. */
    public static int mode(Context context) {
        String name = chosen(context);
        return name.equals("phone") ? 0 : name.equals("light") ? Configuration.UI_MODE_NIGHT_NO : Configuration.UI_MODE_NIGHT_YES;
    }

    static boolean dark(Context context) {
        return (context.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    /**
     * Before the window is made. Android draws a window of its own while the app starts, from the style in the manifest, and
     * that one is dark on every phone. Since Android 12 it can be told to take the light one.
     */
    public static void apply(Activity window) {
        int light = dark(window) ? 0 : window.getResources().getIdentifier("Light", "style", window.getPackageName());
        if (light != 0) window.setTheme(light);
        if (Build.VERSION.SDK_INT >= 31) window.getSplashScreen().setSplashScreenTheme(light);
    }
}
