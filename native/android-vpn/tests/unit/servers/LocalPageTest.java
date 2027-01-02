// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.ByteArrayInputStream;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicInteger;

public final class LocalPageTest {
    public static void main(String[] args) throws Exception {
        InetAddress phone = InetAddress.getByName("192.168.42.1");
        InetAddress loop = InetAddress.getByName("127.0.0.1");
        for (InetAddress address : new InetAddress[]{phone, loop, InetAddress.getByName("203.0.113.8")})
            if (LocalPage.neighbour(phone, address)) throw new AssertionError("not a neighbour");
        for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces())) {
            for (InetAddress assigned : Collections.list(card.getInetAddresses())) {
                if (!assigned.isLoopbackAddress() && LocalPage.neighbour(phone, assigned))
                    throw new AssertionError("own address accepted as neighbour");
            }
        }
        InetAddress remote = null;
        for (String candidate : new String[]{"192.168.42.9", "10.254.254.9", "172.31.254.9"}) {
            InetAddress addr = InetAddress.getByName(candidate);
            if (!addr.equals(phone) && NetworkInterface.getByInetAddress(addr) == null) {
                remote = addr;
                break;
            }
        }
        if (remote == null || !LocalPage.neighbour(phone, remote))
            throw new AssertionError("neighbour address rejected");
        AtomicInteger opened = new AtomicInteger();
        byte[] data = "203.0.113.8".getBytes(StandardCharsets.US_ASCII);
        LocalPage.Item item = new LocalPage.Item("test.pwb", LocalPage.FILE, data.length, () -> {
            opened.incrementAndGet();
            return new ByteArrayInputStream(data);
        });
        try (LocalPage page = new LocalPage(loop, Collections.singletonList(item), 60_000, new SecureRandom(), () -> { })) {
            URI url = URI.create(page.url());
            for (String path : new String[]{"/", "/test.pwb", "/unknown/test.pwb"}) {
                try (Socket peer = new Socket(loop, url.getPort())) {
                    peer.setSoTimeout(5000);
                    String query = "GET " + path + " HTTP/1.1\r\nHost: " + url.getAuthority() + "\r\n\r\n";
                    peer.getOutputStream().write(query.getBytes(StandardCharsets.US_ASCII));
                    String reply = new String(peer.getInputStream().readNBytes(1024), StandardCharsets.US_ASCII);
                    if (!reply.startsWith("HTTP/1.1 404 ") || reply.length() == 1024 || reply.contains("test.pwb")
                            || reply.contains("203.0.113.8") || reply.contains(url.getPath()) || opened.get() != 0)
                        throw new AssertionError("file visible without permission");
                }
            }
            for (String bad : new String[]{
                "GET " + url.getPath() + " HTTP/1.1\r\nHost: evil.example\r\n\r\n",
                "POST / HTTP/1.1\r\nHost: " + url.getAuthority() + "\r\n\r\n",
            }) {
                try (Socket peer = new Socket(loop, url.getPort())) {
                    peer.setSoTimeout(5000);
                    peer.getOutputStream().write(bad.getBytes(StandardCharsets.US_ASCII));
                    String reply = new String(peer.getInputStream().readNBytes(1024), StandardCharsets.US_ASCII);
                    if (!reply.startsWith("HTTP/1.1 400 ") || reply.length() == 1024 || reply.contains("test.pwb")
                            || reply.contains("203.0.113.8") || reply.contains(url.getPath()) || opened.get() != 0)
                        throw new AssertionError("bad request accepted or leaked details");
                }
            }
        }
        text(loop);
        devices(loop);
        System.out.println("Local file access checks OK");
    }

    private static String ask(InetAddress loop, URI url, String head, String body) throws Exception {
        try (Socket peer = new Socket(loop, url.getPort())) {
            peer.setSoTimeout(5000);
            peer.getOutputStream().write((head + " HTTP/1.1\r\nHost: " + url.getAuthority() + "\r\nContent-Length: " + body.length() + "\r\n\r\n" + body)
                .getBytes(StandardCharsets.US_ASCII));
            return new String(peer.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    /** The page of a phone for a TV box: first the package that was chosen, then the one of the phone itself, each with its device. */
    private static void devices(InetAddress loop) throws Exception {
        org.proxyworkbench.vpn.state.Texts.use("en");
        byte[] box = "for the box".getBytes(StandardCharsets.US_ASCII), phone = "for a phone".getBytes(StandardCharsets.US_ASCII);
        java.util.List<LocalPage.Item> items = java.util.Arrays.asList(
            new LocalPage.Item("workbench-vpn-4.8.0-android-armv7.apk", LocalPage.APK, box.length, () -> new ByteArrayInputStream(box), 120L << 20),
            new LocalPage.Item("workbench-vpn-4.8.0-android-arm64.apk", LocalPage.APK, phone.length, () -> new ByteArrayInputStream(phone)));
        try (LocalPage page = new LocalPage(loop, items, 60_000, new SecureRandom(), () -> { })) {
            URI url = URI.create(page.url());
            String text = ask(loop, url, "GET " + url.getPath(), "");
            int first = text.indexOf("1. <b>A TV, a TV box or an old phone</b>"), second = text.indexOf("2. <b>A phone or tablet</b>");
            if (first < 0 || second < first || text.contains("ARM64") || text.indexOf("about 120 MB") < first || text.indexOf("about 120 MB") > second
                    || text.indexOf("only if Android says") < second) throw new AssertionError("The page: " + text);
            String file = ask(loop, url, "GET " + url.getPath() + "workbench-vpn-4.8.0-android-armv7.apk", "");
            if (!file.startsWith("HTTP/1.1 200 ") || !file.endsWith("for the box")) throw new AssertionError("The file: " + file);
        }
    }

    /** A phone sends the line of a server to a television. */
    private static void text(InetAddress loop) throws Exception {
        org.proxyworkbench.vpn.state.Texts.use("en");
        java.util.concurrent.BlockingQueue<String> got = new java.util.concurrent.LinkedBlockingQueue<>();
        try (LocalPage page = new LocalPage(loop, got::add, 60_000, new SecureRandom(), () -> { })) {
            URI url = URI.create(page.url());
            String form = ask(loop, url, "GET " + url.getPath(), "");
            if (!form.startsWith("HTTP/1.1 200 ") || !form.contains("<form method=\"post\" action=\"" + url.getPath() + "\">")
                    || !form.contains("<textarea id=\"t\" name=\"t\"") || !form.contains("form-action 'self'") || form.contains("<script"))
                throw new AssertionError("The form: " + form);
            String sent = ask(loop, url, "POST " + url.getPath(), "t=trojan%3A%2F%2Fpass%2Bword%40203.0.113.7%3A443%23One+two%0D%0A203.0.113.8%3A8000");
            String text = got.poll(5, java.util.concurrent.TimeUnit.SECONDS);
            if (!sent.startsWith("HTTP/1.1 200 ") || !sent.contains("class=\"sent\" role") || sent.contains("203.0.113.7")
                    || !"trojan://pass+word@203.0.113.7:443#One two\n203.0.113.8:8000".equals(text)) throw new AssertionError("The text: " + text + "\n" + sent);
            // Without the random part of the address, without a text, or with something else than the form of this page.
            if (!ask(loop, url, "POST /", "t=one").startsWith("HTTP/1.1 404 ")) throw new AssertionError("A text without the address");
            for (String body : new String[]{"", "t=", "t=+%0D%0A", "t=%zz", "u=one", "t=one&t=two"})
                if (!ask(loop, url, "POST " + url.getPath(), body).startsWith("HTTP/1.1 400 ")) throw new AssertionError("Taken: " + body);
            if (got.poll(300, java.util.concurrent.TimeUnit.MILLISECONDS) != null) throw new AssertionError("A text that nobody sent");
        }
    }
}
