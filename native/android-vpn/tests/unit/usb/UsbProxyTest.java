// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.usb;

import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketException;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.Base64;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLEngine;
import org.proxyworkbench.vpn.state.Texts;

import static org.proxyworkbench.vpn.usb.UsbProtocol.ascii;

/** No test keys or external connections. Only the injected connector sees the reviewed address. */
public class UsbProxyTest {
    private static final String HOST = "owned.example";
    private static final UsbProtocol TARGET = new UsbProtocol(HOST, "8.8.8.8");
    private static final String REQUEST = "CONNECT owned.example:443 HTTP/1.1\r\nHost: owned.example:443\r\n";

    private static UsbProxy proxy(UsbProxy.Connector connector, int seconds, int bytes) {
        return new UsbProxy(new UsbBudget(TARGET, seconds, bytes, () -> System.nanoTime() / 1_000_000), connector);
    }

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static byte[] hello(String host) throws Exception {
        SSLEngine engine = SSLContext.getDefault().createSSLEngine(host, 443);
        engine.setUseClientMode(true);
        engine.beginHandshake();
        ByteBuffer wire = ByteBuffer.allocate(engine.getSession().getPacketBufferSize());
        engine.wrap(ByteBuffer.allocate(0), wire);
        return Arrays.copyOf(wire.array(), wire.position());
    }

    private static Socket open(UsbProxy proxy) throws Exception {
        for (int i = 0; i < 200 && proxy.port == 0 && !proxy.closed; i++) Thread.sleep(10);
        check(proxy.port >= 1024 && !proxy.closed);
        Socket client = new Socket(Proxy.NO_PROXY);
        client.connect(new InetSocketAddress("127.0.0.1", proxy.port), 2000);
        client.setSoTimeout(3000);
        return client;
    }

    private static void request(Socket client, String head, int status) throws IOException {
        client.getOutputStream().write(ascii(head + "\r\n"));
        StringBuilder response = new StringBuilder();
        while (response.indexOf("\r\n\r\n") < 0) {
            int b = client.getInputStream().read();
            if (b < 0) throw new EOFException();
            response.append((char) b);
        }
        check(response.toString().startsWith("HTTP/1.1 " + status + " "));
    }

    private static String valid(UsbProxy proxy) {
        return REQUEST + "Proxy-Authorization: Basic "
            + Base64.getEncoder().encodeToString(ascii("workbench:" + proxy.password)) + "\r\n";
    }

    private static void stranger(UsbProxy proxy) throws Exception {
        for (String auth : new String[]{"", "Proxy-Authorization: Basic eDp4\r\n",
                "Proxy-Authorization: WorkbenchUSB " + "A".repeat(43) + "\r\n"}) {
            String first = null;
            for (String host : new String[]{HOST, "other.example"}) {
                try (Socket client = open(proxy)) {
                    client.getOutputStream().write(ascii(REQUEST.replace(HOST, host) + auth + "\r\n"));
                    client.shutdownOutput();
                    String reply = new String(client.getInputStream().readNBytes(1024), java.nio.charset.StandardCharsets.US_ASCII);
                    check(reply.length() < 1024 && !reply.contains("200 ") && !reply.contains(HOST)
                        && !reply.contains(TARGET.address) && !reply.contains(proxy.password) && !reply.contains("proxy-workbench"));
                    String shape = reply.replaceAll("WorkbenchUSB [A-Za-z0-9_-]{43}\\.[A-Za-z0-9_-]{43}", "challenge");
                    if (first != null) check(first.equals(shape));
                    first = shape;
                }
            }
        }
    }

    private static void ended(Socket socket) throws IOException {
        try { check(socket.getInputStream().read() == -1); }
        catch (SocketException reset) { /* An aborted connection is also closed. */ }
    }

    private static void receive(Socket socket, byte[] expected) throws IOException {
        byte[] actual = new byte[expected.length];
        new DataInputStream(socket.getInputStream()).readFully(actual);
        check(Arrays.equals(expected, actual));
    }

    private static void reject(String name, String address) {
        try {
            new UsbProtocol(name, address);
            throw new AssertionError();
        } catch (IllegalArgumentException invalid) { }
    }

    private static void rejectReflectedProof() throws Exception {
        try (UsbProxy proxy = proxy((socket, target) -> {
            throw new AssertionError("No connection before client authentication");
        }, 10, 65536)) {
            proxy.start();
            String challenge = "A".repeat(43);
            String response = null;
            for (int attempt = 0; attempt < 2; attempt++) {
                try (Socket client = open(proxy)) {
                    String auth = REQUEST + "Proxy-Authorization: WorkbenchUSB ";
                    client.getOutputStream().write(ascii(auth + challenge + "\r\n\r\n"));
                    StringBuilder head = new StringBuilder();
                    while (head.indexOf("\r\n\r\n") < 0) {
                        int b = client.getInputStream().read();
                        check(b >= 0 && head.length() < 512);
                        head.append((char) b);
                    }
                    check(head.toString().startsWith("HTTP/1.1 407 "));
                    check(head.indexOf(proxy.password) == -1);
                    String[] fields = head.toString().split("\r\n")[1].split(" ")[2].split("\\.");
                    check(fields.length == 2 && fields[0].length() == 43 && fields[1].length() == 43);
                    if (response == null) response = fields[1];
                    else check(!fields[1].equals(response));
                    request(client, auth + response + "\r\n", 403);
                    ended(client);
                }
            }
        }
    }

    private static void waitForMobile() {
        for (String event : new String[]{"blocked", "changed", "lost", "timeout", "stop", "error"}) {
            try (UsbProxy proxy = proxy((socket, pin) -> {
                throw new AssertionError("Unexpected connection");
            }, 15, 65536)) {
                AtomicInteger clock = new AtomicInteger(100);
                UsbSession<Integer> session = new UsbSession<>(proxy, 1, () -> {
                    if (event.equals("error")) throw new SecurityException();
                    return true;
                }, clock::get);
                session.available(1);
                session.capabilities(1, true);
                session.tick();
                check(!session.starting() && proxy.port == 0 && proxy.closed == event.equals("error"));
                switch (event) {
                    case "blocked": session.blocked(1, true); break;
                    case "changed": session.available(2); break;
                    case "lost": session.lost(1); break;
                    case "timeout": clock.addAndGet(10_000); session.tick(); break;
                    case "stop": proxy.close(); break;
                }
                check(proxy.closed);
                session.blocked(1, false);
                session.tick();
                check(proxy.port == 0 && !session.starting());
                if (event.equals("stop")) check(session.failure() == null);
                else check(session.failure() == (event.equals("timeout")
                    ? UsbSession.Failure.TIMEOUT : UsbSession.Failure.NETWORK));
            }
        }
    }

    private static void mobileLoss(byte[] hello) throws Exception {
        for (String event : new String[]{"blocked", "changed", "lost", "suspended", "missed", "stop"}) {
            try (ServerSocket service = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
                 UsbProxy proxy = proxy((socket, pin) ->
                     socket.connect(service.getLocalSocketAddress(), 2000), 15, 65536)) {
                service.setSoTimeout(3000);
                AtomicBoolean current = new AtomicBoolean(true);
                UsbSession<Integer> session = new UsbSession<>(proxy, 1, current::get, () -> 0);
                session.blocked(1, false);
                session.tick();
                check(!session.starting() && proxy.port == 0 && !proxy.closed);
                session.capabilities(1, true);
                session.tick();
                try (Socket client = open(proxy)) {
                    int port = proxy.port;
                    session.blocked(1, false);
                    session.lost(2);
                    session.tick();
                    request(client, valid(proxy), 200);
                    client.getOutputStream().write(hello);
                    try (Socket peer = service.accept()) {
                        peer.setSoTimeout(3000);
                        receive(peer, hello);
                        switch (event) {
                            case "blocked": session.blocked(1, true); break;
                            case "changed": session.available(2); break;
                            case "lost": session.lost(1); break;
                            case "suspended": session.capabilities(1, false); break;
                            case "missed": current.set(false); session.tick(); break;
                            case "stop": proxy.close(); break;
                        }
                        check(proxy.closed);
                        ended(client);
                        ended(peer);
                        current.set(true);
                        session.available(1);
                        session.capabilities(1, true);
                        session.blocked(1, false);
                        session.tick();
                        try (Socket stale = new Socket(Proxy.NO_PROXY)) {
                            stale.connect(new InetSocketAddress("127.0.0.1", port), 2000);
                            throw new AssertionError("Stopped port accepted a client");
                        } catch (java.net.ConnectException expected) { }
                    }
                }
            }
        }
    }

    private static void limits() {
        AtomicInteger clock = new AtomicInteger(100);
        for (String bad : new String[]{"0", "-1", "+1", "01", " 1", "1.5", "1\n", "8193", "4294967297"}) {
            try {
                UsbBudget.parse(TARGET, bad, "", clock::get);
                throw new AssertionError();
            } catch (IllegalArgumentException expected) { }
        }
        try {
            UsbBudget.parse(TARGET, "", "301", clock::get);
            throw new AssertionError();
        } catch (IllegalArgumentException expected) { }
        for (String[] values : new String[][]{{"", ""}, {"8192", "300"}, {"1", ""}, {"", "1"}}) {
            UsbBudget budget = UsbBudget.parse(TARGET, values[0], values[1], clock::get);
            boolean strict = "1".equals(values[0]) || "1".equals(values[1]);
            check(budget.restricted() == strict);
            check(budget.bytes == ("1".equals(values[0]) ? 1024 : 8388608));
            check(budget.seconds == ("1".equals(values[1]) ? 1 : 300));
            budget.approve();
            check(budget.charge(true, 13));
            check(budget.charge(false, 17));
            check(!budget.charge(false, budget.bytes - 29));
            clock.addAndGet(603);
            UsbBudget next = budget.forReview();
            next.approve();
            check(next.target == TARGET);
            check(next.remaining() == budget.bytes - (strict ? 30 : 0));
            check(next.millisLeft() == budget.seconds * 1000 - (strict ? 603 : 0));
        }

        // Expiry while Android approval is pending or during another manual review.
        UsbBudget small = UsbBudget.parse(TARGET, "1", "1", clock::get);
        UsbProxy.Connector never = (socket, pin) -> { throw new AssertionError(); };
        try (UsbProxy first = new UsbProxy(small, never)) {
            UsbSession<Integer> wait = new UsbSession<>(first, 1, () -> true, clock::get);
            clock.addAndGet(1000);
            wait.capabilities(1, true);
            wait.blocked(1, false);
            wait.tick();
            check(first.closed && first.port == 0);
        }
        try (UsbProxy expired = new UsbProxy(small.forReview(), never)) {
            expired.start();
            check(expired.closed && expired.port == 0);
        }
    }

    private static void freshSession(byte[] hello) throws Exception {
        int bytes = 2 * hello.length + 4;
        AtomicInteger clock = new AtomicInteger(777);
        UsbBudget budget = new UsbBudget(TARGET, 15, bytes, clock::get);
        try (ServerSocket service = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            service.setSoTimeout(3000);
            UsbProxy.Connector fixture = (socket, pin) -> {
                check(pin.equals(TARGET.destination()));
                socket.connect(service.getLocalSocketAddress(), 2000);
            };
            try (UsbProxy first = new UsbProxy(budget, fixture)) {
                UsbSession<Integer> old = new UsbSession<>(first, 1, () -> true, clock::get);
                old.capabilities(1, true);
                old.blocked(1, false);
                old.tick();
                try (Socket client = open(first)) {
                    request(client, valid(first), 200);
                    client.getOutputStream().write(hello);
                    try (Socket peer = service.accept()) {
                        peer.setSoTimeout(3000);
                        receive(peer, hello);
                        client.getOutputStream().write('a');
                        receive(peer, ascii("a"));
                        peer.getOutputStream().write('b');
                        receive(client, ascii("b"));
                    }
                    ended(client);
                }
                try (Socket pending = open(first)) {
                    request(pending, valid(first), 200);
                    old.lost(1);
                    ended(pending);
                }
                check(first.closed);
                clock.addAndGet(4567);
                try (UsbProxy next = new UsbProxy(budget.forReview(), fixture)) {
                    check(!first.password.equals(next.password));
                    UsbSession<Integer> fresh = new UsbSession<>(next, 2, () -> true, clock::get);
                    fresh.capabilities(2, true);
                    old.blocked(1, false);
                    old.tick();
                    fresh.tick();
                    check(!fresh.starting() && next.port == 0);
                    fresh.blocked(2, false);
                    fresh.tick();
                    old.lost(1);
                    try (Socket stale = open(next)) {
                        request(stale, valid(first), 407);
                        ended(stale);
                    }
                    check(next.budget.millisLeft() == 10433);
                    check(next.budget.remaining() == hello.length + 2);
                    check(next.budget.usage().contains("Отправлено " + (hello.length + 1) + " байт\nПолучено 1 байт"));
                    try (Socket client = open(next)) {
                        request(client, valid(next), 200);
                        client.getOutputStream().write(hello);
                        try (Socket peer = service.accept()) {
                            peer.setSoTimeout(3000);
                            receive(peer, hello);
                            client.getOutputStream().write('a');
                            receive(peer, ascii("a"));
                            peer.getOutputStream().write('b');
                            receive(client, ascii("b"));
                            ended(client);
                            ended(peer);
                            check(next.closed && next.trafficLimit && budget.remaining() == 0);
                        }
                    }
                }
            }
        }
    }

    public static void main(String[] args) throws Exception {
        Texts.use("ru");
        limits();
        waitForMobile();
        mobileLoss(hello(HOST));
        freshSession(hello(HOST));
        rejectReflectedProof();
        for (String name : new String[]{"host", "127.0.0.1", "bad.local", "bad.lan", "a.internal",
                "metadata.azure.com", "other.private", "https://owned.example", "owned.example:443"})
            reject(name, TARGET.address);
        for (String pin : new String[]{"127.0.0.1", "10.0.0.1", "169.254.169.254", "224.0.0.1",
                "01.1.1.1", "100.64.0.1", "168.63.129.16", "198.18.1.1", "203.0.113.1", HOST})
            reject(HOST, pin);

        byte[] good = hello(HOST), wrong = hello("other.example");
        AtomicInteger attempts = new AtomicInteger();
        try (ServerSocket service = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            service.setSoTimeout(3000);
            UsbProxy.Connector connector = (socket, target) -> {
                attempts.incrementAndGet();
                check(target.getAddress().getHostAddress().equals(TARGET.address) && target.getPort() == 443);
                socket.connect(service.getLocalSocketAddress(), 2000);
            };
            String password;
            try (UsbProxy proxy = proxy(connector, 15, 65536)) {
                proxy.start();
                password = proxy.password;
                check(password.matches("[A-Za-z0-9_-]{43}"));
                stranger(proxy);
                check(attempts.get() == 0);
                for (String bad : new String[]{REQUEST, REQUEST + "Proxy-Authorization: Basic eDp4\r\n"}) {
                    try (Socket client = open(proxy)) { request(client, bad, 407); }
                }
                String ok = valid(proxy);
                for (String bad : new String[]{ok.replace("CONNECT", "GET"), ok.replace(":443", ":80"),
                        ok.replaceFirst("owned", "other"), ok.replace("Host: owned", "Host: other"),
                        ok + "Host: owned.example\r\n", ok + "Content-Length: 0\r\n",
                        ok + "Proxy-Authorization: Basic eDp4\r\n"}) {
                    try (Socket client = open(proxy)) { request(client, bad, 403); }
                }
                byte[] fragment = good.clone();
                fragment[4] ^= 1;
                byte[] ech = good.clone();
                int hostname = new String(ech, java.nio.charset.StandardCharsets.ISO_8859_1).indexOf(HOST);
                check(hostname > 9);
                ech[hostname - 9] = (byte) 0xfe;
                ech[hostname - 8] = 0x0d;
                for (byte[] bad : new byte[][]{wrong, fragment, ech, ascii("plain HTTP")}) {
                    try (Socket client = open(proxy)) {
                        request(client, ok, 200);
                        client.getOutputStream().write(bad);
                        client.shutdownOutput();
                        ended(client);
                    }
                }
                check(attempts.get() == 0);
                try (Socket client = open(proxy)) {
                    request(client, ok, 200);
                    client.getOutputStream().write(good);
                    try (Socket peer = service.accept()) {
                        peer.setSoTimeout(3000);
                        receive(peer, good);
                        byte[] up = ascii("upload"), down = ascii("download");
                        client.getOutputStream().write(up);
                        receive(peer, up);
                        peer.getOutputStream().write(down);
                        receive(client, down);
                        check(proxy.budget.remaining() == 65536 - good.length - up.length - down.length);
                        proxy.close();
                        ended(peer);
                        ended(client);
                    }
                }
            }
            try (UsbProxy proxy = proxy(connector, 15, good.length + 1)) {
                check(!proxy.password.equals(password));
                proxy.start();
                try (Socket client = open(proxy)) {
                    request(client, valid(proxy), 200);
                    client.getOutputStream().write(good);
                    try (Socket peer = service.accept()) {
                        peer.setSoTimeout(3000);
                        receive(peer, good);
                        peer.getOutputStream().write(ascii("too large"));
                        ended(client);
                        check(proxy.closed);
                    }
                }
            }
            try (UsbProxy proxy = proxy(connector, 1, 8192)) {
                proxy.start();
                try (Socket client = open(proxy)) {
                    ended(client);
                    check(proxy.closed);
                }
            }
            try (UsbProxy proxy = proxy((socket, pin) -> {
                throw new IOException("No mobile network");
            }, 10, 8192)) {
                proxy.start();
                try (Socket client = open(proxy)) {
                    request(client, valid(proxy), 200);
                    client.getOutputStream().write(good);
                    ended(client);
                    check(proxy.closed);
                }
            }
            check(attempts.get() == 2);
        }
        System.out.println("USB proxy loopback OK");
    }
}
