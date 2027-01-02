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
import java.util.Map;
import java.util.TreeSet;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Executor;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * The network of now, for the memory of Learned. No permission is needed for it: the operator of mobile data, or the router
 * and the names that a Wi-Fi gives to every phone. Only a hash with a secret of this phone is kept.
 */
public final class Where {
    private static final int MAX_TRUSTED = 128;
    // Each write replaces the whole snapshot. A clear or a newer snapshot supersedes queued writes.
    private static final ThreadPoolExecutor WRITER = new ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS,
        new ArrayBlockingQueue<>(1), work -> new Thread(work, "where-store"), new ThreadPoolExecutor.DiscardOldestPolicy());
    private static Runnable latest;
    private static final Executor FILES = task -> {
        latest = task;
        WRITER.execute(() -> {
            synchronized (Where.class) {
                if (latest != task) return;
                latest = null;
                task.run();
            }
        });
    };
    private static volatile Learned cached;
    private static Hosting hosts; // under the lock of this class

    private Where() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("networks", Context.MODE_PRIVATE); }

    /** Null without a network, or below a VPN of another app. */
    private static String name(Context context, Network requested) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        if (networks == null) return null;
        Network network = requested != null ? requested : networks.getActiveNetwork();
        return network == null ? null : describe(context, networks.getNetworkCapabilities(network), networks.getLinkProperties(network), remember(context));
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
        return id(context, null, hide, limited);
    }

    private static String id(Context context, Network network, boolean hide, boolean limited) {
        String name;
        try { name = name(context, network); }
        catch (RuntimeException unavailable) { return null; }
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
            try { salt = memory.getString("salt", null); }
            catch (ClassCastException damaged) { salt = null; }
            if (salt == null || salt.length() != 36) {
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

    private static synchronized Learned current(Context context) {
        Learned hit = cached;
        if (hit != null) {
            if (hit.prune(System.currentTimeMillis())) save(context, hit.save());
            return hit;
        }
        String saved;
        try { saved = memory(context).getString("learned", ""); }
        catch (ClassCastException damaged) { saved = ""; }
        Learned loaded = Learned.read(saved);
        if (!remember(context)) loaded.forgetServers();
        loaded.prune(System.currentTimeMillis());
        String clean = loaded.save();
        if (!clean.equals(saved)) save(context, clean);
        cached = loaded;
        return loaded;
    }

    public static synchronized Learned.Memory learned(Context context, boolean hide, boolean limited) {
        return current(context).of(id(context, hide, limited), System.currentTimeMillis());
    }

    /** The network of now for the memory of hosting companies. The wish to hide the address changes nothing in it. */
    static String here(Context context) { return id(context, false, false); }

    static Map<Long, Hosting.Row> hosts(Context context, long now) { return hosts(context, here(context), now); }

    static synchronized Map<Long, Hosting.Row> hosts(Context context, String network, long now) {
        return allHosts(context).of(network, now);
    }

    static synchronized void hosts(Context context, String network, Map<Long, Hosting.Row> rows) {
        allHosts(context).put(network, rows);
        save(context, current(context).save());
    }

    private static Hosting allHosts(Context context) {
        if (hosts == null) {
            String saved;
            try { saved = memory(context).getString("hosts", ""); }
            catch (ClassCastException damaged) { saved = ""; }
            hosts = Hosting.read(saved);
        }
        return hosts;
    }

    /** This way has opened a page here. */
    static void worked(Context context, boolean hide, boolean limited, AutoWay.Way way, OpenNodes.Node server) {
        change(context, hide, limited, old -> old.with(way, server, System.currentTimeMillis()));
    }

    /** These first bytes open sites here without a server. */
    public static void form(Context context, boolean hide, int form) { change(context, hide, false, old -> old.with(form, System.currentTimeMillis())); }

    public static boolean remember(Context context) {
        try { return memory(context).getBoolean("byNetwork", false); }
        catch (ClassCastException damaged) { return false; }
    }

    public static synchronized void remember(Context context, boolean enabled) {
        Learned all = current(context);
        if (!enabled) all.forgetServers();
        latest = null;
        memory(context).edit().putBoolean("byNetwork", enabled).putString("learned", all.save()).apply();
    }

    public static synchronized void carried(Context context, Network network, OpenNodes nodes, OpenNodes.Node server) {
        if (!remember(context) || nodes.service != null || Pairs.pair(server) || Shield.doubled(context)) return;
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        if (network == null || cm == null) return;
        try {
            String id = id(context, network, nodes.hide, AutoRun.limited(context));
            if (id == null || !network.equals(cm.getActiveNetwork())) return;
            change(context, id, old -> old.carried(server.key, System.currentTimeMillis()));
        } catch (RuntimeException unavailable) { /* The connection must survive a change of link. */ }
    }

    public static String preferred(Context context, OpenNodes nodes, String fallback) {
        return preferred(context, nodes, nodes.hide, fallback);
    }

    static String preferred(Context context, OpenNodes nodes, boolean hide, String fallback) {
        if (!remember(context) || nodes.mode != OpenNodes.Mode.AUTO || nodes.service != null || Pairs.chosen(nodes) || Shield.doubled(context)) return fallback;
        String key = learned(context, hide, AutoRun.limited(context)).preferred(System.currentTimeMillis());
        if (key != null) for (OpenNodes.Node node : nodes.nodes) if (key.equals(node.key)) return key;
        return fallback;
    }

    private static synchronized void change(Context context, boolean hide, boolean limited, java.util.function.UnaryOperator<Learned.Memory> step) {
        change(context, id(context, hide, limited), step);
    }

    private static void change(Context context, String id, java.util.function.UnaryOperator<Learned.Memory> step) {
        if (id == null) return;
        Learned all = current(context);
        long now = System.currentTimeMillis();
        Learned.Memory before = all.of(id, now), after = step.apply(before);
        if (after != before) {
            all.put(id, after).prune(System.currentTimeMillis());
            save(context, all.save());
        }
    }

    private static synchronized void save(Context context, String saved) {
        Context app = context.getApplicationContext();
        final String savedHosts = hosts == null ? null : hosts.save();
        FILES.execute(() -> { // one write for both, because only the last one of several is kept
            SharedPreferences.Editor all = memory(app).edit().putString("learned", saved);
            (savedHosts == null ? all : all.putString("hosts", savedHosts)).apply();
        });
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

    public static synchronized void cleared(Context context) {
        cached = new Learned();
        hosts = new Hosting();
        trustedIn = null;
        TRUSTED.clear();
        latest = null;
        memory(context).edit().clear().apply();
    }
}
