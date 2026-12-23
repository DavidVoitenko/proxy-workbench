// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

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
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * The network of now, for the memory of Learned. No permission is needed for it: the operator of mobile data, or the router
 * and the names that a Wi-Fi gives to every phone. Only a hash with a secret of this phone is kept.
 */
public final class Where {
    private static final int MAX_TRUSTED = 128;
    private static final ExecutorService FILES = Executors.newSingleThreadExecutor(work -> new Thread(work, "where-store"));
    private static volatile Learned cached;

    private Where() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("networks", Context.MODE_PRIVATE); }

    /** Null without a network, or below a VPN of another app. */
    private static String name(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        return describe(context, networks.getNetworkCapabilities(network), networks.getLinkProperties(network), false);
    }

    private static String describe(Context context, NetworkCapabilities caps, LinkProperties link, boolean requireLocalSigns) {
        if (caps == null || link == null || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return null;
        if (TunnelService.cellular(caps)) {
            TelephonyManager phone = context.getSystemService(TelephonyManager.class);
            return "mobile " + (phone == null ? "" : phone.getNetworkOperator());
        }
        TreeSet<String> signs = new TreeSet<>();
        for (InetAddress server : link.getDnsServers()) if (server.isSiteLocalAddress() || server.isLinkLocalAddress()) signs.add(plain(server));
        for (RouteInfo route : link.getRoutes()) if (route.isDefaultRoute() && route.getGateway() != null) signs.add(plain(route.getGateway()));
        String domains = link.getDomains();
        if (requireLocalSigns && signs.isEmpty() && (domains == null || domains.trim().isEmpty())) return null;
        return "local " + domains + " " + signs;
    }

    private static String plain(InetAddress address) { return address.getHostAddress().replaceFirst("%.*$", ""); }

    /**
     * Each wish has a memory of its own: without a server is a fine way only while the address may be seen, and what opens
     * under limits is a detour without them.
     */
    private static String id(Context context, boolean hide, boolean limited) {
        String name = name(context);
        if (name == null) return null;
        return hash(context, name, (hide ? " hidden" : "") + (limited ? " limited" : ""));
    }

    /** Salted print of a physical network without location permission or network names. Null when incomplete or another VPN. */
    public static String print(Context context, Network network) {
        if (network == null) return null;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        if (networks == null) return null;
        String raw = describe(context, networks.getNetworkCapabilities(network), networks.getLinkProperties(network), true);
        return raw == null ? null : hash(context, raw, "");
    }

    private static String hash(Context context, String name, String suffix) {
        String salt;
        synchronized (Where.class) {
            SharedPreferences memory = memory(context);
            salt = memory.getString("salt", null);
            if (salt == null) {
                salt = java.util.UUID.randomUUID().toString();
                memory.edit().putString("salt", salt).apply();
            }
        }
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest((salt + '\n' + name + suffix)
                .getBytes(StandardCharsets.UTF_8));
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < 12; i++) text.append(String.format(Locale.ROOT, "%02x", hash[i]));
            return text.toString();
        } catch (GeneralSecurityException impossible) {
            throw new AssertionError(impossible);
        }
    }

    private static Learned current(Context context) {
        Learned hit = cached;
        if (hit != null) return hit;
        Learned loaded = Learned.read(memory(context).getString("learned", ""));
        cached = loaded;
        return loaded;
    }

    public static Learned.Memory learned(Context context, boolean hide, boolean limited) {
        return current(context).of(id(context, hide, limited), System.currentTimeMillis());
    }

    /** This way has opened a page here. */
    static void worked(Context context, boolean hide, boolean limited, AutoWay.Way way, OpenNodes.Node server) {
        change(context, hide, limited, old -> old.with(way, server, System.currentTimeMillis()));
    }

    /** These first bytes open sites here without a server. */
    public static void form(Context context, boolean hide, int form) { change(context, hide, false, old -> old.with(form, System.currentTimeMillis())); }

    private static void change(Context context, boolean hide, boolean limited, java.util.function.UnaryOperator<Learned.Memory> step) {
        String id = id(context, hide, limited);
        if (id == null) return;
        Learned all = current(context);
        Learned.Memory before = all.of(id, System.currentTimeMillis()), after = step.apply(before);
        if (after != before) {
            String saved = all.put(id, after).save();
            Context app = context.getApplicationContext();
            FILES.execute(() -> memory(app).edit().putString("learned", saved).apply());
        }
    }

    private static Network trustedIn;
    private static final java.util.Set<String> TRUSTED = new java.util.LinkedHashSet<>();

    /**
     * The person uses this own server although nobody can tell whether it hides the address. That holds until the phone leaves the
     * network, and is never written down: two networks can look the same, and at home the answer would be a wrong one.
     */
    static synchronized void trust(Context context, String key) {
        Network here = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (here == null) return;
        if (!here.equals(trustedIn)) TRUSTED.clear();
        trustedIn = here;
        if (!TRUSTED.contains(key) && TRUSTED.size() >= MAX_TRUSTED) {
            java.util.Iterator<String> it = TRUSTED.iterator();
            if (it.hasNext()) { it.next(); it.remove(); }
        }
        TRUSTED.add(key);
    }

    public static synchronized boolean trusts(Context context, String key) {
        Network here = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (here == null || !here.equals(trustedIn)) {
            trustedIn = null; // back in it later, the question comes again
            TRUSTED.clear();
        }
        return TRUSTED.contains(key);
    }

    public static void cleared(Context context) {
        cached = null;
        synchronized (Where.class) {
            trustedIn = null;
            TRUSTED.clear();
        }
        Context app = context.getApplicationContext();
        FILES.execute(() -> memory(app).edit().clear().apply());
    }
}
