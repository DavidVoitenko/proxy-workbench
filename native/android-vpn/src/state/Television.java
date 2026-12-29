// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/**
 * What a screen three metres away and a remote control with five keys need: the margin, the letters, where an arrow leads inside
 * a row, and what a text from a phone may be. The window that uses it is ui/Remote.
 */
public final class Television {
    /** Some televisions cut five percent off every edge of the picture, which is 960 x 540 dp large. */
    public static final int SAFE_X = 48, SAFE_Y = 27;
    /** The smallest letters that are read from a sofa, in sp. */
    public static final float SMALLEST = 16;
    /** A code for the camera of a phone: from three metres it has to be a third of a metre large, in dp. */
    public static final int CODE = 240;
    /** Longer addresses make a code too fine for that distance. */
    public static final int ADDRESS = 200;
    /** For inside(): the row itself, or nothing of this row. */
    public static final int ROW = -1, OUT = -2;
    /** Half of the bar with the name of a page, in dp. */
    private static final int HEAD = 32;

    private Television() { }

    public static float letters(float sp, boolean tv) { return tv ? Math.max(SMALLEST, sp) : sp; }

    /**
     * Whether this app shows a page or a file. Google puts a program on its televisions that takes every link and every question for
     * a file, and only says that there is no app for it. `app` is null where nothing answers at all.
     */
    public static boolean opens(String app) { return app != null && !app.contains("frameworkpackagestubs"); }

    /**
     * A row can hold buttons of its own, such as the star of a server. They lie within the frame of the row, and Android looks for
     * the next control only outside of it. `at` is the button with the light, or ROW, and `on` leads away from the start of the row.
     */
    public static int inside(int buttons, int at, boolean on) {
        int next = on ? at + 1 : at - 1;
        return next >= buttons || next < ROW ? OUT : next;
    }

    /**
     * A new page puts the light on its bright button, and a long page would open at its end then, without its name and the words
     * that say what the button does. In dp.
     */
    public static boolean low(int moved) { return moved > HEAD; }

    /** A list of more than two screens, where an arrow to the side is a short way to the tabs. */
    public static boolean endless(int list, int screen) { return screen > 0 && list > 2 * screen; }
}
