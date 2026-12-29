// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.DnsResolver;
import android.net.LinkProperties;
import android.net.LocalSocket;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.CancellationSignal;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.telephony.TelephonyManager;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.function.BiPredicate;
import java.util.function.LongConsumer;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.PublicLists;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.ProxyFinder;
import org.proxyworkbench.vpn.session.CoreProcess;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.update.Updates;

/**
 * One question to the core about the network under the VPN, engine/look.go. Every socket is bound to
 * the network that Android names now, so an answer never describes the tunnel of this app.
 */
public final class Look {
    /** Runs on the main thread, and never after cancel(). */
    public interface Answer<T> {
        void done(T result);
        /** no_network, vpn_is_on, network_changed, invalid_... or failed. */
        void failed(String code);
    }

    interface Reader<T> { T read(Map<String, Object> answer); }

    /** So many of so many places have been tried. On the main thread. */
    public interface Tried { void at(int done, int total); }

    private static final int MAX_ANSWER = 1 << 20;
    private static final long REST_MS = 5_000; // for the other lists after the first one. The person waits for a server
    private final Context context;
    private final ConnectivityManager networks;
    private final Map<String, Object> request;
    private boolean automaticDownload, onlyThroughServer;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final CancellationSignal questions = new CancellationSignal();
    private final CoreProcess core;
    private OutputStream target;            // of a download
    private LongConsumer progress;
    private BiPredicate<Integer, byte[]> taken; // of several lists
    private MetaListener meta;              // optional HTTP validator / 304 metadata per list
    private boolean every;                  // and all of them are wanted

    /** Receives ETag, Last-Modified and 304 Not Modified metadata for list `at`. */
    public interface MetaListener {
        void onMeta(int at, int from, String etag, String modified, boolean notModified);
    }
    private java.util.function.Consumer<Map<String, Object>> news; // of a search for proxies
    private Tried tried;                    // of a search for an address
    private volatile boolean cancelled;
    private Network network;
    private long deadline;

    private Look(Context context, String kind) {
        this.context = context.getApplicationContext();
        networks = context.getSystemService(ConnectivityManager.class);
        core = new CoreProcess(context);
        request = new LinkedHashMap<>();
        request.put("Kind", kind);
    }

    public void cancel() {
        cancelled = true;
        main.removeCallbacksAndMessages(null);
        questions.cancel();
        core.kill();
    }

    // ---- The questions ----

    /** Why a site does not open. `hasKeys` changes only the advice. */
    public static Look site(Context context, String host, boolean hasKeys, Answer<SiteCheck> answer) {
        Look look = new Look(context, "site");
        look.request.put("Host", host);
        look.request.put("Port", 443L);
        look.request.put("Country", country(context));
        look.request.put("HasNode", hasKeys);
        return look.start(90_000, SiteCheck::new, answer);
    }

    /** What AI services say through `node`, or without one to this phone itself: codes by the names of the services. */
    public static Look services(MainActivity app, Map<String, Object> question, OpenNodes.Node node, Answer<Map<String, Object>> answer) {
        Look look = new Look(app, "services");
        look.request.putAll(question);
        if (node != null) look.servers(app.state(), java.util.Collections.singletonList(node));
        return look.start(90_000, codes -> codes, answer);
    }

    private OpenNodes source;
    private List<OpenNodes.Node> selected;

    /** The servers that carry this look. ask() marks those of strangers in it, or refuses them. */
    private void servers(OpenNodes source, List<OpenNodes.Node> selected) {
        this.source = source;
        this.selected = selected;
        // A pair whose second server is one of the person carries this as well, or it would go out directly.
        if (selected.size() == 1 && Pairs.pair(selected.get(0))) request.put("Own", Pairs.ownLater(source, selected.get(0)));
        if (selected.contains(OpenNodes.TOR)) request.putAll(Tor.task(context));
    }

    public static Look allowed(Context context, Answer<SiteCheck.Allowed> answer) {
        Look look = new Look(context, "allowed");
        look.request.put("Country", country(context));
        return look.start(60_000, SiteCheck.Allowed::new, answer);
    }

    /** Starts the core process with an empty names request to verify it launches and answers without using the network. */
    public static Look engine(Context context, Answer<Boolean> answer) {
        Look look = new Look(context, "names");
        look.request.put("Names", new ArrayList<Object>());
        new Thread(() -> {
            boolean ok = look.ping(12_000);
            look.main.post(() -> {
                if (!look.cancelled) answer.done(Boolean.valueOf(ok));
            });
        }, "look-engine").start();
        return look;
    }

    private boolean ping(long limitMs) {
        deadline = SystemClock.elapsedRealtime() + limitMs;
        try (LocalSocket channel = core.launch()) {
            channel.getOutputStream().write(frame((byte) 5, request));
            DataInputStream input = new DataInputStream(channel.getInputStream());
            while (!expired()) {
                channel.setSoTimeout((int) Math.max(1, Math.min(Integer.MAX_VALUE, deadline - SystemClock.elapsedRealtime())));
                int tag = input.read();
                if (tag != 'R') return false;
                int size = input.readInt();
                if (size < 0 || size > MAX_ANSWER) return false;
                byte[] body = new byte[size];
                input.readFully(body);
                Json.read(new String(body, StandardCharsets.UTF_8));
                return true;
            }
        } catch (IOException | RuntimeException broken) {
            return false;
        } catch (Exception unavailable) {
            return false;
        } finally {
            questions.cancel();
            core.end();
        }
        return false;
    }

    /** The answer is a link for the desktop. Its author asked about the network, so every VPN must be off. */
    public static Look entry(Context context, EntryTask task, Answer<String> answer) {
        Look look = new Look(context, "entry");
        look.request.put("Task", task.request());
        if (TunnelService.active >= 0 || TunnelService.starting()) {
            look.main.post(() -> { if (!look.cancelled) answer.failed("vpn_is_on"); });
            return look;
        }
        String link = link(context);
        return look.start(4 * 60_000, seen -> task.answer(seen, link), answer);
    }

    /**
     * Free proxies, ProxyFinder.search() or again(). `news` hears on the main thread what has come until now. With `carrier`
     * everything goes through that server, or nothing at all.
     */
    public static Look proxies(Context context, Map<String, Object> task, OpenNodes state, OpenNodes.Node carrier,
                        java.util.function.Consumer<Map<String, Object>> news, Answer<Map<String, Object>> answer) {
        Look look = new Look(context, "proxies");
        if (CoreSession.light(context)) task.put("Light", true);
        look.request.put("Proxies", task);
        List<OpenNodes.Node> nodes = new ArrayList<>();
        if (carrier != null) nodes.add(carrier);
        else for (OpenNodes.Node node : state.nodes)
            if (!Pairs.pair(node) && !state.strangers.contains(node.key) && Shield.direct(context, node)) nodes.add(node);
        look.servers(state, nodes);
        look.news = news;
        return look.start((ProxyFinder.WAIT_S + 20) * 1000L, found -> found, answer);
    }

    /** Two letters of the mobile network, or an empty text. No permission is needed, and the core only picks a list by it. */
    public static String country(Context context) {
        TelephonyManager phone = context.getSystemService(TelephonyManager.class);
        String code = phone == null ? "" : phone.getNetworkCountryIso();
        return code != null && code.matches("[a-zA-Z]{2}") ? code.toUpperCase(Locale.ROOT) : "";
    }

    /**
     * The country for the order of lists, in small letters. Without a mobile network the clock of the phone tells it. After
     * a journey it may be wrong, so nothing else depends on it.
     */
    public static String region(Context context) {
        String code = country(context);
        if (code.isEmpty()) {
            try { code = android.icu.util.TimeZone.getRegion(java.util.TimeZone.getDefault().getID()); }
            catch (IllegalArgumentException unknown) { return ""; }
        }
        return code.matches("[A-Z]{2}") ? code.toLowerCase(Locale.ROOT) : "";
    }

    /** The network wants a sign-in on a page of its own first, as in hotels and trains. Android has found that out. */
    public static boolean portal(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)
            && !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }

    /** What the phone uses now: mobile, wifi or other. Null without a network, "vpn" when a VPN of another app is on. */
    public static String link(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
        if (caps == null || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return null;
        if (caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return "vpn";
        return TunnelService.cellular(caps) ? "mobile" : caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ? "wifi" : "other";
    }

    /**
     * Downloads through the core, which goes around a block by itself and then tries the given keys. The app
     * is outside its own VPN, so its ordinary connections would stop at the same block. Blocks the thread.
     */
    public static final class Download implements Updates.Source, PublicLists.Network {
        private final Context context;
        private final OpenNodes keys;
        private final LongConsumer progress;
        private final long limitMs;
        private volatile Look running;
        private volatile boolean cancelled;
        private OpenNodes.Node carrier;
        private boolean only, every, automatic, requireSession;

        /** Manual updates do not wait for Wi-Fi. */
        public Download automatic() { automatic = true; return this; }

        public void sessionOnly() { requireSession = true; }
        private Map<String, Map<String, String>> validators;
        private MetaListener meta;

        /** `progress` receives the bytes so far on the main thread, or is null. */
        public Download(Context context, OpenNodes keys, long limitMs, LongConsumer progress) {
            this.context = context.getApplicationContext();
            this.keys = keys;
            this.limitMs = limitMs;
            this.progress = progress;
            requireSession = TunnelService.openSession() && protectedRoute();
        }

        private boolean protectedRoute() {
            return protectedRoute(context, keys) || automatic && avoidDirect(context);
        }

        private static boolean protectedRoute(Context context, OpenNodes keys) {
            return keys.hide || keys.tor() || Pairs.chosen(keys) || Shield.doubled(context) || TunnelService.health.pair
                || TunnelService.openSession() && TunnelService.protectsSession(context);
        }

        /** Background workers may have an empty or outdated list from before the last choice. */
        public static boolean avoidDirect(Context context) {
            try { return protectedRoute(context, OpenStore.load(context).state); }
            catch (Exception unreadable) { return true; }
        }

        /**
         * The server that carries the session now. It is asked first, so the other side sees its address and not the one of
         * this phone. `alone`: when it fails, nothing else is tried, for a person whose address must stay hidden.
         */
        public Download through(OpenNodes.Node server, boolean alone) {
            carrier = server;
            only = alone || server != null && Pairs.pair(server);
            return this;
        }

        /** All lists are wanted, so the first one does not end the wait for the others. */
        public Download every() {
            every = true;
            return this;
        }

        /** Optional HTTP validators (If-None-Match / If-Modified-Since) and 304 metadata callback. */
        public Download withValidators(Map<String, Map<String, String>> validators, MetaListener meta) {
            this.validators = validators;
            this.meta = meta;
            return this;
        }

        public void cancel() {
            cancelled = true;
            Look look = running;
            if (look != null) look.cancel();
        }

        /** The core may have moved to a reserve pair since the download was scheduled. Never retry outside it. */
        private void protect() throws IOException {
            if (automatic && org.proxyworkbench.vpn.PhoneOptions.defer(context)) throw new IOException();
            // Only a manual request can confirm showing the address before a tunnel exists.
            if ((automatic || TunnelService.openSession()) && protectedRoute()) requireSession = true;
            if (requireSession && !TunnelService.openSession()) throw new IOException();
            if (requireSession) {
                String key = TunnelService.lastKey();
                if (TunnelService.health.state != Health.State.CONNECTED) throw new IOException();
                if (keys.tor() && !Tor.on(context)) throw new IOException();
                carrier = null;
                for (OpenNodes.Node candidate : keys.used()) if (candidate.key.equals(key)) carrier = candidate;
                if (carrier == null || Shield.doubled(context) && !Pairs.pair(carrier)) throw new IOException();
                if (Shield.doubled(context) && Pairs.warp(carrier) != Shield.sealed(context)) throw new IOException();
                only = true;
            }
            if (carrier != null && keys.strangers.contains(carrier.key) && !AutoRun.strangers(context)) throw new IOException();
        }

        private Map<String, Object> fetch(String address, long limit, boolean follow, OutputStream target) throws IOException {
            protect();
            Look look = new Look(context, "fetch");
            look.automaticDownload = automatic;
            Map<String, Object> task = new LinkedHashMap<>();
            task.put("URL", address);
            task.put("Limit", limit);
            task.put("Follow", follow);
            look.request.put("Fetch", task);
            List<OpenNodes.Node> nodes = new ArrayList<>();
            if (carrier != null) {
                look.onlyThroughServer = only;
                task.put("Through", true);
                if (only) task.put("Only", true);
                nodes.add(carrier);
            } else for (OpenNodes.Node node : keys.nodes) if (!Pairs.pair(node) && !keys.strangers.contains(node.key) && Shield.direct(context, node)) nodes.add(node);
            look.servers(keys, nodes);
            look.target = target;
            look.progress = progress;
            running = look;
            if (cancelled) throw new IOException();
            // no_network and vpn_is_on keep their codes: another address would not help, and the person can do something.
            try { return look.ask(limitMs); }
            finally { running = null; }
        }

        @Override public String redirect(String address) throws IOException {
            Object location = fetch(address, 1 << 20, false, null).get("location");
            return location instanceof String && !((String) location).isEmpty() ? (String) location : null;
        }

        @Override public void download(String address, long limit, OutputStream target) throws IOException {
            Map<String, Object> result = fetch(address, limit, true, target);
            if ("too_large".equals(result.get("code"))) throw new OpenNodes.Failure("too_large");
            if (!"".equals(result.get("code"))) throw new IOException();
            if (!Long.valueOf(200).equals(result.get("status"))) throw new OpenNodes.Failure("subscription_refused");
        }

        /** The server of a stranger that carries the traffic now may bring lists of others, but nothing of the person. */
        @Override public void gather(List<List<String>> lists, int limit, BiPredicate<Integer, byte[]> taken) throws IOException {
            if (!AutoRun.strangers(context)) throw new IOException();
            protect();
            Look look = new Look(context, "lists");
            look.automaticDownload = automatic;
            look.onlyThroughServer = only;
            Map<String, Object> task = new LinkedHashMap<>();
            task.put("Lists", new ArrayList<Object>(lists));
            task.put("Limit", (long) limit);
            task.put("Wait", Math.max(1, limitMs / 1000 - 1)); // what has come by then is still told
            task.put("Only", only);
            if (validators != null && !validators.isEmpty()) task.put("Validators", new LinkedHashMap<String, Object>(validators));
            look.request.put("Lists", task);
            List<OpenNodes.Node> nodes = new ArrayList<>();
            if (carrier != null) nodes.add(carrier);
            else {
                // Where only Tor passes the lists come through it. WARP cannot help here: it knows one connection for this phone.
                if (keys.tor() && TunnelService.openSession()) nodes.add(keys.service);
                for (OpenNodes.Node node : keys.nodes) if (!Pairs.pair(node) && Shield.direct(context, node) && (!keys.strangers.contains(node.key) ||
                        node.key.equals(keys.picked) && node.key.equals(TunnelService.lastKey()) && TunnelService.health.state == Health.State.CONNECTED))
                    nodes.add(node);
            }
            look.servers(keys, nodes);
            look.taken = taken;
            look.meta = meta;
            look.every = every;
            running = look;
            if (cancelled) throw new IOException();
            try { look.ask(limitMs); }
            finally { running = null; }
        }

        /** One step of the way through WARP. `helpers` may carry a request when the direct way to the service is closed. */
        public Map<String, Object> warp(Map<String, Object> task, OpenNodes helpers, Tried tried) throws IOException {
            Look look = new Look(context, "warp");
            look.request.put("Warp", task);
            boolean throughOnly = Boolean.TRUE.equals(task.get("ThroughOnly"));
            List<OpenNodes.Node> nodes = new ArrayList<>();
            if (throughOnly) {
                for (OpenNodes.Node node : helpers.nodes) {
                    if (nodes.size() >= 24) break;
                    if (!helpers.strangers.contains(node.key)) nodes.add(Pairs.pair(node) ? Pairs.halves(node).get(0) : node);
                }
                if (AutoRun.strangers(context)) {
                    for (OpenNodes.Node node : helpers.nodes) {
                        if (nodes.size() >= 24) break;
                        // After the sealed protection only a pair may be there. Its first server helps.
                        if (helpers.strangers.contains(node.key) && !Safety.bad(context, node)) nodes.add(Pairs.pair(node) ? Pairs.halves(node).get(0) : node);
                    }
                }
            } else {
                for (OpenNodes.Node node : helpers.nodes) if (!helpers.strangers.contains(node.key) || node.key.equals(helpers.picked) && node.key.equals(TunnelService.lastKey())) nodes.add(node);
            }
            look.servers(helpers, nodes);
            look.tried = tried;
            running = look;
            if (cancelled) throw new IOException();
            try { return look.ask(limitMs); }
            finally { running = null; }
        }

        /** IPv4 addresses of names, from the encrypted resolvers first. Without an answer the name is missing. */
        public Map<String, String> addresses(java.util.Collection<String> names) {
            if (requireSession || protectedRoute() || automatic && org.proxyworkbench.vpn.PhoneOptions.defer(context))
                return java.util.Collections.emptyMap();
            Look look = new Look(context, "names");
            if (automatic) look.automaticDownload = true;
            look.request.put("Names", new ArrayList<Object>(names));
            Map<String, String> result = new LinkedHashMap<>();
            running = look;
            try {
                if (!cancelled && !names.isEmpty())
                    for (Map.Entry<String, Object> row : look.ask(45_000).entrySet()) result.put(row.getKey(), (String) row.getValue());
            } catch (IOException | RuntimeException unavailable) { /* the names stay */ }
            finally { running = null; }
            return result;
        }
    }

    // ---- The exchange ----

    private <T> Look start(long limitMs, Reader<T> reader, Answer<T> answer) {
        new Thread(() -> {
            T result = null;
            String code = "failed";
            try { result = reader.read(ask(limitMs)); }
            catch (OpenNodes.Failure failure) { code = failure.code; }
            catch (IOException | RuntimeException | OutOfMemoryError broken) { /* No text of an exception reaches the log. */ }
            T found = result;
            String problem = code;
            main.post(() -> {
                if (cancelled) return;
                if (found != null) answer.done(found);
                else answer.failed(problem);
            });
        }, "look").start();
        return this;
    }

    private boolean expired() { return cancelled || SystemClock.elapsedRealtime() >= deadline; }

    // The core can still be trying other mirrors when the person turns protection on.
    private boolean directBlocked() {
        return automaticDownload && !onlyThroughServer && Download.avoidDirect(context);
    }

    private Map<String, Object> ask(long limitMs) throws IOException {
        // Check just before starting the process. Losing permission must not turn a request through a server into a direct one.
        if (selected != null) Proof.carriers(request, source, selected,
            node -> AutoRun.strangers(context) && !Safety.bad(context, node) && !AutoRun.asks(context, source));
        deadline = SystemClock.elapsedRealtime() + limitMs;
        String link = link(context);
        if (link == null || link.equals("vpn")) throw new OpenNodes.Failure(link == null ? "no_network" : "vpn_is_on");
        network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) throw new OpenNodes.Failure("no_network");
        if (automaticDownload && org.proxyworkbench.vpn.PhoneOptions.defer(context)) throw new IOException();
        List<Object> resolvers = new ArrayList<>();
        LinkProperties properties = networks.getLinkProperties(network);
        if (properties != null) for (InetAddress server : properties.getDnsServers())
            if (!server.isLinkLocalAddress() && !server.isLoopbackAddress() && !server.isAnyLocalAddress()) resolvers.add(server.getHostAddress());
        request.put("Resolvers", resolvers);
        request.put("Apart", Shield.doubled(context)); // a pair asks at Cloudflare and Google, so this phone asks others
        try (LocalSocket channel = core.launch()) {
            channel.getOutputStream().write(frame((byte) 5, request));
            DataInputStream input = new DataInputStream(channel.getInputStream());
            long received = 0;
            int at = 0;
            ByteBuffer list = null;
            while (!expired()) {
                channel.setSoTimeout((int) Math.max(1, Math.min(Integer.MAX_VALUE, deadline - SystemClock.elapsedRealtime())));
                int tag = input.read();
                if (tag == 'B') {
                    CoreProcess.bind(channel, networks, network, false,
                        () -> expired() || automaticDownload && org.proxyworkbench.vpn.PhoneOptions.defer(context) || directBlocked());
                    continue;
                }
                if (tag != 'D' && tag != 'F' && tag != 'L' && tag != 'P' && tag != 'R') break;
                int size = input.readInt();
                if (size < 0 || size > MAX_ANSWER) break;
                byte[] body = new byte[size];
                input.readFully(body);
                if (tag == 'R') return Json.read(new String(body, StandardCharsets.UTF_8));
                if (tag == 'P') {
                    Map<String, Object> told = Json.read(new String(body, StandardCharsets.UTF_8));
                    if (news != null) main.post(() -> { if (!cancelled) news.accept(told); });
                    else if (tried != null) {
                        int done = (int) Json.number(told, "done"), total = (int) Json.number(told, "total");
                        main.post(() -> { if (!cancelled) tried.at(done, total); });
                    }
                } else if (tag == 'D') {
                    if (directBlocked()) throw new IOException();
                    resolve(channel, Json.read(new String(body, StandardCharsets.UTF_8)));
                } else if (tag == 'L') {
                    Map<String, Object> head = Json.read(new String(body, StandardCharsets.UTF_8));
                    at = (int) Json.number(head, "at");
                    long listSize = Json.number(head, "size");
                    boolean notModified = Boolean.TRUE.equals(head.get("not_modified"));
                    if (meta != null) {
                        String etag = head.get("etag") instanceof String ? (String) head.get("etag") : "";
                        String modified = head.get("modified") instanceof String ? (String) head.get("modified") : "";
                        meta.onMeta(at, (int) Json.number(head, "from"), etag, modified, notModified);
                    }
                    if (notModified || listSize == 0) {
                        list = null;
                        if (notModified && !every) deadline = Math.min(deadline, SystemClock.elapsedRealtime() + REST_MS);
                        continue;
                    }
                    list = ByteBuffer.allocate((int) Math.min(8 << 20, listSize));
                } else if (taken != null) {
                    if (list == null || list.remaining() < size) break;
                    if (list.put(body).hasRemaining()) continue;
                    if (cancelled || !taken.test(at, list.array())) return new LinkedHashMap<>();
                    list = null;
                    if (!every) deadline = Math.min(deadline, SystemClock.elapsedRealtime() + REST_MS);
                } else if (target != null) {
                    target.write(body);
                    long total = received += size;
                    if (progress != null) main.post(() -> { if (!cancelled) progress.accept(total); });
                }
            }
        } catch (IOException ended) {
            if (taken != null && !cancelled) return new LinkedHashMap<>(); // the lists that have come are enough
            // Lost in the middle of a search for proxies. A download goes on at its next address instead.
            if (news != null && !cancelled && !CoreSession.current(networks, network, false)) throw new OpenNodes.Failure("network_changed");
            throw ended;
        } catch (OutOfMemoryError full) {
            // Old phones give an app little memory. A list that does not fit counts as one that has not come, and the app goes on.
            if (taken != null && !cancelled) return new LinkedHashMap<>();
            throw new IOException();
        } catch (Exception unavailable) {
            throw new IOException();
        } finally {
            questions.cancel();
            core.end();
        }
        if (!CoreSession.current(networks, network, false)) throw new OpenNodes.Failure("network_changed");
        if (taken != null && !cancelled) return new LinkedHashMap<>();
        throw new IOException();
    }

    private static byte[] frame(byte tag, Map<String, Object> value) {
        byte[] body = Json.text(value).getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(5 + body.length).put(tag).putInt(body.length).put(body).array();
    }

    /** Android answers as it answers any app: with the resolver of this network and Private DNS. */
    private void resolve(LocalSocket channel, Map<String, Object> question) {
        long id = Json.number(question, "id");
        if (Build.VERSION.SDK_INT < 29) {
            ask(channel, id, Json.string(question, "name"));
            return;
        }
        DnsResolver.getInstance().query(network, Json.string(question, "name"), DnsResolver.FLAG_EMPTY, Runnable::run, questions,
            new DnsResolver.Callback<List<InetAddress>>() {
                @Override public void onAnswer(List<InetAddress> found, int code) {
                    List<Object> addresses = new ArrayList<>();
                    for (InetAddress address : found) addresses.add(address.getHostAddress().replaceFirst("%.*$", ""));
                    reply(channel, id, code == 3 ? "not_found" : code != 0 ? "dns_error" : addresses.isEmpty() ? "no_data" : "ok", addresses);
                }
                @Override public void onError(DnsResolver.DnsException error) { reply(channel, id, "dns_error", new ArrayList<>()); }
            });
    }

    // A question of Android 8 and 9 holds a thread until its answer, and a search asks many at once.
    private static final ThreadPoolExecutor NAMES = new ThreadPoolExecutor(6, 6, 10, TimeUnit.SECONDS, new LinkedBlockingQueue<>(),
        work -> new Thread(work, "look-names"));
    static { NAMES.allowCoreThreadTimeOut(true); }

    /** The same resolver without DnsResolver, which began with Android 10. It does not say why a name has no address. */
    private void ask(LocalSocket channel, long id, String name) {
        Network asked = network;
        NAMES.execute(() -> {
            if (cancelled || questions.isCanceled()) return;
            List<Object> addresses = new ArrayList<>();
            try { for (InetAddress address : asked.getAllByName(name)) addresses.add(address.getHostAddress().replaceFirst("%.*$", "")); }
            catch (IOException | RuntimeException unknown) { /* also a name of a wrong form */ }
            reply(channel, id, addresses.isEmpty() ? "dns_error" : "ok", addresses);
        });
    }

    private void reply(LocalSocket channel, long id, String outcome, List<Object> addresses) {
        Map<String, Object> answer = new LinkedHashMap<>();
        answer.put("id", id);
        answer.put("outcome", outcome);
        answer.put("addresses", addresses);
        byte[] message = frame((byte) 'D', answer);
        try { synchronized (channel) { if (!cancelled) channel.getOutputStream().write(message); } }
        catch (IOException ended) { /* The core has its answer or is gone. */ }
    }
}
