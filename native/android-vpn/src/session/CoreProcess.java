// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.net.Network;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import org.proxyworkbench.vpn.state.Crash;

/** One child process of this app and the only channel to it. */
public final class CoreProcess {
    private final Context context;
    private volatile boolean stopped;
    private volatile Process child;
    private File words;     // of this one process, for the case that it dies

    public CoreProcess(Context context) { this.context = context.getApplicationContext(); }

    public void kill() {
        stopped = true;
        Process process = child;
        if (process != null) process.destroyForcibly();
    }

    boolean alive() {
        Process process = child;
        return process != null && process.isAlive();
    }

    /** Waits until the child has closed every descriptor. False when this thread was interrupted. */
    public boolean end() {
        Process process = child;
        if (process == null) return true;
        process.destroyForcibly();
        try {
            int code = process.waitFor();
            if (words != null) Crash.core(context, code, words);
            return true;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return false;
        } finally {
            child = null;
        }
    }

    public LocalSocket launch() throws Exception {
        String address = "workbench-" + UUID.randomUUID();
        try (LocalServerSocket server = new LocalServerSocket(address)) {
            File binary = new File(context.getApplicationInfo().nativeLibraryDir, "libowned.so");
            words = Crash.words(context);
            ProcessBuilder builder = new ProcessBuilder(binary.getPath(), address)
                .directory(context.getNoBackupFilesDir()).redirectError(words)
                .redirectOutput(new File("/dev/null"));
            child = builder.start();
            if (stopped) throw new IOException();
            StructPollfd poll = new StructPollfd();
            poll.fd = server.getFileDescriptor();
            poll.events = (short) OsConstants.POLLIN;
            if (Os.poll(new StructPollfd[]{poll}, 8000) != 1
                    || (poll.revents & OsConstants.POLLIN) == 0) throw new IOException();
            LocalSocket peer = server.accept();
            try {
                if (stopped || peer.getPeerCredentials().getUid() != android.os.Process.myUid())
                    throw new IOException();
                return peer;
            } catch (Exception error) {
                peer.close();
                throw error;
            }
        }
    }

    // Bind the child's unconnected socket before it can dial, even if the
    // default changes before Android delivers the callback on main.
    public static void bind(LocalSocket channel, ConnectivityManager networks, Network network, boolean cellularOnly,
                     BooleanSupplier expired) throws Exception {
        FileDescriptor[] sockets = channel.getAncillaryFileDescriptors();
        if (sockets == null) throw new IOException();
        try {
            if (sockets.length != 1 || expired.getAsBoolean()
                    || !CoreSession.current(networks, network, cellularOnly)) throw new IOException();
            network.bindSocket(sockets[0]);
            if (expired.getAsBoolean() || !CoreSession.current(networks, network, cellularOnly)) throw new IOException();
        } finally {
            for (FileDescriptor socket : sockets) Os.close(socket);
        }
        channel.getOutputStream().write('B');
    }
}
