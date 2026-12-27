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
import android.util.Log;
import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.lang.reflect.Field;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Crash;

/** Runs in the test app. Only the independent LeakStream process sends site requests. */
public final class LeakCheck extends Instrumentation {
    private int port;
    private String step = "control";

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        port = Integer.parseInt(args.getString("port"));
        start();
    }

    private MainActivity connect(Context app, DataInputStream input) throws Exception {
        step = "certificate";
        int server = input.readUnsignedShort();
        byte[] password = new byte[32];
        input.readFully(password);
        int length = input.readUnsignedShort();
        if (length == 0 || length > 4096) throw new IllegalArgumentException();
        byte[] pem = new byte[length];
        input.readFully(pem);
        X509Certificate cert = (X509Certificate) CertificateFactory.getInstance("X.509")
            .generateCertificate(new ByteArrayInputStream(pem));
        cert.checkValidity();
        // Go's SystemCertPool reads this file in the child only. Android's trust store stays untouched.
        File file = new File(app.getNoBackupFilesDir(), "peer.pem");
        Files.write(file.toPath(), pem);
        Os.setenv("SSL_CERT_FILE", file.getAbsolutePath(), true);
        step = "private pool";
        String link = "trojan://" + new String(password, StandardCharsets.US_ASCII)
            + "@93.184.216.34:" + server + "?sni=gateway.invalid";
        PoolFile pool = new PoolFile(new ByteArrayInputStream(link.getBytes(StandardCharsets.US_ASCII)));
        Vault.save(app, null, pool.plain, "93.184.216.38");
        Vault vault = Vault.load(app);
        step = "launch";
        MainActivity activity = (MainActivity) startActivitySync(new Intent(app, MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        step = "VPN permission";
        if (VpnService.prepare(activity) != null) throw new IllegalStateException();
        // Same reviewed, full-device choice as PoolScreen. Private pools always retain the TUN on failure.
        AndroidApps apps = new AndroidApps(app);
        step = "start private VPN";
        VpnRequest request = new VpnRequest(vault.identity(), 0, false, false, false, "",
            app.getPackageName(), Process.myUid(), apps, SystemClock.elapsedRealtime());
        request.confirm(vault.identity(), 0, false, false, false, "", SystemClock.elapsedRealtime(), apps);
        runOnMainSync(() -> activity.start(request));
        return activity;
    }

    // The private pool exposes translated status text. Keep only the original resource names.
    private static String codes() {
        try {
            Field notes = TunnelService.class.getDeclaredField("notes");
            notes.setAccessible(true);
            String value = String.join(",", (String[]) notes.get(null));
            if (value.matches("[a-z0-9_,]{1,160}")) return value;
        } catch (ReflectiveOperationException | RuntimeException missing) { }
        return "unknown";
    }

    private static void coreLog(Context app) {
        // The core runs at SILENT. CoreProcess sends its stderr to Crash, never to logcat.
        String text = Crash.text(app);
        int first = text.lastIndexOf("core, exit ");
        if (first < 0) {
            Log.i("LeakCore", "Mihomo SILENT, no crash report");
            return;
        }
        String[] lines = text.substring(first).split("\n");
        for (int i = 0; i < lines.length; i++) {
            if (i < 2 || i >= lines.length - 12) Log.e("LeakCore", lines[i]);
        }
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
            step = "status";
            String last = "";
            for (int command; (command = in.read()) != -1;) {
                if (command == 'D') {
                    runOnMainSync(activity::disconnect);
                    continue;
                }
                if (command == 'L') coreLog(app);
                else if (command != '?') break;
                String[] phase = new String[1];
                runOnMainSync(() -> {
                    if (TunnelService.phase() == null) phase[0] = "OFF";
                    else if (!TunnelService.protectsSession(app) || TunnelService.openSession()) phase[0] = "UNSAFE";
                    else phase[0] = TunnelService.phase().name();
                    phase[0] += " " + codes();
                });
                NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
                String network = caps == null ? "none" : caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    ? "wifi" : caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) ? "data" : "other";
                String state = network + " " + phase[0];
                if (!state.equals(last)) Log.i("LeakCheck", state);
                last = state;
                out.writeBytes(state + "\n");
            }
        } catch (Exception failure) {
            Log.e("LeakCheck", step + " " + failure.getClass().getSimpleName());
            coreLog(app);
        }
        finish(0, new Bundle());
    }
}
