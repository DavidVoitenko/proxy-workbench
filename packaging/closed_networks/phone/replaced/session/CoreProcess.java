// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LocalSocket;
import android.net.Network;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.SocketTimeoutException;
import java.util.function.BooleanSupplier;
import org.proxyworkbench.vpn.state.Crash;

/**
 * The laboratory's place holder for the class of the same name: the same methods, and the real core behind them. Only the
 * local socket of Android is missing on a computer, so the program `bridge` holds it.
 */
public final class CoreProcess {
    private final Context context;
    private volatile boolean stopped;
    private volatile Process child;
    private File words;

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

    public boolean end() {
        Process process = child;
        if (process == null) return true;
        process.destroyForcibly();
        try {
            int code = process.waitFor();
            if (words != null) {
                if (code != 0 && code != 137) System.out.println("LAB core ended with " + code + " " + words.length() + " bytes of words");
                Crash.core(context, code, words);
            }
            return true;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return false;
        } finally {
            child = null;
        }
    }

    public LocalSocket launch() throws Exception {
        words = Crash.words(context);
        child = new ProcessBuilder(System.getProperty("lab.bridge"), System.getProperty("lab.core"), System.getProperty("lab.tun"))
            .directory(context.getNoBackupFilesDir()).redirectError(words).start();
        if (stopped) throw new IOException();
        return new Pipe(child);
    }

    public static void bind(LocalSocket channel, ConnectivityManager networks, Network network, boolean cellularOnly,
                     BooleanSupplier expired) throws Exception {
        if (expired.getAsBoolean() || !CoreSession.current(networks, network, cellularOnly)) throw new IOException();
        channel.getOutputStream().write('B');
        channel.getOutputStream().flush();
    }

    private static final class Pipe extends LocalSocket {
        private final Process child;
        private volatile int limitMs;
        private final OutputStream output;
        private final InputStream input;

        Pipe(Process child) {
            this.child = child;
            OutputStream raw = child.getOutputStream();
            output = new OutputStream() {
                @Override public void write(int one) throws IOException { write(new byte[]{(byte) one}, 0, 1); }
                @Override public synchronized void write(byte[] data, int from, int size) throws IOException { raw.write(data, from, size); raw.flush(); }
            };
            InputStream source = child.getInputStream();
            input = new InputStream() {
                @Override public int read() throws IOException {
                    byte[] one = new byte[1];
                    return read(one, 0, 1) < 0 ? -1 : one[0] & 255;
                }
                @Override public int read(byte[] target, int from, int size) throws IOException {
                    long end = System.nanoTime() + limitMs * 1_000_000L;
                    while (source.available() == 0) {
                        if (!child.isAlive() && source.available() == 0) return -1;
                        if (limitMs > 0 && System.nanoTime() > end) throw new SocketTimeoutException();
                        try { Thread.sleep(4); } catch (InterruptedException stop) { throw new IOException(); }
                    }
                    return source.read(target, from, Math.min(size, Math.max(1, source.available())));
                }
            };
        }
        @Override public InputStream getInputStream() { return input; }
        @Override public OutputStream getOutputStream() { return output; }
        @Override public void setSoTimeout(int ms) { limitMs = ms; }
        @Override public void setFileDescriptorsForSend(FileDescriptor[] files) { }
        @Override public void close() { child.destroyForcibly(); }
    }
}
