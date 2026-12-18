// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.VpnService;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;

import java.io.IOException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class TunnelService extends VpnService {
    private static final String CHANNEL = "tunnel";
    static final String CONNECT = "vpn.connect";
    static final String STOP = "vpn.stop";
    static final String INDEX = "server";
    static final String IDENTITY = "approvedPool";
    static final String BACKUP = "allowBackup";
    static final String CELLULAR_ONLY = "cellularOnly";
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
    private static String queued;
    static boolean starting() { return queued != null; }

    static void enqueue(Context context, Intent command) {
        if (starting() || active >= 0) throw new IllegalStateException();
        String ticket = java.util.UUID.randomUUID().toString();
        if (context.startForegroundService(command.putExtra("ticket", ticket)) == null)
            throw new IllegalStateException();
        queued = ticket;
    }
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ParcelFileDescriptor tun;
    private Connection connection;
    private volatile boolean revoked;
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

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || !CONNECT.equals(intent.getAction())) {
            queued = null;
            closeTunnel();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (queued == null || !queued.equals(intent.getStringExtra("ticket"))) {
            if (connection == null) stopSelf(startId);
            return START_NOT_STICKY;
        }
        queued = null;
        if (connection != null || active >= 0) return START_NOT_STICKY;
        try {
            if (revoked || prepare(this) != null) throw new IllegalStateException();
            getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "VPN", NotificationManager.IMPORTANCE_LOW));
            startForeground(1, notification("Подключение"));
            int index = intent.getIntExtra(INDEX, -1);
            Vault account = Vault.load(this);
            if (account == null || !java.security.MessageDigest.isEqual(
                    account.identity(), intent.getByteArrayExtra(IDENTITY))) throw new IllegalStateException();
            boolean useBackup = intent.getBooleanExtra(BACKUP, false) && account.pool.nodes.size() > 1;
            Pool.Selection selection = new Pool.Selection(index, account.pool.nodes.size(), useBackup);
            // Android swaps the active network on successful establish().
            // The core shares our UID, so only this application is excluded.
            Builder builder = new Builder().setSession("Workbench VPN")
                .setMtu(1280).addAddress("198.18.0.1", 30).addAddress("fdfe:dcba:9876::1", 126)
                .addRoute("0.0.0.0", 0).addRoute("::", 0).addDnsServer(account.dns)
                .addDisallowedApplication(getPackageName());
            Connection next = new Connection(account, selection, intent.getBooleanExtra(CELLULAR_ONLY, false));
            // Callback delivery is queued on main, after initial setup.
            next.watch();
            ParcelFileDescriptor descriptor;
            try {
                descriptor = builder.establish();
                if (descriptor == null) throw new IllegalStateException();
            } catch (Exception error) {
                next.close();
                throw error;
            }
            tun = descriptor;
            live = connection = next;
            usesBackup = useBackup;
            usesCellularOnly = next.cellularOnly;
            next.waiting();
        } catch (Exception ex) {
            stopped = "VPN не запущен. Проверьте разрешение и локальный пул";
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
        private CoreSession session;
        private final ConnectivityManager networks = getSystemService(ConnectivityManager.class);
        private final ConnectivityManager.NetworkCallback callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) { available(network); }
            @Override public void onLost(Network network) { lost(network); }
            @Override public void onBlockedStatusChanged(Network network, boolean value) {
                blocked(network, value);
            }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                capabilities(network, usable(caps),
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED), cellularOnly && cellular(caps));
            }
        };

        Connection(Vault account, Pool.Selection selection, boolean cellularOnly) {
            super(selection, cellularOnly);
            this.account = account;
        }

        void watch() {
            // Our UID is excluded, so follow its actual default transport.
            networks.registerDefaultNetworkCallback(callback, main);
        }

        void close() {
            stop();
            try { networks.unregisterNetworkCallback(callback); }
            catch (RuntimeException ignored) { }
        }

        @Override long now() { return SystemClock.elapsedRealtime(); }
        @Override void schedule(Runnable task, long delay) { main.postDelayed(task, delay); }
        @Override void remove(Runnable task) { main.removeCallbacks(task); }

        @Override void status(int index, String message) {
            publish(index, message);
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
