// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.net.VpnService;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import org.json.JSONObject;

import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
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
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ParcelFileDescriptor tun;
    private Connection connection;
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
            closeTunnel();
            stopSelf();
            return START_NOT_STICKY;
        }
        try {
            if (prepare(this) != null) throw new IllegalStateException();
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
            // Callback delivery is queued on main, after this switch commits.
            next.watch();
            ParcelFileDescriptor descriptor;
            try {
                descriptor = builder.establish();
                if (descriptor == null) throw new IllegalStateException();
            } catch (Exception error) {
                next.close();
                throw error;
            }
            closeTunnel();
            tun = descriptor;
            connection = next;
            usesBackup = useBackup;
            usesCellularOnly = next.cellularOnly;
            next.waiting();
        } catch (Exception ex) {
            if (connection != null) {
                publish(active, "Переключение не удалось. Остался прежний туннель");
                startForeground(1, notification(status));
            } else {
                stopped = "VPN не запущен. Проверьте разрешение и локальный пул";
                stopSelf();
            }
        }
        return START_NOT_STICKY;
    }

    private void closeTunnel() {
        if (connection != null) connection.close();
        connection = null;
        if (tun != null) {
            try { tun.close(); } catch (IOException ignored) { }
            tun = null;
        }
    }

    @Override public void onRevoke() {
        main.post(() -> {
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

    private static boolean usable(NetworkCapabilities caps) {
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED);
    }

    private static boolean cellular(NetworkCapabilities caps) {
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) return false;
        // Reject mixed transports, including Wi-Fi. API 35 has no public transport array.
        for (int type = NetworkCapabilities.TRANSPORT_WIFI; type <= NetworkCapabilities.TRANSPORT_SATELLITE; type++)
            if (caps.hasTransport(type)) return false;
        return true;
    }

    private final class Connection extends Recovery<Network> {
        final Vault account;
        private Session session;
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

        @Override void probe(Pool.Selection choice, Network network) {
            // Never close or re-establish the parent TUN during recovery.
            session = new Session(this, choice, tun.getFileDescriptor(), network);
            status(choice.index, "Проверка DNS через туннель…");
            worker.execute(session);
        }
    }

    private final class Session implements Runnable {
        final Connection owner;
        final Pool.Selection selection;
        final Pool.Node node;
        final FileDescriptor descriptor;
        final Network network;
        private volatile boolean cancelled;
        private volatile Process child;

        Session(Connection owner, Pool.Selection selection, FileDescriptor descriptor, Network network) {
            this.owner = owner;
            this.selection = selection;
            this.node = owner.account.pool.nodes.get(selection.index);
            this.descriptor = descriptor;
            this.network = network;
        }

        void cancel() {
            cancelled = true;
            Process process = child;
            if (process != null) process.destroyForcibly();
        }

        private boolean stillCellular() {
            if (cancelled || !network.equals(owner.networks.getActiveNetwork())) return false;
            NetworkCapabilities caps = owner.networks.getNetworkCapabilities(network);
            return usable(caps) && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                && cellular(caps);
        }

        // Bind the child's unconnected socket before it can dial, even if the
        // default changes before Android delivers the callback on main.
        private void bind(LocalSocket channel) throws Exception {
            FileDescriptor[] sockets = channel.getAncillaryFileDescriptors();
            if (sockets == null) throw new IOException();
            try {
                if (!owner.cellularOnly || sockets.length != 1 || !stillCellular()) throw new IOException();
                network.bindSocket(sockets[0]);
                if (!stillCellular()) throw new IOException();
            } finally {
                for (FileDescriptor socket : sockets) Os.close(socket);
            }
            channel.getOutputStream().write('B');
        }

        @Override public void run() {
            if (cancelled) return;
            boolean failedCheck = false;
            try (LocalSocket channel = launch()) {
                channel.setFileDescriptorsForSend(new FileDescriptor[]{descriptor});
                OutputStream output = channel.getOutputStream();
                output.write(1);
                channel.setFileDescriptorsForSend(null);
                JSONObject selected = new JSONObject().put("Server", node.ip).put("Port", node.port)
                    .put("SNI", node.sni).put("Password", node.password).put("DNS", owner.account.dns)
                    .put("CellularOnly", owner.cellularOnly);
                output.write(selected.toString().getBytes(StandardCharsets.UTF_8));
                long deadline = SystemClock.elapsedRealtime() + 30000;
                byte[] signal = new byte[1];
                while (!cancelled) {
                    long remaining = deadline - SystemClock.elapsedRealtime();
                    if (remaining <= 0) break;
                    channel.setSoTimeout((int) remaining);
                    if (channel.getInputStream().read(signal) != 1) break;
                    int result = signal[0];
                    if (result == 'B') {
                        bind(channel);
                        continue;
                    }
                    if (result == '!') {
                        failedCheck = true;
                        break;
                    }
                    if (result != '+') break;
                    main.post(() -> owner.checked(selection));
                    deadline = SystemClock.elapsedRealtime() + 16 * 60 * 1000;
                }
            } catch (Exception ignored) {
                // No config, exceptions containing URIs, or native output in logcat.
            } finally {
                if (child != null) {
                    child.destroyForcibly();
                    try {
                        child.waitFor();
                    } catch (InterruptedException stopped) {
                        Thread.currentThread().interrupt();
                        cancelled = true;
                    }
                    child = null;
                }
            }
            if (cancelled) return;
            boolean pathFailed = failedCheck;
            main.post(() -> owner.failed(selection, pathFailed));
        }

        private LocalSocket launch() throws Exception {
            String address = "workbench-" + UUID.randomUUID();
            try (LocalServerSocket server = new LocalServerSocket(address)) {
                File binary = new File(getApplicationInfo().nativeLibraryDir, "libowned.so");
                ProcessBuilder builder = new ProcessBuilder(binary.getPath(), address)
                    .directory(getNoBackupFilesDir()).redirectErrorStream(true)
                    .redirectOutput(new File("/dev/null"));
                child = builder.start();
                if (cancelled) throw new IOException();
                StructPollfd poll = new StructPollfd();
                poll.fd = server.getFileDescriptor();
                poll.events = (short) OsConstants.POLLIN;
                if (Os.poll(new StructPollfd[]{poll}, 8000) != 1
                        || (poll.revents & OsConstants.POLLIN) == 0) throw new IOException();
                LocalSocket peer = server.accept();
                try {
                    if (cancelled || peer.getPeerCredentials().getUid() != android.os.Process.myUid())
                        throw new IOException();
                    return peer;
                } catch (Exception error) {
                    peer.close();
                    throw error;
                }
            }
        }
    }
}
