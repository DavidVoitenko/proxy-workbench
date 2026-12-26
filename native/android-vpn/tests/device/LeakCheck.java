// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.leak;

import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.VpnService;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import android.system.Os;
import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;

/** Runs in the test app. Only the independent LeakStream process sends site requests. */
public final class LeakCheck extends Instrumentation {
    private int port;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        port = Integer.parseInt(args.getString("port"));
        start();
    }

    private MainActivity connect(Context app, DataInputStream input) throws Exception {
        int server = input.readUnsignedShort();
        byte[] password = new byte[32];
        input.readFully(password);
        byte[] pem = new byte[input.readUnsignedShort()];
        input.readFully(pem);
        // Go's SystemCertPool reads this file in the child only. Android's trust store stays untouched.
        File file = new File(app.getNoBackupFilesDir(), "peer.pem");
        Files.write(file.toPath(), pem);
        Os.setenv("SSL_CERT_FILE", file.getAbsolutePath(), true);
        String link = "trojan://" + new String(password, StandardCharsets.US_ASCII)
            + "@93.184.216.34:" + server + "?sni=gateway.invalid";
        PoolFile pool = new PoolFile(new ByteArrayInputStream(link.getBytes(StandardCharsets.US_ASCII)));
        Vault.save(app, null, pool.plain, "93.184.216.38");
        Vault vault = Vault.load(app);
        MainActivity activity = (MainActivity) startActivitySync(new Intent(app, MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        if (VpnService.prepare(activity) != null) throw new IllegalStateException();
        // Same reviewed, full-device choice as PoolScreen. Private pools always retain the TUN on failure.
        AndroidApps apps = new AndroidApps(app);
        VpnRequest request = new VpnRequest(vault.identity(), 0, false, false, false, "",
            app.getPackageName(), Process.myUid(), apps, SystemClock.elapsedRealtime());
        request.confirm(vault.identity(), 0, false, false, false, "", SystemClock.elapsedRealtime(), apps);
        runOnMainSync(() -> activity.start(request));
        return activity;
    }

    @Override public void onStart() {
        Context app = getTargetContext();
        if (!"org.proxyworkbench.vpn.test".equals(app.getPackageName())
                || (app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) == 0) throw new AssertionError();
        try (Socket control = new Socket("127.0.0.1", port)) {
            control.setSoTimeout(90000);
            DataInputStream in = new DataInputStream(control.getInputStream());
            DataOutputStream out = new DataOutputStream(control.getOutputStream());
            out.writeInt(Process.myUid());
            MainActivity activity = connect(app, in);
            ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
            for (int command; (command = in.read()) != -1;) {
                if (command == 'D') {
                    runOnMainSync(activity::disconnect);
                    continue;
                }
                if (command != '?') break;
                String[] phase = new String[1];
                runOnMainSync(() -> {
                    if (TunnelService.phase() == null) phase[0] = "OFF";
                    else if (!TunnelService.protectsSession(app) || TunnelService.openSession()) phase[0] = "UNSAFE";
                    else phase[0] = TunnelService.phase().name();
                });
                NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
                String network = caps == null ? "none" : caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    ? "wifi" : caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) ? "data" : "other";
                out.writeBytes(network + " " + phase[0] + "\n");
            }
        } catch (Exception failure) {
            android.util.Log.e("LeakCheck", failure.getClass().getSimpleName());
        }
        finish(0, new Bundle());
    }
}
