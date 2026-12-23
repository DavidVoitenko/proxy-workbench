// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Pure JVM checks for RecentCountries ordering, filtering, hiding, and serialization. */
public final class RecentCountriesTest {
    private static void expect(boolean ok, String msg) {
        if (!ok) throw new AssertionError(msg);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual)))
            throw new AssertionError("Expected " + expected + ", got " + actual);
    }

    public static void main(String[] args) {
        // Empty before first country
        expect(RecentCountries.parse("").isEmpty(), "empty parse");
        expect(RecentCountries.parse(null).isEmpty(), "null parse");
        expect(RecentCountries.visible(Collections.emptyList(), null, false).isEmpty(), "empty visible");
        expect(RecentCountries.visible(Collections.emptyList(), "DE", false).isEmpty(), "empty visible with current");

        // Record, normalize, deduplicate, cap at MAX_STORED (4)
        List<String> list = Collections.emptyList();
        list = RecentCountries.record(list, "de");
        list = RecentCountries.record(list, "nl");
        list = RecentCountries.record(list, "fi");
        list = RecentCountries.record(list, "de");
        same(RecentCountries.format(list), "DE,FI,NL");

        list = RecentCountries.record(list, "se");
        list = RecentCountries.record(list, "ch");
        same(RecentCountries.format(list), "CH,SE,DE,FI");

        // Invalid entries ignored
        list = RecentCountries.record(list, "123");
        list = RecentCountries.record(list, "");
        list = RecentCountries.record(list, "x");
        same(RecentCountries.format(list), "CH,SE,DE,FI");

        // Visible returns up to MAX_SHOWN (3) excluding current country
        same(RecentCountries.format(RecentCountries.visible(list, null, false)), "CH,SE,DE");
        same(RecentCountries.format(RecentCountries.visible(list, "CH", false)), "SE,DE,FI");
        same(RecentCountries.format(RecentCountries.visible(list, "se", false)), "CH,DE,FI");

        // Hidden always returns empty
        expect(RecentCountries.visible(list, null, true).isEmpty(), "hidden returns empty");
        expect(RecentCountries.visible(list, "DE", true).isEmpty(), "hidden with current returns empty");

        // Parse/format round-trip filters invalid and duplicate values
        List<String> parsed = RecentCountries.parse("de, US, 1A, de, nl, fi, se");
        same(parsed, Arrays.asList("DE", "US", "NL", "FI"));
        same(RecentCountries.validCode(" pl "), "PL");
        same(RecentCountries.validCode("P1"), null);

        System.out.println("RecentCountries OK");
    }
}
