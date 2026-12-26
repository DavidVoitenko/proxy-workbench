// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** The complete list shown before the person chooses to go outside the VPN. */
public final class Phone {
    public static final Map<String, String> ROAD;

    static {
        Map<String, String> apps = new LinkedHashMap<>();
        apps.put("com.google.android.apps.maps", "Google Maps");
        apps.put("com.waze", "Waze");
        apps.put("app.organicmaps", "Organic Maps");
        apps.put("net.osmand", "OsmAnd");
        apps.put("net.osmand.plus", "OsmAnd+");
        apps.put("com.spotify.music", "Spotify");
        apps.put("com.google.android.apps.youtube.music", "YouTube Music");
        apps.put("com.apple.android.music", "Apple Music");
        apps.put("deezer.android.app", "Deezer");
        ROAD = Collections.unmodifiableMap(apps);
    }

    public static final String TASKER = "net.dinglisch.android.taskerm";

    private Phone() { }

    public static String newCode() {
        byte[] bytes = new byte[16];
        new SecureRandom().nextBytes(bytes);
        return hex(bytes);
    }

    private static String hex(byte[] bytes) {
        StringBuilder out = new StringBuilder();
        for (byte b : bytes) out.append(Character.forDigit((b >> 4) & 15, 16)).append(Character.forDigit(b & 15, 16));
        return out.toString();
    }

    public static String digest(String value) {
        try { return hex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8))); }
        catch (NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
    }

    public static boolean accepts(String caller, String method, String digest, String value) {
        if (!TASKER.equals(caller) || !("on".equals(method) || "off".equals(method))
                || digest == null || digest.length() != 64 || value == null || value.length() != 32) return false;
        return MessageDigest.isEqual(digest.getBytes(StandardCharsets.US_ASCII), digest(value).getBytes(StandardCharsets.US_ASCII));
    }

    public static boolean defer(boolean saving, boolean wifi, boolean mobile, boolean vpn) {
        return saving && (!wifi || mobile || vpn);
    }

    public static boolean allowed(Passing.Mode mode, boolean only, boolean tor) {
        return !only && mode.everything && !mode.strict() && !mode.lockdown && !tor;
    }

    public static String names(Set<String> selected) {
        java.util.List<String> names = new java.util.ArrayList<>();
        for (String id : ROAD.keySet()) if (selected.contains(id)) names.add(ROAD.get(id));
        return String.join(", ", names);
    }

    /** Android excludes a manually selected app only once, even if the preset also lists it. */
    public static String names(Set<String> passing, Iterable<String> manual) {
        Set<String> all = new java.util.LinkedHashSet<>(passing);
        for (String id : manual) all.add(id);
        return names(all);
    }
}
