// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.function.Consumer;
import org.json.JSONObject;

/** One same-UID core process. A null descriptor requests exactly one DNS check without a TUN. */
final class CoreSession implements Runnable {
    private final Context context;
    private final ConnectivityManager networks;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Pool.Node node;
    private final String dns;
    private final FileDescriptor descriptor;
    private final Network network;
    private final boolean cellularOnly;
    private final Runnable ready;
    private final Consumer<Pool.Check> finished;
    private final long checkDeadline;
    private volatile boolean cancelled;
    private volatile Process child;

    CoreSession(Context context, Vault account, int index, FileDescriptor descriptor, Network network,
                boolean cellularOnly, Runnable ready, Consumer<Pool.Check> finished) {
        this(context, account, index, descriptor, network, cellularOnly, ready, finished, Long.MAX_VALUE);
        if (descriptor == null) throw new IllegalArgumentException();
    }

    CoreSession(Context context, Vault account, int index, Network network, boolean cellularOnly,
                long deadline, Consumer<Pool.Check> finished) {
        this(context, account, index, null, network, cellularOnly, null, finished, deadline);
    }

    private CoreSession(Context context, Vault account, int index, FileDescriptor descriptor, Network network,
                        boolean cellularOnly, Runnable ready, Consumer<Pool.Check> finished, long deadline) {
        checkDeadline = deadline;
        this.context = context.getApplicationContext();
        networks = context.getSystemService(ConnectivityManager.class);
        node = account.pool.nodes.get(index);
        dns = account.dns;
        this.descriptor = descriptor;
        this.network = network;
        this.cellularOnly = cellularOnly;
        this.ready = ready;
        this.finished = finished;
    }

    void cancel() {
        cancelled = true;
        Process process = child;
        if (process != null) process.destroyForcibly();
    }

    static boolean eligible(NetworkCapabilities caps, boolean cellularOnly) {
        return TunnelService.usable(caps) && (!cellularOnly ||
            (caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) && TunnelService.cellular(caps)));
    }

    static boolean current(ConnectivityManager networks, Network network, boolean cellularOnly) {
        return network != null && network.equals(networks.getActiveNetwork())
            && eligible(networks.getNetworkCapabilities(network), cellularOnly);
    }

    private boolean expired() {
        return cancelled || descriptor == null && SystemClock.elapsedRealtime() >= checkDeadline;
    }

    // Bind the child's unconnected socket before it can dial, even if the
    // default changes before Android delivers the callback on main.
    private void bind(LocalSocket channel) throws Exception {
        FileDescriptor[] sockets = channel.getAncillaryFileDescriptors();
        if (sockets == null) throw new IOException();
        try {
            if ((descriptor != null && !cellularOnly) || sockets.length != 1
                    || expired() || !current(networks, network, cellularOnly)) throw new IOException();
            network.bindSocket(sockets[0]);
            if (expired() || !current(networks, network, cellularOnly)) throw new IOException();
        } finally {
            for (FileDescriptor socket : sockets) Os.close(socket);
        }
        channel.getOutputStream().write('B');
    }

    @Override public void run() {
        if (expired()) return;
        Pool.Check result = Pool.Check.ERROR;
        try (LocalSocket channel = launch()) {
            if (expired() || !current(networks, network, cellularOnly)) throw new IOException();
            OutputStream output = channel.getOutputStream();
            if (descriptor == null) {
                output.write(2);
            } else {
                channel.setFileDescriptorsForSend(new FileDescriptor[]{descriptor});
                output.write(1);
                channel.setFileDescriptorsForSend(null);
            }
            JSONObject selected = new JSONObject().put("Server", node.ip).put("Port", node.port)
                .put("SNI", node.sni).put("Password", node.password).put("DNS", dns)
                .put("CellularOnly", cellularOnly);
            output.write(selected.toString().getBytes(StandardCharsets.UTF_8));
            long deadline = Math.min(checkDeadline, SystemClock.elapsedRealtime() + 30000);
            byte[] signal = new byte[1];
            while (!cancelled) {
                long remaining = deadline - SystemClock.elapsedRealtime();
                if (remaining <= 0) break;
                channel.setSoTimeout((int) remaining);
                if (channel.getInputStream().read(signal) != 1) break;
                int tag = signal[0];
                if (tag == 'B') {
                    bind(channel);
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
                Process process = child;
                main.post(() -> {
                    if (!cancelled && process.isAlive()) ready.run();
                });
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
        Pool.Check outcome = result;
        main.post(() -> { if (!cancelled) finished.accept(outcome); });
    }

    private LocalSocket launch() throws Exception {
        String address = "workbench-" + UUID.randomUUID();
        try (LocalServerSocket server = new LocalServerSocket(address)) {
            File binary = new File(context.getApplicationInfo().nativeLibraryDir, "libowned.so");
            ProcessBuilder builder = new ProcessBuilder(binary.getPath(), address)
                .directory(context.getNoBackupFilesDir()).redirectErrorStream(true)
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
