// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Application;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.DnsResolver;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.VpnService;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import java.io.File;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.Key;
import java.security.KeyStoreSpi;
import java.security.Provider;
import java.security.SecureRandom;
import java.security.Security;
import java.security.cert.Certificate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ServiceController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;
import org.robolectric.annotation.LooperMode;
import org.robolectric.annotation.RealObject;
import org.robolectric.shadows.ShadowConnectivityManager;
import org.robolectric.shadows.ShadowLooper;
import org.robolectric.shadows.ShadowNetworkCapabilities;
import org.robolectric.shadows.ShadowVpnService;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Peek;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.state.Json;
import stand.StandRunner;

/**
 * One press on the button of the real app, with its real search, its real service and its real core. Android itself is
 * Robolectric. The clock is the real one: a second of the search is a second of the network.
 */
@RunWith(StandRunner.class)
@Config(sdk = 35, shadows = {Press.Tunnel.class, Press.Names.class})
@LooperMode(LooperMode.Mode.PAUSED)
public final class Press {
    /** The device of the laboratory stands for the one that Android would make. The bridge hands it to the core. */
    @Implements(VpnService.Builder.class)
    public static class Tunnel {
        @RealObject private VpnService.Builder builder;

        // Android reads an address with a method that the Java of a computer does not have.
        private static InetAddress read(String address) {
            try { return InetAddress.getByName(address); }
            catch (java.net.UnknownHostException wrong) { throw new IllegalArgumentException(address); }
        }
        @Implementation protected VpnService.Builder addAddress(String address, int bits) { return builder.addAddress(read(address), bits); }
        @Implementation protected VpnService.Builder addRoute(String address, int bits) { return builder.addRoute(read(address), bits); }
        @Implementation protected VpnService.Builder addDnsServer(String address) { return builder.addDnsServer(read(address)); }
        @Implementation protected VpnService.Builder addAllowedApplication(String name) { return builder; }
        @Implementation protected VpnService.Builder addDisallowedApplication(String name) { return builder; }
        @Implementation protected ParcelFileDescriptor establish() {
            try { return ParcelFileDescriptor.open(new File("/dev/null"), ParcelFileDescriptor.MODE_READ_ONLY); }
            catch (java.io.IOException impossible) { return null; }
        }
    }

    /** The resolver of the network, as Android asks it for any app. */
    @Implements(DnsResolver.class)
    public static class Names {
        @Implementation protected void query(Network network, String name, int flags, Executor executor, CancellationSignal stop,
                                             DnsResolver.Callback<? super List<InetAddress>> answer) {
            new Thread(() -> {
                List<InetAddress> found = new ArrayList<>();
                int code = 0;
                try { found.addAll(Arrays.asList(InetAddress.getAllByName(name))); }
                catch (java.net.UnknownHostException none) { code = 3; }
                int told = code;
                executor.execute(() -> answer.onAnswer(found, told));
            }, "names").start();
        }
    }

    public static final class Store extends KeyStoreSpi {
        static final Map<String, Key> KEYS = new HashMap<>();
        public Key engineGetKey(String alias, char[] word) { return KEYS.get(alias); }
        public Certificate[] engineGetCertificateChain(String alias) { return null; }
        public Certificate engineGetCertificate(String alias) { return null; }
        public Date engineGetCreationDate(String alias) { return null; }
        public void engineSetKeyEntry(String alias, Key key, char[] word, Certificate[] chain) { }
        public void engineSetKeyEntry(String alias, byte[] key, Certificate[] chain) { }
        public void engineSetCertificateEntry(String alias, Certificate certificate) { }
        public void engineDeleteEntry(String alias) { KEYS.remove(alias); }
        public Enumeration<String> engineAliases() { return Collections.enumeration(KEYS.keySet()); }
        public boolean engineContainsAlias(String alias) { return KEYS.containsKey(alias); }
        public int engineSize() { return KEYS.size(); }
        public boolean engineIsKeyEntry(String alias) { return true; }
        public boolean engineIsCertificateEntry(String alias) { return false; }
        public String engineGetCertificateAlias(Certificate certificate) { return null; }
        public void engineStore(java.io.OutputStream out, char[] word) { }
        public void engineLoad(java.io.InputStream in, char[] word) { }
    }

    public static final class Generator extends javax.crypto.KeyGeneratorSpi {
        protected void engineInit(SecureRandom random) { }
        protected void engineInit(java.security.spec.AlgorithmParameterSpec spec, SecureRandom random) { }
        protected void engineInit(int size, SecureRandom random) { }
        protected javax.crypto.SecretKey engineGenerateKey() {
            byte[] raw = new byte[32];
            new SecureRandom().nextBytes(raw);
            javax.crypto.SecretKey key = new javax.crypto.spec.SecretKeySpec(raw, "AES");
            Store.KEYS.put("open-nodes-v2", key);
            return key;
        }
    }

    public static final class Keys extends Provider {
        public Keys() {
            super("AndroidKeyStore", "1", "the laboratory");
            put("KeyStore.AndroidKeyStore", Store.class.getName());
            put("KeyGenerator.AES", Generator.class.getName());
        }
    }

    private final Path seat = Path.of(System.getProperty("lab.seat"));
    private final Set<ConnectivityManager.NetworkCallback> told = new HashSet<>();
    private Application application;
    private ConnectivityManager networks;
    private NetworkCapabilities caps;
    private ServiceController<TunnelService> service;
    private long clock = System.nanoTime(), left;

    private void write(String name, String text) throws Exception {
        Path part = seat.resolve(name + ".part");
        Files.writeString(part, text);
        Files.move(part, seat.resolve(name), StandardCopyOption.ATOMIC_MOVE);
    }

    /** The main thread lives as long as it takes: Robolectric's clock follows the real one. */
    private void live(long ms) throws Exception {
        for (long end = System.nanoTime() + ms * 1_000_000; System.nanoTime() < end; ) {
            Thread.sleep(10);
            long now = System.nanoTime();
            left += now - clock;
            clock = now;
            long whole = left / 1_000_000;
            left -= whole * 1_000_000;
            ShadowLooper.idleMainLooper(whole, TimeUnit.MILLISECONDS);
            android();
        }
    }

    /** What Android does by itself: it starts and ends the service, and it tells about the network. */
    private void android() {
        for (Intent start; (start = Shadows.shadowOf(application).getNextStartedService()) != null; ) {
            if (start.getComponent() == null || !start.getComponent().getClassName().endsWith("TunnelService")) continue;
            if (service == null) service = Robolectric.buildService(TunnelService.class, start).create();
            service.get().onStartCommand(start, 0, 1);
        }
        for (Intent stop; (stop = Shadows.shadowOf(application).getNextStoppedService()) != null; ) {
            if (service != null) end();
        }
        if (service != null && Shadows.shadowOf(service.get()).isStoppedBySelf()) end();
        Network network = networks.getActiveNetwork();
        for (ConnectivityManager.NetworkCallback callback : new ArrayList<>(Shadows.shadowOf(networks).getNetworkCallbacks())) {
            if (!told.add(callback)) continue;
            callback.onAvailable(network);
            callback.onCapabilitiesChanged(network, caps);
            callback.onBlockedStatusChanged(network, false);        // Android always tells this one as well.
        }
    }

    private void end() {
        ServiceController<TunnelService> old = service;
        service = null;
        old.destroy();
    }

    @Test public void press() throws Exception {
        Map<String, Object> order = Json.read(Files.readString(seat.resolve("order.json")));
        String scenario = Json.string(order, "scenario");
        if (Security.getProvider("AndroidKeyStore") == null) Security.addProvider(new Keys());
        application = RuntimeEnvironment.getApplication();
        networks = application.getSystemService(ConnectivityManager.class);
        ShadowConnectivityManager shadow = Shadows.shadowOf(networks);
        Network network = networks.getActiveNetwork();
        caps = ShadowNetworkCapabilities.newInstance();
        for (int item : new int[]{NetworkCapabilities.NET_CAPABILITY_INTERNET, NetworkCapabilities.NET_CAPABILITY_NOT_VPN,
                NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED, NetworkCapabilities.NET_CAPABILITY_NOT_METERED,
                NetworkCapabilities.NET_CAPABILITY_VALIDATED}) Shadows.shadowOf(caps).addCapability(item);
        Shadows.shadowOf(caps).addTransportType(NetworkCapabilities.TRANSPORT_WIFI);
        shadow.setNetworkCapabilities(network, caps);
        LinkProperties link = new LinkProperties();
        link.setDnsServers(List.of(InetAddress.getByName(System.getProperty("lab.resolver"))));
        shadow.setLinkProperties(network, link);

        ShadowVpnService.setPrepareResult(null);        // The person has allowed the VPN in Android's own window.
        boolean strangers = !scenario.equals("own"), hide = Json.string(order, "hide").equals("yes");
        OpenNodes state = OpenNodes.EMPTY;
        if (scenario.equals("own")) state = state.add(OpenNodes.parse(Files.readString(seat.resolve("own.txt"))));
        OpenStore.save(application, OpenStore.load(application), state.hide(hide));
        MainActivity app = Robolectric.buildActivity(MainActivity.class).create().start().resume().get();
        live(500);
        List<String> steps = new ArrayList<>();
        String shown = "";
        long pressed = System.nanoTime();
        double limit = Json.number(order, "seconds");
        AutoRun.start(app, strangers);
        System.out.println("LAB pressed");
        boolean connected = false;
        String told = "";
        double took = 0;
        while (took < limit) {
            live(100);
            took = (System.nanoTime() - pressed) / 1e9;
            AutoWay view = AutoRun.view();
            StringBuilder marks = new StringBuilder();
            for (AutoWay.Way way : AutoWay.Way.values()) marks.append(way).append('=').append(view.mark(way)).append(' ');
            String now = view.current() + " chosen " + Peek.chosen() + " | " + marks + "| " + TunnelService.health.state
                + (TunnelService.health.cut ? " cut" : "") + " | " + view.reason() + " | " + TunnelService.status().replace('\n', ' ')
                + (app.failure.isEmpty() ? "" : " | " + app.failure) + (app.starting() ? " | asks" : "") + (service == null ? "" : " | service");
            if (!now.equals(shown)) {
                shown = now;
                steps.add(String.format(java.util.Locale.ROOT, "%.1f %s", took, now));
                System.out.println("LAB " + steps.get(steps.size() - 1));
            }
            connected = Peek.chosen() != null && TunnelService.health.good();
            if (connected) break;
            if (view.failed()) { told = view.reason(); break; }
        }
        Map<String, Object> result = new java.util.LinkedHashMap<>();
        result.put("connected", connected);
        result.put("way", String.valueOf(Peek.chosen()).toLowerCase(java.util.Locale.ROOT));
        result.put("steps_seen", new ArrayList<Object>(steps));
        if (connected) {
            result.put("tenths", Math.round(took * 10));
            result.put("server", String.valueOf(OpenStore.load(application).state.picked));
            write("connected.json", Json.text(result));
            // Another user of this machine opens the pages now, through the tunnel, while the app lives on.
            for (int i = 0; i < 1800 && !Files.exists(seat.resolve("measured.json")); i++) live(100);
            result.put("way_after", String.valueOf(Peek.chosen()).toLowerCase(java.util.Locale.ROOT));
            result.put("health_after", TunnelService.health.state + (TunnelService.health.cut ? " cut" : ""));
            result.put("server_after", String.valueOf(OpenStore.load(application).state.picked));
        } else if (!told.isEmpty()) {
            result.put("told", told);
            result.put("tenths", Math.round(took * 10));
        }
        write("phone.json", Json.text(result));
        System.out.println("LAB done");
        if (service != null) end();
    }
}
