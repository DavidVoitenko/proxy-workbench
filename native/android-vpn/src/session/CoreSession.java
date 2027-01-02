// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.app.ActivityManager;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.LocalSocket;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.DataInputStream;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import org.json.JSONObject;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Checkup;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AwayStore;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Task;
import org.proxyworkbench.vpn.search.TaskStore;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Where;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.servers.Vault;

/** One same-UID core process. A null descriptor requests exactly one check without a TUN. */
public final class CoreSession implements Runnable {
    private static final long BEAT_MS = 16 * 60_000L; // a working core sends '+' at least every 15 minutes
    private final ConnectivityManager networks;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Pool.Node node;
    private final String dns;
    private final OpenNodes open; // the open mode replaces the single node
    private final Consumer<OpenNodes.Report> reported;
    private final FileDescriptor descriptor;
    private final Network network;
    private final boolean cellularOnly;
    private final Runnable ready;
    private final Consumer<Pool.Check> finished;
    private final long checkDeadline, silenceMs;
    private final Context context;
    private final CoreProcess core;
    private String prefer; // key of the node that worked last
    private boolean silentDns, whole;
    private Pairs.Quest quest; // a check that looks for two servers in a row
    private static final long SLOW_MS = 10 * 60_000L;
    private static volatile Network slow; // where a check has needed more time for every answer
    private static volatile long slowAt;
    private final Map<String, Object> wanted = new java.util.LinkedHashMap<>(); // more of a check, see needs() and places()
    private volatile boolean cancelled;
    private OutputStream control; // set while a tunnel works, guarded by this
    private volatile Consumer<String> examined; // gets the answers of the page that checks the connection
    private volatile Consumer<String> besideListener; // gets local-network sharing events ('L')

    public CoreSession(Context context, Vault account, int index, FileDescriptor descriptor, Network network,
                boolean cellularOnly, Runnable ready, Consumer<Pool.Check> finished) {
        this(context, account.pool.nodes.get(index), account.dns, null, null, descriptor, network, cellularOnly,
            ready, finished, Long.MAX_VALUE);
        if (descriptor == null) throw new IllegalArgumentException();
    }

    public CoreSession(Context context, Vault account, int index, Network network, boolean cellularOnly,
                long deadline, Consumer<Pool.Check> finished) {
        this(context, account.pool.nodes.get(index), account.dns, null, null, null, network, cellularOnly,
            null, finished, deadline);
    }

    /** The open mode. Reports arrive on main before the result and while the tunnel works. */
    public CoreSession(Context context, OpenNodes open, FileDescriptor descriptor, Network network, long deadline,
                Consumer<OpenNodes.Report> reported, Runnable ready, Consumer<Pool.Check> finished) {
        this(context, null, null, open, reported, descriptor, network, false, ready, finished, deadline);
    }

    private CoreSession(Context context, Pool.Node node, String dns, OpenNodes open, Consumer<OpenNodes.Report> reported,
                        FileDescriptor descriptor, Network network, boolean cellularOnly, Runnable ready,
                        Consumer<Pool.Check> finished, long deadline) {
        checkDeadline = deadline;
        // The core reports every step of a start. In a silent network one test site takes every form in turn.
        silenceMs = open != null && descriptor == null ? 45_000 : 30_000;
        this.context = context.getApplicationContext();
        core = new CoreProcess(context);
        networks = context.getSystemService(ConnectivityManager.class);
        this.node = node;
        this.dns = dns;
        this.open = open;
        this.reported = reported;
        this.descriptor = descriptor;
        this.network = network;
        this.cellularOnly = cellularOnly;
        this.ready = ready;
        this.finished = finished;
    }

    /** What the last session learned: the node that worked, and that this network closes the encrypted resolvers. */
    public CoreSession remember(String key, boolean silent) {
        prefer = key;
        silentDns = silent;
        return this;
    }

    /** A check names only those servers as passed with which these services work, see Services.question(). */
    public CoreSession needs(Map<String, Object> question) {
        wanted.putAll(question);
        return this;
    }

    /** A check that also finds servers whose connections stop after the first kilobytes. */
    public CoreSession whole() {
        whole = true;
        return this;
    }

    /** The same for two servers in a row, whose list is that of the check. */
    public CoreSession pairs(Pairs.Quest search) {
        quest = search;
        return this;
    }

    /** A check that also asks through every server that answers which country sites see there. */
    public CoreSession places() {
        wanted.put("Places", true);
        return this;
    }

    public void cancel() {
        cancelled = true;
        examined = null;
        besideListener = null;
        main.removeCallbacksAndMessages(null);
        core.kill();
    }

    /** Asks the core to make a request now. The answer is a report. */
    public synchronized void look() {
        try { if (control != null && !cancelled) control.write('C'); }
        catch (IOException ended) { core.kill(); } // a core we can no longer control must not carry traffic
    }

    /** Tells the running core whether the screen is awake ('Z') or off ('z'). */
    public synchronized void screen(boolean awake) {
        try { if (control != null && !cancelled) control.write(awake ? 'Z' : 'z'); }
        catch (IOException ended) { core.kill(); }
    }

    /** Asks the running core to release unused heap pages ('M') under memory pressure. */
    public synchronized void trimMemory() {
        try { if (control != null && !cancelled) control.write('M'); }
        catch (IOException ended) { core.kill(); }
    }

    /** True on low-RAM phones, weak CPU counts, or metered mobile data. */
    public static boolean light(Context context) {
        ActivityManager am = context.getSystemService(ActivityManager.class);
        return (am != null && am.isLowRamDevice())
            || Runtime.getRuntime().availableProcessors() <= 4
            || ReserveKeeper.metered(context);
    }

    /** Opens connections without encryption through a server of strangers until this session ends, or closes them again. */
    public synchronized void plain(boolean opened) {
        try { if (control != null && !cancelled) control.write(opened ? 'P' : 'p'); }
        catch (IOException ended) { core.kill(); } // especially when permission has just been withdrawn
    }

    /** Asks about the present connection, engine/speed.go and clean.go. Answers come on main. False when nothing works. */
    public synchronized boolean examine(int id, String kind, Consumer<String> answer) {
        if (control == null || cancelled) return false;
        byte[] body = ("{\"ID\":" + id + ",\"Kind\":\"" + kind + "\"}").getBytes(StandardCharsets.UTF_8);
        byte[] whole = java.nio.ByteBuffer.allocate(5 + body.length).put((byte) 'Q').putInt(body.length).put(body).array();
        examined = answer;
        try { control.write(whole); }
        catch (IOException ended) { control = null; core.kill(); }
        return control != null;
    }

    /** Sends a local-network sharing command, engine/beside.go. Events arrive on main. False when nothing works. */
    public synchronized boolean beside(String json, Consumer<String> events) {
        if (control == null || cancelled || json == null) return false;
        byte[] body = json.getBytes(StandardCharsets.UTF_8);
        byte[] whole = java.nio.ByteBuffer.allocate(5 + body.length).put((byte) 'L').putInt(body.length).put(body).array();
        if (events != null) besideListener = events;
        try { control.write(whole); }
        catch (IOException ended) { control = null; core.kill(); }
        return control != null;
    }

    private synchronized void control(OutputStream output) { control = output; }

    public static boolean eligible(NetworkCapabilities caps, boolean cellularOnly) {
        return TunnelService.usable(caps) && (!cellularOnly ||
            (caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) && TunnelService.cellular(caps)));
    }

    public static boolean current(ConnectivityManager networks, Network network, boolean cellularOnly) {
        return network != null && network.equals(networks.getActiveNetwork())
            && eligible(networks.getNetworkCapabilities(network), cellularOnly);
    }

    private boolean expired() {
        return cancelled || descriptor == null && SystemClock.elapsedRealtime() >= checkDeadline;
    }

    /** Time without a message that the core still has. Its clock stands still while the phone sleeps, and so does this one. */
    private long patience(long heard, long limitMs) {
        long left = heard + limitMs - SystemClock.uptimeMillis();
        return descriptor == null ? Math.min(left, checkDeadline - SystemClock.elapsedRealtime()) : left;
    }

    /** The core has no access to the system resolver. It asks these servers only after its encrypted ones fail. */
    private List<String> resolvers() {
        List<String> result = new ArrayList<>();
        LinkProperties link = networks.getLinkProperties(network);
        if (link != null) for (InetAddress server : link.getDnsServers())
            if (!server.isLinkLocalAddress() && !server.isLoopbackAddress() && !server.isAnyLocalAddress())
                result.add(server.getHostAddress());
        return result;
    }

    /** A session on such a line has to wait as long as the check that has found its server. */
    private boolean patient() { return network.equals(slow) && SystemClock.elapsedRealtime() - slowAt < SLOW_MS; }

    /** What only the phone knows: the place of tor, the first bytes that opened sites in this network the last time, or what the servers have to open. */
    private Map<String, Object> more() {
        Map<String, Object> base = new java.util.LinkedHashMap<>(open.tor() ? Tor.task(context) : wanted);
        if (AutoRun.strangers(context)) base.put("Seed", Known.seed(context));
        if (Safety.checkedOnly(context)) base.put("CheckedOnly", true);
        if (descriptor == null) return base;
        if (org.proxyworkbench.vpn.PhoneOptions.saving(context)) base.put("BlockAds", true);
        Task.Kind task = TaskStore.get(context);
        if (!task.wire().isEmpty()) {
            base.put("Task", task.wire());
            if (ReserveKeeper.metered(context)) base.put("TaskMetered", true);
        }
        if (Shield.sealed(context)) base.put("Sealed", true);
        List<String> spared = PassingStore.sites(context, open);
        if (!spared.isEmpty()) base.put("Spared", spared);
        int form = open.mode == OpenNodes.Mode.ALONE ? Where.learned(context, false, false).form : 0;
        if (form > 0) base.put("Form", (long) form);
        if (open.hide && !open.tor()) sure(base);
        if (light(context)) base.put("Light", true);
        return base;
    }

    /** Servers of the person that may be used in this network without a comparison. */
    private void sure(Map<String, Object> request) {
        List<Object> sure = new java.util.ArrayList<>();
        for (int i = 0; i < open.nodes.size(); i++) {
            OpenNodes.Node node = open.nodes.get(i);
            boolean own = quest != null ? quest.mine(i) : !open.strangers.contains(node.key) || Pairs.pair(node) && Pairs.ownLater(open, node);
            if (own && Where.trusts(context, node.key)) sure.add((long) i);
        }
        if (!sure.isEmpty()) request.put("Sure", sure);
    }

    /** A check that opens sites the person has named, for somebody who always hides: none of them may see the phone either. */
    public CoreSession hiding() {
        wanted.put("Hide", true);
        sure(wanted);
        return this;
    }

    private byte[] request() throws Exception {
        if (open != null) {
            if (descriptor != null && open.broken()) throw new IOException(); // without a core nothing leaves the phone
            boolean allowed = AutoRun.strangers(context);
            // In a quest the owner is recorded by position, separately from the list of candidates.
            if (quest != null && !allowed)
                for (int i = 0; i < open.nodes.size(); i++) if (!quest.mine(i)) throw new IOException();
            return Pairs.mark(open.request(descriptor == null, resolvers(), prefer, Look.country(context), silentDns, whole, patient(), allowed,
                descriptor == null ? java.util.Collections.emptySet() : AwayStore.refused(context, open), more()),
                quest, descriptor == null ? null : open, Shield.doubled(context));
        }
        return new JSONObject().put("Server", node.ip).put("Port", node.port)
            .put("SNI", node.sni).put("Password", node.password).put("DNS", dns)
            .put("CellularOnly", cellularOnly).toString().getBytes(StandardCharsets.UTF_8);
    }

    // The frame was written at once, so the rest of it is already on the way.
    private static String frame(LocalSocket channel) throws IOException {
        DataInputStream input = new DataInputStream(channel.getInputStream());
        byte[] body = new byte[input.readUnsignedShort()];
        input.readFully(body);
        return new String(body, StandardCharsets.UTF_8);
    }

    // The private DNS check runs under our excluded UID. It can beat Android installing the VPN for other apps.
    private void waitForRoutes() throws IOException, InterruptedException {
        long deadline = SystemClock.elapsedRealtime() + 5_000;
        while (!Boolean.TRUE.equals(Checkup.routes(context, true))) {
            if (cancelled || !core.alive()) throw new IOException();
            if (SystemClock.elapsedRealtime() >= deadline) {
                if (Boolean.FALSE.equals(Checkup.routes(context, false))) throw new IOException();
                return; // This Android does not tell. The check of DNS has passed, as it was enough before.
            }
            Thread.sleep(100);
        }
    }

    @Override public void run() {
        if (expired()) return;
        Pool.Check result = Pool.Check.ERROR;
        try (LocalSocket channel = core.launch()) {
            if (expired() || !current(networks, network, cellularOnly)) throw new IOException();
            if (open != null && AutoRun.strangers(context)) Known.contacted(context, Pairs.contacts(open, quest)); // the core begins in a moment
            OutputStream output = channel.getOutputStream();
            int kind = open == null ? 1 : 3;
            if (descriptor == null) {
                output.write(kind + 1);
            } else {
                channel.setFileDescriptorsForSend(new FileDescriptor[]{descriptor});
                output.write(kind);
                channel.setFileDescriptorsForSend(null);
            }
            boolean allowed = Safety.plain(), heeds = false;
            output.write(open == null ? request() : Safety.guarded(context, open, request(), descriptor == null));
            long heard = SystemClock.uptimeMillis(), limitMs = silenceMs;
            byte[] signal = new byte[1];
            while (!cancelled) {
                long remaining = patience(heard, limitMs);
                if (remaining <= 0) break;
                channel.setSoTimeout((int) remaining);
                if (channel.getInputStream().read(signal) != 1) break;
                int tag = signal[0];
                if (tag == 'B') {
                    if (descriptor != null && !cellularOnly) throw new IOException();
                    CoreProcess.bind(channel, networks, network, cellularOnly, this::expired);
                    continue;
                }
                if (tag == 'S' && open != null) {
                    OpenNodes.Report report = new OpenNodes.Report(frame(channel));
                    if (report.slow && !patient()) {
                        slowAt = SystemClock.elapsedRealtime();
                        slow = network;
                    }
                    main.post(() -> { if (!cancelled) reported.accept(report); });
                    heard = SystemClock.uptimeMillis(); // a long list keeps reporting while it is tested
                    continue;
                }
                if (tag == 'Q' && open != null) {
                    String answer = frame(channel);
                    main.post(() -> { if (!cancelled && examined != null) examined.accept(answer); });
                    continue;
                }
                if (tag == 'L' && open != null) {
                    String event = frame(channel);
                    main.post(() -> { if (!cancelled && besideListener != null) besideListener.accept(event); });
                    continue;
                }
                if (tag == '!') {
                    result = Pool.Check.FAILED;
                    break;
                }
                if (tag != '+') break;
                if (descriptor == null) {
                    result = Pool.Check.PASSED;
                    break;
                }
                if (!heeds && open == null) waitForRoutes();
                control(output); // private sessions also accept an immediate check on wake
                // The person may have closed connections without encryption again while the core was starting and heard nothing.
                if (open != null && !heeds && allowed != Safety.plain()) plain(!allowed);
                heeds = true;
                main.post(() -> { if (!cancelled && core.alive()) ready.run(); });
                heard = SystemClock.uptimeMillis();
                limitMs = BEAT_MS;
            }
        } catch (Exception ignored) {
            // No config, exceptions containing URIs, or native output in logcat.
        } finally {
            examined = null;
            besideListener = null;
            control(null);
            if (!core.end()) cancelled = true;
        }
        if (cancelled) return;
        Pool.Check outcome = result;
        main.post(() -> { if (!cancelled) finished.accept(outcome); });
    }
}
