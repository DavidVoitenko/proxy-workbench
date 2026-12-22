// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import java.util.Locale;

/** Every language in its own words, so it is found by those who need it. */
final class LanguageScreen extends Screen {
    @Override String title() { return t("language"); }

    /** Null is the language of the phone: `shown` is the one that it gives. */
    static String name(String code, String shown) {
        Locale locale = Locale.forLanguageTag(code == null ? shown : code);
        String name = locale.getDisplayLanguage(locale);
        return name.substring(0, 1).toUpperCase(locale) + name.substring(1);
    }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        String now = Locales.chosen(app);
        LinearLayout list = p.group(page);
        row(p, list, null, now == null);
        for (String code : Locales.CODES) row(p, list, code, code.equals(now));
    }

    private void row(Parts p, LinearLayout list, String code, boolean chosen) {
        LinearLayout row = p.bare(list, () -> {
            Locales.choose(app, code);
            app.recreate();
        });
        row.setMinimumHeight(p.dp(58));
        p.text(row, code == null ? t("language_phone") : name(code, null), "");
        View mark = new View(app);
        if (chosen) mark.setBackground(new Parts.Mark(p));
        row.addView(mark, new LinearLayout.LayoutParams(p.dp(26), p.dp(26)));
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(RadioButton.class.getName());
                info.setCheckable(true);
                info.setChecked(chosen);
            }
        });
    }
}
