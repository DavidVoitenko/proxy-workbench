// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Pure rules for recently connected country badges on Home. No Android imports. */
public final class RecentCountries {
    public static final int MAX_SHOWN = 3;
    public static final int MAX_STORED = 4;

    private RecentCountries() { }

    public static String validCode(String code) {
        if (code == null) return null;
        String clean = code.trim().toUpperCase(Locale.ROOT);
        if (clean.length() != 2) return null;
        char a = clean.charAt(0), b = clean.charAt(1);
        return a >= 'A' && a <= 'Z' && b >= 'A' && b <= 'Z' ? clean : null;
    }

    public static List<String> parse(String raw) {
        if (raw == null || raw.isEmpty()) return Collections.emptyList();
        List<String> out = new ArrayList<>();
        for (String part : raw.split(",")) {
            String code = validCode(part);
            if (code != null && !out.contains(code)) {
                out.add(code);
                if (out.size() == MAX_STORED) break;
            }
        }
        return out;
    }

    public static String format(List<String> codes) {
        if (codes == null || codes.isEmpty()) return "";
        List<String> clean = new ArrayList<>();
        for (String item : codes) {
            String code = validCode(item);
            if (code != null && !clean.contains(code)) {
                clean.add(code);
                if (clean.size() == MAX_STORED) break;
            }
        }
        if (clean.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < clean.size(); i++) {
            if (i > 0) sb.append(',');
            sb.append(clean.get(i));
        }
        return sb.toString();
    }

    /** Prepends a newly worked country, deduplicates, and caps stored entries at MAX_STORED. */
    public static List<String> record(List<String> existing, String code) {
        String valid = validCode(code);
        List<String> out = new ArrayList<>();
        if (valid != null) out.add(valid);
        if (existing != null) {
            for (String item : existing) {
                String clean = validCode(item);
                if (clean != null && !out.contains(clean)) {
                    out.add(clean);
                    if (out.size() == MAX_STORED) break;
                }
            }
        }
        if (out.size() > MAX_STORED) return new ArrayList<>(out.subList(0, MAX_STORED));
        return out;
    }

    /** Up to MAX_SHOWN recent countries excluding the current one, or empty if hidden. */
    public static List<String> visible(List<String> existing, String currentCode, boolean hidden) {
        if (hidden || existing == null || existing.isEmpty()) return Collections.emptyList();
        String current = validCode(currentCode);
        List<String> out = new ArrayList<>();
        for (String item : existing) {
            String clean = validCode(item);
            if (clean == null || clean.equals(current) || out.contains(clean)) continue;
            out.add(clean);
            if (out.size() == MAX_SHOWN) break;
        }
        return out;
    }
}
