// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.Arrays;
import java.util.Collections;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Texts;

/** Pure JVM checks for local-network VPN sharing state, validation and EN/RU texts. */
public final class BesideTest {
    private static void ok(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected " + expected + "\nReceived " + actual);
        }
    }

    public static void main(String[] args) throws Exception {
        // RFC 1918 IPv4 validation.
        for (String good : new String[]{"192.168.1.23", "192.168.43.1", "10.0.0.2", "172.16.0.1", "172.31.255.254"}) {
            ok(Beside.isPrivateIpv4(good), "expected private IPv4: " + good);
        }
        for (String bad : new String[]{"", "0.0.0.0", "127.0.0.1", "169.254.1.1", "100.64.0.1", "172.15.0.1",
                "172.32.0.1", "8.8.8.8", "192.168.1.256", "192.168.01.1", "::1", "fe80::1", "192.168.1"}) {
            ok(!Beside.isPrivateIpv4(bad), "expected rejected IP: " + bad);
        }

        // Interface filtering.
        ok(Beside.isHotspotInterface("ap0"), "ap0 hotspot");
        ok(Beside.isHotspotInterface("swlan0"), "swlan0 hotspot");
        ok(Beside.isHotspotInterface("softap0"), "softap0 hotspot");
        ok(!Beside.isHotspotInterface("wlan0"), "wlan0 not hotspot");
        ok(Beside.isLocalInterface("wlan0"), "wlan0 local");
        ok(!Beside.isLocalInterface("tun0"), "tun0 excluded");
        ok(!Beside.isLocalInterface("rmnet0"), "rmnet0 excluded");
        ok(!Beside.isLocalInterface("ccmni1"), "ccmni1 excluded");
        ok(!Beside.isLocalInterface("lo"), "lo excluded");
        ok(Beside.stillAvailable("192.168.1.10", Arrays.asList("192.168.1.10", "10.0.0.2")), "still available");
        ok(!Beside.stillAvailable("192.168.1.10", Collections.singletonList("10.0.0.2")), "no longer available");

        // canShare requires open session with a connected server, never serverless or off.
        ok(!Beside.canShare(false, Health.OFF, false), "off cannot share");
        ok(!Beside.canShare(true, Health.OFF, false), "disconnected cannot share");
        ok(!Beside.canShare(true, Health.OFF, true), "serverless cannot share");

        // State machine and 16-item asking cap.
        Beside state = new Beside();
        same(state.snapshot().phase, Beside.Phase.OFF);
        ok(state.begin("0.0.0.0", 8899) == null, "refuse 0.0.0.0");
        same(state.snapshot().error, Beside.CODE_INVALID_HOST);

        String startCmd = state.begin("192.168.1.10", 0);
        ok(startCmd != null && startCmd.contains("\"action\":\"start\"") && startCmd.contains("\"port\":8899"), startCmd);
        same(state.snapshot().phase, Beside.Phase.STARTING);

        // Ask ignored while not ON.
        ok(!state.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.1.23\"}"), "ask ignored before ON");

        ok(state.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[]}"), "started event");
        same(state.snapshot().phase, Beside.Phase.ON);
        same(state.snapshot().port, 8899);

        // Cap at 16 distinct unknown devices (host 192.168.1.10 itself is always excluded).
        for (int i = 1; i <= 20; i++) {
            boolean accepted = state.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.2." + i + "\"}");
            same(accepted, i <= Beside.MAX_ASKING);
        }
        same(state.snapshot().asking.size(), Beside.MAX_ASKING);
        ok(!state.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.2.1\"}"), "duplicate ask rejected");

        // Invalid peer IP ignored.
        state.deny("192.168.2.2");
        ok(!state.onEvent("{\"kind\":\"ask\",\"address\":\"8.8.8.8\"}"), "public IP ask rejected");

        // Allow moves device from asking to allowed.
        String allowCmd = state.allowCommand("192.168.2.1");
        ok(allowCmd != null && allowCmd.contains("\"action\":\"allow\""), allowCmd);
        ok(state.snapshot().allowed.contains("192.168.2.1"), "allowed contains device");
        ok(!state.snapshot().asking.contains("192.168.2.1"), "asking removed device");

        // Revoke removes allowed device.
        String revokeCmd = state.revokeCommand("192.168.2.1");
        ok(revokeCmd != null && revokeCmd.contains("\"action\":\"revoke\""), revokeCmd);
        ok(!state.snapshot().allowed.contains("192.168.2.1"), "revoked removed device");

        // Stopped clears everything (per session only).
        ok(state.onEvent("{\"kind\":\"stopped\",\"code\":\"ended\"}"), "stopped event");
        same(state.snapshot().phase, Beside.Phase.OFF);
        ok(state.snapshot().allowed.isEmpty() && state.snapshot().asking.isEmpty(), "cleared after stop");

        // Error sets error code and resets phase.
        state.begin("192.168.1.10", 8899);
        ok(state.onEvent("{\"kind\":\"error\",\"code\":\"no_carrier\"}"), "error event");
        same(state.snapshot().phase, Beside.Phase.OFF);
        same(state.snapshot().error, Beside.CODE_NO_CARRIER);

        // Russian texts.
        Texts.use("ru");
        state.begin("192.168.1.10", 8899);
        same(Beside.moreSummary(state.snapshot()), "Запуск…");
        state.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899}");
        same(Beside.statusNote(state.snapshot()), "Раздача 192.168.1.10:8899");
        same(Beside.moreSummary(state.snapshot()), "Вкл · 192.168.1.10:8899");
        state.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.1.23\"}");
        same(Beside.askText("192.168.1.23"), "Новое устройство 192.168.1.23. Это ваше?");
        same(Beside.statusNote(state.snapshot()), "Новое устройство 192.168.1.23");
        same(Beside.errorText(Beside.CODE_NO_CARRIER), "Сначала подключитесь через сервер.");
        state.stopCommand();
        same(Beside.moreSummary(state.snapshot()), "Выкл");

        // English texts.
        Texts.use("en");
        state.begin("192.168.1.10", 8899);
        same(Beside.moreSummary(state.snapshot()), "Starting…");
        state.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899}");
        same(Beside.statusNote(state.snapshot()), "Sharing 192.168.1.10:8899");
        same(Beside.moreSummary(state.snapshot()), "On · 192.168.1.10:8899");
        state.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.1.23\"}");
        same(Beside.askText("192.168.1.23"), "New device 192.168.1.23. Is it yours?");
        same(Beside.statusNote(state.snapshot()), "New device 192.168.1.23");
        same(Beside.errorText(Beside.CODE_NO_CARRIER), "Connect through a server first.");
        state.stopCommand();
        same(Beside.moreSummary(state.snapshot()), "Off");

        // keepSharing stays true during brief server switches, never for off/bypass/alone.
        OpenNodes oneServer = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@one.example:443"));
        Health connectedHealth = Health.of(oneServer, Recovery.Phase.WORKS,
            new OpenNodes.Report("{\"now\":0,\"rows\":[[0,10]],\"real\":10}"), Health.OFF, 1);
        Health searchingHealth = Health.of(oneServer, Recovery.Phase.CHECKING, null, connectedHealth, 2);
        Health startingHealth = Health.of(oneServer, Recovery.Phase.WAITING, null, Health.OFF, 1);
        Health bypassHealth = Health.of(OpenNodes.EMPTY, Recovery.Phase.WORKS,
            new OpenNodes.Report("{\"now\":-1,\"real\":10,\"sites\":[[0,10]]}"), Health.OFF, 1);
        ok(Beside.keepSharing(true, searchingHealth, false), "keep sharing while searching");
        ok(Beside.keepSharing(true, startingHealth, false), "keep sharing while starting");
        ok(!Beside.keepSharing(true, Health.OFF, false), "do not keep sharing when off");
        ok(!Beside.keepSharing(true, bypassHealth, false), "do not keep sharing on bypass");
        ok(!Beside.keepSharing(true, connectedHealth, true), "do not keep sharing when alone");

        // suspendForSwitch preserves host, port and allowed list across a core restart.
        Beside switching = new Beside();
        switching.begin("192.168.1.10", 8899);
        switching.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[]}");
        switching.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.1.23\"}");
        switching.allowCommand("192.168.1.23");
        switching.suspendForSwitch();
        same(switching.snapshot().phase, Beside.Phase.OFF);
        String resumeCmd = switching.resumeCommand(Collections.singletonList("192.168.1.10"));
        ok(resumeCmd != null && resumeCmd.contains("\"action\":\"start\"")
            && resumeCmd.contains("\"host\":\"192.168.1.10\"")
            && resumeCmd.contains("\"port\":8899")
            && resumeCmd.contains("\"allowed\":[\"192.168.1.23\"]"), "resume command: " + resumeCmd);
        same(switching.snapshot().phase, Beside.Phase.STARTING);

        // Changing Wi-Fi discards pending resume.
        switching.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[\"192.168.1.23\"]}");
        switching.suspendForSwitch();
        ok(switching.resumeCommand(Collections.singletonList("10.0.0.2")) == null, "wifi change clears resume");
        ok(switching.resumeCommand(Collections.singletonList("192.168.1.10")) == null, "resume cleared after wifi change");

        // Disconnecting clears pending resume.
        switching.begin("192.168.1.10", 8899);
        switching.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[]}");
        switching.suspendForSwitch();
        switching.reset("");
        ok(switching.resumeCommand(Collections.singletonList("192.168.1.10")) == null, "reset clears resume");

        // Cap allowed devices at MAX_ALLOWED.
        Beside capped = new Beside();
        capped.begin("192.168.1.10", 8899);
        capped.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[]}");
        for (int i = 1; i <= Beside.MAX_ALLOWED + 5; i++) {
            String cmd = capped.allowCommand("10.0.0." + i);
            same(cmd != null, i <= Beside.MAX_ALLOWED);
        }
        same(capped.snapshot().allowed.size(), Beside.MAX_ALLOWED);

        // Self-peer (phone's own IP) is refused in both ask events and allowCommand.
        Beside self = new Beside();
        self.begin("192.168.1.10", 8899);
        self.onEvent("{\"kind\":\"started\",\"host\":\"192.168.1.10\",\"port\":8899,\"allowed\":[]}");
        ok(!self.onEvent("{\"kind\":\"ask\",\"address\":\"192.168.1.10\"}"), "self ask rejected");
        ok(self.allowCommand("192.168.1.10") == null, "self allow rejected");

        // dropSuspendedIfUnavailable clears pending resume once host IP disappears.
        self.suspendForSwitch();
        ok(self.hasPendingResume(), "pending resume recorded");
        ok(!self.dropSuspendedIfUnavailable(Collections.singletonList("192.168.1.10")), "kept while IP present");
        ok(self.hasPendingResume(), "still pending");
        ok(self.dropSuspendedIfUnavailable(Collections.singletonList("10.0.0.5")), "dropped when IP gone");
        ok(!self.hasPendingResume(), "pending cleared");
        ok(self.resumeCommand(Collections.singletonList("192.168.1.10")) == null, "will not resume after drop");

        // An unplanned listener or core loss keeps permission only on the original link.
        Beside retry = new Beside();
        String first = "192.168.43.1", next = "192.168.60.1", guest = "192.168.43.20";
        String up = "{\"kind\":\"started\",\"host\":\"192.168.43.1\",\"port\":9000}";
        retry.begin(first, 9000);
        ok(!retry.onEvent(up.replace("9000", "4294976296")), "oversized port");
        ok(!retry.onEvent(up.replace(first, next)), "wrong interface");
        ok(!retry.onEvent(up.replace("9000", "9000,\"allowed\":[false]")), "bad guest list");
        ok(retry.onEvent(up), "listening");
        retry.allowCommand(guest);
        ok(retry.onEvent("{\"kind\":\"stopped\",\"code\":\"listener_lost\"}"), "listener loss");
        ok(retry.snapshot().waiting, "waiting for a listener");
        String again = retry.resumeCommand(Collections.singletonList(first));
        ok(!again.contains(guest) && again.contains("9000"), "listener loss forgets guests and keeps port");
        ok(retry.onEvent(up), "restarted listener");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        ok(retry.resumeCommand(Collections.singletonList(first)).contains(guest), "server switch keeps guest");
        ok(retry.onEvent("{\"kind\":\"error\",\"code\":\"port_unavailable\"}"), "bind failed");
        ok(retry.hasPendingResume(), "still waiting");
        ok(!retry.resumeCommand(Collections.singletonList(first)).contains(guest), "port_unavailable forgets guests");
        ok(retry.onEvent(up), "listening again");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        retry.hotspotChanged(null);
        ok(!retry.resumeCommand(Collections.singletonList(first)).contains(guest), "new lease at the old address");
        ok(retry.onEvent(up), "new listener");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        retry.hotspotChanged(next);
        String moved = retry.resumeCommand(Collections.singletonList(next));
        ok(moved.contains(next) && !moved.contains(guest), "new hotspot asks again");
        ok(!retry.onEvent("{\"kind\":\"stopped\",\"code\":\"stopped\"}"), "ignore old stop");
        ok(retry.onEvent(up.replace(first, next)), "started on new address");
        retry.allowCommand(guest);
        retry.onEvent("{\"kind\":\"stopped\",\"code\":\"ended\"}");
        ok(retry.hasPendingResume(), "core ended");
        ok(retry.resumeCommand(Collections.singletonList(next)).contains(guest), "core end keeps guest on same link");
        retry.stopCommand();
        ok(!retry.hasPendingResume() && !retry.onEvent(up), "cannot resume after explicit stop");
        ok(!retry.onEvent(new String(new char[8193])), "oversized event");
        retry.begin(first, 9000);
        ok(!retry.startTimedOut(0) && !retry.startTimedOut(14_999), "wait for start");
        ok(retry.startTimedOut(15_000) && retry.hasPendingResume(), "missing start reply");
        ok(retry.resumeCommand(Collections.singletonList(first)).contains("9000"), "retry the requested port");
        ok(!retry.startTimedOut(30_000), "a new attempt has its own deadline");
        ok(retry.onEvent(up) && !retry.startTimedOut(100_000), "live listener has no time limit");
        retry.stopCommand();
        ok(!retry.startTimedOut(200_000) && !retry.hasPendingResume(), "never restart after a stop");
        retry.begin(first, 9000);
        ok(retry.onEvent(up), "ready for no_carrier test");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        ok(retry.resumeCommand(Collections.singletonList(first)).contains(guest), "switch kept guest before no_carrier");
        ok(retry.onEvent("{\"kind\":\"error\",\"code\":\"no_carrier\"}") && retry.hasPendingResume(),
            "carrier went away during start");
        ok(retry.resumeCommand(Collections.singletonList(first)).contains(guest), "no_carrier keeps guest on same link");
        // A tap can arrive just after the listener was suspended.
        retry.begin(first, 9000);
        ok(retry.onEvent(up), "ready for a guest");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        retry.revokeCommand(guest);
        ok(!retry.resumeCommand(Collections.singletonList(first)).contains(guest), "revoked while suspended");
        ok(retry.onEvent(up), "listener resumed");
        retry.allowCommand(guest);
        retry.suspendForSwitch();
        retry.hotspotChanged(first);
        ok(!retry.resumeCommand(Collections.singletonList(first)).contains(guest), "same address on a recreated hotspot");
        String ask = "{\"kind\":\"ask\",\"address\":\"" + guest + "\"}";
        ok(retry.onEvent(up) && retry.onEvent(ask), "old request");
        Beside.Snapshot shown = retry.snapshot();
        retry.suspendForSwitch();
        retry.hotspotChanged(first);
        String fresh = retry.resumeCommand(Collections.singletonList(first), new Beside.Hotspot(first, "ap0", 17));
        ok(fresh.contains("\"index\":17") && fresh.contains("\"interface\":\"ap0\""), "identify the new interface");
        ok(retry.onEvent(up) && retry.onEvent(ask), "new request at same IP");
        ok(retry.allowCommand(guest, shown) == null, "old button cannot approve the new guest");
        ok(retry.allowCommand(guest, retry.snapshot()) != null, "current button works");

        // The old start reply can still be in the main queue when the same IP returns.
        Beside queued = new Beside();
        String original = queued.begin(first, 9000);
        long previous = queued.snapshot().generation;
        queued.suspendForSwitch();
        String replacement = queued.resumeCommand(Collections.singletonList(first));
        long current = queued.snapshot().generation;
        String oldTag = "{\"generation\":" + previous + ",";
        String tag = "{\"generation\":" + current + ",";
        ok(!queued.onEvent(oldTag + up.substring(1)), "late start must not confirm the replacement");
        ok(!queued.onEvent(oldTag + "\"kind\":\"error\",\"code\":\"port_unavailable\"}"), "late bind error");
        ok(queued.onEvent(tag + up.substring(1)), "replacement ready");
        ok(!queued.onEvent(oldTag + ask.substring(1)), "old guest request");
        ok(!queued.onEvent(oldTag + "\"kind\":\"stopped\",\"code\":\"stopped\"}"), "old listener stopped");
        ok(queued.snapshot().on() && queued.onEvent(tag + ask.substring(1)), "new listener still in use");
        ok(original.contains("\"generation\":" + previous) && replacement.contains("\"generation\":" + current),
            "each start identifies its listener");
        // The current listener may report a lost link just after the VPN has suspended it.
        queued.allowCommand(guest, queued.snapshot());
        queued.suspendForSwitch();
        ok(queued.onEvent(tag + "\"kind\":\"stopped\",\"code\":\"listener_lost\"}"), "lost while suspended");
        ok(!queued.resumeCommand(Collections.singletonList(first)).contains(guest), "forget suspended guests");
        ok(queued.onEvent(up), "started after link loss");
        queued.allowCommand(guest);
        queued.suspendForSwitch();
        queued.resumeCommand(Collections.singletonList(first));
        queued.suspendForSwitch();
        ok(queued.onEvent("{\"kind\":\"error\",\"code\":\"port_unavailable\"}"), "bind failed during switch");
        ok(!queued.resumeCommand(Collections.singletonList(first)).contains(guest), "forget guests after failed bind");
        System.out.println("Beside OK");
    }
}
