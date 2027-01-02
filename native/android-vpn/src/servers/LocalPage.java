// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.BufferedInputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.update.OtherDevice;
import org.proxyworkbench.vpn.update.Updates;

/**
 * A page for the phone beside this one, reached through a hotspot and without internet. It offers the APK
 * of this app and, when the person chose keys, a file that stays closed without the password.
 *
 * On a television it works the other way round: the phone sends one text, so that nobody picks the letters of a server with the
 * arrows, see TypeScreen. The text only fills a page there that asks the person.
 *
 * The connection is not encrypted, so nothing secret may be an item, and the page that takes a text says so. The address holds
 * a random part and works for a limited time. Only devices of the same local network are answered.
 */
public final class LocalPage implements Closeable {
    public static final long LIMIT_MS = 15 * 60_000L;
    public static final String APK = "application/vnd.android.package-archive", FILE = "application/octet-stream";
    private static final int CONNECTIONS = 6, MAX_HEAD = 8 << 10, MAX_TEXT = 512 << 10;

    public interface Body { InputStream open() throws IOException; }

    /** Gets the text of the phone, on a thread of the page. */
    public interface Taker { void take(String text); }

    public static final class Item {
        final String name, type;
        final long size, space;
        final Body body;
        public Item(String name, String type, long size, Body body) { this(name, type, size, body, 0); }

        /** `space`: the bytes that an app takes on the other device, or zero where nobody has counted them. */
        public Item(String name, String type, long size, Body body, long space) {
            if (!name.matches("[A-Za-z0-9._-]{1,100}") || size <= 0) throw new IllegalArgumentException();
            this.name = name;
            this.type = type;
            this.size = size;
            this.body = body;
            this.space = space;
        }
    }

    private final List<Item> items;
    private final Taker taker; // null where the page only gives out files
    private final ServerSocket server;
    private final String path, host;
    private final long limitMs, started = System.nanoTime();
    private final Runnable changed;
    private final ThreadPoolExecutor workers;
    private final List<Socket> open = Collections.synchronizedList(new ArrayList<>());
    private volatile int taken;
    private volatile boolean closed;

    /** `changed` runs on a thread of the page after a file has left, and once at the end. */
    public LocalPage(InetAddress place, List<Item> items, long limitMs, SecureRandom random, Runnable changed) throws IOException {
        this(place, items, null, limitMs, random, changed);
    }

    /** A page with a field and a button instead of files. */
    public LocalPage(InetAddress place, Taker taker, long limitMs, SecureRandom random, Runnable changed) throws IOException {
        this(place, Collections.emptyList(), taker, limitMs, random, changed);
    }

    private LocalPage(InetAddress place, List<Item> items, Taker taker, long limitMs, SecureRandom random, Runnable changed) throws IOException {
        this.items = Collections.unmodifiableList(new ArrayList<>(items));
        this.taker = taker;
        this.limitMs = limitMs;
        this.changed = changed;
        StringBuilder token = new StringBuilder("/");
        for (int i = 0; i < 12; i++) token.append("abcdefghjkmnpqrstuvwxyz23456789".charAt(random.nextInt(31))); // no similar letters
        path = token.append('/').toString();
        server = new ServerSocket();
        server.bind(new InetSocketAddress(place, 0), 16);
        host = place.getHostAddress() + ":" + server.getLocalPort();
        workers = new ThreadPoolExecutor(CONNECTIONS, CONNECTIONS, 10, TimeUnit.SECONDS, new ArrayBlockingQueue<>(16));
        workers.allowCoreThreadTimeOut(true);
        Thread accept = new Thread(this::accept, "local-page");
        accept.setDaemon(true);
        accept.start();
    }

    /** Addresses where a neighbour can reach this phone, a hotspot first. Mobile data and VPN are left out. */
    /** Whether other devices use the internet of this phone. "wlan1" is a second Wi-Fi on some phones, so it proves nothing. */
    public static boolean hotspot() {
        try {
            for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces()))
                if (shares(card.getName()) && card.isUp())
                    for (InetAddress address : Collections.list(card.getInetAddresses())) if (address instanceof Inet4Address && address.isSiteLocalAddress()) return true;
        } catch (IOException unavailable) { /* nothing is claimed */ }
        return false;
    }

    static boolean shares(String card) { return card.toLowerCase(Locale.ROOT).matches("(?:ap|swlan|softap|rndis|bt-pan).*"); }

    public static List<InetAddress> places() {
        List<InetAddress> hotspots = new ArrayList<>(), others = new ArrayList<>();
        try {
            for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                String name = card.getName().toLowerCase(Locale.ROOT);
                if (!card.isUp() || card.isLoopback() || card.isPointToPoint() || name.matches("(?:tun|rmnet|ccmni|wwan|pdp|ppp|dummy).*")) continue;
                for (InetAddress address : Collections.list(card.getInetAddresses()))
                    if (address instanceof Inet4Address && address.isSiteLocalAddress())
                        (shares(name) || name.startsWith("wlan1") ? hotspots : others).add(address);
            }
        } catch (IOException unavailable) { /* No place to offer. */ }
        hotspots.addAll(others);
        return hotspots;
    }

    public String url() { return "http://" + host + path; }
    public int taken() { return taken; }
    public boolean running() { return !closed; }
    public long leftMs() { return Math.max(0, limitMs - (System.nanoTime() - started) / 1_000_000); }

    static boolean neighbour(InetAddress local, InetAddress from) {
        if (local.isLoopbackAddress()) return from.isLoopbackAddress(); // isolated JVM listener
        if (!from.isSiteLocalAddress() || local.equals(from)) return false;
        try { return NetworkInterface.getByInetAddress(from) == null; }
        catch (IOException | SecurityException unavailable) { return false; }
    }

    private void accept() {
        try {
            while (!closed && leftMs() > 0) {
                server.setSoTimeout((int) Math.max(1, Math.min(leftMs(), 60_000)));
                Socket peer;
                try { peer = server.accept(); }
                catch (java.net.SocketTimeoutException quiet) { continue; }
                InetAddress from = peer.getInetAddress();
                if (!neighbour(peer.getLocalAddress(), from)) {
                    peer.close();
                    continue;
                }
                open.add(peer);
                try { workers.execute(() -> serve(peer)); }
                catch (java.util.concurrent.RejectedExecutionException busy) { end(peer); }
            }
        } catch (IOException ended) { /* close() was called. */ }
        close();
    }

    private void end(Socket peer) {
        open.remove(peer);
        try { peer.close(); }
        catch (IOException ignored) { }
    }

    private void serve(Socket peer) {
        try {
            peer.setSoTimeout(20_000);
            InputStream input = new BufferedInputStream(peer.getInputStream());
            StringBuilder head = new StringBuilder();
            while (head.indexOf("\r\n\r\n") < 0) {
                int next = input.read();
                if (next < 0 || head.length() > MAX_HEAD) return;
                head.append((char) next);
            }
            answer(input, peer.getOutputStream(), head.toString().split("\r\n", -1)); // never empty, whatever came
        } catch (IOException | RuntimeException gone) {
            // The phone went away and may ask again. An exception out of here would stop the app and its VPN.
        } finally {
            end(peer);
        }
    }

    private void answer(InputStream input, OutputStream output, String[] head) throws IOException {
        String[] request = head[0].split(" ", -1);
        boolean ours = false;
        long from = 0;
        int length = 0;
        for (String line : head) {
            if (line.equalsIgnoreCase("Host: " + host)) ours = true; // a page elsewhere cannot make a browser ask for this one
            if (line.toLowerCase(Locale.ROOT).matches("range: bytes=[0-9]{1,15}-")) from = Long.parseLong(line.replaceAll("[^0-9]", ""));
            if (line.toLowerCase(Locale.ROOT).matches("content-length: *[0-9]{1,9}")) length = Integer.parseInt(line.replaceAll("[^0-9]", ""));
        }
        boolean only = request[0].equals("HEAD"), sent = taker != null && request[0].equals("POST");
        if (!ours || request.length != 3 || !only && !sent && !request[0].equals("GET")) {
            write(output, "400 Bad Request", "text/plain", new byte[0], only);
            return;
        }
        if (request[1].equals(path) && sent) {
            String text = length > MAX_TEXT ? "" : field(input, length);
            // First the answer: the television leaves its page as soon as it has the text, and that closes this one.
            write(output, text.isEmpty() ? "400 Bad Request" : "200 OK", "text/html; charset=utf-8",
                form(!text.isEmpty()).getBytes(StandardCharsets.UTF_8), false);
            if (!text.isEmpty()) taker.take(text);
            return;
        }
        if (request[1].equals(path)) {
            write(output, "200 OK", "text/html; charset=utf-8", (taker == null ? page() : form(false)).getBytes(StandardCharsets.UTF_8), only);
            return;
        }
        for (Item item : items) {
            if (!request[1].equals(path + item.name)) continue;
            from = from < item.size ? from : 0; // a phone continues a broken download
            output.write(head(from > 0 ? "206 Partial Content\r\nContent-Range: bytes " + from + "-" + (item.size - 1) + "/" + item.size : "200 OK",
                item.type, item.size - from, "Accept-Ranges: bytes\r\nContent-Disposition: attachment; filename=\"" + item.name + "\"\r\n"));
            if (only) return;
            try (InputStream body = item.body.open()) {
                for (long skipped = 0; skipped < from;) {
                    long step = body.skip(from - skipped);
                    if (step <= 0) throw new IOException();
                    skipped += step;
                }
                byte[] block = new byte[64 << 10];
                long left = item.size - from;
                for (int size; left > 0 && !closed && (size = body.read(block, 0, (int) Math.min(block.length, left))) > 0; left -= size)
                    output.write(block, 0, size);
                output.flush();
                if (left == 0) {
                    synchronized (this) { taken++; }
                    changed.run();
                }
            }
            return;
        }
        write(output, "404 Not Found", "text/plain", new byte[0], only);
    }

    private static byte[] head(String status, String type, long size, String more) {
        return ("HTTP/1.1 " + status + "\r\nContent-Type: " + type + "\r\nContent-Length: " + size + "\r\n" + more
            + "Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n"
            + "Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; form-action 'self'\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII);
    }

    private static void write(OutputStream output, String status, String type, byte[] body, boolean only) throws IOException {
        output.write(head(status, type, body.length, ""));
        if (!only) output.write(body);
        output.flush();
    }

    /** The only field of the form, as a browser sends it: t=... Nothing where it is empty, broken or cut short. */
    private static String field(InputStream input, int size) throws IOException {
        byte[] body = new byte[size];
        for (int at = 0, step; at < size; at += step) if ((step = input.read(body, at, size - at)) < 0) return "";
        String text = new String(body, StandardCharsets.US_ASCII);
        if (!text.startsWith("t=") || text.indexOf('&') >= 0) return "";
        try { return java.net.URLDecoder.decode(text.substring(2), "UTF-8").replace("\r\n", "\n").trim(); }
        catch (IllegalArgumentException broken) { return ""; }
    }

    /** What the phone shows for a television. Without a script, so any browser can show it. */
    private String form(boolean sent) {
        StringBuilder text = top();
        if (sent) text.append("<p class=\"sent\" role=\"status\">").append(Lang.t("tv_phone_sent")).append("</p>");
        return text.append("<form method=\"post\" action=\"").append(path).append("\"><label for=\"t\">").append(Lang.t("own_line"))
            .append("</label><textarea id=\"t\" name=\"t\" rows=\"6\" dir=\"ltr\" required autocapitalize=\"off\" autocomplete=\"off\" spellcheck=\"false\"></textarea><button>")
            .append(Lang.t("tv_phone_send")).append("</button></form><p>").append(Lang.t("tv_phone_safe")).append("</p></html>").toString();
    }

    private StringBuilder top() {
        return new StringBuilder("<!doctype html><html lang=\"").append(Lang.t("language_code"))
            .append("\"><meta charset=\"utf-8\"><meta name=\"color-scheme\" content=\"dark\"><meta name=\"viewport\" content=\"width=device-width\"><title>Workbench VPN</title><style>"
                + "html{color-scheme:dark;background:#080c12}body{font:18px/1.5 sans-serif;margin:auto;max-width:34em;padding:1em;color:#f1f4f9}"
                + "a{display:block;margin:.6em 0;padding:.9em;border-radius:10px;background:#7cacf8;color:#062e6f;text-align:center;overflow-wrap:anywhere}"
                + "textarea,button{display:block;box-sizing:border-box;width:100%;margin:.6em 0;padding:.9em;border-radius:10px;font:inherit}"
                + "textarea{background:#0c1518;color:#f1f4f9;border:1px solid #4d697e}button{background:#7cacf8;color:#062e6f;border:0;font-weight:700}.sent{color:#36f1b0;font-weight:700}"
                + "</style><h1>Workbench VPN</h1>");
    }

    private String page() {
        StringBuilder text = top();
        int step = 1;
        boolean second = false; // a package for another device stands below the one that the owner of the phone has chosen
        for (Item item : items) {
            boolean app = item.type.equals(APK);
            OtherDevice.Kind kind = app ? OtherDevice.of(item.name) : null;
            text.append("<p>").append(step++).append(". ");
            if (kind != null) text.append("<b>").append(Lang.t(kind.text())).append("</b><br>");
            text.append(app ? Lang.t(second ? "page_app_other" : "page_app") : Lang.t("page_keys"));
            if (item.space > 0) text.append(' ').append(Lang.t("page_app_space", Lang.size(item.space)));
            second |= app;
            text.append("</p><a href=\"").append(item.name).append("\">").append(Lang.t(app ? "page_app_button" : "page_keys_button"))
                .append(" · ").append(Lang.size(item.size)).append("</a>");
        }
        text.append("<p>").append(Lang.t("project_source")).append(": ").append(Updates.PROJECT.substring("https://".length())).append("</p>"); // to type later, here is no internet
        return text.append("</html>").toString();
    }

    @Override public void close() {
        synchronized (this) {
            if (closed) return;
            closed = true;
        }
        try { server.close(); }
        catch (IOException ignored) { }
        for (Socket peer : new ArrayList<>(open)) end(peer);
        workers.shutdownNow();
        changed.run();
    }
}
