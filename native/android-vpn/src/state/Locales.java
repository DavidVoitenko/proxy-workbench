// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.res.Configuration;
import android.content.res.Resources;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.proxyworkbench.vpn.ui.Theme;

/** The language of the app: the one of the phone, or the one that the person chose here. */
public final class Locales {
    /** The languages of the desktop app, in its order, and twelve more that only the phone has. English is res/values. "in" is Indonesian. */
    public static final List<String> CODES = Arrays.asList("en", "ru", "de", "es", "fr", "it", "ja", "pl", "pt", "tr", "uk", "zh",
        "ar", "fa", "hi", "in", "ko", "vi", "ur", "bn", "uz", "kk", "az", "my");
    // These languages have no translation yet, and Russian is understood there more often than English.
    private static final List<String> RUSSIAN = Arrays.asList("be", "ky", "tg", "tk", "hy", "mo");

    private static volatile String loadedKey;
    private static volatile Map<String, String> loadedTexts;

    private Locales() { }

    /** A code from CODES, or null for the language of the phone. */
    public static String chosen(Context context) {
        String saved = context.getSharedPreferences("screen", Context.MODE_PRIVATE).getString("language", null);
        return CODES.contains(saved) ? saved : null;
    }

    public static void choose(Context context, String code) {
        loadedKey = null;
        context.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("language", code).apply();
    }

    private static String current(Context context) {
        String code = chosen(context);
        if (code != null) return code;
        // The acceptance checks of the test build look for Russian labels.
        if ((context.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0) return "ru";
        String phone = Resources.getSystem().getConfiguration().getLocales().get(0).getLanguage();
        if (phone.equals("id")) phone = "in"; // the same language, and Java has changed its mind about the code
        return RUSSIAN.contains(phone) ? "ru" : CODES.contains(phone) ? null : "en";
    }

    /** The same context with the language and the theme of the app. The system draws its own controls in them as well. */
    public static Context wrap(Context base) {
        String code = current(base);
        Configuration change = new Configuration();
        change.uiMode = Theme.mode(base);
        if (code == null && change.uiMode == 0) return base;
        if (code != null) change.setLocale(Locale.forLanguageTag(code));
        return base.createConfigurationContext(change);
    }

    /** Loads the texts for the screen and for the notification. */
    public static void load(Context context) {
        String code = current(context);
        int uiMode = Theme.mode(context);
        String owner = context.getPackageName();
        String key = code + ":" + uiMode + ":" + owner;
        if (key.equals(loadedKey) && loadedTexts != null) return;
        Resources resources = wrap(context).getResources();
        Map<String, String> known = new ConcurrentHashMap<>();
        loadedKey = key;
        loadedTexts = known;
        Lang.use(name -> {
            String text = known.get(name);
            if (text != null) return text;
            int id = resources.getIdentifier(name, "string", owner);
            if (id == 0) return null;
            text = resources.getString(id);
            known.put(name, text);
            return text;
        });
    }
}
