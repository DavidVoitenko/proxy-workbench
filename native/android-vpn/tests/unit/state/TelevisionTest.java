// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** The numbers of a screen three metres away, and where the five keys lead inside a row. */
public final class TelevisionTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        // Five percent of 960 x 540 dp, on every side.
        expect(Television.SAFE_X * 20 >= 960 && Television.SAFE_Y * 20 >= 540, "The margin");
        expect(Television.letters(12, true) == 16 && Television.letters(16, true) == 16 && Television.letters(30, true) == 30, "Letters on a television");
        for (float size : new float[]{12, 13, 15, 24}) expect(Television.letters(size, false) == size, "A phone keeps its letters");
        // The code and the name of the page fit between the margins of 540 dp.
        expect(Television.CODE <= 540 - 2 * Television.SAFE_Y - 240, "The code is too large: " + Television.CODE);

        expect(!Television.opens(null) && !Television.opens("com.google.android.tv.frameworkpackagestubs")
            && !Television.opens("com.android.frameworkpackagestubs"), "The program that only says that there is no app");
        expect(Television.opens("com.android.chrome") && Television.opens("android"), "A browser, and the choice between several");

        // A row with a star and three dots: right, right, end of the row, and back again.
        expect(Television.inside(2, Television.ROW, true) == 0 && Television.inside(2, 0, true) == 1 && Television.inside(2, 1, true) == Television.OUT, "Into the row");
        expect(Television.inside(2, 1, false) == 0 && Television.inside(2, 0, false) == Television.ROW
            && Television.inside(2, Television.ROW, false) == Television.OUT, "Back out of the row");
        expect(Television.inside(0, Television.ROW, true) == Television.OUT, "A row without buttons");

        expect(!Television.low(0) && !Television.low(32) && Television.low(33), "A page opens at its beginning");
        expect(Television.endless(3000, 480) && !Television.endless(900, 480) && !Television.endless(900, 0), "The short way to the tabs");
        System.out.println("Television OK");
    }
}
