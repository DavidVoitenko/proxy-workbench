// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Locale;

/**
 * Texts of the screen by name, from res/values and its 11 translations. Classes without Android use
 * them too, so the source is set from outside: Locales on a phone, the XML files in a test on the JVM.
 */
final class Lang {
    interface Source {
        /** Null when there is no such text. */
        String find(String name);
    }

    private static volatile Source source = name -> null;

    private Lang() { }

    static void use(Source next) { source = next; }

    /** A text without a source shows its name. TextsTest finds every name that has no text. */
    static String t(String name, Object... values) {
        String text = source.find(name);
        if (text == null) return name;
        return values.length == 0 ? text : String.format(Locale.ROOT, text, values);
    }

    /** Somebody else chose this name. Its direction marks must not reorder our sentence. */
    static String quoted(String name) { return '\u2068' + name + '\u2069'; }

    /** Sentences one after another. Chinese and Japanese have no space between them. */
    static String join(String... sentences) {
        StringBuilder text = new StringBuilder();
        for (String sentence : sentences) {
            if (sentence == null || sentence.isEmpty()) continue;
            if (text.length() > 0 && "。\n".indexOf(text.charAt(text.length() - 1)) < 0) text.append(' ');
            text.append(sentence);
        }
        return text.toString();
    }

    /** Milliseconds of a page and a word for those who do not count in them. */
    static String speed(int ms) {
        String text = t("ms", ms) + ", " + t(ms < 300 ? "speed_fast" : ms < 800 ? "speed_normal" : "speed_slow");
        return text.replace(' ', '\u00A0'); // a number never loses its unit at the end of a line
    }

    static String size(long bytes) {
        return bytes < 1 << 20 ? t("size_kb", Math.max(1, bytes >> 10)) : t("size_mb", (bytes + (1 << 19)) >> 20);
    }
}
