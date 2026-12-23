// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.RouteInfo;
import android.telephony.TelephonyManager;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.TreeSet;

/**
 * The network of now, for the memory of Learned. No permission is needed for it: the operator of mobile data, or the router
 * and the names that a Wi-Fi gives to every phone. Only a hash with a secret of this phone is kept.
 */
final class Where {
    private Where() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("networks", Context.MODE_PRIVATE); }

    /** Null without a network, or below a VPN of another app. */
    private static String name(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        NetworkCapabilities caps = networks.getNetworkCapabilities(network);
        LinkProperties link = networks.getLinkProperties(network);
        if (caps == null || link == null || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return null;
        if (TunnelService.cellular(caps)) {
            TelephonyManager phone = context.getSystemService(TelephonyManager.class);
            return "mobile " + (phone == null ? "" : phone.getNetworkOperator());
        }
        TreeSet<String> signs = new TreeSet<>();
        for (InetAddress server : link.getDnsServers()) if (server.isSiteLocalAddress() || server.isLinkLocalAddress()) signs.add(plain(server));
        for (RouteInfo route : link.getRoutes()) if (route.isDefaultRoute() && route.getGateway() != null) signs.add(plain(route.getGateway()));
        return "local " + link.getDomains() + " " + signs;
    }

    private static String plain(InetAddress address) { return address.getHostAddress().replaceFirst("%.*$", ""); }

    /**
     * Each wish has a memory of its own: without a server is a fine way only while the address may be seen, and what opens
     * under limits is a detour without them.
     */
    private static String id(Context context, boolean hide, boolean limited) {
        String name = name(context);
        if (name == null) return null;
        SharedPreferences memory = memory(context);
        String salt = memory.getString("salt", null);
        if (salt == null) {
            salt = java.util.UUID.randomUUID().toString();
            memory.edit().putString("salt", salt).apply();
        }
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest((salt + '\n' + name + (hide ? " hidden" : "") + (limited ? " limited" : ""))
                .getBytes(StandardCharsets.UTF_8));
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < 12; i++) text.append(String.format(Locale.ROOT, "%02x", hash[i]));
            return text.toString();
        } catch (GeneralSecurityException impossible) {
            throw new AssertionError(impossible);
        }
    }

    static Learned.Memory learned(Context context, boolean hide, boolean limited) {
        return Learned.read(memory(context).getString("learned", "")).of(id(context, hide, limited), System.currentTimeMillis());
    }

    /** This way has opened a page here. */
    static void worked(Context context, boolean hide, boolean limited, AutoWay.Way way, OpenNodes.Node server) {
        change(context, hide, limited, old -> old.with(way, server, System.currentTimeMillis()));
    }

    /** These first bytes open sites here without a server. */
    static void form(Context context, boolean hide, int form) { change(context, hide, false, old -> old.with(form, System.currentTimeMillis())); }

    private static void change(Context context, boolean hide, boolean limited, java.util.function.UnaryOperator<Learned.Memory> step) {
        String id = id(context, hide, limited);
        if (id == null) return;
        Learned all = Learned.read(memory(context).getString("learned", ""));
        Learned.Memory before = all.of(id, System.currentTimeMillis()), after = step.apply(before);
        if (after != before) memory(context).edit().putString("learned", all.put(id, after).save()).apply();
    }

    /** The answer of the person about an own server of which nobody can tell in this network whether it hides the address. */
    static void trust(Context context, String key) {
        String sign = sign(context, key);
        if (sign == null) return;
        java.util.List<String> all = new java.util.ArrayList<>(java.util.Arrays.asList(memory(context).getString("trusted", "").split(" ")));
        all.removeIf(old -> old.isEmpty() || old.equals(sign));
        all.add(0, sign);
        memory(context).edit().putString("trusted", String.join(" ", all.subList(0, Math.min(40, all.size())))).apply();
    }

    static boolean trusts(Context context, String key) {
        String sign = sign(context, key);
        return sign != null && java.util.Arrays.asList(memory(context).getString("trusted", "").split(" ")).contains(sign);
    }

    /** Names neither the network nor the server. */
    private static String sign(Context context, String key) {
        String here = id(context, true, false);
        return here == null ? null : here + key.substring(0, 12);
    }

    static void cleared(Context context) { memory(context).edit().clear().apply(); }
}
