// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.IOException;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;

/** The AI services that a person has ticked, and what they have said last. Main thread only. */
public final class ServiceDesk {
    private static Services catalog;
    private static Map<String, String> said = Collections.emptyMap();   // codes by names, never written to a file
    private static String place;    // the server through which they have said it, "" for this phone itself, or null
    private static Look look;

    private ServiceDesk() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("screen", Context.MODE_PRIVATE); }

    public static Services catalog(Context context) {
        if (catalog == null) {
            try { catalog = new Services(ReserveKeeper.asset(context, Services.FILE)); }
            catch (IOException missing) { throw new IllegalStateException("The catalog of services is missing"); }
        }
        return catalog;
    }

    public static Set<String> ticked(Context context) {
        String saved = memory(context).getString("services", "");
        return saved.isEmpty() ? Collections.emptySet() : catalog(context).known(Arrays.asList(saved.split(",")));
    }

    public static void tick(Context context, String id, boolean on) {
        Set<String> ids = new LinkedHashSet<>(ticked(context));
        if (on) ids.add(id);
        else ids.remove(id);
        memory(context).edit().putString("services", String.join(",", ids)).apply();
    }

    public static void untick(Context context) { memory(context).edit().remove("services").remove("must").apply(); }

    /** The sites that have to open, see Must. */
    public static List<String> sites(Context context) {
        String saved = memory(context).getString("must", "");
        return saved.isEmpty() ? Collections.emptyList() : Arrays.asList(saved.split(","));
    }

    public static void sites(Context context, List<String> sites) { memory(context).edit().putString("must", String.join(",", sites)).apply(); }

    /** Everything that the next server has to serve: the ticked services and the sites. */
    public static Set<String> wanted(Context context) {
        Set<String> ids = new LinkedHashSet<>(ticked(context));
        ids.addAll(sites(context));
        return ids;
    }

    /** What the server in use has last answered about them, by their names. */
    public static Map<String, String> answers(MainActivity app) { return place(server(app)).equals(place) && !"".equals(place) ? said : Collections.emptyMap(); }

    // ---- Answers ----

    /** The server that is in use now, or null while sites see this phone. */
    public static OpenNodes.Node server(MainActivity app) {
        if (!TunnelService.openSession() || TunnelService.health.state != Health.State.CONNECTED) return null;
        for (OpenNodes.Node node : app.state().nodes) if (node.key.equals(TunnelService.lastKey())) return node;
        return null;
    }

    private static String place(OpenNodes.Node server) { return server == null ? "" : server.key; }

    public static boolean through(MainActivity app) { return server(app) != null; }

    /** All services. Answers through another server say nothing about this one. */
    public static List<Services.Row> rows(MainActivity app) {
        return catalog(app).rows(ticked(app), place(server(app)).equals(place) ? said : Collections.emptyMap());
    }

    /** What most people open, by the address that is asked. The names are those of the services and are the same in every language. */
    private static final String[][] USUAL = {{"youtube.com", "YouTube"}, {"instagram.com", "Instagram"}, {"tiktok.com", "TikTok"}, {"facebook.com", "Facebook"},
        {"x.com", "X"}, {"web.telegram.org", "Telegram"}, {"web.whatsapp.com", "WhatsApp"}, {"discord.com", "Discord"}};

    /** Those with their last answers. They only have to open: nobody signs in. */
    public static List<Services.Row> usual(MainActivity app) {
        Map<String, String> codes = place(server(app)).equals(place) ? said : Collections.emptyMap();
        List<Services.Row> rows = new java.util.ArrayList<>();
        for (String[] one : USUAL) rows.add(new Services.Row(one[0], one[1], false, codes.containsKey(one[0]) ? Services.Answer.of(codes.get(one[0])) : null));
        return rows;
    }

    /** A check has just seen all of these work through this server. */
    public static void works(String key, Collection<String> ids) {
        Map<String, String> codes = new HashMap<>();
        for (String id : ids) codes.put(id, "");
        said = codes;
        place = key;
    }

    public static boolean asking() { return look != null; }

    /**
     * A question without a server would show the address of this phone, although the person never wants that, or although another
     * way carries everything now: Tor, WARP, or a server that has just been lost.
     */
    public static boolean shows(MainActivity app) {
        return server(app) == null && (Shield.unseen(app) || TunnelService.openSession() && !TunnelService.alone());
    }

    public static void ask(MainActivity app) { ask(app, false); }

    /** With the usual ones, which cost more traffic and are asked only by a press. */
    public static void askAll(MainActivity app) { ask(app, true); }

    private static void ask(MainActivity app, boolean usual) {
        if (look != null) return;
        if (shows(app)) app.confirm(Lang.t("shows_address"), Lang.t("check"), () -> question(app, usual));
        else question(app, usual);
    }

    private static void question(MainActivity app, boolean usual) {
        if (look != null) return;
        OpenNodes.Node server = server(app);
        String from = place(server);
        Services services = catalog(app);
        Set<String> all = new LinkedHashSet<>(services.ids());
        all.addAll(sites(app));
        if (usual) for (String[] one : USUAL) all.add(one[0]);
        look = Look.services(app, services.question(all), server, new Look.Answer<Map<String, Object>>() {
            @Override public void done(Map<String, Object> codes) {
                Map<String, String> fresh = new HashMap<>(from.equals(place) ? said : Collections.emptyMap());
                for (Map.Entry<String, Object> row : codes.entrySet()) if (row.getValue() instanceof String) fresh.put(row.getKey(), (String) row.getValue());
                said = fresh;
                place = from;
                end();
            }
            @Override public void failed(String code) { end(); }
        });
        tell();
    }

    private static void end() {
        look = null;
        tell();
    }

    /** A search needs the network for itself. */
    public static void stop() {
        if (look != null) look.cancel();
        look = null;
    }

    private static void tell() { if (TunnelService.changed != null) TunnelService.changed.run(); }
}
