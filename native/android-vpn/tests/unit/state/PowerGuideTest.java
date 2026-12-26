// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;

public final class PowerGuideTest {
    private static void check(String maker, String brand, String expected) {
        String found = PowerGuide.steps(maker, brand);
        if (!found.equals(expected)) throw new AssertionError(found + " instead of " + expected);
    }

    public static void main(String[] args) {
        Locale initial = Locale.getDefault();
        try {
            Locale.setDefault(Locale.forLanguageTag("tr"));
            check("SAMSUNG", null, "life_samsung");
            check("other", " XIAOMI ", "life_xiaomi");
            check("Redmi", "", "life_xiaomi");
            check("", "POCO", "life_xiaomi");
            check("HUAWEI", "unknown", "life_huawei");
            check("OPPO", "OPPO", "life_oppo");
            check("OPPO", "OnePlus", "life_oneplus");
            check("VIVO", "VIVO", "life_vivo");
            check(null, "iQOO", "life_vivo");
            check("unexpected", "NotSamsung", "life_android");
            check(null, null, "life_android");
            check("Google", "life_shortcut", "life_android");
        } finally {
            Locale.setDefault(initial);
        }
        System.out.println("Power guide OK");
    }
}
