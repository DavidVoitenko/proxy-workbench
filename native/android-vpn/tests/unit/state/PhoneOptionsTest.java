// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.Set;

/** Protection and consent do not depend on the Android UI. */
public final class PhoneOptionsTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    public static void main(String[] args) throws Exception {
        Passing.Mode full = new Passing.Mode(true, false, "ONE", false);
        expect(Phone.allowed(full, false, false));
        expect(!Phone.allowed(full, true, false) && !Phone.allowed(full, false, true));
        expect(!Phone.allowed(new Passing.Mode(false, false, "ONE", false), false, false));
        expect(!Phone.allowed(new Passing.Mode(true, true, "ONE", false), false, false));
        expect(!Phone.allowed(new Passing.Mode(true, false, "TWO", false), false, false));
        expect(!Phone.allowed(new Passing.Mode(true, false, "SEALED", false), false, false));
        expect(!Phone.allowed(new Passing.Mode(true, false, "ONE", true), false, false));
        Set<String> installed = new LinkedHashSet<>(Arrays.asList("com.spotify.music", "com.waze", "org.example.other"));
        expect(Phone.names(installed).equals("Waze, Spotify"));
        expect(Phone.names(installed, Arrays.asList("com.waze", "net.osmand", "org.example.other"))
            .equals("Waze, OsmAnd, Spotify"));
        expect(Phone.names(java.util.Collections.emptySet()).isEmpty());

        expect(Phone.defer(true, false, true, false));
        expect(Phone.defer(true, true, true, false));
        expect(Phone.defer(true, false, false, false));
        expect(Phone.defer(true, true, false, true));
        expect(!Phone.defer(true, true, false, false));
        expect(!Phone.defer(false, false, true, false));
        expect(!Phone.defer(false, false, false, false));

        String value = Phone.newCode(), saved = Phone.digest(value);
        expect(value.length() == 32 && saved.length() == 64);
        for (String method : Arrays.asList("on", "off")) {
            expect(Phone.accepts(Phone.TASKER, method, saved, value));
            expect(!Phone.accepts(Phone.TASKER, method, null, value));
            expect(!Phone.accepts("other", method, saved, value));
            expect(!Phone.accepts(null, method, saved, value));
            expect(!Phone.accepts(Phone.TASKER, method, saved, null));
            expect(!Phone.accepts(Phone.TASKER, method, saved, ""));
            expect(!Phone.accepts(Phone.TASKER, method, saved, value + value));
            expect(!Phone.accepts(Phone.TASKER, method, saved, "!" + value.substring(1)));
            expect(!Phone.accepts(Phone.TASKER, method, saved, value.substring(0, 31) + "!"));
            expect(!Phone.accepts(Phone.TASKER, method, Phone.digest(Phone.newCode()), value));
        }
        expect(!Phone.accepts(Phone.TASKER, "toggle", saved, value));
        expect(!Phone.accepts(Phone.TASKER, null, saved, value));
        System.out.println("Phone options OK");
    }
}
