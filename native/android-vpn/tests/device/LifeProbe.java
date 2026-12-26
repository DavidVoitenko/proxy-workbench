// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.life;

import android.app.Instrumentation;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.SystemClock;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;

/** An independent UID. Only the VPN core's outgoing connection is redirected to this listener. */
public final class LifeProbe extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        ConnectivityManager cm = getTargetContext().getSystemService(ConnectivityManager.class);
        Network vpn = cm.getActiveNetwork();
        NetworkCapabilities caps = cm.getNetworkCapabilities(vpn);
        Bundle result = new Bundle();
        result.putString("probe", "no VPN");
        if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
            try (ServerSocket server = new ServerSocket(); Socket client = new Socket()) {
                server.setReuseAddress(true);
                server.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 21387));
                server.setSoTimeout(3000);
                vpn.bindSocket(client);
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
