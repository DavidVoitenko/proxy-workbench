// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Pure session-only state and protocol helpers for sharing the phone VPN with a
 * TV, console or tablet on the same Wi-Fi or phone hotspot. No Android imports.
 */
public final class Beside {
    public static final int DEFAULT_PORT = 8899;
    public static final int MAX_ASKING = 16;
    public static final int MAX_ALLOWED = 32;
    private static final long START_TIMEOUT_MS = 15_000;

    public static final String ACTION_START = "start";
    public static final String ACTION_STOP = "stop";
    public static final String ACTION_ALLOW = "allow";
    public static final String ACTION_REVOKE = "revoke";

    public static final String EVENT_STARTED = "started";
    public static final String EVENT_STOPPED = "stopped";
    public static final String EVENT_ASK = "ask";
    public static final String EVENT_ERROR = "error";

    public static final String CODE_NO_CARRIER = "no_carrier";
    public static final String CODE_INVALID_HOST = "invalid_host";
    public static final String CODE_PORT_UNAVAILABLE = "port_unavailable";
    public static final String CODE_ENDED = "ended";
    public static final String CODE_STOPPED = "stopped";

    public enum Phase { OFF, STARTING, ON }

    public static final class Snapshot {
        public final Phase phase;
        public final String host;
        public final int port;
        public final List<String> allowed;
        public final List<String> asking;
        public final String error;
        public final boolean waiting;
        public final long generation;

        Snapshot(Phase phase, String host, int port, List<String> allowed, List<String> asking, String error, boolean waiting, long generation) {
            this.phase = phase;
            this.host = host;
            this.port = port;
            this.allowed = Collections.unmodifiableList(new ArrayList<>(allowed));
            this.asking = Collections.unmodifiableList(new ArrayList<>(asking));
            this.error = error;
            this.waiting = waiting;
            this.generation = generation;
        }

        public boolean on() { return phase == Phase.ON; }
        public boolean busy() { return phase == Phase.STARTING; }
    }

    private Phase phase = Phase.OFF;
    private String host = "";
    private int port, requestedPort;
    private long startingAt, generation;
    private final Set<String> allowed = new LinkedHashSet<>();
    private final Set<String> asking = new LinkedHashSet<>();
    private String error = "";
    private String apkPath = "";
    private String apkName = "";
    private String resumeHost = "";
    private int resumePort;
    private String resumeApkPath = "";
    private String resumeApkName = "";
    private final Set<String> resumeAllowed = new LinkedHashSet<>();

    public synchronized Snapshot snapshot() {
        return new Snapshot(phase, hasPendingResume() ? resumeHost : host, port, new ArrayList<>(allowed), new ArrayList<>(asking), error, hasPendingResume(), generation);
    }

    /** True only when an open session with a carrying server is connected. */
    public static boolean canShare(boolean openSession, Health health, boolean alone) {
        return openSession && !alone && health != null && health.state == Health.State.CONNECTED;
    }

    /** True while an open session with servers is connected or switching between servers. */
    public static boolean keepSharing(boolean openSession, Health health, boolean alone) {
        return openSession && !alone && health != null && (health.state == Health.State.CONNECTED || health.busy());
    }

    /** True strictly for RFC 1918 private IPv4 literals. */
    public static boolean isPrivateIpv4(String raw) {
        if (raw == null || raw.length() > 32) return false;
        String text = raw.trim();
        String[] parts = text.split("\\.", -1);
        if (parts.length != 4) return false;
        int[] o = new int[4];
        for (int i = 0; i < 4; i++) {
            String part = parts[i];
            if (part.isEmpty() || part.length() > 3) return false;
            if (part.length() > 1 && part.charAt(0) == '0') return false;
            int value = 0;
            for (int j = 0; j < part.length(); j++) {
                char c = part.charAt(j);
                if (c < '0' || c > '9') return false;
                value = value * 10 + (c - '0');
            }
            if (value > 255) return false;
            o[i] = value;
        }
        return o[0] == 10
            || (o[0] == 172 && o[1] >= 16 && o[1] <= 31)
            || (o[0] == 192 && o[1] == 168);
    }

    public static boolean isHotspotInterface(String name) {
        if (name == null) return false;
        return name.toLowerCase(Locale.ROOT).matches("(?:ap|swlan|softap|rndis|bt-pan).*");
    }

    public static boolean isLocalInterface(String name) {
        if (name == null || name.isEmpty()) return false;
        String lower = name.toLowerCase(Locale.ROOT);
        return !lower.matches("(?:tun|tap|rmnet|ccmni|wwan|pdp|ppp|dummy|lo).*");
    }

    /** Local RFC 1918 IPv4 addresses on active Wi-Fi or hotspot interfaces, hotspots first. */
    public static List<String> localAddresses() {
        List<String> hotspots = new ArrayList<>();
        List<String> others = new ArrayList<>();
        try {
            for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                String name = card.getName();
                if (!card.isUp() || card.isLoopback() || card.isPointToPoint() || !isLocalInterface(name)) continue;
                boolean hot = isHotspotInterface(name) || name.toLowerCase(Locale.ROOT).startsWith("wlan1");
                for (InetAddress address : Collections.list(card.getInetAddresses())) {
                    if (!(address instanceof Inet4Address)) continue;
                    String text = address.getHostAddress();
                    if (!isPrivateIpv4(text)) continue;
                    List<String> target = hot ? hotspots : others;
                    if (!hotspots.contains(text) && !others.contains(text)) target.add(text);
                }
            }
        } catch (Exception unavailable) {
            return Collections.emptyList();
        }
        hotspots.addAll(others);
        return hotspots;
    }

    public static Hotspot link(String host) {
        if (!isPrivateIpv4(host)) return null;
        try {
            NetworkInterface card = NetworkInterface.getByInetAddress(InetAddress.getByName(host.trim()));
            if (card != null && card.isUp() && card.getIndex() > 0 && isLocalInterface(card.getName()))
                return new Hotspot(host, card.getName(), card.getIndex());
        } catch (Exception unavailable) { /* Do not guess. */ }
        return null;
    }

    public static final class Hotspot {
        public final String address, name;
        public final int index;

        Hotspot(String address, String name, int index) {
            this.address = address;
            this.name = name;
            this.index = index;
        }

        void bind(Map<String, Object> command) {
            command.put("interface", name);
            command.put("index", (long) index);
        }
    }

    public static Hotspot addressOn(String name) {
        if (!isHotspotInterface(name)) return null;
        try {
            NetworkInterface card = NetworkInterface.getByName(name);
            if (card != null && card.isUp() && card.getIndex() > 0) for (InetAddress address : Collections.list(card.getInetAddresses())) {
                if (address instanceof Inet4Address && isPrivateIpv4(address.getHostAddress()))
                    return new Hotspot(address.getHostAddress(), name, card.getIndex());
            }
        } catch (Exception unavailable) { /* A hotspot may be restarting. */ }
        return null;
    }

    public static boolean stillAvailable(String host, List<String> current) {
        return host != null && !host.isEmpty() && current != null && current.contains(host);
    }

    /** Transitions to STARTING and returns the JSON command for the core, or null if invalid. */
    public synchronized String begin(String selectedHost, int preferredPort) {
        return begin(selectedHost, preferredPort, "", "");
    }

    /** Transitions to STARTING with optional local APK metadata for Android devices. */
    public synchronized String begin(String selectedHost, int preferredPort, String apkPath, String apkName) {
        return begin(selectedHost, preferredPort, apkPath, apkName, null);
    }

    public synchronized String begin(String selectedHost, int preferredPort, String apkPath, String apkName, Hotspot link) {
        if (!isPrivateIpv4(selectedHost)) {
            error = CODE_INVALID_HOST;
            return null;
        }
        int targetPort = preferredPort > 0 && preferredPort <= 65535 ? preferredPort : DEFAULT_PORT;
        phase = Phase.STARTING;
        generation++;
        startingAt = -1;
        requestedPort = targetPort;
        host = selectedHost.trim();
        port = 0;
        error = "";
        allowed.clear();
        asking.clear();
        clearResumeLocked();
        String safeApkPath = "";
        String safeApkName = "";
        if (apkPath != null && !apkPath.isEmpty() && validApkName(apkName)) {
            safeApkPath = apkPath;
            safeApkName = apkName;
        }
        this.apkPath = safeApkPath;
        this.apkName = safeApkName;
        Map<String, Object> cmd = new java.util.LinkedHashMap<>();
        cmd.put("action", ACTION_START);
        cmd.put("generation", generation);
        cmd.put("host", host);
        cmd.put("port", (long) targetPort);
        if (link != null) link.bind(cmd);
        if (!safeApkPath.isEmpty()) {
            cmd.put("apk_path", safeApkPath);
            cmd.put("apk_name", safeApkName);
        }
        return Json.text(cmd);
    }

    private static boolean validApkName(String name) {
        return name != null && name.matches("[A-Za-z0-9._-]{1,100}\\.apk") && !name.contains("..");
    }

    public synchronized String stopCommand() {
        phase = Phase.OFF;
        host = "";
        port = 0;
        apkPath = "";
        apkName = "";
        allowed.clear();
        asking.clear();
        error = "";
        clearResumeLocked();
        Map<String, Object> cmd = new java.util.LinkedHashMap<>();
        cmd.put("action", ACTION_STOP);
        return Json.text(cmd);
    }

    public synchronized String allowCommand(String address, Snapshot shown) {
        if (shown.generation != generation || !shown.asking.contains(address) || !asking.contains(address)) return null;
        return allowCommand(address);
    }

    synchronized String allowCommand(String address) {
        if (!isPrivateIpv4(address) || phase != Phase.ON) return null;
        String clean = address.trim();
        if (clean.equals(host)) return null;
        if (!allowed.contains(clean) && allowed.size() >= MAX_ALLOWED) return null;
        asking.remove(clean);
        allowed.add(clean);
        Map<String, Object> cmd = new java.util.LinkedHashMap<>();
        cmd.put("action", ACTION_ALLOW);
        cmd.put("address", clean);
        return Json.text(cmd);
    }

    public synchronized void deny(String address) {
        if (address != null) asking.remove(address.trim());
    }

    public synchronized String revokeCommand(String address) {
        if (address == null) return null;
        String clean = address.trim();
        allowed.remove(clean);
        resumeAllowed.remove(clean);
        asking.remove(clean);
        if (!isPrivateIpv4(clean)) return null;
        Map<String, Object> cmd = new java.util.LinkedHashMap<>();
        cmd.put("action", ACTION_REVOKE);
        cmd.put("address", clean);
        return Json.text(cmd);
    }

    public synchronized void reset(String reason) {
        phase = Phase.OFF;
        host = "";
        port = 0;
        apkPath = "";
        apkName = "";
        allowed.clear();
        asking.clear();
        clearResumeLocked();
        error = reason == null ? "" : reason;
    }

    private void clearResumeLocked() {
        resumeHost = "";
        resumePort = 0;
        resumeApkPath = "";
        resumeApkName = "";
        resumeAllowed.clear();
    }

    public synchronized boolean hasPendingResume() { return !resumeHost.isEmpty(); }

    /** A write can succeed just as the core drops its listener. Do not wait forever for its reply. */
    public synchronized boolean startTimedOut(long now) {
        if (phase != Phase.STARTING) return false;
        if (startingAt < 0) startingAt = now;
        if (now - startingAt < START_TIMEOUT_MS) return false;
        suspendForSwitch();
        return true;
    }

    public synchronized boolean dropSuspendedIfUnavailable(List<String> currentAddresses) {
        if (resumeHost.isEmpty() || stillAvailable(resumeHost, currentAddresses)) return false;
        clearResumeLocked();
        return true;
    }

    /** Saves the current listener so it can be restored after a server switch restarts the core. */
    public synchronized void suspendForSwitch() {
        if (phase != Phase.OFF && isPrivateIpv4(host)) {
            resumeHost = host;
            resumePort = port > 0 ? port : requestedPort;
            resumeApkPath = apkPath;
            resumeApkName = apkName;
            resumeAllowed.clear();
            for (String item : allowed) {
                if (resumeAllowed.size() >= MAX_ALLOWED) break;
                resumeAllowed.add(item);
            }
        }
        phase = Phase.OFF;
        host = "";
        port = 0;
        apkPath = "";
        apkName = "";
        allowed.clear();
        asking.clear();
        error = "";
    }

    /** A new hotspot lease may belong to entirely different guests, even at the same IP. */
    public synchronized void hotspotChanged(String next) {
        if (!hasPendingResume()) return;
        resumeAllowed.clear();
        if (isPrivateIpv4(next)) resumeHost = next;
    }

    public synchronized String pendingHost() { return resumeHost; }

    /** Returns a start command to restore suspended sharing if the host address is still available. */
    public synchronized String resumeCommand(List<String> currentAddresses) {
        return resumeCommand(currentAddresses, null);
    }

    public synchronized String resumeCommand(List<String> currentAddresses, Hotspot link) {
        if (phase != Phase.OFF || resumeHost.isEmpty()) return null;
        if (!stillAvailable(resumeHost, currentAddresses)) {
            clearResumeLocked();
            return null;
        }
        String savedHost = resumeHost;
        int savedPort = resumePort > 0 ? resumePort : DEFAULT_PORT;
        String savedApkPath = resumeApkPath;
        String savedApkName = resumeApkName;
        List<String> savedAllowed = new ArrayList<>(resumeAllowed);
        clearResumeLocked();
        phase = Phase.STARTING;
        generation++;
        startingAt = -1;
        host = savedHost;
        requestedPort = savedPort;
        port = 0;
        apkPath = savedApkPath;
        apkName = savedApkName;
        error = "";
        allowed.clear();
        asking.clear();
        Map<String, Object> cmd = new java.util.LinkedHashMap<>();
        cmd.put("action", ACTION_START);
        cmd.put("generation", generation);
        cmd.put("host", savedHost);
        cmd.put("port", (long) savedPort);
        if (link != null) link.bind(cmd);
        if (!savedApkPath.isEmpty() && validApkName(savedApkName)) {
            cmd.put("apk_path", savedApkPath);
            cmd.put("apk_name", savedApkName);
        }
        allowed.addAll(savedAllowed);
        if (!savedAllowed.isEmpty()) cmd.put("allowed", savedAllowed);
        return Json.text(cmd);
    }

    /** Applies one JSON event framed by the core with tag 'L'. Returns true if state changed. */
    public synchronized boolean onEvent(String rawJson) {
        if (rawJson == null || rawJson.length() > 8192) return false;
        Map<String, Object> doc;
        try {
            doc = Json.read(rawJson);
        } catch (RuntimeException invalid) {
            return false;
        }
        // A queued reply to the previous start may name the very same host and port.
        if (doc.containsKey("generation") && !Long.valueOf(generation).equals(doc.get("generation"))) return false;
        Object kindObj = doc.get("kind");
        if (!(kindObj instanceof String)) return false;
        String kind = (String) kindObj;
        if (EVENT_STARTED.equals(kind)) {
            Object hostObj = doc.get("host");
            Object portObj = doc.get("port");
            if (!(hostObj instanceof String) || !(portObj instanceof Long)) return false;
            String nextHost = (String) hostObj;
            if (phase != Phase.STARTING || !host.equals(nextHost) || (Long) portObj < 1 || (Long) portObj > 65535) return false;
            int nextPort = ((Long) portObj).intValue();
            List<String> restored;
            try { restored = Json.strings(doc, "allowed"); }
            catch (RuntimeException malformed) { return false; }
            if (restored.size() > MAX_ALLOWED) return false;
            phase = Phase.ON;
            host = nextHost;
            port = nextPort;
            error = "";
            allowed.retainAll(restored);
            return true;
        }
        if (EVENT_STOPPED.equals(kind)) {
            String code = doc.get("code") instanceof String ? (String) doc.get("code") : "";
            if ("listener_lost".equals(code) && (phase == Phase.ON || hasPendingResume())) {
                suspendForSwitch();
                hotspotChanged(null);
                return true;
            }
            if (phase != Phase.ON) return false;
            if (CODE_ENDED.equals(code)) {
                suspendForSwitch();
                return true;
            }
            phase = Phase.OFF;
            host = "";
            port = 0;
            allowed.clear();
            asking.clear();
            error = CODE_STOPPED.equals(code) || CODE_ENDED.equals(code) ? "" : code;
            return true;
        }
        if (EVENT_ASK.equals(kind)) {
            if (phase != Phase.ON) return false;
            Object addrObj = doc.get("address");
            if (!(addrObj instanceof String)) return false;
            String addr = ((String) addrObj).trim();
            if (!isPrivateIpv4(addr) || addr.equals(host) || allowed.contains(addr) || asking.contains(addr)) return false;
            if (asking.size() >= MAX_ASKING) return false;
            asking.add(addr);
            return true;
        }
        if (EVENT_ERROR.equals(kind)) {
            String code = doc.get("code") instanceof String ? (String) doc.get("code") : "";
            if (phase != Phase.STARTING && !(hasPendingResume() && CODE_PORT_UNAVAILABLE.equals(code))) return false;
            if (CODE_PORT_UNAVAILABLE.equals(code) || CODE_NO_CARRIER.equals(code)) {
                suspendForSwitch();
                if (CODE_PORT_UNAVAILABLE.equals(code)) hotspotChanged(null);
                error = code;
                return true;
            }
            phase = Phase.OFF;
            host = "";
            port = 0;
            allowed.clear();
            asking.clear();
            error = code;
            return true;
        }
        return false;
    }

    /** Short note appended to TunnelService's existing notification while sharing is active. */
    public static String statusNote(Snapshot snap) {
        if (snap != null && snap.waiting) return Lang.t("phone_share_wait");
        if (snap == null || snap.phase != Phase.ON) return "";
        if (!snap.asking.isEmpty()) return Lang.t("beside_note_ask", snap.asking.get(0));
        return Lang.t("beside_note_on", snap.host, String.valueOf(snap.port));
    }

    /** Short second line for the row in MoreScreen. */
    public static String moreSummary(Snapshot snap) {
        if (snap != null && snap.waiting) return Lang.t("phone_share_wait");
        if (snap == null || snap.phase == Phase.OFF) return Lang.t("beside_short_off");
        if (snap.phase == Phase.STARTING) return Lang.t("beside_short_starting");
        if (!snap.asking.isEmpty()) return Lang.t("beside_short_ask");
        return Lang.t("beside_short_on", snap.host + ":" + snap.port);
    }

    public static String askText(String address) {
        return Lang.t("beside_ask_device", address);
    }

    public static String setupUrl(Snapshot snap) {
        if (snap == null || !snap.on() || !isPrivateIpv4(snap.host) || snap.port < 1 || snap.port > 65535) return "";
        return "http://" + snap.host + ":" + snap.port + "/";
    }

    public static String pacUrl(Snapshot snap) {
        if (snap == null || !snap.on() || !isPrivateIpv4(snap.host) || snap.port < 1 || snap.port > 65535) return "";
        return "http://" + snap.host + ":" + snap.port + "/proxy.pac";
    }

    /** True for a user-added HTTP or SOCKS5 proxy pointing at a private IPv4 phone address. */
    public static boolean isPhoneProxy(OpenNodes.Node node) {
        if (node == null || !node.proxy()) return false;
        Object server = node.options.get("server");
        return server instanceof String && isPrivateIpv4((String) server);
    }

    /** True when the report indicates a local phone proxy refused connections (first phone stopped sharing). */
    public static boolean hasDeadPhoneProxy(OpenNodes nodes, OpenNodes.Report report) {
        if (nodes == null || report == null || nodes.service != null) return false;
        for (Integer idx : report.denied) {
            if (idx != null && idx >= 0 && idx < nodes.nodes.size() && isPhoneProxy(nodes.nodes.get(idx))) {
                return true;
            }
        }
        return false;
    }

    public static String errorText(String code) {
        if (CODE_NO_CARRIER.equals(code)) return Lang.t("beside_err_no_server");
        if (CODE_INVALID_HOST.equals(code)) return Lang.t("beside_err_no_wifi");
        if (CODE_PORT_UNAVAILABLE.equals(code)) return Lang.t("beside_err_port");
        return "";
    }
}
