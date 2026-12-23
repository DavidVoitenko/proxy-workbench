// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;

/**
 * Texts of the screen by name, from res/values and its 23 translations. Classes without Android use
 * them too, so the source is set from outside: Locales on a phone, the XML files in a test on the JVM.
 */
public final class Lang {
    interface Source {
        /** Null when there is no such text. */
        String find(String name);
    }

    private static volatile Source source = name -> null;
    private static volatile char zero = '0';
    private static volatile boolean joined, leftwards;

    private Lang() { }

    static void use(Source next) {
        String code = String.valueOf(next.find("language_code"));
        zero = code.equals("fa") ? '\u06F0' : code.equals("bn") ? '\u09E6' : code.equals("my") ? '\u1040' : '0'; // phones in Arabic, Urdu and Hindi mostly show the Latin ones
        leftwards = code.equals("ar") || code.equals("fa") || code.equals("ur");
        joined = leftwards || code.equals("hi") || code.equals("bn") || code.equals("my");
        source = next;
    }

    /** A number of our own in the digits of the language. Addresses, versions and passwords keep theirs, because somebody types them. */
    public static String number(String latin) {
        if (zero == '0') return latin;
        StringBuilder text = new StringBuilder(latin);
        for (int i = 0; i < text.length(); i++) if (text.charAt(i) >= '0' && text.charAt(i) <= '9') text.setCharAt(i, (char) (zero + text.charAt(i) - '0'));
        return text.toString();
    }

    public static String number(long value) { return number(String.valueOf(value)); }

    /** What somebody has typed with the digits of any keyboard, in those that a computer reads. */
    public static String latin(String typed) {
        StringBuilder text = new StringBuilder(typed);
        for (int i = 0; i < text.length(); i++) if (text.charAt(i) > 127 && Character.isDigit(text.charAt(i))) text.setCharAt(i, (char) ('0' + Character.digit(text.charAt(i), 10)));
        return text.toString();
    }

    /** Letters that hold hands. Space between them, or less of it, would tear them apart. */
    public static float spacing(float wanted) { return joined ? 0 : wanted; }

    /** A text without a source shows its name. TextsTest finds every name that has no text. */
    public static String t(String name, Object... values) {
        String text = source.find(name);
        if (text == null) return name;
        if (values.length == 0) return side(text);
        Object[] ours = values.clone();
        for (int i = 0; i < ours.length; i++) if (ours[i] instanceof Number) ours[i] = number(String.valueOf(ours[i]));
        return side(String.format(Locale.ROOT, text, ours));
    }

    /**
     * The first letter of a text decides from which side it is read. An Arabic sentence that begins with "VPN" would be laid out
     * like an English one, so an invisible mark stands before it. A text without a letter of its own language stays as it is.
     */
    private static String side(String text) {
        if (!leftwards) return text;
        boolean foreign = false;
        for (int i = 0; i < text.length(); i++) {
            byte kind = Character.getDirectionality(text.charAt(i));
            if (kind == Character.DIRECTIONALITY_LEFT_TO_RIGHT) foreign = true;
            else if (kind == Character.DIRECTIONALITY_RIGHT_TO_LEFT || kind == Character.DIRECTIONALITY_RIGHT_TO_LEFT_ARABIC)
                return foreign ? '\u200F' + text : text;
        }
        return text;
    }

    /** Somebody else chose this name. Its direction marks must not reorder our sentence. */
    public static String quoted(String name) { return '\u2068' + name + '\u2069'; }

    /** Sentences one after another. Chinese and Japanese have no space between them. */
    public static String join(String... sentences) {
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

    public static String size(long bytes) {
        return bytes < 1 << 20 ? t("size_kb", Math.max(1, bytes >> 10)) : t("size_mb", (bytes + (1 << 19)) >> 20);
    }
}
