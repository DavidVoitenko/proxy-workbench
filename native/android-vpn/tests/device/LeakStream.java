// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.leak;

import android.app.Instrumentation;
import android.os.Bundle;
import android.os.Process;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketException;
import java.net.SocketTimeoutException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** Self-instrumentation gives the client its own ordinary application UID, even with a rooted adbd. */
public final class LeakStream extends Instrumentation {
    private static final String SITE = "10.0.2.2";
    private int port, site;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        port = Integer.parseInt(args.getString("port"));
        start();
    }

    private boolean tcp(String id) throws IOException {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(SITE, site), 800);
            socket.setSoTimeout(800);
            socket.getOutputStream().write(("GET /" + id + " HTTP/1.0\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            byte[] expected = ("HTTP/1.0 200 OK\r\nContent-Length: 8\r\n\r\n" + id).getBytes(StandardCharsets.US_ASCII);
            byte[] reply = new byte[expected.length];
            new DataInputStream(socket.getInputStream()).readFully(reply);
            return Arrays.equals(expected, reply);
        }
    }

    private boolean dns(String id, int seq) throws IOException {
        // A new name and socket every time. No Android resolver cache or binding to a physical network.
        byte[] query = ByteBuffer.allocate(38).putShort((short) seq).putShort((short) 256)
            .putShort((short) 1).put(new byte[6]).put((byte) 8).put(id.getBytes(StandardCharsets.US_ASCII))
            .put(new byte[]{6, 'l', 'a', 'b', '2', '4', '1', 4, 't', 'e', 's', 't', 0, 0, 1, 0, 1}).array();
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.connect(new InetSocketAddress(SITE, 53));
            socket.setSoTimeout(800);
            socket.send(new DatagramPacket(query, query.length));
            byte[] bytes = new byte[512];
            DatagramPacket reply = new DatagramPacket(bytes, bytes.length);
            socket.receive(reply);
            return reply.getLength() == 54 && bytes[0] == query[0] && bytes[1] == query[1]
                && bytes[2] == (byte) 0x81 && bytes[3] == (byte) 0x80 && bytes[7] == 1
                && Arrays.equals(Arrays.copyOfRange(query, 12, 38), Arrays.copyOfRange(bytes, 12, 38));
        }
    }

    private void probe(DataOutputStream out, int seq, boolean udp) {
        int error;
        String id = String.format(Locale.ROOT, "%08x", seq);
        try {
            error = (udp ? dns(id, seq) : tcp(id)) ? 0 : 1;
        } catch (SocketTimeoutException timeout) {
            error = 2;
        } catch (EOFException shortReply) {
            error = 3;
        } catch (SocketException socketError) {
            error = 4;
        } catch (IOException blocked) {
            error = 5;
        }
        int result = 2 * seq + (udp ? 1 : 0);
        synchronized (out) {
            // The ID fits in 16 bits. Keep the signed frame and include a reason only on failure.
            try { out.writeInt(error == 0 ? result : -((error << 16) | result)); }
            catch (IOException closed) { /* The host ended the run. */ }
        }
    }

    // Only packets routed outside the TUN reach this loopback socket. adb reverse has no UDP transport.
    private void forward(DatagramSocket listener, int relay) {
        byte[] query = new byte[39];
        while (!listener.isClosed()) {
            try {
                DatagramPacket packet = new DatagramPacket(query, query.length);
                listener.receive(packet);
                if (packet.getLength() != 38) continue;
                try (Socket bridge = new Socket()) {
                    bridge.connect(new InetSocketAddress("127.0.0.1", relay), 800);
                    bridge.setSoTimeout(800);
                    bridge.getOutputStream().write(query, 0, 38);
                    byte[] reply = new byte[54];
                    new DataInputStream(bridge.getInputStream()).readFully(reply);
                    listener.send(new DatagramPacket(reply, reply.length, packet.getSocketAddress()));
                } catch (IOException failed) {
                    // A failed adb stream belongs to one query. Keep listening for the next control.
                    if (!listener.isClosed()) android.util.Log.e("LeakStream", "DNS bridge " + failed.getClass().getSimpleName());
                }
            } catch (IOException closed) {
                if (!listener.isClosed()) android.util.Log.e("LeakStream", "DNS bridge " + closed);
                return;
            }
        }
    }

    @Override public void onStart() {
        if (!"org.proxyworkbench.vpn.leak".equals(getTargetContext().getPackageName())) throw new AssertionError();
        // After an emulator stall adb can release several seconds of probes together. Never discard one.
        ThreadPoolExecutor pool = new ThreadPoolExecutor(16, 16, 0, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(8), new ThreadPoolExecutor.CallerRunsPolicy());
        try (Socket control = new Socket("127.0.0.1", port);
             DatagramSocket listener = new DatagramSocket(new InetSocketAddress("127.0.0.1", 0))) {
            control.setSoTimeout(65000); // The VPN controller starts between the control and the stream.
            DataInputStream in = new DataInputStream(control.getInputStream());
            DataOutputStream out = new DataOutputStream(control.getOutputStream());
            out.writeInt(Process.myUid());
            out.writeShort(listener.getLocalPort());
            site = in.readUnsignedShort();
            int relay = in.readUnsignedShort();
            new Thread(() -> forward(listener, relay), "direct-dns").start();
            for (int i = 0; i < 3000; i++) {
                int seq = in.readInt();
                if (seq <= 0) break;
                pool.execute(() -> probe(out, seq, false));
                pool.execute(() -> probe(out, seq, true));
            }
        } catch (IOException closed) {
            android.util.Log.i("LeakStream", closed.getClass().getSimpleName());
        } finally {
            pool.shutdownNow();
        }
        finish(0, new Bundle());
    }
}
