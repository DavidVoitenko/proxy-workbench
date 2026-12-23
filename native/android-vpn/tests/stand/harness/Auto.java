package org.proxyworkbench.vpn;

import static org.junit.Assert.*;
import android.app.*;
import android.content.*;
import android.net.*;
import android.os.Looper;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.security.*;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.junit.*;
import org.junit.runner.RunWith;
import org.proxyworkbench.vpn.AutoWay.Way;
import org.robolectric.*;
import org.robolectric.android.controller.*;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.*;
import stand.StandRunner;

@RunWith(StandRunner.class)
@Config(sdk = 35)
public final class Auto {
    public static class Store extends KeyStoreSpi {
        static final Map<String, Key> K = new HashMap<>();
        public Key engineGetKey(String a, char[] p) { return K.get(a); }
        public java.security.cert.Certificate[] engineGetCertificateChain(String a) { return null; }
        public java.security.cert.Certificate engineGetCertificate(String a) { return null; }
        public Date engineGetCreationDate(String a) { return null; }
        public void engineSetKeyEntry(String a, Key k, char[] p, java.security.cert.Certificate[] c) { }
        public void engineSetKeyEntry(String a, byte[] k, java.security.cert.Certificate[] c) { }
        public void engineSetCertificateEntry(String a, java.security.cert.Certificate c) { }
        public void engineDeleteEntry(String a) { K.remove(a); }
        public Enumeration<String> engineAliases() { return Collections.enumeration(K.keySet()); }
        public boolean engineContainsAlias(String a) { return K.containsKey(a); }
        public int engineSize() { return K.size(); }
        public boolean engineIsKeyEntry(String a) { return true; }
        public boolean engineIsCertificateEntry(String a) { return false; }
        public String engineGetCertificateAlias(java.security.cert.Certificate c) { return null; }
        public void engineStore(java.io.OutputStream o, char[] p) { }
        public void engineLoad(java.io.InputStream i, char[] p) { }
    }
    public static class Gen extends javax.crypto.KeyGeneratorSpi {
        protected void engineInit(SecureRandom r) { }
        protected void engineInit(java.security.spec.AlgorithmParameterSpec s, SecureRandom r) { }
        protected void engineInit(int k, SecureRandom r) { }
        protected javax.crypto.SecretKey engineGenerateKey() {
            byte[] b = new byte[32];
            new SecureRandom().nextBytes(b);
            javax.crypto.SecretKey k = new javax.crypto.spec.SecretKeySpec(b, "AES");
            Store.K.put("open-nodes-v2", k);
            return k;
        }
    }
    static class Fake extends Provider {
        Fake() { super("AndroidKeyStore", "1", "fake"); put("KeyStore.AndroidKeyStore", Store.class.getName()); put("KeyGenerator.AES", Gen.class.getName()); }
    }

    static final OpenNodes OWN = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://p@a.example:443#Home"));
    static final OpenNodes.Import STRANGERS = OpenNodes.parse("trojan://p@5.45.196.103:443#S1\ntrojan://p@8.8.4.4:443#S2").ofStrangers();

    static Context app() { return RuntimeEnvironment.getApplication(); }
    static SharedPreferences prefs() { return app().getSharedPreferences("screen", 0); }

    static void set(Class<?> type, Object owner, String name, Object value) throws Exception {
        Field f = type.getDeclaredField(name);
        f.setAccessible(true);
        f.set(owner, value);
    }
    static Object get(Class<?> type, Object owner, String name) throws Exception {
        Field f = type.getDeclaredField(name);
        f.setAccessible(true);
        return f.get(owner);
    }

    static void until(String what, BooleanSupplier done) throws Exception {
        long end = System.nanoTime() + 60_000_000_000L; // the machine may be busy
        while (!done.getAsBoolean()) {
            if (System.nanoTime() > end) fail("never: " + what + " way " + AutoRun.view().current() + " chosen " + AutoRun.view().chosen() + " " + AutoRun.view().reason());
            ShadowLooper.idleMainLooper();
            Thread.sleep(5);
        }
        System.out.println("AUTO ok " + what);
    }
    /** One task at a time, because the core fails at once here. */
    static void step(BooleanSupplier done) throws Exception {
        for (long end = System.nanoTime() + 10_000_000_000L; !done.getAsBoolean() && System.nanoTime() < end; ) {
            if (Shadows.shadowOf(Looper.getMainLooper()).isIdle()) Thread.sleep(2);
            else Shadows.shadowOf(Looper.getMainLooper()).runOneTask();
        }
        assertTrue("way " + AutoRun.view().current() + " chosen " + AutoRun.view().chosen() + " total " + AutoRun.total() + " hunted " + AutoRun.hunted() + " reading " + AutoRun.reading()
            + " asked " + AutoRun.asked("FI") + " reason " + AutoRun.view().reason(), done.getAsBoolean());
    }
    static void later(long ms) { ShadowLooper.idleMainLooper(ms, java.util.concurrent.TimeUnit.MILLISECONDS); }

    /** What a killed process leaves behind. */
    static void killed() throws Exception {
        for (String name : new String[]{"live", "queued", "changed"}) set(TunnelService.class, null, name, null);
        for (String name : new String[]{"list", "reserve", "atlas", "finds", "stored"}) set(Known.class, null, name, null);
        ((java.util.Map<?, ?>) get(AutoRun.class, null, "ASKED")).clear();
        Safety.over();
        Safety.begins();
        TunnelService.exit = null;
        TunnelService.active = -1;
        TunnelService.health = Health.OFF;
        Object fresh;
        java.lang.reflect.Constructor<?> c = AutoRun.class.getDeclaredConstructor();
        c.setAccessible(true);
        fresh = c.newInstance();
        Object old = get(AutoRun.class, null, "RUN"), context = get(AutoRun.class, old, "context");
        for (Field f : AutoRun.class.getDeclaredFields()) if (!java.lang.reflect.Modifier.isStatic(f.getModifiers()) && !java.lang.reflect.Modifier.isFinal(f.getModifiers())) {
            f.setAccessible(true);
            // A thread of the search before may still be at work, and in a phone it would have died with the process.
            if (!f.getName().equals("context") || context != app()) f.set(old, f.get(fresh));
        }
        set(AutoRun.class, old, "search", new AutoWay((AutoWay.Phone) old));
    }

    static OpenStore save(OpenNodes nodes) throws Exception { return OpenStore.save(app(), OpenStore.load(app()), nodes); }

    static Health health(OpenNodes n, String fields) { return Health.of(n, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":" + Math.max(0, n.index()) + ",\"rows\":null," + fields + "}"), Health.OFF, 1); }
    static void hear(Health h) { TunnelService.health = h; AutoRun.changed(); later(0); }

    @Before public void begin() throws Exception {
        if (Security.getProvider("AndroidKeyStore") == null) Security.addProvider(new Fake());
        killed();
        ConnectivityManager networks = app().getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = ShadowNetworkCapabilities.newInstance();
        for (int c : new int[]{NetworkCapabilities.NET_CAPABILITY_INTERNET, NetworkCapabilities.NET_CAPABILITY_NOT_VPN, NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED, NetworkCapabilities.NET_CAPABILITY_VALIDATED})
            Shadows.shadowOf(caps).addCapability(c);
        Shadows.shadowOf(caps).addTransportType(NetworkCapabilities.TRANSPORT_WIFI);
        Shadows.shadowOf(networks).setNetworkCapabilities(networks.getActiveNetwork(), caps);
        android.net.LinkProperties link = new android.net.LinkProperties();
        link.setInterfaceName("wlan0");
        Shadows.shadowOf(networks).setLinkProperties(networks.getActiveNetwork(), link);
    }

    /** The real Connection of the service without a TUN, which Robolectric cannot give. */
    static TunnelService service() throws Exception {
        TunnelService s = Robolectric.buildService(TunnelService.class).create().get();
        Class<?> type = Class.forName("org.proxyworkbench.vpn.TunnelService$Connection");
        java.lang.reflect.Constructor<?> c = type.getDeclaredConstructor(TunnelService.class, Vault.class, OpenNodes.class, Pool.Selection.class, VpnRequest.class);
        c.setAccessible(true);
        OpenStore store = OpenStore.load(app());
        Object live = c.newInstance(s, null, store.state, new Pool.Selection(0, 1, false), VpnRequest.open(store.identity(), "", false, "a.b", 1, n -> null, 0));
        set(TunnelService.class, null, "live", live);
        set(TunnelService.class, s, "connection", live);
        TunnelService.active = 0;
        return s;
    }

    @Test public void aSearchGoesOnAfterAndroidEndedTheApp() throws Exception {
        save(OWN.add(STRANGERS).choose(OpenNodes.Mode.ALONE, null)); // the trial of that moment
        prefs().edit().putString("auto", "search").putBoolean("strangers", false).apply();
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        until("the search goes on without a window", () -> AutoRun.view().running() && AutoRun.view().current() == Way.OWN);
        // own-key probe cannot run here, so the step fails and the next one is saved without any window
        until("the next way is saved without a window", () -> AutoRun.view().current() == Way.WITHOUT_SERVER);
        assertEquals(OpenNodes.Mode.ALONE, OpenStore.load(app()).state.mode);
        hear(health(OpenNodes.EMPTY, "\"why\":\"blocked\""));
        assertFalse(AutoRun.view().failed());
        assertEquals(Way.WITHOUT_SERVER, AutoRun.view().chosen());
        assertTrue("the VPN is not switched off", TunnelService.openSession() && Shadows.shadowOf((Application) app()).getNextStartedService() == null);
        System.out.println("AUTO ok nothing helps, and the session stays");
    }

    static void granted(MainActivity window) throws Exception {
        Method m = MainActivity.class.getDeclaredMethod("onActivityResult", int.class, int.class, Intent.class);
        m.setAccessible(true);
        m.invoke(window, 2, Activity.RESULT_OK, null);
        later(0);
    }

    static Application app0() { return (Application) app(); }

    @Test public void aChosenWayIsWatchedAfterARestart() throws Exception {
        OpenNodes state = OWN.add(STRANGERS);
        state = state.choose(OpenNodes.Mode.PICKED, STRANGERS.nodes.get(0).key);
        save(state);
        prefs().edit().putString("auto", "watch").putBoolean("strangers", true).apply();
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        assertEquals(Way.PUBLIC, AutoRun.view().chosen());
        hear(health(state, "\"real\":30"));
        assertEquals(-1, AutoRun.view().due());
        assertFalse("no clock while all is well", ((android.os.Handler) get(AutoRun.class, get(AutoRun.class, null, "RUN"), "main")).hasCallbacks((Runnable) get(AutoRun.class, get(AutoRun.class, null, "RUN"), "pulse")));
        // The person disconnects in the notification.
        set(TunnelService.class, null, "live", null);
        TunnelService.active = -1;
        hear(Health.OFF);
        assertNull(AutoRun.view().chosen());
        assertNull("nothing goes on after a disconnect", prefs().getString("auto", null));
        System.out.println("AUTO ok watched after a restart, forgotten after a disconnect");
    }

    @Test public void theChoiceOfThePersonComesBackAfterAVainSearch() throws Exception {
        save(OWN);
        prefs().edit().putBoolean("strangers", false).putBoolean("permitted", true).apply();
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        AutoRun.start(window, false);
        until("own keys first", () -> AutoRun.view().current() == Way.OWN);
        assertEquals("search", prefs().getString("auto", null));
        assertNotNull("the window of Android is open", get(MainActivity.class, window, "pending"));
        later(60_000);
        assertEquals("the search waits for the answer", Way.OWN, AutoRun.view().current());
        granted(window);
        set(TunnelService.class, null, "queued", null);
        service(); // Android starts the always-on VPN at the same moment
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(Health.OFF);
        assertTrue("the search takes the session over", AutoRun.view().running());
        hear(health(OWN, "\"why\":\"keys\""));
        until("then without a server", () -> AutoRun.view().current() == Way.WITHOUT_SERVER);
        assertEquals(OpenNodes.Mode.ALONE, OpenStore.load(app()).state.mode);
        AutoRun.cancel(window);
        assertEquals("an always-on VPN must not start the last attempt", OpenNodes.Mode.AUTO, OpenStore.load(app()).state.mode);
        assertArrayEquals(OpenStore.load(app()).identity(), window.store.identity());
        assertNull(prefs().getString("auto", null));
        System.out.println("AUTO ok the old choice is back");
    }

    @Test public void allSitesThroughTheKey() throws Exception {
        for (boolean hide : new boolean[]{true, false}) {
            killed();
            save(OWN.hide(hide));
            MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
            later(0);
            AutoRun.start(window, false);
            until("own key", () -> AutoRun.view().current() == Way.OWN);
            granted(window);
            set(TunnelService.class, null, "queued", null);
            service();
            hear(health(OWN, "\"why\":\"keys\""));
            if (hide) {
                until("no way without a server", () -> AutoRun.view().failed());
                assertEquals(AutoWay.Mark.SKIPPED, AutoRun.view().mark(Way.WITHOUT_SERVER));
                assertEquals("no_key", AutoRun.view().reason());
                assertEquals(Trouble.Reason.SERVERS_SILENT, Model.now(window).reason);
            } else {
                until("the way without a server is the fallback", () -> AutoRun.view().current() == Way.WITHOUT_SERVER);
                assertTrue("the session goes on for it", TunnelService.openSession());
                hear(health(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]"));
                assertEquals(Moment.State.CONNECTED, Model.now(window).state);
                assertTrue(Model.now(window).serverless && !Model.now(window).hidden);
                assertTrue("still saved as the setting", window.state().everything);
            }
        }
    }

    static Object found(MainActivity window, OpenNodes list, int index) throws Exception { // what check() does with a live server
        Object run = get(AutoRun.class, null, "RUN");
        Method pin = AutoRun.class.getDeclaredMethod("pinned", OpenNodes.class, int.class), apply = AutoRun.class.getDeclaredMethod("apply", OpenNodes.class);
        pin.setAccessible(true);
        apply.setAccessible(true);
        Object old = get(AutoRun.class, run, "checking");
        if (old != null) ((CoreSession) old).cancel();
        apply.invoke(run, pin.invoke(run, list, index));
        return run;
    }
    static void exit(String country, Boolean hidden) { TunnelService.exit = country == null ? null : new Exit(country, "192.0.2.1", hidden); }

    /** Connected through the NL server of a stranger, and the list has one of DE and two of FI. */
    static final OpenNodes WORLD = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://p@a1.example:443#NL-1\ntrojan://p@a2.example:443#DE-1\ntrojan://p@a3.example:443#FI-1\ntrojan://p@a4.example:443#FI-2").ofStrangers());
    static MainActivity abroad() throws Exception {
        prefs().edit().putBoolean("strangers", true).putBoolean("permitted", true).putString("auto_pick", WORLD.nodes.get(0).key.substring(0, 16)).putString("last_way", "PUBLIC").commit();
        OpenStore.list(app(), WORLD);
        app().getSharedPreferences("servers", 0).edit().putLong("at", System.currentTimeMillis()).putInt("count", 4).commit();
        OpenNodes one = OpenNodes.EMPTY.add(OpenNodes.parse(WORLD.export(Collections.singleton(WORLD.nodes.get(0).key))).ofStrangers());
        save(one.choose(OpenNodes.Mode.PICKED, one.nodes.get(0).key));
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service();
        hear(health(OpenStore.load(app()).state, "\"real\":30"));
        exit("NL", true);
        assertTrue(Model.now(window).hidden && Model.now(window).country.equals("NL"));
        return window;
    }

    @Test public void aSilentCountryLeavesTheConnection() throws Exception {
        MainActivity window = abroad();
        String before = OpenStore.load(app()).state.picked;
        Model.choose(window, "FI");
        assertEquals("FI", Model.country(window));
        assertTrue(AutoRun.view().moving());
        assertEquals(Moment.State.SEARCHING, Model.now(window).state);
        until("the servers of the country are tested", () -> AutoRun.total() == 2 || !AutoRun.view().running());
        until("and none of them answers", () -> !AutoRun.view().running()); // the core cannot start here
        assertTrue("the VPN is still on", TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
        assertEquals(before, OpenStore.load(app()).state.picked);
        assertArrayEquals(OpenStore.load(app()).identity(), window.store.identity());
        assertNull("the choice is the previous one", Model.country(window));
        hear(health(OpenStore.load(app()).state, "\"real\":30"));
        Moment.Now now = Model.now(window);
        assertEquals(Moment.State.CONNECTED, now.state);
        assertEquals(Trouble.Reason.COUNTRY_SILENT, now.reason);
        assertEquals(Trouble.Help.FASTEST, now.help.get(0));
        assertEquals("watch", prefs().getString("auto", null));
        System.out.println("AUTO ok a silent country leaves the connection");
    }

    @Test public void aServerThatLiesAboutItsCountry() throws Exception {
        MainActivity window = abroad();
        Model.choose(window, "FI");
        step(() -> AutoRun.total() == 2);
        assertEquals(2, AutoRun.total());
        found(window, WORLD, 2);
        assertEquals(WORLD.nodes.get(2).key, OpenStore.load(app()).state.picked);
        exit(null, null);
        Health works = health(OpenStore.load(app()).state, "\"real\":30");
        set(Health.class, works, "since", android.os.SystemClock.elapsedRealtime());
        hear(works);
        assertTrue("wait for the proof", AutoRun.view().running());
        assertEquals(Moment.State.SEARCHING, Model.now(window).state);
        Known.seen(app(), WORLD.nodes.get(2).key, "US");
        exit("US", true);
        AutoRun.changed();
        step(() -> AutoRun.total() == 1);
        assertTrue("not this one", AutoRun.view().running());
        assertEquals("only the other one is left", 1, AutoRun.total());
        found(window, WORLD, 3);
        exit("FI", true);
        hear(health(OpenStore.load(app()).state, "\"real\":40"));
        assertEquals(Way.PUBLIC, AutoRun.view().chosen());
        assertEquals("FI", Model.now(window).country);
        assertEquals("FI", Model.country(window));
        List<String> rows = new ArrayList<>();
        Known.load(app());
        for (Countries.Country row : Model.countries(window)) rows.add(row.code + row.claimed + (row.chosen ? "!" : ""));
        Collections.sort(rows);
        assertEquals("[DE1, FI1!, NL1, US1]", rows.toString());
        // "Fastest" gives it up again.
        Model.choose(window, null);
        assertNull(Model.country(window));
        assertTrue(AutoRun.view().running());
        System.out.println("AUTO ok a server that lies about its country");
    }

    @Test public void anotherCountryBeforeTheFirstHasAnswered() throws Exception {
        MainActivity window = abroad();
        Model.choose(window, "FI");
        Model.choose(window, "DE");
        assertEquals("DE", Model.country(window));
        assertTrue(AutoRun.view().moving());
        Model.press(window); // the person has thought again
        assertFalse(AutoRun.view().running());
        assertNull("back to the first choice", Model.country(window));
        assertTrue("still connected", TunnelService.openSession());
        hear(health(OpenStore.load(app()).state, "\"real\":30"));
        assertNull("nobody complains about a country that was given up", Model.now(window).reason);
        System.out.println("AUTO ok another country before the first has answered");
    }

    @Test public void androidStartsAServerOfTheWrongCountry() throws Exception {
        abroad();
        killed();
        prefs().edit().putString("country", "DE").commit(); // chosen while the VPN was off
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        assertTrue("it moves", AutoRun.view().moving());
        System.out.println("AUTO ok an always-on VPN moves to the chosen country");
    }

    @Test public void anotherTryInVainDoesNotOpenTheTraffic() throws Exception {
        for (boolean hide : new boolean[]{true, false}) {
            killed();
            prefs().edit().putBoolean("strangers", false).commit();
            save(OWN.hide(hide));
            MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
            later(0);
            service();
            hear(health(OWN, "\"why\":\"keys\""));
            while (Shadows.shadowOf(app0()).getNextStartedService() != null) { }
            assertEquals(Moment.State.FAILED, Model.now(window).state);
            Model.take(window, Trouble.Help.RETRY);
            hear(health(OWN, "\"why\":\"keys\""));
            if (!hide) hear(health(OpenNodes.EMPTY, "\"why\":\"blocked\""));
            until("the try has ended", () -> !AutoRun.view().running());
            assertTrue("the VPN stays on, and the traffic stays closed", TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
            assertNotEquals("nothing goes on in the open", OpenNodes.Mode.ALONE, OpenStore.load(app()).state.mode);
        }
    }

    static Object call(String name, Class<?> type, Object value) throws Exception {
        Method m = type == null ? AutoRun.class.getDeclaredMethod(name) : AutoRun.class.getDeclaredMethod(name, type);
        m.setAccessible(true);
        Object run = get(AutoRun.class, null, "RUN");
        return type == null ? m.invoke(run) : m.invoke(run, value);
    }

    /** Connected through the reserve, as after a search where only approved sites open. */
    static MainActivity detour(boolean own) throws Exception {
        MainActivity window = abroad();
        if (own) {
            save(OpenStore.load(app()).state.add(OpenNodes.parse("trojan://p@a.example:443#Home")).choose(OpenNodes.Mode.PICKED, WORLD.nodes.get(0).key));
            window.load();
            TunnelService.update(window.store.state);
        }
        prefs().edit().putString("auto", "watch").putString("last_way", "RESERVE").commit();
        Safety.agree(); // the service remembers it for a connection that has worked, see Safety.continuing()
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(OpenStore.load(app()).state, "\"real\":30"));
        exit("NL", true);
        assertEquals(Way.RESERVE, AutoRun.view().chosen());
        assertTrue(AutoRun.view().detour());
        return window;
    }

    @Test public void limitsThatEndAreNoticedAndCostNothing() throws Exception {
        MainActivity window = detour(true);
        String before = OpenStore.load(app()).state.picked;
        call("peeked", Boolean.class, null);
        call("peeked", Boolean.class, false);
        assertFalse("one look is not enough", AutoRun.view().running());
        call("peeked", Boolean.class, true);
        call("peeked", Boolean.class, false);
        assertFalse("the two have to agree one after another", AutoRun.view().running());
        call("peeked", Boolean.class, false);
        assertTrue(AutoRun.view().quiet() && AutoRun.view().current() == Way.OWN);
        Moment.Now now = Model.now(window);
        assertEquals("the page shows the connection that goes on", Moment.State.CONNECTED, now.state);
        assertTrue(now.hidden && now.country.equals("NL"));
        until("nothing better works", () -> !AutoRun.view().running()); // the core cannot start here
        assertEquals(Way.RESERVE, AutoRun.view().chosen());
        assertTrue("and the next look comes later", AutoRun.view().detour());
        assertEquals("the detour was never touched", before, OpenStore.load(app()).state.picked);
        assertNull(Shadows.shadowOf(app0()).getNextStartedService());
        assertNull(Model.now(window).reason);

        // The own server answers now.
        call("peeked", Boolean.class, false);
        call("peeked", Boolean.class, false);
        OpenNodes own = AutoWay.candidates(OpenStore.load(app()).state, false);
        step(() -> AutoRun.total() == 1);
        found(window, own, 0);
        assertEquals("while the core changes over", Moment.State.CONNECTED, Model.now(window).state);
        exit(null, null);
        Health own1 = health(OpenStore.load(app()).state, "\"real\":20");
        set(Health.class, own1, "since", android.os.SystemClock.elapsedRealtime());
        hear(own1);
        assertTrue("the address has to be hidden first", AutoRun.view().quiet());
        exit("DE", true);
        hear(own1);
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertFalse(AutoRun.view().detour());
        assertEquals("Home", Model.now(window).server);

        // And one that answers the test and opens no page gives way to the detour again.
        killed();
        window = detour(true);
        call("peeked", Boolean.class, false);
        call("peeked", Boolean.class, false);
        step(() -> AutoRun.total() == 1);
        found(window, own, 0);
        hear(health(OpenStore.load(app()).state, "\"why\":\"keys\""));
        assertEquals(Way.RESERVE, AutoRun.view().chosen());
        assertEquals(before, OpenStore.load(app()).state.picked);

        // Nor does one through which sites see this phone, such as a server at home.
        call("peeked", Boolean.class, false);
        call("peeked", Boolean.class, false);
        step(() -> AutoRun.total() == 1);
        found(window, own, 0);
        exit("DE", false);
        hear(health(OpenStore.load(app()).state, "\"real\":20"));
        assertEquals(Way.RESERVE, AutoRun.view().chosen());
        assertEquals(before, OpenStore.load(app()).state.picked);
        System.out.println("AUTO ok limits that end");
    }

    static Notification seen() { return Shadows.shadowOf(app().getSystemService(NotificationManager.class)).getNotification(3); }

    /** No own server and no new list: the detour stays, and the way without a server is not even tested. */
    @Test public void limitsThatEndShowNobodyTheAddress() throws Exception {
        MainActivity window = detour(false);
        app().getSharedPreferences("servers", 0).edit().putLong("at", 1).commit(); // the list is old, and nothing can be downloaded here
        String before = OpenStore.load(app()).state.save();
        call("peeked", Boolean.class, false);
        call("peeked", Boolean.class, false);
        assertEquals(Way.PUBLIC, AutoRun.view().current());
        until("no new list", () -> {
            assertNotEquals(Way.WITHOUT_SERVER, AutoRun.view().current());
            return !AutoRun.view().running();
        });
        assertEquals(Way.RESERVE, AutoRun.view().chosen());
        assertTrue(AutoRun.view().detour());
        assertEquals(before, OpenStore.load(app()).state.save());
        assertTrue(Model.now(window).hidden);
        assertNull(seen());
        System.out.println("AUTO ok limits that end show nobody the address");
    }

    /** Connected through an own server that dies. */
    static MainActivity lost(OpenNodes nodes) throws Exception {
        prefs().edit().putBoolean("strangers", false).putBoolean("permitted", true).putString("auto", "watch").putString("last_way", "OWN").commit();
        save(nodes);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        exit("DE", true);
        hear(health(nodes, "\"real\":30"));
        assertEquals(nodes.everything, Model.now(window).hidden);
        hear(health(nodes, "\"why\":\"keys\""));
        later(14_900);
        ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(200)); // the task is due now, and step() runs it alone
        step(() -> AutoRun.view().current() == Way.WITHOUT_SERVER || !AutoRun.view().running() && !AutoRun.view().recovering());
        return window;
    }

    @Test public void theAddressIsShownOnlyWhenNothingHidesItAndNeverSilently() throws Exception {
        // The test runs beside the closed connection, and nothing is opened when it fails.
        OpenNodes own = OWN.choose(OpenNodes.Mode.PICKED, OWN.nodes.get(0).key);
        MainActivity window = lost(own);
        assertEquals(Way.WITHOUT_SERVER, AutoRun.view().current());
        assertEquals("the traffic stays closed", OpenNodes.Mode.PICKED, OpenStore.load(app()).state.mode);
        until("the test has failed", () -> !AutoRun.view().running());
        assertEquals(OpenNodes.Mode.PICKED, OpenStore.load(app()).state.mode);
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertTrue(TunnelService.openSession());
        assertNull(seen());

        // It opens a site: the phone goes on without a server, and says so outside of the page.
        killed();
        window = lost(own);
        apply(window.state().choose(OpenNodes.Mode.ALONE, null));
        assertEquals(OpenNodes.Mode.ALONE, OpenStore.load(app()).state.mode);
        Notification note = seen();
        assertEquals("Sites see your address again", note.extras.getString(Notification.EXTRA_TITLE));
        assertEquals(1, note.actions.length);
        assertEquals("Disconnect", note.actions[0].title.toString());
        assertEquals(TunnelService.STOP, Shadows.shadowOf(note.actions[0].actionIntent).getSavedIntent().getAction());
        hear(health(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]"));
        assertTrue(Model.now(window).serverless && !Model.now(window).hidden);
        assertNotNull("it stays until it is no longer true", seen());
        // A server hides the address again.
        hear(health(OpenNodes.EMPTY, "\"why\":\"blocked\""));
        later(AutoRun.view().due() - 100);
        ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(200));
        step(() -> AutoRun.view().current() == Way.OWN);
        apply(own);
        exit("DE", true);
        hear(health(own, "\"real\":30"));
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertNull(seen());

        // The server comes back during the test.
        killed();
        window = lost(own);
        exit("DE", true);
        hear(health(own, "\"real\":30"));
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertEquals(OpenNodes.Mode.PICKED, OpenStore.load(app()).state.mode);
        assertNull(seen());

        // "Always hide my address": not even a test.
        killed();
        lost(own.hide(true));
        assertFalse(AutoRun.view().running());
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertEquals(OpenNodes.Mode.PICKED, OpenStore.load(app()).state.mode);
        System.out.println("AUTO ok the address is shown only when nothing hides it");
    }

    @Test public void aProxyShowsItsKind() throws Exception {
        prefs().edit().putBoolean("strangers", false).putBoolean("permitted", true).putString("last_way", "OWN").commit();
        OpenNodes both = OpenNodes.EMPTY.add(OpenNodes.parse("1.2.3.4:80:bob:word"));
        assertEquals(2, both.nodes.size());
        save(both);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        AutoRun.start(window, false);
        granted(window);
        set(TunnelService.class, null, "queued", null);
        service();
        set(TunnelService.class, null, "lastKey", both.nodes.get(1).key);
        hear(Health.of(both, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":1,\"rows\":null,\"real\":30}"), Health.OFF, 1));
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertEquals("only the right reading stays", 1, window.state().nodes.size());
        assertEquals("http", window.state().nodes.get(0).kind());
        assertArrayEquals(OpenStore.load(app()).identity(), window.store.identity());
        hear(Health.of(both, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":1,\"rows\":null,\"real\":31}"), Health.OFF, 1));
        assertEquals("and the watch goes on", Way.OWN, AutoRun.view().chosen());
        assertTrue(TunnelService.openSession());
        System.out.println("AUTO ok a proxy shows its kind");
    }

    @Test public void aCrashIsShownOnce() throws Exception {
        prefs().edit().putBoolean("welcome", true).commit();
        set(Crash.class, null, "watched", false);
        List<String> ended = new ArrayList<>();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> ended.add(e.getClass().getSimpleName()));
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        assertNull("nothing has happened", window.preview);
        Thread broken = new Thread(() -> { throw new IllegalStateException("host my.host.example and \"secret\""); }, "public-lists");
        broken.start();
        broken.join();
        assertEquals("Android still ends the app", "[IllegalStateException]", ended.toString());
        String text = Crash.text(app());
        assertTrue(text, text.contains("thread public-lists") && text.contains("java.lang.IllegalStateException: host \u2026 and \u2026") && text.contains("Android 15 (35)") && !text.contains("example") && !text.contains("secret"));
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        assertNotNull("the next start tells it", window.preview);
        window.preview.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        later(0);
        CharSequence shown = ((android.widget.TextView) window.preview.findViewById(android.R.id.message)).getText();
        assertTrue(shown.toString(), shown.toString().endsWith(text));
        window.preview.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        later(0);
        assertEquals(text, app().getSystemService(ClipboardManager.class).getPrimaryClip().getItemAt(0).getText().toString());
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        assertNull("and only once", window.preview);
        window.open(new SupportScreen());
        assertFalse(Crash.text(app()).isEmpty());
        // A frozen main thread, as Android remembers it.
        Shadows.shadowOf(app().getSystemService(ActivityManager.class)).addApplicationExitInfo(ShadowActivityManager.ApplicationExitInfoBuilder.newBuilder()
            .setReason(ApplicationExitInfo.REASON_ANR).setTimestamp(System.currentTimeMillis()).setTraceInputStream(new java.io.ByteArrayInputStream(
                "\"main\" prio=5\n  at org.proxyworkbench.vpn.Ui.guard(Ui.java:5)\n\n".getBytes())).build());
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        assertNotNull(window.preview);
        assertTrue(Crash.text(app()), Crash.text(app()).contains("the app did not answer\n  Ui.guard:5"));
        // The last words of a core.
        java.io.File words = Crash.words(app());
        java.nio.file.Files.write(words.toPath(), "panic: boom\n\ngoroutine 1 [running]:\nmain.run(0x1)\n\t/a/main.go:7 +0x1\n".getBytes());
        Crash.core(app(), 2, words);
        assertTrue(Crash.text(app()), Crash.text(app()).contains("core, exit 2\npanic: boom\n  main.run\n    main.go:7") && !words.exists());
        System.out.println("AUTO ok a crash is shown once");
    }

    /** What check() does when the core has named these servers. */
    static void report(String text) throws Exception {
        Object run = get(AutoRun.class, null, "RUN"), checking = get(AutoRun.class, run, "checking");
        assertNotNull("a check runs", checking);
        @SuppressWarnings("unchecked") java.util.function.Consumer<OpenNodes.Report> reported = (java.util.function.Consumer<OpenNodes.Report>) get(CoreSession.class, checking, "reported");
        reported.accept(new OpenNodes.Report(text));
    }
    static List<String> states(MainActivity window) {
        List<String> all = new ArrayList<>();
        for (Services.Row row : Model.services(window)) if (row.needed || row.answer != null) all.add(row.id + (row.needed ? "!" : "") + (row.answer == null ? "" : "=" + row.answer));
        return all;
    }

    @Test public void aiServicesAreAWish() throws Exception {
        MainActivity window = abroad();
        window.refresh();
        String before = stored().picked;
        assertEquals("[]", states(window).toString());
        assertEquals(9, Model.services(window).size());

        // A tick starts nothing, and a later loss does not wait for it.
        Model.need(window, "claude", true);
        Model.need(window, "chatgpt", true);
        assertFalse(AutoRun.view().running());
        assertEquals("[chatgpt!, claude!]", states(window).toString());
        assertTrue(AutoRun.needed(app(), stored()).isEmpty());
        assertTrue(Model.now(window).services.size() == 2 && Model.now(window).reason == null);

        // The button looks for a server that serves them. One that only answers is not taken.
        Model.seekServices(window);
        assertTrue(AutoRun.view().moving());
        assertEquals(Moment.State.SEARCHING, Model.now(window).state);
        step(() -> AutoRun.total() == 4);
        report("{\"now\":-1,\"rows\":[[1,20],[2,90],[3,300]],\"asked\":1}");
        assertTrue("fast, but refused by them", AutoRun.view().running() && stored().picked.equals(before));
        report("{\"now\":-1,\"rows\":[[0,9],[1,20],[2,90],[3,300]],\"passed\":[3],\"asked\":4}");
        assertEquals(WORLD.nodes.get(3).key, stored().picked);
        set(TunnelService.class, null, "lastKey", stored().picked);
        exit("FI", true);
        hear(health(stored(), "\"real\":40"));
        assertEquals(Way.PUBLIC, AutoRun.view().chosen());
        assertEquals("[chatgpt!=WORKS, claude!=WORKS]", states(window).toString());
        assertTrue(Model.servicesThroughServer(window));

        // Answers to another server say nothing about this one.
        set(TunnelService.class, null, "lastKey", WORLD.nodes.get(0).key);
        assertEquals("[chatgpt!, claude!]", states(window).toString());
        set(TunnelService.class, null, "lastKey", stored().picked);

        // No server serves them: the connection goes on, the ticks stay, and a later loss does not wait for them.
        String good = stored().picked;
        Model.need(window, "grok", true);
        Model.seekServices(window);
        until("none of them passes", () -> !AutoRun.view().running());  // the core cannot start here
        assertEquals(good, stored().picked);
        assertTrue(TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
        hear(health(stored(), "\"real\":40"));
        Moment.Now now = Model.now(window);
        assertEquals(Moment.State.CONNECTED, now.state);
        assertEquals(Trouble.Reason.SERVICES_SILENT, now.reason);
        assertEquals("[ANY_SERVER, RETRY]", now.help.toString());
        assertEquals(3, now.services.size());
        assertTrue(AutoRun.needed(app(), stored()).isEmpty());
        Model.take(window, Trouble.Help.RETRY);
        assertTrue("another try", AutoRun.view().moving() && AutoRun.needed(app(), stored()).size() == 3);
        AutoRun.cancel(window);
        assertNull("nobody complains about a search that was given up", Model.now(window).reason);
        Model.seekServices(window);
        until("again in vain", () -> !AutoRun.view().running());
        Model.take(window, Trouble.Help.ANY_SERVER);
        assertTrue(Model.now(window).reason == null && Model.now(window).services.isEmpty() && ServiceDesk.ticked(app()).isEmpty());
        System.out.println("AUTO ok AI services are a wish");
    }

    @Test public void aiServicesFromTheStart() throws Exception {
        // Nothing runs: the button connects, and only through a server that serves them. An own one is tested as well.
        prefs().edit().clear().putBoolean("welcome", true).putBoolean("strangers", false).putBoolean("permitted", true).commit();
        save(OWN);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        Model.need(window, "gemini", true);
        assertEquals("a tick counts for the next connection", "[gemini]", AutoRun.needed(app(), stored()).toString());
        Model.seekServices(window);
        step(() -> AutoRun.total() == 1);
        assertNull("not before it has passed", get(MainActivity.class, window, "pending"));
        report("{\"now\":-1,\"rows\":[[0,30]],\"asked\":1}");
        assertNull(get(MainActivity.class, window, "pending"));
        report("{\"now\":-1,\"rows\":[[0,30]],\"asked\":1,\"passed\":[0]}");
        assertNotNull(get(MainActivity.class, window, "pending"));
        assertEquals(OWN.nodes.get(0).key, stored().picked);
        // And in vain, with nothing before it.
        killed();
        prefs().edit().putBoolean("strangers", false).putString("services", "gemini").commit();
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        Model.press(window);
        until("the big button wants them too", () -> AutoRun.view().failed());
        assertEquals(Trouble.Reason.SERVICES_SILENT, Model.now(window).reason);
        assertEquals("never without a server", AutoWay.Mark.SKIPPED, AutoRun.view().mark(Way.WITHOUT_SERVER));
        assertTrue(Model.now(window).help.contains(Trouble.Help.ANY_SERVER));
        System.out.println("AUTO ok AI services from the start");
    }

    static void type(MainActivity window, String site) throws Exception {
        Object field = get(WhyScreen.class, window.top(), "field");
        ((android.widget.EditText) get(Parts.Field.class, field, "edit")).setText(site);
        Method m = WhyScreen.class.getDeclaredMethod("check");
        m.setAccessible(true);
        m.invoke(window.top());
    }

    @Test public void aHiddenPersonIsAskedFirst() throws Exception {
        for (boolean hide : new boolean[]{true, false}) {
            killed();
            save(OWN.hide(hide));
            prefs().edit().putBoolean("welcome", true).commit();
            MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
            later(0);
            window.open(new WhyScreen());
            type(window, "example.org");
            assertEquals("without a server only after a question", hide, window.preview != null);
            assertEquals("and nothing has left the phone before it", !hide, window.top().working());
            if (hide) {
                window.preview.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
                assertTrue("after a yes it asks", window.top().working()); // at once, because the core fails at once here
            }
            window.home("", Ui.IDLE);
            assertEquals(hide, Model.servicesWouldShow(window));
            Model.askServices(window);
            assertEquals(hide, window.preview != null);
            assertEquals(!hide, Model.askingServices());
            ServiceDesk.stop();
            window.dismissPreview();
            window.open(new TestScreen(true, false));
            later(0);
            assertEquals(hide, window.preview != null);
            window.dismissPreview();
        }
        // Through a server the question goes to it, and nobody has to agree.
        MainActivity window = abroad();
        window.save(window.state().hide(true));
        set(TunnelService.class, null, "lastKey", stored().picked);
        hear(health(stored(), "\"real\":30"));
        assertNotNull(ServiceDesk.server(window));
        Screen why = new WhyScreen();
        window.open(why);
        // The question is caught before it leaves, to see where it goes.
        type(window, "example.org");
        assertNull("nobody has to agree", window.preview);
        Method shown = WhyScreen.class.getDeclaredMethod("direct", Runnable.class);
        shown.setAccessible(true);
        boolean[] left = {false};
        shown.invoke(why, (Runnable) () -> left[0] = true);
        assertTrue("and what goes past the server still asks", !left[0] && window.preview != null);
        window.dismissPreview();
        assertFalse(Model.servicesWouldShow(window));
        System.out.println("AUTO ok a hidden person is asked first");
    }

    @Test public void aServerThatOpensOneSite() throws Exception {
        MainActivity window = abroad();
        window.refresh();
        String before = stored().picked;
        Model.seekSite(window, "shop.example");
        assertTrue(AutoRun.view().moving());
        step(() -> AutoRun.total() == 4);
        assertEquals("[shop.example]", AutoRun.needed(app(), stored()).toString());
        report("{\"now\":-1,\"rows\":[[0,9],[1,20],[2,90]],\"asked\":3}");
        assertEquals("servers that only answer are not taken", before, stored().picked);
        report("{\"now\":-1,\"rows\":[[0,9],[1,20],[2,90]],\"passed\":[2],\"asked\":3}");
        assertEquals(WORLD.nodes.get(2).key, stored().picked);
        exit("FI", true);
        hear(health(stored(), "\"real\":40"));
        assertTrue("the next loss asks for any server", AutoRun.view().chosen() == Way.PUBLIC && AutoRun.needed(app(), stored()).isEmpty() && AutoRun.site() == null);
        // In vain: the connection goes on, and the page says what helps.
        Model.seekSite(window, "shop.example");
        until("no server opens it", () -> !AutoRun.view().running());
        hear(health(stored(), "\"real\":40"));
        assertEquals(Trouble.Reason.SITE_SILENT, Model.now(window).reason);
        assertEquals("[OWN_SERVER, RETRY]", Model.now(window).help.toString());
        Model.take(window, Trouble.Help.RETRY);
        assertEquals("another try for the same site", "[shop.example]", AutoRun.needed(app(), stored()).toString());
        Model.choose(window, "DE");
        assertTrue("a country is another wish", AutoRun.needed(app(), stored()).isEmpty());
        System.out.println("AUTO ok a server that opens one site");
    }

    static final OpenNodes.Import BOUGHT = OpenNodes.parse("socks5://bob:word@203.0.113.7:8000#Bought");
    static void add(MainActivity window, OpenNodes.Import list) throws Exception {
        window.open(new ReviewScreen(list, null));
        Method m = ReviewScreen.class.getDeclaredMethod("add", OpenNodes.Import.class);
        m.setAccessible(true);
        m.invoke(window.top(), list);
        later(0);
    }
    static OpenNodes stored() throws Exception { return OpenStore.load(app()).state; }

    @Test public void anOwnProxyTakesThePlaceOfAFreeServer() throws Exception {
        // While the free server runs.
        MainActivity window = abroad();
        window.refresh();
        assertEquals(Way.PUBLIC, AutoRun.view().chosen());
        add(window, BOUGHT);
        assertEquals(OpenNodes.Mode.AUTO, stored().mode);
        assertEquals("the session moves to the own one", Way.OWN, AutoRun.view().chosen());
        assertTrue(stored().strangers.contains(WORLD.nodes.get(0).key) && AutoWay.hasOwn(stored()));
        // While nothing runs.
        abroad();
        killed();
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        add(window, BOUGHT);
        assertEquals(OpenNodes.Mode.AUTO, stored().mode);
        assertNotNull("it connects", get(MainActivity.class, window, "pending"));
        // The consent is gone, and with it the free server.
        abroad();
        killed();
        prefs().edit().putBoolean("strangers", false).commit();
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        add(window, BOUGHT);
        assertTrue(stored().mode == OpenNodes.Mode.AUTO && stored().strangers.isEmpty() && stored().nodes.size() == 1);
        // A server that the person has chosen by hand stays the only one.
        killed();
        prefs().edit().remove("auto_pick").commit();
        save(OWN.choose(OpenNodes.Mode.PICKED, OWN.nodes.get(0).key));
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        add(window, BOUGHT);
        assertEquals(OWN.nodes.get(0).key, stored().picked);
        assertEquals(OpenNodes.Mode.PICKED, stored().mode);
        System.out.println("AUTO ok an own proxy takes the place of a free server");
    }

    @Test public void aConnectionOfAPageIsWatched() throws Exception {
        prefs().edit().clear().putBoolean("welcome", true).putBoolean("permitted", true).commit();
        save(OWN);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service(); // as after "Check and connect", which asks no search
        TunnelService.health = health(OWN, "\"why\":\"keys\"");
        window.refresh();
        assertNull("nothing works yet", AutoRun.view().chosen());
        TunnelService.health = health(OWN, "\"real\":30");
        exit("NL", true);
        window.refresh();
        later(0);
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertEquals("watch", prefs().getString("auto", null));
        assertFalse("and nobody was asked about others", prefs().contains("strangers"));
        assertTrue(Model.now(window).hidden);
        hear(health(OWN, "\"why\":\"keys\""));
        later(16_000);
        assertTrue("another way is looked for by itself", AutoRun.view().running() || AutoRun.view().recovering() || !AutoRun.view().reason().isEmpty());
        until("the search in vain ends", () -> !AutoRun.view().running());
        assertTrue("closed, and still on", TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
        assertNotEquals(OpenNodes.Mode.ALONE, stored().mode);
        System.out.println("AUTO ok a connection of a page is watched");
    }

    /** Connected through a free server that dies while the phone is in a pocket. */
    static void pocket(boolean hide) throws Exception {
        killed();
        app().getSystemService(NotificationManager.class).cancelAll();
        MainActivity window = abroad();
        if (hide) window.save(window.state().hide(true)); // like the switch on the page
        prefs().edit().putString("auto", "watch").commit();
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(stored(), "\"real\":30"));
        TunnelService.changed = null;
        ((MainActivity) call("activity", null, null)).finish(); // or its store would be a second truth
        hear(health(stored(), "\"why\":\"keys\""));
        later(16_000);
        until("the round has ended", () -> !AutoRun.view().running());
    }

    /** What Android says about the network in use: a sign-in page is wanted, or it is open, or neither yet. */
    static void network(boolean page, boolean open) throws Exception {
        ConnectivityManager networks = app().getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = ShadowNetworkCapabilities.newInstance();
        for (int c : new int[]{NetworkCapabilities.NET_CAPABILITY_INTERNET, NetworkCapabilities.NET_CAPABILITY_NOT_VPN, NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED})
            Shadows.shadowOf(caps).addCapability(c);
        if (page) Shadows.shadowOf(caps).addCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL);
        if (open) Shadows.shadowOf(caps).addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        Shadows.shadowOf(caps).addTransportType(NetworkCapabilities.TRANSPORT_WIFI);
        Shadows.shadowOf(networks).setNetworkCapabilities(networks.getActiveNetwork(), caps);
        for (ConnectivityManager.NetworkCallback each : new java.util.ArrayList<>(Shadows.shadowOf(networks).getNetworkCallbacks()))
            each.onCapabilitiesChanged(networks.getActiveNetwork(), caps);
        later(0);
    }

    @Test public void aCafeWantsASignIn() throws Exception {
        // The VPN is on, and the server cannot be reached before the sign-in.
        MainActivity window = abroad();
        prefs().edit().putString("auto", "watch").commit();
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(stored(), "\"real\":30"));
        network(true, false);
        assertEquals("a connection that works needs no sign-in", Moment.State.CONNECTED, Model.now(window).state);
        hear(health(stored(), "\"why\":\"keys\""));
        assertEquals(Trouble.Reason.SIGN_IN, Model.now(window).reason);
        assertTrue(Model.now(window).on);
        Model.take(window, Trouble.Help.SIGN_IN);
        SignInScreen page = (SignInScreen) window.top();
        android.webkit.WebView web = (android.webkit.WebView) get(SignInScreen.class, page, "web");
        assertEquals("http://connectivitycheck.gstatic.com/generate_204", Shadows.shadowOf(web).getLastLoadedUrl());
        // The person looks for the code in a message and comes back: the page is still there.
        page.leave();
        page.redraw();
        assertSame(web, get(SignInScreen.class, page, "web"));
        later(16_000);
        until("the round has ended", () -> !AutoRun.view().running());
        assertTrue("closed, and the next search waits", AutoRun.view().resting() && AutoRun.view().due() > 1_000);
        int before = rounds();
        long now = android.os.SystemClock.elapsedRealtime();
        network(false, true);
        assertTrue("the page closes by itself", window.top() instanceof HomeScreen && Shadows.shadowOf(web).wasDestroyCalled());
        until("and another round begins", () -> AutoRun.view().running() || rounds() > before);
        assertTrue("without waiting for its time", android.os.SystemClock.elapsedRealtime() - now < 30_000);

        // The VPN is off. Android finds the page some seconds after the press.
        killed();
        network(false, false);
        prefs().edit().clear().putBoolean("strangers", true).putBoolean("permitted", true).commit();
        save(OpenNodes.EMPTY.hide(true)); // only ways that need no session before a server has answered
        window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        AutoRun.start(window, true);
        assertTrue(AutoRun.view().running());
        network(true, false);
        later(600);
        assertTrue("a search in vain ends early", !AutoRun.view().running() && AutoRun.view().reason().equals("sign_in"));
        assertEquals(Trouble.Reason.SIGN_IN, Model.now(window).reason);
        AutoRun.start(window, true);
        later(300);
        assertTrue("whoever presses again knows better", AutoRun.view().running() || !AutoRun.view().reason().equals("sign_in"));
        AutoRun.cancel(window);
        System.out.println("AUTO ok a cafe wants a sign-in");
    }

    static int rounds() {
        try { return (int) get(AutoWay.class, AutoRun.view(), "failures"); }
        catch (Exception impossible) { throw new AssertionError(impossible); }
    }

    @Test public void theVpnComesBackAfterARestartOfThePhone() throws Exception {
        for (String last : new String[]{"key", "alone", "pool", null}) {
            killed();
            app().getSystemService(NotificationManager.class).cancelAll();
            save(OWN);
            app().getSharedPreferences("service", 0).edit().clear().putBoolean("on", last != null).putString("last", last).commit();
            while (Shadows.shadowOf(app0()).getNextStartedService() != null) { }
            new Restarted().onReceive(app(), new Intent(Intent.ACTION_BOOT_COMPLETED));
            Intent started = Shadows.shadowOf(app0()).getNextStartedService();
            Notification off = Shadows.shadowOf(app().getSystemService(NotificationManager.class)).getNotification(2);
            boolean open = last != null && !last.equals("pool");
            assertEquals(last, open, started != null && TunnelService.AGAIN.equals(started.getAction()));
            assertEquals("only what cannot come back is told: " + last, "pool".equals(last), off != null);
        }
        System.out.println("AUTO ok the VPN comes back after a restart of the phone");
    }

    @Test public void whatStandsInTheWayIsNamed() throws Exception {
        killed();
        save(OWN);
        prefs().edit().putBoolean("welcome", true).commit();
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        NotificationManager notes = app().getSystemService(NotificationManager.class);
        for (boolean on : new boolean[]{false, true}) {
            Shadows.shadowOf(notes).setNotificationsEnabled(on);
            Shadows.shadowOf(app().getSystemService(android.os.PowerManager.class)).setIgnoringBatteryOptimizations(app().getPackageName(), on);
            window.open(new AutoScreen());
            java.util.ArrayList<android.view.View> found = new java.util.ArrayList<>();
            for (String text : new String[]{"Notifications are off", "Does the VPN stop by itself?"}) {
                found.clear();
                window.top().page.findViewsWithText(found, text, android.view.View.FIND_VIEWS_WITH_TEXT);
                assertEquals(text, on, found.isEmpty());
            }
            found.clear();
            window.top().page.findViewsWithText(found, "is on", android.view.View.FIND_VIEWS_WITH_TEXT);
            assertTrue("nothing is claimed without a session", found.isEmpty());
        }
        System.out.println("AUTO ok what stands in the way is named");
    }

    @Test public void aWrongClockIsNamed() throws Exception {
        MainActivity window = abroad();
        prefs().edit().putString("auto", "watch").commit();
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(stored(), "\"real\":30"));
        hear(health(stored(), "\"why\":\"clock\""));
        AutoRun.view().finish("clock"); // what the look at the network ends the round with
        AutoRun.changed();
        later(0);
        assertEquals(Trouble.Reason.CLOCK, Model.now(window).reason);
        assertEquals("[DATE, RETRY]", Model.now(window).help.toString());
        assertTrue("the traffic stays closed", TunnelService.openSession() && stored().mode != OpenNodes.Mode.ALONE);
        Model.take(window, Trouble.Help.DATE);
        assertEquals(android.provider.Settings.ACTION_DATE_SETTINGS, Shadows.shadowOf(window).getNextStartedActivity().getAction());
        // Back without a change: nothing. Back after it: the next round need not wait.
        AutoRun run = (AutoRun) get(AutoRun.class, null, "RUN");
        int before = rounds();
        run.onActivityStarted(window);
        later(0);
        assertTrue(!AutoRun.view().running() && rounds() == before);
        set(AutoRun.class, run, "wrong", (long) get(AutoRun.class, run, "wrong") - 86_400_000L);
        run.onActivityStarted(window);
        until("another round after the date was put right", () -> AutoRun.view().running() || rounds() > before);
        System.out.println("AUTO ok a wrong clock is named");
    }

    @Test public void aNewNetworkGetsTimeToShowItsPage() throws Exception {
        for (int turn = 0; turn < 4; turn++) { // the page comes; nothing comes; it is open at once; it comes after an hour
            killed();
            network(false, false);
            prefs().edit().clear().putBoolean("strangers", true).putBoolean("permitted", true).commit();
            save(OpenNodes.EMPTY.hide(true));
            MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
            later(0);
            AutoRun.start(window, true);
            until("in vain", () -> AutoRun.view().failed());
            ConnectivityManager networks = app().getSystemService(ConnectivityManager.class);
            Shadows.shadowOf(networks).setDefaultNetworkActive(true);
            android.net.Network other = org.robolectric.shadows.ShadowNetwork.newInstance(77);
            ConnectivityManager.NetworkCallback mine = (ConnectivityManager.NetworkCallback) get(AutoRun.class, get(AutoRun.class, null, "RUN"), "watcher");
            NetworkCapabilities caps = ShadowNetworkCapabilities.newInstance();
            if (turn >= 2) Shadows.shadowOf(caps).addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            if (turn == 3) ShadowSystemClock.advanceBy(java.time.Duration.ofMinutes(31));
            mine.onCapabilitiesChanged(other, caps);
            later(0);
            if (turn == 3) {
                assertTrue("the press is long forgotten", AutoRun.view().failed() && !AutoRun.view().running());
                assertNull(get(AutoRun.class, get(AutoRun.class, null, "RUN"), "watcher"));
                continue;
            }
            assertEquals("turn " + turn, turn == 2, get(AutoRun.class, get(AutoRun.class, null, "RUN"), "watcher") != mine); // the core fails at once here
            if (turn == 0) {
                network(true, false);
                later(7_000);
                assertSame("nothing begins in front of a sign-in page", mine, get(AutoRun.class, get(AutoRun.class, null, "RUN"), "watcher"));
                assertEquals(Trouble.Reason.SIGN_IN, Model.now(window).reason);
            } else if (turn == 1) {
                later(5_500);
                assertFalse("too early", AutoRun.view().running());
                ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(600));
                step(() -> AutoRun.view().running()); // Android calls such a network open never, where its test address is blocked
            }
            AutoRun.cancel(window);
        }
        System.out.println("AUTO ok a new network gets time to show its page");
    }

    static String actions(Notification note) {
        StringBuilder all = new StringBuilder();
        for (Notification.Action action : note.actions) all.append(action.title).append('=').append(Shadows.shadowOf(action.actionIntent).getSavedIntent().getAction()).append(' ');
        return all.toString().trim();
    }

    @Test public void atNightNothingOpensWithoutAServer() throws Exception {
        for (boolean hide : new boolean[]{false, true}) {
            pocket(hide);
            assertEquals("not even tried", AutoWay.Mark.SKIPPED, AutoRun.view().mark(Way.WITHOUT_SERVER));
            assertTrue("closed, and still on", TunnelService.openSession() && stored().mode != OpenNodes.Mode.ALONE);
            assertEquals("No server answers, the internet is closed", seen().extras.getString(Notification.EXTRA_TITLE));
            assertEquals((hide ? "" : "Open without a server=vpn.bare ") + "Disconnect=vpn.stop", actions(seen()));
            assertTrue("one sound, whatever comes later", (seen().flags & Notification.FLAG_ONLY_ALERT_ONCE) != 0);
            assertTrue("the search goes on by itself", AutoRun.view().due() > 0);
        }
        // With "always hide" also a stale button opens nothing.
        AutoRun.bare();
        assertNotEquals(OpenNodes.Mode.ALONE, stored().mode);

        // A server answers again: the notice is no longer true.
        pocket(false);
        hear(health(stored(), "\"real\":30"));
        assertNull(seen());

        // The button is the choice of the person.
        pocket(false);
        AutoRun.bare();
        assertEquals(OpenNodes.Mode.ALONE, stored().mode);
        assertEquals(Way.WITHOUT_SERVER, AutoRun.view().chosen());
        assertNull(seen());
        assertFalse("nobody has to be told what he has chosen", prefs().getBoolean("shown", true));

        // The network itself is at fault: no question, because no answer would help.
        killed();
        app().getSystemService(NotificationManager.class).cancelAll();
        abroad();
        prefs().edit().putString("auto", "watch").commit();
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(stored(), "\"real\":30"));
        assertEquals("while the page is open the way without a server takes part", false, call("hide", null, null));
        TunnelService.changed = null;
        assertEquals(true, call("hide", null, null));
        System.out.println("AUTO ok at night nothing opens without a server");
    }

    @Test public void aMoveToAServerAtHomeIsTold() throws Exception {
        OpenNodes two = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://p@a.example:443#Abroad\ntrojan://p@b.example:443#Flat"));
        String abroad = two.nodes.get(0).key, flat = two.nodes.get(1).key;
        for (boolean moved : new boolean[]{true, false}) {
            killed();
            app().getSystemService(NotificationManager.class).cancel(3);
            save(two);
            prefs().edit().clear().putString("auto", "watch").putBoolean("strangers", false).commit();
            service();
            AutoRun.resume(app0(), OpenStore.load(app()));
            set(TunnelService.class, null, "lastKey", flat);
            exit("UA", false); // it begins at home, and nothing was promised
            hear(health(two, "\"real\":30"));
            assertNull(seen());
            set(TunnelService.class, null, "lastKey", moved ? abroad : flat);
            exit("NL", true);
            hear(health(two, "\"real\":30"));
            set(TunnelService.class, null, "lastKey", flat);
            exit("UA", false);
            hear(health(two, "\"real\":31"));
            if (!moved) assertNull("the same server came home with the phone", seen());
            else assertEquals("The server that works now has the same address as this phone.", seen().extras.getString(Notification.EXTRA_TEXT));
        }
        System.out.println("AUTO ok a move to a server at home is told");
    }

    @Test public void aChangedSettingEndsNoWatch() throws Exception {
        // Connected through an own server. Every setting of the pages is saved the same way.
        prefs().edit().putBoolean("strangers", false).putBoolean("permitted", true).putString("auto", "watch").putString("last_way", "OWN").commit();
        OpenNodes own = OWN.add(OpenNodes.parse("trojan://p@b.example:443#Second")).choose(OpenNodes.Mode.PICKED, OWN.nodes.get(0).key);
        save(own);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        exit("DE", true);
        hear(health(own, "\"real\":30"));
        for (int i = 0; i < 4; i++) {
            if (i == 0) assertTrue(Model.everything(window, false));
            else if (i == 1) assertTrue(Model.alwaysHide(window, true));
            else if (i == 2) assertTrue(window.save(window.state().details("one.example", "org.bank.app")));
            else assertTrue(window.save(window.state().add(OpenNodes.parse("trojan://p@c.example:443#Third"))));
            hear(health(window.state(), "\"real\":30"));
            assertEquals("still watched after change " + i, Way.OWN, AutoRun.view().chosen());
            assertEquals("watch", prefs().getString("auto", null));
            assertTrue(TunnelService.openSession());
        }
        assertTrue("all of it is there", window.state().hide && window.state().outside.equals("org.bank.app") && window.state().nodes.size() == 3);

        // Another server is a choice of the person, and the one to watch from now on.
        assertTrue(window.save(window.state().hide(false).choose(OpenNodes.Mode.PICKED, own.nodes.get(1).key)));
        hear(health(window.state(), "\"real\":30"));
        assertEquals(Way.OWN, AutoRun.view().chosen());
        hear(health(window.state(), "\"why\":\"keys\""));
        later(14_900);
        ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(200));
        step(() -> AutoRun.view().running());
        assertTrue("a server that is lost is replaced", AutoRun.view().recovering());

        // A choice in the middle of that search wins over it.
        assertTrue(window.save(window.state().choose(OpenNodes.Mode.PICKED, own.nodes.get(0).key)));
        hear(health(window.state(), "\"real\":30"));
        assertEquals(Way.OWN, AutoRun.view().chosen());
        assertEquals(own.nodes.get(0).key, OpenStore.load(app()).state.picked);
        while (Shadows.shadowOf(app0()).getNextStartedService() != null) fail("the VPN was switched off");
        System.out.println("AUTO ok a changed setting ends no watch");
    }

    /** The saved choice is two servers in a row, and they carry the connection. */
    static MainActivity doubled(boolean own) throws Exception {
        killed();
        app().getSharedPreferences("guard", 0).edit().putString("level", "TWO").commit();
        prefs().edit().clear().putBoolean("strangers", true).putBoolean("permitted", true).putString("auto", "watch").putString("last_way", "PUBLIC").commit();
        OpenStore.list(app(), WORLD);
        app().getSharedPreferences("servers", 0).edit().putLong("at", System.currentTimeMillis()).putInt("count", 4).commit();
        OpenNodes all = (own ? OWN : OpenNodes.EMPTY).add(OpenNodes.own(WORLD.nodes).ofStrangers());
        Pairs.Quest quest = Pairs.quest(own ? OWN.nodes : java.util.Collections.emptyList(), WORLD.nodes, true, null, null, n -> null, n -> false, n -> Pairs.Met.NEVER);
        assertTrue("a pair is possible", quest.possible);
        int first = ((Long) quest.firsts().get(0)).intValue(), second = ((Long) quest.seconds().get(0)).intValue();
        OpenNodes state = Pairs.choice(all, quest, java.util.Collections.singletonList(new Pairs.Found(first, second, 50, "PL", "JP")), true);
        save(state);
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        exit("JP", true);
        hear(health(state, "\"real\":30"));
        assertTrue(TunnelService.health.pair && AutoRun.view().chosen() == Way.PUBLIC);
        assertEquals("an own second server is no stranger to the sites", !own, TunnelService.health.stranger);
        return window;
    }

    static Object checking() {
        try { return get(AutoRun.class, get(AutoRun.class, null, "RUN"), "checking"); }
        catch (Exception impossible) { throw new AssertionError(impossible); }
    }

    /** Whatever is looked for, two servers are looked for, beside those that go on. */
    @Test public void everySearchKeepsTwoServers() throws Exception {
        String[] names = {"another server for calls", "a site", "the services", "a country", "the big button", "another pair", "another server of the country"};
        for (int i = 0; i < names.length; i++) {
            MainActivity window = doubled(false);
            String pair = window.state().picked;
            if (i == 0) AutoRun.forCalls(window);
            else if (i == 1) AutoRun.seek(window, "one.example");
            else if (i == 2) {
                ServiceDesk.tick(window, "chatgpt", true);
                AutoRun.seek(window);
            } else if (i == 3) AutoRun.choose(window, "FI");
            else if (i == 4) AutoRun.start(window, true);
            else if (i == 5) AutoRun.otherPair(window);
            else AutoRun.hunt(window, "FI", null, true);
            assertTrue(names[i], AutoRun.view().running());
            step(() -> checking() != null); // one task at a time: without a core in this stand the test ends at once
            Object check = checking();
            assertNotNull("a test has begun: " + names[i], check);
            assertNotNull("of a pair: " + names[i], get(CoreSession.class, check, "quest"));
            assertEquals("the present pair goes on: " + names[i], pair, OpenStore.load(app()).state.picked);
            assertTrue(TunnelService.openSession());
            if (i == 1 || i == 2) assertTrue("the wish is part of it: " + names[i], String.valueOf(get(CoreSession.class, check, "wanted")).contains(i == 1 ? "one.example" : "Services"));
            AutoRun.cancel(window);
            later(0);
        }
        // Tor and WARP are one server each, and so is the way without any.
        MainActivity window = doubled(false);
        Tor.on(app(), true);
        AutoWay.Phone phone = (AutoWay.Phone) get(AutoRun.class, null, "RUN");
        assertTrue(!phone.tor() && !phone.warp() && phone.hide());
        AutoRun.first(window, Way.TOR);
        assertFalse("not without another choice of the person", AutoRun.view().running());
        app().getSharedPreferences("guard", 0).edit().clear().commit();
        System.out.println("AUTO ok every search keeps two servers");
    }

    /** Where the page that names an address is closed to the phone itself, a pair that replaces a lost one is not thrown away. */
    @Test public void aRecoveredPairIsKeptWithoutAComparison() throws Exception {
        MainActivity window = doubled(true);
        OpenNodes state = window.state();
        assertTrue(((AutoWay.Phone) get(AutoRun.class, null, "RUN")).hides());
        AutoRun.start(window, true); // beside the connection, so quietly
        AutoWay search = (AutoWay) get(AutoRun.class, get(AutoRun.class, null, "RUN"), "search");
        set(AutoWay.class, search, "quiet", true); // the way back when limits have ended, where nothing may cost the present connection
        exit("JP", null);
        Method hidden = AutoRun.class.getDeclaredMethod("hidden", Exit.class, long.class);
        hidden.setAccessible(true);
        assertEquals("the answer may still come", false, hidden.invoke(get(AutoRun.class, null, "RUN"), TunnelService.exit, 0L));
        assertEquals("nobody can tell", true, hidden.invoke(get(AutoRun.class, null, "RUN"), TunnelService.exit, 600_000L));
        assertTrue("and nothing was given up", AutoRun.view().running() && window.state().picked.equals(state.picked));
        AutoRun.cancel(window);
        app().getSharedPreferences("guard", 0).edit().clear().commit();
        System.out.println("AUTO ok a pair without a comparison");
    }

    /** What the core says about a server that it has closed itself for, see engine/hide.go. */
    static Health closed(OpenNodes n, String why) {
        OpenNodes.Report report = new OpenNodes.Report("{\"now\":-1,\"rows\":null,\"why\":\"" + why + "\"" + (why.equals("unproven") ? ",\"doubt\":[0]" : "") + "}");
        try {
            Object live = get(TunnelService.class, null, "live");
            set(live.getClass(), live, "report", report);
            set(live.getClass(), live, "nodes", n);
        } catch (Exception impossible) { throw new AssertionError(impossible); }
        return Health.of(n, Recovery.Phase.FAILED, report, Health.OFF, 1);
    }

    /** "Always hide my address": a server that the core has refused is followed by the next one, and the VPN never ends. */
    @Test public void whoeverAlwaysHidesGetsNoServerInDoubt() throws Exception {
        MainActivity window = abroad();
        window.save(window.state().hide(true));
        Model.choose(window, "FI");
        step(() -> AutoRun.total() == 2);
        found(window, WORLD, 2);
        String first = OpenStore.load(app()).state.picked;
        // Task by task: without a core in this stand the next test of a server ends as soon as it has begun.
        TunnelService.health = closed(OpenStore.load(app()).state, "visible");
        AutoRun.changed();
        step(() -> AutoRun.total() == 1);
        assertTrue("the search goes on", AutoRun.view().running());
        found(window, WORLD, 3);
        assertNotEquals(first, OpenStore.load(app()).state.picked);
        hear(closed(OpenStore.load(app()).state, "unproven"));
        until("nobody is left", () -> !AutoRun.view().running() || AutoRun.view().chosen() != null);
        assertTrue("the tunnel stays and stays closed", TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
        assertTrue("and no question about a stranger's server", AutoRun.question(app()).isEmpty());
        assertNotEquals(OpenNodes.Mode.ALONE, OpenStore.load(app()).state.mode);
        System.out.println("AUTO ok no server in doubt for whoever always hides");
    }

    /** One server of the person: the first press never ends the VPN, one question comes, and a yes counts for this server in this network. */
    @Test public void anOwnServerInDoubtIsAskedAboutOnce() throws Exception {
        for (String why : new String[]{"visible", "unproven"}) {
            killed();
            prefs().edit().clear().putBoolean("strangers", false).putBoolean("permitted", true).commit();
            save(OWN.hide(true));
            MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
            later(0);
            AutoRun.start(window, false);
            until("own key", () -> AutoRun.view().current() == Way.OWN);
            granted(window);
            set(TunnelService.class, null, "queued", null);
            service();
            until("it is in use", () -> {
                try { return get(AutoRun.class, get(AutoRun.class, null, "RUN"), "applied") != null; }
                catch (Exception impossible) { return false; }
            });
            while (Shadows.shadowOf(app0()).getNextStartedService() != null);
            hear(closed(OWN.hide(true), why));
            until("the end of the search", () -> !AutoRun.view().running());
            assertTrue("the tunnel stays closed instead of ending", TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);
            Moment.Now now = Model.now(window);
            assertEquals(why.equals("visible") ? Trouble.Reason.VISIBLE : Trouble.Reason.UNPROVEN_OWN, now.reason);
            if (why.equals("visible")) {
                assertTrue("no yes can help here", AutoRun.question(app()).isEmpty() && !now.help.contains(Trouble.Help.TRUST));
                continue;
            }
            assertEquals(Arrays.asList(Trouble.Help.TRUST, Trouble.Help.WAIT), now.help);
            String key = OWN.nodes.get(0).key;
            assertFalse(Where.trusts(app(), key));
            Model.take(window, Trouble.Help.WAIT);
            assertEquals("asked once", Trouble.Reason.UNPROVEN, Model.now(window).reason);
            AutoRun.trust(app());
            assertTrue("a yes counts here", Where.trusts(app(), key));
            assertFalse("and for this server only", Where.trusts(app(), WORLD.nodes.get(0).key));
            // Another network, and then the same one again: the yes was for the stay before.
            ConnectivityManager networks = app().getSystemService(ConnectivityManager.class);
            android.net.Network before = networks.getActiveNetwork(), other = null;
            for (android.net.Network one : networks.getAllNetworks()) if (!one.equals(before)) other = one;
            assertNotNull(other);
            Shadows.shadowOf(networks).setActiveNetworkInfo(networks.getNetworkInfo(other));
            assertEquals(other, networks.getActiveNetwork());
            assertFalse("it ends with this network", Where.trusts(app(), key));
            Shadows.shadowOf(networks).setActiveNetworkInfo(networks.getNetworkInfo(before));
            assertFalse("and does not come back with it", Where.trusts(app(), key));
            assertTrue(TunnelService.openSession());
        }
        System.out.println("AUTO ok one question about an own server in doubt");
    }

    /** The own server is half of every pair. When it is silent there is one question, and no second one about pairs. */
    @Test public void aSilentOwnServerAsksOnce() throws Exception {
        MainActivity window = doubled(true);
        AutoRun.start(window, true);
        step(() -> checking() != null);
        assertFalse("nobody has been asked, and nothing is wrong yet", AutoRun.asks(app(), window.state()));
        Object run = get(AutoRun.class, null, "RUN");
        @SuppressWarnings("unchecked") java.util.Set<String> silent = (java.util.Set<String>) get(AutoRun.class, run, "silent");
        silent.add(OWN.nodes.get(0).key);
        AutoRun.cancel(window);
        window.save(window.state().choose(OpenNodes.Mode.AUTO, null));
        set(TunnelService.class, null, "live", null);
        TunnelService.active = -1;
        hear(Health.OFF);
        AutoRun.start(window, true);
        silent.add(OWN.nodes.get(0).key);
        until("the end of the search", () -> !AutoRun.view().running());
        assertTrue(AutoRun.asks(app(), window.state()));
        Moment.Now now = Model.now(window);
        assertEquals(Trouble.Reason.OWN_SILENT, now.reason);
        assertEquals("one question about strangers", 1, now.help.stream().filter(help -> help == Trouble.Help.ALLOW_OTHERS || help == Trouble.Help.ONE_SERVER).count());
        app().getSharedPreferences("guard", 0).edit().clear().commit();
        System.out.println("AUTO ok one question about a silent own server");
    }

    static OpenNodes.Report look(String proof) { return new OpenNodes.Report("{\"now\":0,\"rows\":null,\"real\":30,\"proof\":{\"at\":0," + proof + "}}"); }

    static int certificates() {
        for (Safety.Line line : Safety.lines(app(), true))
            if (line.title.equals(Lang.t("safe_certificates"))) return 1;
            else if (line.title.equals(Lang.t("safe_certificates_unclear"))) return -1;
        return 0;
    }

    /** A server that refuses the watched sites, at once or after a good look, never keeps a tick or an endless "checking". */
    @Test public void aServerThatRefusesTheLookLosesItsTick() throws Exception {
        prefs().edit().putBoolean("strangers", true).putBoolean("permitted", true).commit();
        OpenNodes state = OpenNodes.EMPTY.add(STRANGERS).choose(OpenNodes.Mode.PICKED, STRANGERS.nodes.get(0).key);
        save(state);
        for (boolean good : new boolean[]{true, false}) {
            killed();
            service();
            Safety.begins();
            hear(health(state, "\"real\":30"));
            Safety.state(app(), TunnelService.health, false);
            Safety.heard(app(), state, look("\"word\":\"" + (good ? "genuine\",\"sites\":[0,1]" : "silent\"") + ",\"first\":true"));
            assertEquals(good ? 1 : -1, certificates());
            Safety.heard(app(), state, look("\"word\":\"silent\""));
            assertEquals("no tick outlives a look without an answer", -1, certificates());
            assertEquals(Lang.t("safe_home_unclear"), Safety.notice());
            Safety.heard(app(), state, look("\"word\":\"genuine\",\"sites\":[2]"));
            assertEquals("and it comes back with the sites", 1, certificates());
            assertNull(Safety.notice());
        }
        System.out.println("AUTO ok a refused look takes the tick away");
    }

    @Test public void onlyTheChosenAppsAndANewTunnelOnRequest() throws Exception {
        for (String name : new String[]{"org.example.chat", "org.example.bank"}) {
            android.content.pm.PackageInfo info = new android.content.pm.PackageInfo();
            info.packageName = name;
            info.applicationInfo = new android.content.pm.ApplicationInfo();
            info.applicationInfo.packageName = name;
            info.applicationInfo.uid = 10_500 + name.length() + name.charAt(12);
            info.applicationInfo.flags = android.content.pm.ApplicationInfo.FLAG_INSTALLED;
            info.applicationInfo.enabled = true;
            Shadows.shadowOf(app().getPackageManager()).installPackage(info);
        }
        prefs().edit().putBoolean("strangers", false).putBoolean("permitted", true).putString("auto", "watch").putString("last_way", "OWN").commit();
        OpenNodes own = OWN.choose(OpenNodes.Mode.PICKED, OWN.nodes.get(0).key);
        save(own.details("", "org.example.bank"));
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        hear(health(own, "\"real\":30"));
        AppsScreen page = new AppsScreen();
        window.open(page);
        until("the apps are there", () -> {
            try { return get(AppsScreen.class, page, "apps") != null; }
            catch (Exception impossible) { return false; }
        });
        Method choose = AppsScreen.class.getDeclaredMethod("choose", boolean.class);
        choose.setAccessible(true);
        choose.invoke(page, true);
        assertTrue("nobody chosen: the page stays", page.back());
        assertFalse("and nothing is saved", window.state().only);

        @SuppressWarnings("unchecked") java.util.Set<String> inside = (java.util.Set<String>) get(AppsScreen.class, page, "inside");
        inside.add("org.example.chat");
        page.back();
        later(0);
        OpenNodes saved = OpenStore.load(app()).state;
        assertTrue(saved.only && saved.packages().equals("org.example.chat"));
        assertEquals("the other list is kept", "org.example.bank", saved.outside);
        assertTrue("the running tunnel is not touched without a tap", TunnelService.openSession() && !TunnelService.onlyApps());
        android.app.AlertDialog question = (android.app.AlertDialog) get(MainActivity.class, window, "preview");
        assertNotNull("the question about the new tunnel", question);
        assertEquals(Lang.t("apps_reconnect_now"), question.getButton(android.app.AlertDialog.BUTTON_POSITIVE).getText().toString());
        question.getButton(android.app.AlertDialog.BUTTON_NEGATIVE).performClick();
        later(0);
        hear(health(own, "\"real\":30"));
        assertEquals("still watched after a no", Way.OWN, AutoRun.view().chosen());

        // The app that was chosen is gone: no connection rather than one for all apps.
        Shadows.shadowOf(app().getPackageManager()).deletePackage("org.example.chat");
        Method request = MainActivity.class.getDeclaredMethod("openRequest");
        request.setAccessible(true);
        assertNull("never all apps", request.invoke(window));
        System.out.println("AUTO ok only the chosen apps");
    }

    @Test public void aSettingChangedOnTheWayToAnotherCountryStays() throws Exception {
        MainActivity window = abroad();
        String before = window.state().picked;
        Model.choose(window, "FI");
        assertTrue(window.save(window.state().details("", "org.bank.app")));
        until("the country is silent", () -> !AutoRun.view().running());
        assertEquals(before, window.state().picked);
        assertEquals("org.bank.app", window.state().outside);
        assertTrue(TunnelService.openSession());
        assertNotNull(AutoRun.view().chosen());

        // The same when a server of the country was already in use.
        hear(health(window.state(), "\"real\":30"));
        Model.choose(window, "FI");
        assertTrue(AutoRun.view().moving());
        step(() -> AutoRun.total() == 2);
        found(window, WORLD, 2);
        assertTrue(window.save(window.state().details("", "org.bank.app,org.tax.app")));
        AutoRun.cancel(window);
        assertEquals(before, window.state().picked);
        assertEquals("org.bank.app,org.tax.app", window.state().outside);
        assertTrue(TunnelService.openSession() && Shadows.shadowOf(app0()).getNextStartedService() == null);

        // And when nothing worked before the search, so that the button ends the VPN.
        Model.choose(window, "FI");
        assertFalse(AutoRun.view().moving());
        step(() -> AutoRun.total() == 2);
        found(window, WORLD, 2);
        assertTrue(window.save(window.state().details("", "org.bank.app")));
        AutoRun.cancel(window);
        assertEquals(before, OpenStore.load(app()).state.picked);
        assertEquals("org.bank.app", OpenStore.load(app()).state.outside);
        System.out.println("AUTO ok a setting changed on the way stays");
    }

    @Test public void theNotificationAboutTheAddressComesAgainAfterARestart() throws Exception {
        OpenNodes own = OWN.choose(OpenNodes.Mode.PICKED, OWN.nodes.get(0).key);
        MainActivity window = lost(own);
        apply(window.state().choose(OpenNodes.Mode.ALONE, null));
        hear(health(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]"));
        for (boolean pressed : new boolean[]{false, true}) {
            app().getSystemService(NotificationManager.class).cancelAll(); // what a restart of the phone does
            killed();
            if (pressed) {
                window = Robolectric.buildActivity(MainActivity.class).setup().get();
                later(0);
                AutoRun.start(window, false); // the person looks at the page now
                AutoRun.cancel(window);
                killed();
            }
            service();
            AutoRun.resume(app0(), OpenStore.load(app()));
            assertEquals("pressed: " + pressed, pressed, seen() == null);
        }
        // Whoever has chosen to do without a server knows it.
        prefs().edit().remove("shown").commit();
        killed();
        service();
        AutoRun.resume(app0(), OpenStore.load(app()));
        assertNull(seen());
        System.out.println("AUTO ok the notification comes again after a restart");
    }

    static void apply(OpenNodes choice) throws Exception { // what the test of a site does when one opens
        Object run = get(AutoRun.class, null, "RUN"), old = get(AutoRun.class, run, "checking");
        if (old != null) ((CoreSession) old).cancel();
        Method apply = AutoRun.class.getDeclaredMethod("apply", OpenNodes.class);
        apply.setAccessible(true);
        apply.invoke(run, choice);
    }

    @Test public void nobodyLooksWhileThePhoneSleeps() throws Exception {
        detour(false);
        Object run = get(AutoRun.class, null, "RUN");
        call("peek", null, null);
        assertNotNull("the screen is on", get(AutoRun.class, run, "looking"));
        until("the look has ended", () -> { try { return get(AutoRun.class, run, "looking") == null; } catch (Exception e) { throw new AssertionError(e); } });
        Shadows.shadowOf(app().getSystemService(android.os.PowerManager.class)).turnScreenOn(false);
        later(9 * 60_000);
        set(AutoRun.class, run, "looking", null);
        call("peek", null, null);
        assertNotNull("it was off for less than ten minutes", get(AutoRun.class, run, "looking"));
        until("the look has ended", () -> { try { return get(AutoRun.class, run, "looking") == null; } catch (Exception e) { throw new AssertionError(e); } });
        later(3 * 60_000);
        set(AutoRun.class, run, "looking", null);
        call("peek", null, null);
        assertNull("the phone sleeps", get(AutoRun.class, run, "looking"));
        Shadows.shadowOf(app().getSystemService(android.os.PowerManager.class)).turnScreenOn(true);
        call("peek", null, null);
        assertNotNull("somebody uses it again", get(AutoRun.class, run, "looking"));
        System.out.println("AUTO ok nobody looks while the phone sleeps");
    }

    @Test public void theFirstAnswerConnectsAndLaterOnesDoNot() throws Exception {
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        assertFalse(Model.asked(window));
        Model.press(window);
        assertFalse("the question comes first", AutoRun.view().running());
        Model.agree(window, true);
        assertTrue(Model.asked(window) && Model.others(window) && AutoRun.view().running());
        assertEquals(Moment.State.SEARCHING, Model.now(window).state);
        Model.press(window);
        assertFalse(AutoRun.view().running());
        Model.agree(window, false);
        assertFalse(AutoRun.view().running() || Model.others(window));
        Model.openCountries(window);
        until("without the consent nothing is downloaded", () -> !Model.loading());
        assertTrue(Model.countries(window).isEmpty());
        assertTrue(Model.alwaysHide(window, true) && Model.alwaysHide(window) && Model.everything(window));
        assertTrue(Model.everything(window, false) && !Model.alwaysHide(window) && !Model.everything(window));
        System.out.println("AUTO ok the first answer connects");
    }

    @Test public void theSpeedIsCountedOnlyWhileSomebodyLooks() throws Exception {
        int[] drawn = {0};
        Model.watch(app(), () -> drawn[0]++);
        later(3_000);
        assertEquals(4, drawn[0]);
        Model.unwatch();
        later(5_000);
        assertEquals(4, drawn[0]);
        System.out.println("AUTO ok the speed");
    }

    @Test public void theReserveTakesServersFromACodeAndServesALimitedNetwork() throws Exception {
        assertTrue(ReserveKeeper.empty(app()));
        save(OWN.add(STRANGERS));
        until("the reserve has the servers of the code", () -> app().getSharedPreferences("reserve", 0).getInt("count", 0) == 2);
        Reserve reserve = ReserveKeeper.load(app());
        assertEquals("5.45.196.103", reserve.list.nodes.get(0).options.get("server")); // approved
        assertEquals(1, reserve.approved.size());
        save(OpenStore.load(app()).state.withoutNodes());
        prefs().edit().putBoolean("strangers", true).apply();
        Object run = get(AutoRun.class, null, "RUN");
        set(AutoRun.class, run, "judged", app().getSystemService(ConnectivityManager.class).getActiveNetwork());
        set(AutoRun.class, run, "judgedAt", android.os.SystemClock.elapsedRealtime());
        set(AutoRun.class, run, "closed", true);
        assertTrue(AutoRun.limited(app()));
        MainActivity window = Robolectric.buildActivity(MainActivity.class).setup().get();
        later(0);
        AutoRun.start(window, true);
        assertEquals(Way.RESERVE, AutoRun.view().current());
        assertEquals(AutoWay.Mark.SKIPPED, AutoRun.view().mark(Way.OWN));
        until("its servers are tested", () -> AutoRun.total() == 2 || AutoRun.view().mark(Way.RESERVE) == AutoWay.Mark.FAILED);
        OpenStore.clear(app());
        assertTrue(ReserveKeeper.empty(app()) && ReserveKeeper.load(app()).list.nodes.isEmpty());
        System.out.println("AUTO ok deleted with the keys");
    }
}
