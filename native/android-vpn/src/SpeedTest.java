// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Locale;
import java.util.Map;

/** One answer of engine/speed.go: a step on the way or the result. No Android here. */
final class SpeedTest {
    /** What the measured download is enough for, in megabits per second. */
    enum Level {
        FAST(25), GOOD(6), SLOW(1), WEAK(0);

        final double from;

        Level(double from) { this.from = from; }

        String word() { return Lang.t("check_speed_" + name().toLowerCase(Locale.ROOT)); }
        String advice() { return Lang.t("check_speed_" + name().toLowerCase(Locale.ROOT) + "_more"); }
    }

    /** The most that the page asks for: 18 MB in, 6 MB out and the greetings. The core keeps to it. */
    static final int MEGABYTES = 25;

    final String step;          // delay, down, up or done
    final double now;           // of a step, the last second
    final double down, up;      // 0 while nobody has measured
    final int delay;            // ms, or 0
    final String source;        // who gave the files, or empty

    SpeedTest(Map<String, Object> answer) {
        step = answer.get("step") == null ? "done" : Json.string(answer, "step");
        now = number(answer, "now") / 1000;     // from kilobits
        down = number(answer, "down") / 1000;
        up = number(answer, "up") / 1000;
        delay = (int) number(answer, "delay");
        source = answer.get("source") == null ? "" : Json.string(answer, "source");
    }

    private static double number(Map<String, Object> answer, String name) {
        Object value = answer.get(name);
        return value instanceof Long && (Long) value > 0 && (Long) value < 100_000_000 ? (Long) value : 0;
    }

    boolean done() { return step.equals("done"); }

    /** Null when no file has come. */
    Level level() { return down > 0 ? level(down) : null; }

    static Level level(double megabits) {
        for (Level level : Level.values()) if (megabits >= level.from) return level;
        return Level.WEAK;
    }

    /** "48", "4,2" or "0,3" in the language of the app. */
    static String digits(double megabits) {
        String code = Lang.t("language_code");
        Locale words = code.equals("ar") ? Locale.ROOT : Locale.forLanguageTag(code); // as in Rate
        return Lang.number(String.format(words, megabits >= 9.95 ? "%.0f" : "%.1f", megabits));
    }

    static String text(double megabits) { return Lang.t("rate_mbit", digits(megabits)).replace(' ', '\u00A0'); }

    /** Part of the round scale, 0 to 1. Every step of the scale is a multiple, or slow lines would all look like nothing. */
    static float part(double megabits) { return (float) Math.min(1, Math.log1p(Math.max(0, megabits)) / Math.log1p(200)); }
}
