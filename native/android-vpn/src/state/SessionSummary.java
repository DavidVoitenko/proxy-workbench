// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;
import org.proxyworkbench.vpn.search.Countries;

/** In-memory summary of the most recently ended VPN session. Nothing is written to disk. No Android imports. */
public final class SessionSummary {
    public static final long MIN_DURATION_MS = 1_000L;

    public static final class Summary {
        public final String country;   // two-letter ISO code or null
        public final long durationMs;
        public final long bytes;       // negative when unknown

        public Summary(String country, long durationMs, long bytes) {
            this.country = country != null && !country.isEmpty() ? country : null;
            this.durationMs = Math.max(0L, durationMs);
            this.bytes = bytes;
        }
    }

    public static final class Tracker {
        private boolean active;
        private long startMs;
        private long startBytes = -1L;
        private String country;
        private Summary last;

        public synchronized void connected(String country, long nowMs, long totalBytes) {
            last = null;
            if (!active) {
                active = true;
                startMs = nowMs;
                startBytes = totalBytes;
                this.country = null;
            }
            if (country != null && !country.isEmpty()) {
                this.country = country;
            }
        }

        public synchronized Summary disconnected(long nowMs, long totalBytes) {
            if (!active) return null;
            long durationMs = Math.max(0L, nowMs - startMs);
            long bytes = (startBytes >= 0L && totalBytes >= startBytes) ? (totalBytes - startBytes) : -1L;
            String place = country;
            active = false;
            startMs = 0L;
            startBytes = -1L;
            country = null;
            last = durationMs >= MIN_DURATION_MS ? new Summary(place, durationMs, bytes) : null;
            return last;
        }

        public synchronized void abort() {
            active = false;
            startMs = 0L;
            startBytes = -1L;
            country = null;
            last = null;
        }

        public synchronized void clear() {
            last = null;
        }

        public synchronized Summary current() {
            return last;
        }
    }

    private SessionSummary() { }

    public static String plural(int value, String oneKey, String fewKey, String manyKey) {
        int abs = Math.abs(value);
        String code = Lang.t("language_code");
        String key;
        if ("ru".equals(code) || "uk".equals(code)) {
            int mod100 = abs % 100;
            int mod10 = abs % 10;
            if (mod100 >= 11 && mod100 <= 14) key = manyKey;
            else if (mod10 == 1) key = oneKey;
            else if (mod10 >= 2 && mod10 <= 4) key = fewKey;
            else key = manyKey;
        } else {
            key = abs == 1 ? oneKey : manyKey;
        }
        return Lang.t(key, abs);
    }

    public static String duration(long ms) {
        if (ms < 60_000L) return Lang.t("polish_under_min");
        long totalMinutes = ms / 60_000L;
        if (totalMinutes < 60L) {
            return plural((int) totalMinutes, "polish_min_one", "polish_min_few", "polish_min_many");
        }
        int hours = (int) (totalMinutes / 60L);
        int remMinutes = (int) (totalMinutes % 60L);
        String hText = plural(hours, "polish_hour_one", "polish_hour_few", "polish_hour_many");
        if (remMinutes == 0) return hText;
        String mText = plural(remMinutes, "polish_min_one", "polish_min_few", "polish_min_many");
        return hText + " " + mText;
    }

    public static String volume(long bytes) {
        if (bytes < 1024L) return "";
        if (bytes < 1L << 30) return Lang.size(bytes).replace(' ', '\u00A0');
        String code = Lang.t("language_code");
        Locale loc = "ar".equals(code) ? Locale.ROOT : Locale.forLanguageTag(code);
        float gb = bytes / (float) (1L << 30);
        return Lang.t("ui_size_gb", Lang.number(String.format(loc, gb < 10f ? "%.1f" : "%.0f", gb))).replace(' ', '\u00A0');
    }

    public static String text(Summary summary) {
        if (summary == null) return "";
        String dur = duration(summary.durationMs);
        String vol = volume(summary.bytes);
        if (summary.country != null) {
            String place = Countries.name(summary.country);
            return vol.isEmpty() ? Lang.t("polish_was_place", place, dur)
                : Lang.t("polish_was_place_vol", place, dur, vol);
        }
        return vol.isEmpty() ? Lang.t("polish_was", dur) : Lang.t("polish_was_vol", dur, vol);
    }

    public static String actionText(Summary summary) {
        return summary != null && summary.country != null ? Lang.t("polish_connect_there") : Lang.t("polish_connect_again");
    }
}
