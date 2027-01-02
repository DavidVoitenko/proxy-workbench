// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.life;

import android.app.Instrumentation;
import android.app.UiAutomation;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;

/** An independent UID. Only the VPN core's outgoing connection is redirected to this listener. */
public final class LifeProbe extends Instrumentation {
    private String launch;
    private boolean away; // the echo is on the computer, because this Android lets nobody redirect a connection

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        launch = args == null ? null : args.getString("launch");
        away = args != null && "computer".equals(args.getString("echo"));
        start();
    }

    private static boolean launcher(AccessibilityNodeInfo root) {
        String pkg = root == null ? "" : String.valueOf(root.getPackageName());
        return pkg.equals("com.android.launcher3") || pkg.equals("com.google.android.apps.nexuslauncher");
    }

    static boolean launcherClick(UiAutomation ui, String... labels) {
        long end = SystemClock.elapsedRealtime() + (labels.length == 1 ? 4000 : 12000);
        while (SystemClock.elapsedRealtime() < end) {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (launcher(root)) {
                for (String label : labels) {
                    for (AccessibilityNodeInfo item : root.findAccessibilityNodeInfosByText(label)) {
                        if (!launcher(item) || !item.isVisibleToUser()
                                || !item.isEnabled() || !item.isClickable()
                                || !(label.equalsIgnoreCase(String.valueOf(item.getText()))
                                    || label.equalsIgnoreCase(String.valueOf(item.getContentDescription())))) continue;
                        if (item.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
                    }
                }
            }
            SystemClock.sleep(150);
        }
        return false;
    }

    /** What the window in front says, for whoever reads a failed run. */
    static String words(AccessibilityNodeInfo node) {
        if (node == null) return "";
        StringBuilder text = new StringBuilder();
        if (node.getText() != null) text.append(node.getText()).append(" | ");
        else if (node.getContentDescription() != null) text.append(node.getContentDescription()).append(" | ");
        for (int i = 0; i < node.getChildCount() && text.length() < 600; i++) text.append(words(node.getChild(i)));
        return text.toString().replace('\n', ' ');
    }

    @Override public void onStart() {
        if (launch != null) {
            Bundle result = new Bundle();
            UiAutomation ui = getUiAutomation();
            result.putString("shortcut", launcherClick(ui, launch) ? "tapped"
                : launcher(ui.getRootInActiveWindow()) ? "another page" : "not on home screen");
            finish(0, result);
            return;
        }
        ConnectivityManager cm = getTargetContext().getSystemService(ConnectivityManager.class);
        // Android 15 and newer open the network to an app a moment after it has come to the front. Before that there seems to be none.
        Network vpn = cm.getActiveNetwork();
        for (int i = 0; vpn == null && i < 20; i++) {
            SystemClock.sleep(150);
            vpn = cm.getActiveNetwork();
        }
        NetworkCapabilities caps = vpn == null ? null : cm.getNetworkCapabilities(vpn);
        Bundle result = new Bundle();
        result.putString("probe", caps == null ? "offline" : "no VPN");
        if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) && away) {
            try (Socket client = new Socket()) {
                client.connect(new InetSocketAddress("192.0.2.17", 21387), 5000);
                client.setSoTimeout(5000);
                long challenge = SystemClock.elapsedRealtimeNanos();
                new DataOutputStream(client.getOutputStream()).writeLong(challenge);
                result.putString("probe", new DataInputStream(client.getInputStream()).readLong() == ~challenge ? "echo" : "another answer");
            } catch (IOException | RuntimeException failure) {
                result.putString("probe", failure.getClass().getSimpleName());
            }
        } else if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
            try (ServerSocket server = new ServerSocket(); Socket client = new Socket()) {
                server.setReuseAddress(true);
                server.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 21387));
                server.setSoTimeout(3000);
                // Use the ordinary app route. Explicit binding could hide a broken default route.
                client.connect(new InetSocketAddress("192.0.2.17", 21387), 3000);
                client.setSoTimeout(3000);
                long challenge = SystemClock.elapsedRealtimeNanos();
                new DataOutputStream(client.getOutputStream()).writeLong(challenge);
                try (Socket peer = server.accept()) {
                    peer.setSoTimeout(3000);
                    long received = new DataInputStream(peer.getInputStream()).readLong();
                    new DataOutputStream(peer.getOutputStream()).writeLong(~received);
                    if (new DataInputStream(client.getInputStream()).readLong() == ~challenge)
                        result.putString("probe", "echo");
                }
            } catch (IOException | RuntimeException failure) {
                result.putString("probe", failure.getClass().getSimpleName());
            }
        }
        finish(0, result);
    }
}
