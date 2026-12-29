// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

public final class OldAndroidTest {
    private static final String OWN = "org.proxyworkbench.vpn";

    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    public static void main(String[] args) {
        for (int sdk = 26; sdk < 29; sdk++) expect(!OldAndroid.tells(sdk), "API " + sdk + " has no method for it");
        expect(OldAndroid.tells(29) && OldAndroid.tells(36), "Android 10 and later answer");

        expect(OldAndroid.blocks(OWN, "1", OWN), "both switches are on for this app");
        expect(OldAndroid.always(OWN, OWN) && !OldAndroid.blocks(OWN, "0", OWN), "only the first switch is on");
        expect(!OldAndroid.blocks(OWN, null, OWN), "a phone without the second row");
        expect(!OldAndroid.blocks("other.vpn", "1", OWN) && !OldAndroid.always("other.vpn", OWN), "the switches of another VPN");
        expect(!OldAndroid.blocks(null, "1", OWN) && !OldAndroid.always(null, OWN), "a row that is missing");
        expect(!OldAndroid.blocks(OWN, "true", OWN) && !OldAndroid.blocks(OWN, "", OWN), "only 1 stands for on");
        expect(!OldAndroid.always(null, null), "no name proves nothing");
        System.out.println("Old Android tests passed");
    }
}
