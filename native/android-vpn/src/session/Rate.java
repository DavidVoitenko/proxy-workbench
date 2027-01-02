// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.Locale;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Speed of the connection for two small graphs: one sample a second, the last SIZE ones, the newest last. It reads the
 * counters of Android for this app, whose core carries the traffic of all others.
 */
public final class Rate {
    public static final int SIZE = 40;
    private final float[] down = new float[SIZE], up = new float[SIZE];
    private long received = -1, sent = -1, at;

    /** The bytes of this app since the start of the phone, negative where Android does not count them. */
    public void sample(long in, long out, long now) {
        boolean first = received < 0 || in < received || out < sent || now <= at;
        if (in >= 0 && out >= 0 && !first) {
            push(down, (in - received) * 1000f / (now - at));
            push(up, (out - sent) * 1000f / (now - at));
        }
        received = out < 0 ? -1 : in;
        sent = out;
        at = now;
    }

    private static void push(float[] row, float value) {
        System.arraycopy(row, 1, row, 0, SIZE - 1);
        row[SIZE - 1] = value;
    }

    /** Bytes in a second. Always SIZE values, zeros before the first sample. Do not change them. */
    public float[] down() { return down; }
    public float[] up() { return up; }

    /** The greatest value of both, at least 1, so that both graphs can share one scale. */
    public float peak() {
        float peak = 1;
        for (int i = 0; i < SIZE; i++) peak = Math.max(peak, Math.max(down[i], up[i]));
        return peak;
    }

    /** The newest values in megabits, the unit of the computer and of every provider: "19 Мбит/с". */
    public String downText() { return text(down[SIZE - 1]); }
    public String upText() { return text(up[SIZE - 1]); }

    /** False on a phone that does not count bytes. Then there is no graph. */
    public boolean known() { return received >= 0; }

    private static String text(float rate) {
        String code = Lang.t("language_code");
        Locale words = code.equals("ar") ? Locale.ROOT : Locale.forLanguageTag(code); // the digits of Lang.number, the comma of the language
        float value = rate * 8 / 1_000_000; // from bytes
        return Lang.t("rate_mbit", String.format(words, value < .05 || value >= 9.95 ? "%.0f" : "%.1f", value)).replace(' ', '\u00A0');
    }
}
