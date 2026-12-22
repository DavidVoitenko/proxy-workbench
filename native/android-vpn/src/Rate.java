// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/** Speed of the connection for two small graphs: one sample a second, the last SIZE ones, the newest last. */
final class Rate {
    static final int SIZE = 40;
    private final float[] down = new float[SIZE], up = new float[SIZE];

    /** Bytes in a second. Always SIZE values, zeros before the first sample. Do not change them. */
    float[] down() { return down; }
    float[] up() { return up; }

    /** The greatest value of both, at least 1, so that both graphs can share one scale. */
    float peak() { return 1; }

    /** The newest values in words, such as "2,4 МБ/с". */
    String downText() { return ""; }
    String upText() { return ""; }

    /** False on a phone that does not count bytes. Then there is no graph. */
    boolean known() { return false; }
}
