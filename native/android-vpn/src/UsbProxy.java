// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.BufferedInputStream;
import java.io.Closeable;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ServerSocket;
import java.net.Socket;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import static org.proxyworkbench.vpn.UsbProtocol.ascii;

/** One session, one client at a time. close() interrupts accept, handshake and both copies. */
final class UsbProxy implements AutoCloseable {
    interface Connector {
        void connect(Socket socket, InetSocketAddress destination) throws IOException;
    }

    static final int SECONDS = 300, MAX_BYTES = 8 * 1024 * 1024;
    private final UsbProtocol service;
    private final Connector connector;
    private final ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor();
    private final long deadline;
    private ServerSocket listener;
    private Socket client, remote;
    final String password;
    volatile int port, remaining;
    volatile boolean closed;
    volatile boolean trafficLimit;

    UsbProxy(UsbProtocol service, Connector connector, int seconds, int bytes) {
        if (seconds < 1 || seconds > SECONDS || bytes < 1 || bytes > MAX_BYTES)
            throw new IllegalArgumentException();
        this.service = service;
        this.connector = connector;
        this.remaining = bytes;
        deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(seconds);
        byte[] random = new byte[32];
        new SecureRandom().nextBytes(random);
        password = Base64.getUrlEncoder().withoutPadding().encodeToString(random);
    }

    int secondsLeft() {
        return (int) Math.ceil((deadline - System.nanoTime()) / 1e9);
    }

    void start() {
        timer.schedule(this::close, deadline - System.nanoTime(), TimeUnit.NANOSECONDS);
        new Thread(this::serve, "USB proxy").start();
    }

    private static void release(Closeable socket) {
        if (socket != null) {
            try { socket.close(); } catch (IOException ignored) { }
        }
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed = true;
        timer.shutdownNow();
        release(listener);
        release(client);
        release(remote);
    }

    private void serve() {
        try {
            InetAddress local = InetAddress.getByAddress(new byte[]{127, 0, 0, 1});
            try (ServerSocket server = new ServerSocket()) {
                synchronized (this) {
                    if (closed) return;
                    listener = server;
                }
                server.bind(new InetSocketAddress(local, 0), 1);
                port = server.getLocalPort();
                while (!closed) {
                    try (Socket from = server.accept(); Socket to = new Socket(Proxy.NO_PROXY)) {
                        if (!local.equals(from.getInetAddress())) continue;
                        synchronized (this) {
                            if (closed) return;
                            client = from;
                            remote = to;
                        }
                        try { exchange(from, to); }
                        catch (IOException rejected) { /* Close this connection without logging secrets. */ }
                    }
                }
            }
        } catch (IOException | RuntimeException failed) {
            // No retries via a different socket or network.
        } finally {
            close();
        }
    }

    private void exchange(Socket from, Socket to) throws IOException {
        DataInputStream input = new DataInputStream(new BufferedInputStream(from.getInputStream()));
        byte[] hello;
        ScheduledFuture<?> timeout = timer.schedule(() -> release(from), 5, TimeUnit.SECONDS);
        try {
            String refusal = service.refusal(input, from.getOutputStream(), password);
            if (refusal != null) {
                from.getOutputStream().write(ascii("HTTP/1.1 " + refusal
                    + "\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"));
                return;
            }
            from.getOutputStream().write(ascii("HTTP/1.1 200 Connection Established\r\n\r\n"));
            hello = service.hello(input);
        } finally {
            timeout.cancel(false);
        }
        if (closed || from.isClosed()) return;
        if (hello.length > remaining) {
            trafficLimit = true;
            close();
            return;
        }
        try {
            connector.connect(to, service.destination());
        } catch (IOException unavailable) {
            close();
            return;
        }
        from.setSoTimeout(30000);
        to.setSoTimeout(30000);
        send(to, hello, hello.length);
        Thread upload = new Thread(() -> {
            try {
                copy(input, to);
            } catch (IOException failed) {
                release(to);
            }
        }, "USB upload");
        upload.start();
        try {
            copy(to.getInputStream(), from);
        } finally {
            release(from);
            release(to);
            try { upload.join(); }
            catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                close();
            }
        }
    }

    private void copy(InputStream input, Socket output) throws IOException {
        byte[] buffer = new byte[16384];
        for (int n; (n = input.read(buffer)) != -1;) send(output, buffer, n);
        output.shutdownOutput();
    }

    private void send(Socket socket, byte[] data, int count) throws IOException {
        synchronized (this) {
            if (closed || secondsLeft() <= 0) throw new IOException();
            if (remaining < count) {
                trafficLimit = true;
                close();
                throw new IOException();
            }
            remaining -= count;
            if (remaining == 0) trafficLimit = true;
        }
        try {
            socket.getOutputStream().write(data, 0, count);
        } finally {
            if (trafficLimit) close();
        }
    }
}
