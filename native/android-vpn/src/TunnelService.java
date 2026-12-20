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
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class TunnelService extends VpnService {
    private static final String CHANNEL = "tunnel";
    static final String CONNECT = "vpn.connect";
    static final String STOP = "vpn.stop";
    static final String IDLE = "VPN выключен";
    // Read and published only on the main thread in this app process.
    static Runnable changed;
    static String status = IDLE;
    static int active = -1;
    static boolean usesBackup, usesCellularOnly;
    // MainActivity and the service share one main looper. Never send a
    // switch as a start intent that could outlive or recreate its session.
    private static Connection live;
    static Recovery<?> controls(Vault reviewed) {
        return live != null && reviewed != null && java.security.MessageDigest.isEqual(
            live.account.identity(), reviewed.identity()) ? live : null;
    }
    // Cover the gap between the permission result and onStartCommand, including recreation.
    private static VpnRequest queued;
    static String appDetails() {
        return live != null && live.request.split
            ? "\nОстальной трафик идёт как обычно. Под VPN только эти приложения\n" + live.request.names() : "";
    }
    static boolean starting() { return queued != null; }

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
    private String stopped = IDLE;

    private void publish(int index, String message) {
        active = index;
        status = index < 0 ? message : "Сервер " + (index + 1) + " · " + message;
        if (changed != null) changed.run();
    }

    private Notification notification(String message) {
        PendingIntent open = PendingIntent.getActivity(this, 0,
            new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getService(this, 0,
            new Intent(this, TunnelService.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_lock_lock)
            .setOngoing(true).setOnlyAlertOnce(true).setContentTitle("Workbench VPN")
            .setContentText(message).setStyle(new Notification.BigTextStyle().bigText(message))
            .setContentIntent(open)
            .addAction(new Notification.Action.Builder(null, "Отключить", stop).build()).build();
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
        try { enterForeground(stopped); }
        catch (IllegalStateException | SecurityException denied) { /* Stop immediately. */ }
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || !CONNECT.equals(intent.getAction())) {
            boolean hadQueued = queued != null;
            queued = null;
            closeTunnel();
            if (hadQueued) stopCancelledStart();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (queued == null || !queued.ticket.equals(intent.getStringExtra("ticket"))) {
            if (connection == null) {
                stopCancelledStart();
                stopSelf(startId);
            }
            return START_NOT_STICKY;
        }
        VpnRequest request = queued;
        queued = null;
        if (connection != null || active >= 0) return START_NOT_STICKY;
        try {
            enterForeground("Подключение");
            if (revoked || prepare(this) != null) throw new IllegalStateException();
            Vault account = Vault.load(this);
            if (account == null) throw new IllegalStateException();
            boolean useBackup = request.backup && account.pool.nodes.size() > 1;
            Pool.Selection selection = new Pool.Selection(request.index, account.pool.nodes.size(), useBackup);
            // The child shares our UID. A split list never includes it.
            Builder builder = new Builder().setSession("Workbench VPN")
                .setMtu(1280).addAddress("198.18.0.1", 30).addAddress("fdfe:dcba:9876::1", 126)
                .addRoute("0.0.0.0", 0).addRoute("::", 0).addDnsServer(account.dns);
            Connection next = new Connection(account, selection, request);
            // Subscribe before the final check. Callbacks are delivered on main.
            try {
                next.watch();
                request.configure(account.identity(), SystemClock.elapsedRealtime(), next.apps,
                    builder::addAllowedApplication, builder::addDisallowedApplication);
                tun = builder.establish();
                if (tun == null || revoked) throw new IllegalStateException();
                request.checkApps(next.apps);
            } catch (Exception error) {
                next.close();
                throw error;
            }
            live = connection = next;
            usesBackup = useBackup;
            usesCellularOnly = next.cellularOnly;
            next.waiting();
        } catch (Exception ex) {
            stopped = request.split
                ? "VPN не запущен. Проверьте приложения, пул и разрешение. Трафик идёт как обычно"
                : "VPN не запущен. Проверьте разрешение и локальный пул";
            closeTunnel();
            stopSelf();
        }
        return START_NOT_STICKY;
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
            stopped = "Android отозвал разрешение VPN";
            closeTunnel();
            stopSelf();
        });
    }

    @Override public void onDestroy() {
        closeTunnel();
        worker.shutdownNow();
        stopForeground(STOP_FOREGROUND_REMOVE);
        usesBackup = usesCellularOnly = false;
        publish(-1, stopped);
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
        final Vault account;
        final VpnRequest request;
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

        Connection(Vault account, Pool.Selection selection, VpnRequest request) {
            super(selection, request.cellularOnly);
            this.account = account;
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
        @Override void schedule(Runnable task, long delay) { main.postDelayed(task, delay); }
        @Override void remove(Runnable task) { main.removeCallbacks(task); }

        @Override void status(int index, String message) {
            publish(index, request.split ? "Только выбранные приложения (" + request.count() + ") · " + message : message);
            getSystemService(NotificationManager.class).notify(1, notification(TunnelService.status));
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
            // One executor. CoreSession kills and waits for the previous
            // child before the next child can receive this same TUN.
            session = new CoreSession(TunnelService.this, account, choice.index, tun.getFileDescriptor(),
                network, cellularOnly, () -> checked(choice), result -> failed(choice, result == Pool.Check.FAILED));
            status(choice.index, "Проверка DNS через туннель. Трафик заблокирован");
            worker.execute(session);
        }
    }
}
