// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.HashMap;
import java.util.Map;

/**
 * Names of countries that people type into the search field and that Android does not know: it has only the official
 * one of every language. In Russian and English, with the cities where many servers stand. None of them is ever shown.
 */
public final class Spellings {
    private static final Map<String, String> EVERYDAY = new HashMap<>();
    static {
        for (String row : ("AE эмираты,дубай,emirates;AT вена;BE брюссель;BG софия;BY белоруссия;CH цюрих,женева,swiss;CI ivory coast;CZ чешская республика,прага,czech republic;"
            + "DE берлин,франкфурт,мюнхен;DK копенгаген;EE таллин;ES мадрид,барселона;FI хельсинки;FR париж;GB англия,британия,шотландия,лондон,britain,scotland;GR афины;"
            + "HK hongkong;HU будапешт;IE дублин;IT рим,милан;JP токио;KG киргизия;KP северная корея;KR южная корея,сеул;LT вильнюс;LV рига;MD молдавия;MM бирма,burma;"
            + "MO macau;NL голландия,амстердам,holland;NO осло;PL варшава;PT лиссабон;RO бухарест;SE стокгольм;TR стамбул,turkey;TW тайбэй;US сша,америка,нью йорк,usa,america;"
            + "VN viet nam;ZA юар").split(";")) EVERYDAY.put(row.substring(0, 2), row.substring(3));
    }

    private Spellings() { }

    /** Separated by commas, or empty. */
    public static String of(String code) { return EVERYDAY.getOrDefault(code, ""); }
}
