// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.usb;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import org.proxyworkbench.vpn.servers.Pool;

/** One reviewed target. No DNS, HTTP headers, or credentials cross the proxy hop. */
final class UsbProtocol {
    final String host, address;

    UsbProtocol(String host, String address) {
        if (!Pool.validDomain(host)
                || host.matches(".*\\.(internal|lan|private|localdomain|corp|home|intranet|arpa)")
                || host.matches("metadata\\.(goog|azure\\.com|oraclecloud\\.com|tencentyun\\.com|"
                    + "hetzner\\.cloud|platformequinix\\.com|packet\\.net)|kubernetes\\.default\\.svc")
                || "147.75.207.207".equals(address)) throw new IllegalArgumentException();
        this.host = host;
        this.address = Pool.address(address);
    }

    InetSocketAddress destination() throws IOException {
        String[] octets = address.split("\\.");
        byte[] ip = new byte[4];
        for (int i = 0; i < 4; i++) ip[i] = (byte) Integer.parseInt(octets[i]);
        return new InetSocketAddress(InetAddress.getByAddress(ip), 443);
    }

    static byte[] ascii(String text) {
        return text.getBytes(StandardCharsets.US_ASCII);
    }

    static final String FORBIDDEN = "403 Forbidden";
    static final String AUTH = "407 Proxy Authentication Required\r\n"
        + "Proxy-Authenticate: Basic realm=\"proxy\"";

    private static final class Request {
        final String auth;
        final boolean target;
        Request(String auth, boolean target) {
            this.auth = auth;
            this.target = target;
        }
    }

    private Request credentials(InputStream input) throws IOException {
        StringBuilder head = new StringBuilder();
        while (true) {
            int b = input.read();
            if (head.length() >= 8192 || (b < 32 && b != '\r' && b != '\n') || b > 126) return null;
            head.append((char) b);
            int n = head.length();
            if (n >= 4 && b == '\n' && head.substring(n - 4).equals("\r\n\r\n")) break;
        }
        String[] lines = head.toString().split("\r\n");
        String request = "CONNECT " + host + ":443 HTTP/1.";
        if (lines.length == 0 || !lines[0].startsWith("CONNECT ")) return null;
        // A different reply for the right host would let another app guess the destination.
        boolean target = lines[0].equals(request + "1") || lines[0].equals(request + "0");
        Set<String> fields = new HashSet<>();
        String auth = "";
        for (int i = 1; i < lines.length; i++) {
            int colon = lines[i].indexOf(':');
            if (colon <= 0 || lines[i].contains("\r") || lines[i].contains("\n")) return null;
            String key = lines[i].substring(0, colon).toLowerCase(Locale.ROOT);
            if (!key.matches("[a-z0-9-]+") || !fields.add(key)
                    || key.matches("content-length|transfer-encoding|trailer|upgrade|expect")) return null;
            String value = lines[i].substring(colon + 1).trim();
            if (key.equals("host") && !value.equals(host + ":443") && !value.equals(host)) target = false;
            if (key.equals("proxy-authorization")) auth = value;
        }
        if (!fields.contains("host")) return null;
        return new Request(auth, target);
    }

    private String proof(String role, String password, String client, String server) throws IOException {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(ascii(password), "HmacSHA256"));
            String context = "workbench-usb-v1\n" + role + "\n" + host + "\n" + address
                + "\n443\n" + client + "\n" + server;
            return Base64.getUrlEncoder().withoutPadding().encodeToString(mac.doFinal(ascii(context)));
        } catch (GeneralSecurityException ex) {
            throw new IOException();
        }
    }

    String refusal(InputStream input, OutputStream output, String password) throws IOException {
        Request request = credentials(input);
        if (request == null) return FORBIDDEN;
        String auth = request.auth;
        // The dedicated checker verifies this listener before answering.
        // A new server nonce is valid only on the same pending connection.
        if (auth.matches("WorkbenchUSB [A-Za-z0-9_-]{43}")) {
            String client = auth.substring("WorkbenchUSB ".length());
            byte[] random = new byte[32];
            new SecureRandom().nextBytes(random);
            String nonce = Base64.getUrlEncoder().withoutPadding().encodeToString(random);
            String signed = proof("phone", password, client, nonce);
            output.write(ascii("HTTP/1.1 407 Proxy Authentication Required\r\n"
                + "Proxy-Authenticate: WorkbenchUSB " + nonce + "." + signed
                + "\r\nContent-Length: 0\r\n\r\n"));
            output.flush();
            Request answer = credentials(input);
            String clientProof = "WorkbenchUSB " + proof("computer", password, client, nonce);
            return answer != null && MessageDigest.isEqual(ascii(answer.auth), ascii(clientProof))
                && request.target && answer.target ? null : FORBIDDEN;
        }
        String expected = "Basic " + Base64.getEncoder().encodeToString(ascii("workbench:" + password));
        if (!MessageDigest.isEqual(ascii(expected), ascii(auth))) return AUTH;
        return request.target ? null : FORBIDDEN;
    }

    private static void require(boolean valid) throws IOException {
        if (!valid) throw new IOException();
    }

    private static int size(ByteBuffer data) {
        return data.getShort() & 65535;
    }

    private static void skip(ByteBuffer data, int count) throws IOException {
        require(count <= data.remaining());
        data.position(data.position() + count);
    }

    /** Accept exactly one complete ClientHello with one clear, matching host_name. */
    byte[] hello(DataInputStream input) throws IOException {
        int type = input.readUnsignedByte();
        int version = input.readUnsignedShort();
        int length = input.readUnsignedShort();
        require(type == 22 && (version == 0x0301 || version == 0x0303) && length >= 42 && length <= 16384);
        ByteBuffer data = ByteBuffer.allocate(5 + length);
        data.put((byte) type).putShort((short) version).putShort((short) length);
        input.readFully(data.array(), 5, length);
        try {
            require(data.getInt() == 0x01000000 + length - 4 && size(data) == 0x0303);
            skip(data, 32);
            int session = data.get() & 255;
            require(session <= 32);
            skip(data, session);
            int suites = size(data);
            require(suites >= 2 && suites % 2 == 0);
            skip(data, suites);
            int methods = data.get() & 255;
            require(methods > 0);
            skip(data, methods);
            require(size(data) == data.remaining());
            Set<Integer> seen = new HashSet<>();
            while (data.hasRemaining()) {
                int kind = size(data), count = size(data);
                require(seen.add(kind) && kind != 0xfe0d);
                if (kind == 0) {
                    require(count == host.length() + 5 && size(data) == host.length() + 3
                        && data.get() == 0 && size(data) == host.length());
                    for (byte b : ascii(host)) require(data.get() == b);
                } else skip(data, count);
            }
            require(seen.contains(0));
            return data.array();
        } catch (java.nio.BufferUnderflowException invalid) {
            throw new IOException();
        }
    }
}
