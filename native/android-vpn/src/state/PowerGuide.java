// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;

/** Names of ordered instructions in life.xml. */
public final class PowerGuide {
    public static final String RECOVERY = "life_recovery", SHORTCUT = "life_shortcut";

    private PowerGuide() { }

    public static String steps(String manufacturer, String brand) {
        // Some OnePlus phones report OPPO as their manufacturer.
        String family = known(brand);
        if (family == null) family = known(manufacturer);
        return family == null ? "life_android" : family;
    }

    private static String known(String value) {
        if (value == null || value.length() > 64) return null;
        switch (value.trim().toLowerCase(Locale.ROOT)) {
            case "samsung": return "life_samsung";
            case "xiaomi": case "redmi": case "poco": return "life_xiaomi";
            case "huawei": return "life_huawei";
            case "oppo": return "life_oppo";
            case "vivo": case "iqoo": return "life_vivo";
            case "oneplus": return "life_oneplus";
            default: return null;
        }
    }
}
