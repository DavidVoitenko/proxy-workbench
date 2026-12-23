// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.state.Json;

/**
 * WARP of Cloudflare as a way of a search, engine/warp.go. The person accepts the terms of the service, with a link beside
 * the question, and without that nothing is sent there. The registration of this phone is sealed like a server of the person.
 */
public final class Warp {
    public static final String TERMS = "https://www.cloudflare.com/application/terms/";
    private static final String FILE = "warp-v1";
    /** A second registration for a search beside a running sealed connection: Cloudflare answers only the way that has greeted it last. */
    private static final String SECOND = "warp-v1-second";
    private static final int GOOD = 4; // addresses that have worked

    interface Found {
        void node(OpenNodes.Node node);
        void failed(String code);
    }

    private Warp() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("ways", Context.MODE_PRIVATE); }

    public static boolean accepted(Context context) { return memory(context).getBoolean("warp", false); }

    public static void accept(Context context) { memory(context).edit().putBoolean("warp", true).apply(); }

    /** From this moment on no search uses it. The registration is deleted by forget(). */
    public static void refuse(Context context) { memory(context).edit().remove("warp").apply(); }

    /** A registration that the service could not delete is still here. */
    public static boolean left(Context context) { return memory(context).getBoolean("warp_left", false); }

    /** True when an existing registration was created directly (or before origin tracking was added). */
    public static boolean registeredDirectly(Context context) {
        return (left(context) || account(context) != null) && !"server".equals(memory(context).getString("warp_origin", null));
    }

    static List<String> good(Context context) {
        String saved = memory(context).getString("warp_good", "");
        return saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(Arrays.asList(saved.split(" ")));
    }

    /** Pages have opened through this address, so it is the first one next time. */
    static void worked(Context context, OpenNodes.Node node) {
        List<String> good = good(context);
        String place = node.options.get("server") + ":" + node.options.get("port");
        good.remove(place);
        good.add(0, place);
        memory(context).edit().putString("warp_good", String.join(" ", good.subList(0, Math.min(GOOD, good.size())))).apply();
    }

    private static Map<String, Object> task(String action, Map<String, Object> account) {
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("Action", action);
        if (account != null) task.put("Account", account);
        return task;
    }

    static Map<String, Object> account(Context context) {
        String saved = OpenStore.secret(context, FILE);
        return saved == null ? null : Json.read(saved);
    }

    /** A registration that the running connection does not use, or null when there is none yet. `busy` is the private key of that connection. */
    static Map<String, Object> free(Context context, String busy) {
        for (String file : new String[]{FILE, SECOND}) {
            String saved = OpenStore.secret(context, file);
            Map<String, Object> account = saved == null ? null : Json.read(saved);
            if (account != null && !String.valueOf(account.get("private")).equals(busy)) return account;
        }
        return null;
    }

    /** Registers this phone strictly through a server from `servers` so Cloudflare never sees its address. */
    public static Map<String, Object> registerThrough(Context context, OpenNodes servers, Look.Download network) {
        if (!accepted(context)) throw new OpenNodes.Failure("consent_required");
        try {
            Map<String, Object> task = task("register", null);
            task.put("Accepted", true);
            task.put("ThroughOnly", true);
            Map<String, Object> answer = network.warp(task, servers, null);
            failed(answer);
            Map<String, Object> acct = Json.object(answer.get("account"));
            if (OpenStore.secret(context, FILE) != null) OpenStore.secret(context, SECOND, Json.text(acct));
            else {
                OpenStore.secret(context, FILE, Json.text(acct));
                memory(context).edit().putBoolean("warp_left", true).putString("warp_origin", "server").apply();
            }
            return acct;
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (Exception broken) {
            throw new OpenNodes.Failure("warp_unreachable");
        }
    }

    /** Deletes an existing direct registration and creates a new one strictly through a server. */
    public static Map<String, Object> reregisterThrough(Context context, OpenNodes servers, Look.Download network) {
        if (!accepted(context)) throw new OpenNodes.Failure("consent_required");
        try {
            Map<String, Object> old = account(context);
            if (old != null) {
                Map<String, Object> del = task("forget", old);
                del.put("ThroughOnly", true);
                failed(network.warp(del, servers, null));
                OpenStore.secret(context, FILE, null);
                memory(context).edit().remove("warp_left").remove("warp_origin").remove("warp_good").apply();
            }
            return registerThrough(context, servers, network);
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (Exception broken) {
            throw new OpenNodes.Failure("warp_unreachable");
        }
    }

    /**
     * Registers this phone when that has not happened yet, and looks for an address through which pages open. Blocks the
     * thread. `keys` are servers that may help when the service itself is blocked.
     */
    static OpenNodes.Node find(Context context, OpenNodes keys, Look.Download network, Look.Tried tried) {
        Map<String, Object> account = account(context);
        try {
            if (account == null) {
                if (!accepted(context)) throw new OpenNodes.Failure("consent_required");
                boolean throughOnly = keys.hide || Shield.level(context) == Shield.Level.SEALED;
                Map<String, Object> task = task("register", null);
                task.put("Accepted", true);
                if (throughOnly) task.put("ThroughOnly", true);
                Map<String, Object> answer = network.warp(task, keys, null);
                failed(answer);
                account = Json.object(answer.get("account"));
                OpenStore.secret(context, FILE, Json.text(account));
                memory(context).edit().putBoolean("warp_left", true).putString("warp_origin", throughOnly ? "server" : "direct").apply();
            }
            Map<String, Object> task = task("find", account);
            task.put("Good", new ArrayList<Object>(good(context)));
            Map<String, Object> answer = network.warp(task, OpenNodes.EMPTY, tried);
            failed(answer);
            return OpenNodes.Node.build(Json.object(answer.get("node")), "WARP");
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (Exception broken) {
            throw new OpenNodes.Failure("warp_unreachable");
        }
    }

    private static void failed(Map<String, Object> answer) {
        String code = Json.string(answer, "code");
        if (!code.isEmpty()) throw new OpenNodes.Failure(code);
    }

    /**
     * Takes the consent back: the service deletes the registration, and this phone forgets it. Blocks the thread. When the
     * service cannot be reached the registration stays, or nobody could delete it any more.
     */
    public static void forget(Context context, OpenNodes keys, Look.Download network) {
        try {
            for (String file : new String[]{SECOND, FILE}) {
                String saved = OpenStore.secret(context, file);
                if (saved != null) {
                    Map<String, Object> task = task("forget", Json.read(saved));
                    // A registration that was made through a server goes away through one as well, whatever is chosen now. Asked
                    // directly, the service would learn whose traffic it has carried.
                    if (file.equals(SECOND) || keys.hide || !registeredDirectly(context) || Shield.level(context) == Shield.Level.SEALED) task.put("ThroughOnly", true);
                    failed(network.warp(task, keys, null));
                }
                OpenStore.secret(context, file, null);
            }
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (Exception broken) {
            throw new OpenNodes.Failure("warp_unreachable");
        }
        cleared(context);
    }

    public static void cleared(Context context) { memory(context).edit().remove("warp").remove("warp_good").remove("warp_left").remove("warp_origin").apply(); }
}
