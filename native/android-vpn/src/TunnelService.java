// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.VpnService;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.PatternMatcher;
import android.os.SystemClock;
import java.io.IOException;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class TunnelService extends VpnService {
    private static final String CHANNEL = "tunnel", LOST = "lost";
    static final String CONNECT = "vpn.connect";
    static final String STOP = "vpn.stop";
    private static final String IDLE = "note_off";
    // Inside the core's own range. Every DNS request to it is answered by the core.
    private static final String CORE_DNS = "198.18.0.2";
    static final long OPEN_RETRY_MS = 60_000L, OPEN_RESTART_MS = 3_000L;
    // A person who leaves home sees Wi-Fi go and mobile data come within seconds.
    private static final long OPEN_SETTLE_MS = 1_000L, OPEN_RESUME_MS = 5_000L;
    // Read and published only on the main thread in this app process.
    static Runnable changed;
    static int active = -1;
    private static String[] notes = {IDLE}; // names of texts about the private pool and about the end of a session
    /** What the screen may say about an open session. Read on main, after `changed` ran. */
    static Health health = Health.OFF;
    private static String lastKey; // of the node that worked last, never written to a file
    static boolean usesBackup, usesCellularOnly;
    // MainActivity and the service share one main looper. Never send a
    // switch as a start intent that could outlive or recreate its session.
    private static Connection live;
    /** The state in words of the present language. */
    static String status() {
        if (active >= 0 && openSession()) return health.line();
        String[] words = new String[notes.length];
        for (int i = 0; i < words.length; i++) words[i] = Lang.t(notes[i]);
        String text = Lang.join(words);
        if (live != null && live.request.split) text = Lang.t("note_only_apps", live.request.count()) + " · " + text;
        return active < 0 ? text : Lang.t("note_server", active + 1) + " · " + text;
    }
    /** What the private pool does now, or null without a session. */
    static Recovery.Phase phase() { return live == null ? null : live.phase(); }
    /** The last session ended by itself, and status() says why. */
    static boolean broke() { return active < 0 && !starting() && !notes[0].equals(IDLE); }

    /** New keys or rules for a running open session. */
    static void update(OpenNodes nodes) {
        if (live != null && live.request.open) live.update(nodes);
    }

    static Recovery<?> controls(Vault reviewed) {
        return live != null && live.account != null && reviewed != null && MessageDigest.isEqual(
            live.account.identity(), reviewed.identity()) ? live : null;
    }
    /** An open session occupies the service, but none of the controls of the private pool. */
    static boolean openSession() {
        return live != null && live.request.open || queued != null && queued.open;
    }
    // Cover the gap between the permission result and onStartCommand, including recreation.
    private static VpnRequest queued;
    static String appDetails() {
        if (live != null && live.request.open && live.request.count() > 0)
            return "\n" + Lang.t("pool_apps_outside") + "\n" + live.request.names();
        return live != null && live.request.split
            ? "\n" + Lang.t("pool_apps_inside") + "\n" + live.request.names() : "";
    }
    static boolean starting() { return queued != null; }

    /** The person looks at the screen, so check the connection now instead of at the next interval. */
    static void look() {
        if (live == null || live.nodes == null) return;
        if (live.phase() == Recovery.Phase.FAILED) live.renew(); // no core runs until the next attempt
        else if (live.session != null) live.session.look();
    }

    static void enqueue(Context context, VpnRequest request) {
        if (starting() || active >= 0) throw new IllegalStateException();
        Intent command = new Intent(context, TunnelService.class).setAction(CONNECT)
            .putExtra("ticket", request.ticket);
        if (context.startForegroundService(command) == null) throw new IllegalStateException();
        queued = request;
    }
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ParcelFileDescriptor tun;
    private Connection connection;
    private volatile boolean revoked;
    private boolean foreground;
    private String[] stopped = {IDLE};

    @Override public void onCreate() {
        super.onCreate();
        Locales.load(this);
    }

    private void publish(int index, String... words) {
        active = index;
        notes = words;
        if (changed != null) changed.run();
    }

    private PendingIntent screen() {
        return PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    /**
     * The VPN has ended without the person, and from now on traffic goes out directly. The permanent
     * notification is gone too, so without this one nobody would learn about it.
     */
    private void warn() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(LOST, Lang.t("health_stopped"), NotificationManager.IMPORTANCE_HIGH));
        String message = Lang.join(status(), Lang.t("health_stopped_more"));
        manager.notify(2, new Notification.Builder(this, LOST).setSmallIcon(android.R.drawable.stat_sys_warning).setAutoCancel(true)
            .setContentTitle(Lang.t("health_stopped")).setContentText(message).setStyle(new Notification.BigTextStyle().bigText(message))
            .setContentIntent(screen()).build());
    }

    private Notification notification(String message) {
        PendingIntent stop = PendingIntent.getService(this, 0,
            new Intent(this, TunnelService.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_lock_lock)
            .setOngoing(true).setOnlyAlertOnce(true).setContentTitle("Workbench VPN")
            .setContentText(message).setStyle(new Notification.BigTextStyle().bigText(message))
            .setContentIntent(screen())
            .addAction(new Notification.Action.Builder(null, Lang.t("disconnect"), stop).build()).build();
    }

    private void enterForeground(String message) {
        if (foreground) return;
        getSystemService(NotificationManager.class).createNotificationChannel(
            new NotificationChannel(CHANNEL, "VPN", NotificationManager.IMPORTANCE_LOW));
        startForeground(1, notification(message));
        foreground = true;
    }

    private void stopCancelledStart() {
        // A revoked VPN may no longer be allowed to enter the foreground.
        try { enterForeground(Lang.t(stopped[0])); }
        catch (IllegalStateException | SecurityException denied) { /* Stop immediately. */ }
    }

    /**
     * Android has stopped this app while an open session ran, as phones with little memory often do, and
     * traffic goes out directly since then. Nobody has disconnected, so the saved choice starts again.
     * A VPN of another app that is on by now stays: prepare() would take its place.
     */
    private VpnRequest again() {
        if (connection != null || starting() || "vpn".equals(Look.link(this))) return null;
        try {
            OpenStore saved = OpenStore.load(this);
            VpnRequest request = VpnRequest.open(saved.identity(), saved.state.outside, getPackageName(), android.os.Process.myUid(),
                new AndroidApps(this), SystemClock.elapsedRealtime());
            request.confirmOpen(saved.identity());
            return request;
        } catch (Exception unreadable) {
            stopped = new String[]{"note_not_started", "note_check_keys"};
            return null;
        }
    }

    /** Only the open mode comes back by itself. The private pool needs a review for every start. */
    private int kept() { return connection != null && connection.request.open ? START_STICKY : START_NOT_STICKY; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        VpnRequest resumed = intent == null ? again() : null;
        if (resumed == null && (intent == null || !CONNECT.equals(intent.getAction()))) {
            boolean hadQueued = queued != null;
            queued = null;
            closeTunnel();
            if (hadQueued) stopCancelledStart();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (resumed == null && (queued == null || !queued.ticket.equals(intent.getStringExtra("ticket")))) {
            if (connection == null) {
                stopCancelledStart();
                stopSelf(startId);
            }
            return kept();
        }
        VpnRequest request = resumed != null ? resumed : queued;
        queued = null;
        if (connection != null || active >= 0) return kept();
        try {
            enterForeground(Lang.t("note_connecting"));
            if (revoked || prepare(this) != null) throw new IllegalStateException();
            OpenStore nodes = request.open ? OpenStore.load(this) : null;
            Vault account = request.open ? null : Vault.load(this);
            if (!request.open && account == null) throw new IllegalStateException();
            boolean useBackup = !request.open && request.backup && account.pool.nodes.size() > 1;
            // The core chooses among open nodes itself, so the service sees one entry.
            Pool.Selection selection = request.open ? new Pool.Selection(0, 1, false)
                : new Pool.Selection(request.index, account.pool.nodes.size(), useBackup);
            // The child shares our UID. A split list never includes it.
            Builder builder = new Builder().setSession("Workbench VPN")
                .setMtu(1280).addAddress("198.18.0.1", 30).addAddress("fdfe:dcba:9876::1", 126)
                .addRoute("0.0.0.0", 0).addRoute("::", 0)
                .addDnsServer(request.open ? CORE_DNS : account.dns);
            // Android calls every VPN metered, and then photos and updates wait for Wi-Fi that is there already.
            if (request.open) builder.setMetered(false);
            Connection next = new Connection(account, nodes == null ? null : nodes.state, selection, request);
            // Subscribe before the final check. Callbacks are delivered on main.
            try {
                next.watch();
                request.configure(request.open ? nodes.identity() : account.identity(), SystemClock.elapsedRealtime(), next.apps,
                    builder::addAllowedApplication, builder::addDisallowedApplication);
                tun = builder.establish();
                if (tun == null || revoked) throw new IllegalStateException();
                request.checkApps(next.apps);
            } catch (Exception error) {
                next.close();
                throw error;
            }
            live = connection = next;
            getSystemService(NotificationManager.class).cancel(2);
            usesBackup = useBackup;
            usesCellularOnly = next.cellularOnly;
            next.waiting();
            main.postDelayed(() -> { if (live == next && next.phase() == Recovery.Phase.WAITING) next.waiting(); }, Health.FIRST_MS);
        } catch (Exception ex) {
            stopped = new String[]{"note_not_started", request.open ? "note_check_keys" : request.split ? "note_check_apps" : "note_check_pool"};
            closeTunnel();
            stopSelf();
        }
        return kept();
    }

    private void closeTunnel() {
        if (live == connection) live = null;
        if (connection != null) connection.close();
        connection = null;
        if (tun != null) {
            try { tun.close(); } catch (IOException ignored) { }
            tun = null;
        }
    }

    @Override public void onRevoke() {
        revoked = true;
        main.post(() -> {
            if (worker.isShutdown()) return;
            queued = null;
            stopped = new String[]{"note_revoked"};
            closeTunnel();
            stopSelf();
        });
    }

    @Override public void onDestroy() {
        closeTunnel();
        worker.shutdownNow();
        stopForeground(STOP_FOREGROUND_REMOVE);
        usesBackup = usesCellularOnly = false;
        health = stopped[0].equals(IDLE) ? Health.OFF : Health.stopped(SystemClock.elapsedRealtime());
        publish(-1, stopped);
        if (changed == null && !stopped[0].equals(IDLE)) warn(); // on the screen the main page says it
        super.onDestroy();
    }

    static boolean usable(NetworkCapabilities caps) {
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED);
    }

    static boolean cellular(NetworkCapabilities caps) {
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) return false;
        // Reject mixed transports, including Wi-Fi. API 35 has no public transport array.
        for (int type = NetworkCapabilities.TRANSPORT_WIFI; type <= NetworkCapabilities.TRANSPORT_SATELLITE; type++)
            if (caps.hasTransport(type)) return false;
        return true;
    }

    private final class Connection extends Recovery<Network> {
        final Vault account;    // null in the open mode
        private OpenNodes nodes; // null for the private pool
        final VpnRequest request;
        private OpenNodes.Report report; // of the current attempt
        private boolean worked; // since the last wait
        final AndroidApps apps = new AndroidApps(TunnelService.this);
        private boolean watchingApps;
        private final BroadcastReceiver changedApp = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (live != Connection.this || intent.getData() == null
                        || !request.includes(intent.getData().getSchemeSpecificPart())) return;
                if (Intent.ACTION_PACKAGE_REMOVED.equals(intent.getAction())) invalidateApps();
                else appsCurrent();
            }
        };
        private CoreSession session;
        private final ConnectivityManager networks = getSystemService(ConnectivityManager.class);
        // A default notification is a wakeup, not an instruction to
        // bind the core to that network. Resolve the UID's actual default
        // outside the callback after Android's ordered events have run.
        private final Runnable reconcile = () -> {
            if (live != Connection.this || revoked) return;
            Network active;
            try { active = networks.getActiveNetwork(); }
            catch (RuntimeException unavailable) { active = null; }
            selectLink(active);
        };

        private void reconsider() {
            main.removeCallbacks(reconcile);
            main.post(reconcile);
        }

        private final ConnectivityManager.NetworkCallback defaults = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) { reconsider(); }
            @Override public void onLost(Network network) { reconsider(); }
            @Override public void onBlockedStatusChanged(Network network, boolean value) { reconsider(); }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) { reconsider(); }
        };

        private final ConnectivityManager.NetworkCallback links = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) { foundLink(network); reconsider(); }
            @Override public void onLost(Network network) { removedLink(network); reconsider(); }
            @Override public void onBlockedStatusChanged(Network network, boolean value) {
                blockLink(network, value);
                reconsider();
            }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                changedLink(network, usable(caps),
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED), cellularOnly && cellular(caps));
                reconsider();
            }
        };

        Connection(Vault account, OpenNodes nodes, Pool.Selection selection, VpnRequest request) {
            super(selection, request.cellularOnly);
            this.account = account;
            this.nodes = nodes;
            this.request = request;
        }

        void watch() {
            if (request.split) {
                IntentFilter filter = new IntentFilter(Intent.ACTION_PACKAGE_REMOVED);
                filter.addAction(Intent.ACTION_PACKAGE_REPLACED);
                filter.addAction(Intent.ACTION_PACKAGE_CHANGED);
                filter.addDataScheme("package");
                for (String name : request.packageNames())
                    filter.addDataSchemeSpecificPart(name, PatternMatcher.PATTERN_LITERAL);
                registerReceiver(changedApp, filter);
                watchingApps = true;
            }
            NetworkRequest physical = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build();
            networks.registerNetworkCallback(physical, links, main);
            networks.registerDefaultNetworkCallback(defaults, main);
        }

        @Override void checkApps() throws Exception { request.checkApps(apps); }

        void close() {
            stop();
            if (watchingApps) {
                watchingApps = false;
                try { unregisterReceiver(changedApp); }
                catch (RuntimeException ignored) { }
            }
            main.removeCallbacks(reconcile);
            try { networks.unregisterNetworkCallback(links); }
            catch (RuntimeException ignored) { }
            try { networks.unregisterNetworkCallback(defaults); }
            catch (RuntimeException ignored) { }
        }

        @Override long now() { return SystemClock.elapsedRealtime(); }
        @Override void schedule(Runnable task, long delay) {
            // Another node or network may work at any moment, so the open mode does not wait 15 minutes.
            if (nodes != null && delay == RETRY_MS) delay = worked ? OPEN_RESTART_MS : OPEN_RETRY_MS;
            worked = false;
            main.postDelayed(task, delay);
        }
        @Override void remove(Runnable task) { main.removeCallbacks(task); }
        @Override long settleMs() { return nodes == null ? super.settleMs() : OPEN_SETTLE_MS; }
        @Override boolean revalidated() {
            if (nodes == null || session == null || phase() != Phase.WORKS) return false;
            session.look();
            return true;
        }
        @Override long resumeLimitMs() { return nodes == null ? super.resumeLimitMs() : OPEN_RESUME_MS; }

        @Override void status(int index, String... words) {
            if (nodes != null) {
                worked |= phase() == Phase.WORKS;
                health = Health.of(nodes, phase(), report, health, now());
                if (health.state == Health.State.CONNECTED) lastKey = nodes.nodes.get(report.now).key;
            }
            publish(index, words);
            getSystemService(NotificationManager.class).notify(1, notification(TunnelService.status()));
        }

        void update(OpenNodes next) {
            nodes = next;
            worked = false;
            health = Health.OFF; // the next words are about the new choice, not about a lost connection
            renew();
        }

        private void reported(OpenNodes.Report fresh) {
            report = fresh;
            if (live == this && phase() == Phase.WORKS) status(0, "note_dns_works");
        }

        @Override void cancelWorker() {
            if (session != null) session.cancel();
            session = null;
        }

        @Override boolean current(Network network) {
            try {
                return !revoked && live == this && CoreSession.current(networks, network, cellularOnly);
            } catch (RuntimeException unavailable) {
                return false;
            }
        }

        @Override void probe(Pool.Selection choice, Network network) {
            if (revoked) return;
            report = null; // it described another network or another choice
            // One executor. CoreSession kills and waits for the previous
            // child before the next child can receive this same TUN.
            session = nodes != null
                ? new CoreSession(TunnelService.this, nodes, tun.getFileDescriptor(), network, Long.MAX_VALUE,
                    this::reported, () -> checked(choice), result -> failed(choice, result == Pool.Check.FAILED)).prefer(lastKey)
                : new CoreSession(TunnelService.this, account, choice.index, tun.getFileDescriptor(),
                    network, cellularOnly, () -> checked(choice), result -> failed(choice, result == Pool.Check.FAILED));
            status(choice.index, "note_checking_dns", "note_blocked");
            worker.execute(session);
        }
    }
}
