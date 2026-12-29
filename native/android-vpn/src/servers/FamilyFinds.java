// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.BufferedInputStream;
import java.io.ByteArrayInputStream;
import java.io.Closeable;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.URI;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import org.proxyworkbench.vpn.state.Json;

/**
 * Servers from public lists that have worked today, once from one device of a family to another in the same home network. The
 * other side for a computer is proxy_workbench/unblock/sharing/family_lan.py. Own servers never travel this way.
 *
 * PW1 is the code of a computer: its address, the SHA-256 of its certificate and a password, over TLS. PW2 is the code of a
 * phone: its address, the path of a LocalPage and a key. The page is not encrypted, so its only file is, with AES-128-GCM.
 */
public final class FamilyFinds {
    public static final int MOST = 8;
    public static final long LIMIT_MS = 5 * 60_000L;
    private static final String FILE = "finds.bin";
    private static final byte[] SEAL = "proxy-workbench/finds/v2".getBytes(StandardCharsets.US_ASCII);
    private static final Pattern CODE = Pattern.compile("(?<![A-Za-z0-9_-])(?:PW1-[A-Za-z0-9_-]{66}|PW2-[A-Za-z0-9_-]{46})(?![A-Za-z0-9_-])"),
        SIZE = Pattern.compile("\r\ncontent-length: *([0-9]{1,6})\r\n");
    private static final int MAX = 64 << 10, WAIT_MS = 5000, READ_MS = 8000;

    private FamilyFinds() { }

    public static boolean recognized(String text) { return CODE.matcher(text.trim()).matches(); }

    /** The code inside a message, or null. */
    public static String find(String message) {
        Matcher code = CODE.matcher(message);
        return code.find() ? code.group() : null;
    }

    private static OpenNodes.Failure bad() { return new OpenNodes.Failure("family_code"); }

    // ---- To give ----

    /** One file for one device. It closes after that, after five minutes or with close(). */
    public static final class Offer implements Closeable {
        public final String code;
        public final int count;
        private final LocalPage page;

        private Offer(String code, int count, LocalPage page) {
            this.code = code;
            this.count = count;
            this.page = page;
        }

        public boolean running() { return page.running(); }
        public boolean taken() { return page.taken() > 0; }
        public long leftMs() { return page.leftMs(); }
        @Override public void close() { page.close(); }
    }

    /** `place` is the address of this phone in the home network. `changed` runs on another thread when the page has closed. */
    public static Offer offer(InetAddress place, List<OpenNodes.Node> nodes, SecureRandom random, Runnable changed)
            throws IOException, GeneralSecurityException {
        if (nodes.isEmpty() || nodes.size() > MOST) throw new OpenNodes.Failure("family_empty");
        List<Object> rows = new ArrayList<>(), numbers = new ArrayList<>();
        for (OpenNodes.Node node : nodes) {
            numbers.add((long) rows.size());
            rows.add(node.outbound());
        }
        Map<String, Object> document = new LinkedHashMap<>();
        document.put("pwbpool", 2L);
        document.put("nodes", rows);
        document.put("public", numbers);
        byte[] key = new byte[16], nonce = new byte[12];
        random.nextBytes(key);
        random.nextBytes(nonce);
        byte[] secret = cipher(Cipher.ENCRYPT_MODE, key, nonce).doFinal(Json.text(document).getBytes(StandardCharsets.US_ASCII));
        byte[] sealed = ByteBuffer.allocate(nonce.length + secret.length).put(nonce).put(secret).array();
        if (sealed.length > MAX) throw new OpenNodes.Failure("too_large");
        AtomicReference<LocalPage> opened = new AtomicReference<>();
        LocalPage page = new LocalPage(place, Collections.singletonList(new LocalPage.Item(FILE, LocalPage.FILE, sealed.length,
            () -> new ByteArrayInputStream(sealed))), LIMIT_MS, random, () -> {
                LocalPage current = opened.get();
                if (current == null) return;
                if (current.running()) current.close(); // the only file has left. This comes back here once more
                else changed.run();
            });
        opened.set(page);
        URI url = URI.create(page.url());
        byte[] path = url.getPath().replace("/", "").getBytes(StandardCharsets.US_ASCII);
        byte[] code = ByteBuffer.allocate(6 + path.length + key.length).put(place.getAddress()).putShort((short) url.getPort()).put(path).put(key).array();
        return new Offer("PW2-" + Base64.getUrlEncoder().withoutPadding().encodeToString(code), nodes.size(), page);
    }

    private static Cipher cipher(int mode, byte[] key, byte[] nonce) throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
        cipher.updateAAD(SEAL);
        return cipher;
    }

    // ---- To take ----

    /** Asks the device that shows this code, only when it is in the same home network. Everything it gives counts as a stranger's. */
    public static OpenNodes.Import receive(String code) {
        try {
            InetAddress peer = InetAddress.getByAddress(Arrays.copyOf(unpack(code), 4));
            if (!peer.isSiteLocalAddress()) throw bad();
            return fetch(code, place(peer));
        } catch (IOException | GeneralSecurityException gone) { throw bad(); }
    }

    private static byte[] unpack(String code) {
        if (!recognized(code)) throw bad();
        return Base64.getUrlDecoder().decode(code.trim().substring(4));
    }

    static OpenNodes.Import fetch(String code, InetAddress local) throws IOException, GeneralSecurityException {
        byte[] data = unpack(code);
        InetAddress peer = InetAddress.getByAddress(Arrays.copyOf(data, 4));
        int port = (data[4] & 255) << 8 | data[5] & 255;
        if (port < 1024) throw bad();
        String host = peer.getHostAddress() + ":" + port;
        try (Socket socket = new Socket()) {
            socket.bind(new InetSocketAddress(local, 0)); // through this network, and never through another one
            socket.connect(new InetSocketAddress(peer, port), WAIT_MS);
            socket.setSoTimeout(READ_MS);
            String text;
            if (code.trim().startsWith("PW2-")) {
                String path = new String(data, 6, 12, StandardCharsets.US_ASCII);
                if (!path.matches("[a-z0-9]{12}")) throw bad();
                byte[] sealed = ask(socket, "GET /" + path + "/" + FILE + " HTTP/1.1\r\nHost: " + host + "\r\nConnection: close\r\n\r\n");
                if (sealed.length < 29) throw bad();
                byte[] plain = cipher(Cipher.DECRYPT_MODE, Arrays.copyOfRange(data, 18, 34), Arrays.copyOf(sealed, 12)).doFinal(sealed, 12, sealed.length - 12);
                text = new String(plain, StandardCharsets.US_ASCII);
            } else {
                String password = new String(data, 38, 11, StandardCharsets.US_ASCII);
                if (!password.matches("[A-Z0-9]{5}-[A-Z0-9]{5}")) throw bad();
                SSLContext context = SSLContext.getInstance("TLS");
                context.init(null, new TrustManager[]{new Pinned(Arrays.copyOfRange(data, 6, 38))}, null);
                try (SSLSocket secure = (SSLSocket) context.getSocketFactory().createSocket(socket, peer.getHostAddress(), port, true)) {
                    secure.startHandshake(); // the password leaves only after the certificate was compared
                    byte[] retry = new byte[15];
                    new SecureRandom().nextBytes(retry);
                    String body = "{\"code\":\"" + password + "\",\"retry\":\"" + Base64.getUrlEncoder().encodeToString(retry) + "\"}";
                    byte[] links = ask(secure, "POST /open HTTP/1.0\r\nHost: " + host + "\r\nContent-Type: application/json\r\nContent-Length: "
                        + body.length() + "\r\n\r\n" + body);
                    text = String.join("\n", Json.strings(Json.read("{\"links\":" + new String(links, StandardCharsets.US_ASCII) + "}"), "links"));
                }
            }
            OpenNodes.Import found = OpenNodes.parse(text);
            if (found.subscription != null || found.nodes.size() > MOST) throw bad();
            return found.ofStrangers();
        }
    }

    private static byte[] ask(Socket socket, String request) throws IOException {
        socket.getOutputStream().write(request.getBytes(StandardCharsets.US_ASCII));
        socket.getOutputStream().flush();
        InputStream input = new BufferedInputStream(socket.getInputStream());
        StringBuilder head = new StringBuilder();
        while (head.indexOf("\r\n\r\n") < 0) {
            int next = input.read();
            if (next < 0 || head.length() > 4096) throw bad();
            head.append((char) next);
        }
        String text = head.toString().toLowerCase(Locale.ROOT);
        Matcher size = SIZE.matcher(text);
        if (!text.startsWith("http/1.0 200 ") && !text.startsWith("http/1.1 200 ") || !size.find()) throw bad();
        int length = Integer.parseInt(size.group(1));
        if (length < 1 || length > MAX) throw bad();
        byte[] body = new byte[length];
        new DataInputStream(input).readFully(body);
        return body;
    }

    /** The address of this phone in the network of the other device. A tunnel and mobile data are no home network. */
    static InetAddress place(InetAddress peer) throws IOException {
        for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces())) {
            if (!card.isUp() || card.isLoopback() || card.isPointToPoint()) continue;
            for (InterfaceAddress own : card.getInterfaceAddresses()) {
                InetAddress address = own.getAddress();
                int bits = own.getNetworkPrefixLength();
                if (!(address instanceof Inet4Address) || bits < 22 || bits > 30 || address.equals(peer)) continue;
                if (((number(address) ^ number(peer)) & -1 << 32 - bits) == 0) return address;
            }
        }
        throw new OpenNodes.Failure("family_network");
    }

    private static int number(InetAddress address) { return ByteBuffer.wrap(address.getAddress()).getInt(); }

    /** The certificate was made for this one transfer, and its hash is in the code that the person has scanned. */
    private static final class Pinned implements X509TrustManager {
        private final byte[] pin;

        Pinned(byte[] pin) { this.pin = pin; }

        @Override public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException { throw new CertificateException(); }

        @Override public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
            byte[] found;
            try { found = MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded()); }
            catch (GeneralSecurityException impossible) { throw new CertificateException(impossible); }
            if (!MessageDigest.isEqual(found, pin)) throw new CertificateException();
        }

        @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
    }
}
