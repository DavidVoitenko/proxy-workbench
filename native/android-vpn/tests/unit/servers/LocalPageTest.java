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
        System.out.println("Local file access checks OK");
    }
}
