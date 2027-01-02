// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.TrafficStats;
import android.net.VpnService;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.PatternMatcher;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.screens.TestScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.search.Where;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.LinkCallback;
import org.proxyworkbench.vpn.session.PowerBudget;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.session.TunnelRoutes;
import org.proxyworkbench.vpn.session.UsageStore;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.state.Events;
import org.proxyworkbench.vpn.state.EventsStore;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.OldAndroid;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.Phone;
import org.proxyworkbench.vpn.state.Rotate;
import org.proxyworkbench.vpn.state.SessionSummary;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.Updates;

public final class TunnelService extends VpnService {
    private static final long SLEPT_MS = 30_000L; // ignore a brief screen toggle
    private static final String CHANNEL = "tunnel", LOST = "lost", SEEN = "seen";
    static final String CONNECT = "vpn.connect";
    public static final String STOP = "vpn.stop";
    /** The button of a notice: connect with the saved choice, without the window of the app. */
    static final String AGAIN = "vpn.again";
    static final String BARE = "vpn.bare";
    static final String TRUST = "vpn.trust"; // the same for an own server in doubt, see AutoRun.trust()
    static final String OTHER = "vpn.other";
    static final String BACK = "vpn.back"; // to the server before a change by hand, for two minutes
    static final String PAUSE = "vpn.pause";
    static final String STOP_PAUSED = "vpn.stop.paused";
    static final String PAUSE_TOKEN = "vpn.pause.token";
    private static final String pauseNonce = freshToken();
    private static final String IDLE = "note_off";

    private static String freshToken() {
        byte[] bytes = new byte[16];
        new SecureRandom().nextBytes(bytes);
        StringBuilder out = new StringBuilder(32);
        for (byte b : bytes) out.append(String.format(java.util.Locale.ROOT, "%02x", b));
        return out.toString();
    }

    public static boolean fromPauseNotice(Intent intent) {
        if (intent == null) return false;
        String got = intent.getStringExtra(PAUSE_TOKEN);
        return got != null && MessageDigest.isEqual(
            pauseNonce.getBytes(StandardCharsets.UTF_8),
            got.getBytes(StandardCharsets.UTF_8));
    }
    // Inside the core's own range. Every DNS request to it is answered by the core.
    private static final String CORE_DNS = "198.18.0.2";
    static final long OPEN_RETRY_MS = 60_000L, OPEN_RESTART_MS = 3_000L;
    // A person who leaves home sees Wi-Fi go and mobile data come within seconds.
    private static final long OPEN_SETTLE_MS = 1_000L, OPEN_RESUME_MS = 5_000L;
    private static final long BESIDE_CHECK_MS = 15_000L;
    private static final String HOTSPOT_STATE = "android.net.wifi.WIFI_AP_STATE_CHANGED";
    // Read and published only on the main thread in this app process.
    public static Runnable changed;
    public static int active = -1;
    private static String[] notes = {IDLE}; // names of texts about the private pool and about the end of a session
    /** What the screen may say about an open session. Read on main, after `changed` ran. */
    public static volatile Health health = Health.OFF; // download workers also check the current carrier
    /** What sites see through the connection of now, or null until somebody has told. Never written to a file. */
    public static Exit exit;
    private static volatile String lastKey; // of the node that worked last, never written to a file
    private static Network silentDns; // where the encrypted resolvers do not answer, or null
    public static boolean usesBackup, usesCellularOnly;
    // MainActivity and the service share one main looper. Never send a
    // switch as a start intent that could outlive or recreate its session.
    private static volatile Connection live;
    private static volatile TunnelService instance;
    private static final Beside beside = new Beside();
    private String sharingHotspot;
    private int hotspotIndex;
    private boolean checkingBeside, sharingAwake;
    private long retryBesideAt;
    private int sharingGeneration;
    private static final Rotate rotate = new Rotate();
    /** In-memory summary of the last ended session, never saved to disk. */
    public static final SessionSummary.Tracker sessionSummary = new SessionSummary.Tracker();

    private static long uidBytes() {
        int uid = android.os.Process.myUid();
        long rx = TrafficStats.getUidRxBytes(uid);
        long tx = TrafficStats.getUidTxBytes(uid);
        return rx >= 0L && tx >= 0L ? rx + tx : -1L;
    }
    /** The state in words of the present language. */
    public static String status() {
        if (active >= 0 && openSession()) {
            if (phase() == Recovery.Phase.HALTED) return Lang.join(words(notes, 0), blockedScope());
            String line = health.line();
            String shared = Beside.statusNote(beside.snapshot());
            return shared.isEmpty() ? line : line + " · " + shared;
        }
        String text = words(notes, 0);
        if (live != null && live.request.split) text = Lang.t("note_only_apps", live.request.count()) + " · " + text;
        return active < 0 ? text : Lang.t("note_server", active + 1) + " · " + text;
    }
    private static String words(String[] names, int from) {
        String[] words = new String[names.length - from];
        for (int i = 0; i < words.length; i++) words[i] = Lang.t(names[from + i]);
        return Lang.join(words);
    }
    /** "Block connections without VPN" is on, so nothing opens while this VPN is off, and status() says it. */
    public static boolean closed() { return active < 0 && notes[0].equals(IDLE) && notes.length > 1; }
    /** What the private pool does now, or null without a session. */
    public static Recovery.Phase phase() { return live == null ? null : live.phase(); }
    /** The last start came to nothing, before any server was asked. */
    static boolean neverStarted() { return active < 0 && notes[0].equals("note_not_started"); }
    /** The last session ended by itself, and status() says why. */
    public static boolean broke() { return active < 0 && !starting() && !notes[0].equals(IDLE); }

    /** False when a change left the tunnel closed to traffic. */
    public static boolean update(OpenNodes nodes) {
        return live == null || !live.request.open || live.update(nodes) && phase() != Recovery.Phase.HALTED;
    }

    /** Another mode or answer counts for what goes past the VPN by itself, although the servers are the same. */
    public static void settle() { if (live != null && live.request.open && live.unsettled()) live.update(live.nodes); }

    public static void refreshFilter() {
        if (live != null && live.request.open && live.phase() != Recovery.Phase.HALTED) live.update(live.nodes);
    }

    public static Recovery<?> controls(Vault reviewed) {
        return live != null && live.account != null && reviewed != null && MessageDigest.isEqual(
            live.account.identity(), reviewed.identity()) ? live : null;
    }
    /** An open session occupies the service, but none of the controls of the private pool. */
    public static boolean openSession() {
        // A download can race a disconnect or the delivery of a start command.
        Connection current = live;
        VpnRequest next = queued;
        return current != null && current.request.open || next != null && next.open;
    }
    // Cover the gap between the permission result and onStartCommand, including recreation.
    private static volatile VpnRequest queued;
    public static String appDetails() {
        if (live != null && live.request.open && !live.request.split && live.request.count() > 0)
            return "\n" + Lang.t("pool_apps_outside") + "\n" + live.request.names();
        return live != null && live.request.split
            ? "\n" + Lang.t("pool_apps_inside") + "\n" + live.request.names() : "";
    }
    public static boolean starting() { return queued != null; }

    public static boolean onlyApps() { return live != null && live.request.open && live.request.split; }

    /** A server answers, and nothing passes until its address is compared with that of the phone. */
    public static boolean proving() { return live != null && live.report != null && live.report.proving; }

    /** Keys of the person's own servers of which the running core could not tell that. */
    public static java.util.Set<String> doubted() {
        java.util.Set<String> keys = new java.util.HashSet<>();
        if (live == null || live.nodes == null || live.report == null || health.state != Health.State.UNPROVEN) return keys;
        for (int at : live.report.doubt) if (at >= 0 && at < live.nodes.nodes.size()) {
            OpenNodes.Node node = live.nodes.nodes.get(at);
            if (!live.nodes.strangers.contains(node.key) || Pairs.pair(node) && Pairs.ownLater(live.nodes, node)) keys.add(node.key);
        }
        return keys;
    }

    /** Show the exceptions of the current interface, including while a new one starts. */
    public static String roadNames() {
        if (live == null || !live.request.open || live.request.split || lockdown()) return "";
        if (instance != null && PhoneOptions.road(instance))
            return Phone.names(live.request.passing(), live.request.packageNames());
        return Phone.names(live.request.passing());
    }

    /** Size of the active list. Zero means all apps, even if a different choice is saved for next time. */
    public static int apart() { return live == null || !live.request.open ? 0 : live.request.count(); }

    /** Only the apps on the retained Android interface are blocked. */
    public static String blockedScope() {
        int count = apart();
        if (count == 0) return "";
        if (lockdown()) return Lang.t("apps_locked");
        if (onlyApps()) return Lang.join(Lang.t("note_only_apps", count), Lang.t("apps_only_hint"));
        return Lang.t("apps_direct") + " (" + Lang.number(count) + ")";
    }

    /** The server that has carried the last connection, or null. */
    public static String lastKey() { return lastKey; }

    /** How many servers of the saved choice the core has tested in this start. */
    public static int tested() { return live == null || live.report == null ? 0 : live.report.delays.size(); }

    /** The person looks at the screen, so check the connection now instead of at the next interval. */
    public static void look() {
        Connection current = live;
        TunnelService service = instance;
        boolean woke = service != null && service.darkSince > 0
            && SystemClock.elapsedRealtime() - service.darkSince >= SLEPT_MS;
        if (current != null) {
            if (!tellsLockdown() && current.phase() == Recovery.Phase.WAITING) current.reconsider(false);
            if (current.checkNow() && current.session != null) current.session.look();
            if (woke) current.woke();
        }
        syncRotate();
    }

    /** A question of the page that checks the connection. False when no core can answer it. */
    public static boolean examine(int id, String kind, java.util.function.Consumer<String> answer) {
        return live != null && live.nodes != null && live.session != null && live.session.examine(id, kind, answer);
    }

    /** The session that runs has no server at all. */
    public static boolean alone() { return live != null && live.nodes != null && (live.nodes.mode == OpenNodes.Mode.ALONE || live.nodes.nodes.isEmpty()); }

    /** The decision of the person about pages without encryption reaches the running core. */
    public static void plain(boolean opened) { if (live != null && live.nodes != null && live.session != null) live.session.plain(opened); }

    /** Current state of local-network VPN sharing for TV, console or tablet. */
    public static Beside.Snapshot beside() { return beside.snapshot(); }

    /** Current local RFC 1918 IPv4 addresses on Wi-Fi or hotspot interfaces, hotspots first. */
    public static java.util.List<String> localAddresses() { return Beside.localAddresses(); }

    /** True only when an open session with an active server is connected. */
    public static boolean canShare() { return live != null && Beside.canShare(openSession(), health, alone()); }

    public static boolean startBeside(String host) {
        if (!canShare() || live == null || live.session == null) {
            beside.reset(Beside.CODE_NO_CARRIER);
            notifyBesideChanged();
            return false;
        }
        String apkPath = "";
        String apkName = "";
        TunnelService service = instance;
        if (service != null) {
            try {
                java.io.File apk = new ApkFiles(service).file();
                String version = service.getPackageManager().getPackageInfo(service.getPackageName(), 0).versionName;
                if (apk != null && apk.isFile() && version != null && !version.trim().isEmpty()) {
                    apkPath = apk.getPath();
                    apkName = Updates.fileName(version.trim());
                }
            } catch (Exception unavailable) {
                apkPath = "";
                apkName = "";
            }
        }
        if (service == null || !Beside.stillAvailable(host, Beside.localAddresses())) return false;
        Beside.Hotspot hotspot = Beside.link(host);
        if (hotspot == null) return false;
        // Only a tethering interface can be followed to a new IP. wlan1 can be another Wi-Fi.
        service.sharingHotspot = Beside.isHotspotInterface(hotspot.name) ? hotspot.name : null;
        service.hotspotIndex = hotspot.index;
        service.sharingGeneration++;
        service.retryBesideAt = 0;
        String command = beside.begin(host, Beside.DEFAULT_PORT, apkPath, apkName, hotspot);
        if (command == null) {
            notifyBesideChanged();
            return false;
        }
        if (!live.session.beside(command, TunnelService::onBesideEvent)) {
            beside.reset(Beside.CODE_NO_CARRIER);
            notifyBesideChanged();
            return false;
        }
        AutoRun.abortRotate();
        syncRotate();
        notifyBesideChanged();
        return true;
    }

    public static void stopBeside() {
        String command = beside.stopCommand();
        if (live != null && live.session != null) live.session.beside(command, TunnelService::onBesideEvent);
        syncRotate();
        notifyBesideChanged();
    }

    public static void allowBeside(String address, Beside.Snapshot shown) {
        String command = beside.allowCommand(address, shown);
        if (command != null && live != null && live.session != null) live.session.beside(command, TunnelService::onBesideEvent);
        notifyBesideChanged();
    }

    public static void denyBeside(String address) {
        beside.deny(address);
        notifyBesideChanged();
    }

    public static void revokeBeside(String address) {
        String command = beside.revokeCommand(address);
        if (command != null && live != null && live.session != null) live.session.beside(command, TunnelService::onBesideEvent);
        notifyBesideChanged();
    }

    private static void resetBeside() {
        boolean notify = sharing() || !beside.snapshot().error.isEmpty();
        beside.reset("");
        syncRotate();
        if (notify) notifyBesideChanged();
    }

    private static void onBesideEvent(String raw) {
        if (beside.onEvent(raw)) {
            syncRotate();
            if (beside.hasPendingResume() && instance != null) {
                instance.retryBesideAt = SystemClock.elapsedRealtime() + BESIDE_CHECK_MS;
                instance.stopListener();
            } else notifyBesideChanged();
        }
    }

    public static int rotateMinutesLeft() {
        return rotate.remainingMinutes(SystemClock.elapsedRealtime());
    }

    public static long rotateRemainingMs() {
        return rotate.remainingMs(SystemClock.elapsedRealtime());
    }

    public static void rotateChanged(Context context) {
        syncRotate();
        if (changed != null) changed.run();
    }

    public static void syncRotate() {
        TunnelService service = instance;
        if (service != null) service.updateRotate();
    }

    public static void checkBeside() {
        TunnelService service = instance;
        if (service != null) service.checkBesideNow();
    }

    public static boolean sharing() {
        return beside.hasPendingResume() || beside.snapshot().phase != Beside.Phase.OFF;
    }

    private void scheduleBeside() {
        if (!sharing() || revoked || worker.isShutdown()) {
            main.removeCallbacks(besideTick);
            besideScheduled = false;
            besideIntervalMs = 0L;
            sharingGeneration++;
            sharingHotspot = null;
            hotspotIndex = 0;
            retryBesideAt = 0;
            return;
        }
        long delay = PowerBudget.besideCheckDelayMs(screenOn, beside.hasPendingResume());
        if (!besideScheduled || besideIntervalMs != delay) {
            main.removeCallbacks(besideTick);
            besideIntervalMs = delay;
            besideScheduled = true;
            main.postDelayed(besideTick, delay);
        }
    }

    private void checkBesideNow() {
        if (worker.isShutdown() || revoked || !sharing() || checkingBeside) return;
        if (beside.startTimedOut(SystemClock.elapsedRealtime())) stopListener();
        Beside.Snapshot shared = beside.snapshot();
        String host = shared.host;
        String hotspot = sharingHotspot;
        int generation = sharingGeneration;
        checkingBeside = true;
        // The session worker is busy for the entire lifetime of the tunnel.
        new Thread(() -> {
            java.util.List<String> addresses = Beside.localAddresses();
            boolean ok = Beside.stillAvailable(shared.host, addresses);
            Beside.Hotspot current = hotspot == null ? Beside.link(host) : Beside.addressOn(hotspot);
            String address = current == null ? null : current.address;
            int index = current == null ? 0 : current.index;
            main.post(() -> {
                checkingBeside = false;
                if (instance != this || worker.isShutdown() || revoked || !sharing()) return;
                if (generation == sharingGeneration) {
                    if (hotspot == null && (!ok || index != hotspotIndex)) {
                        if (!ok && beside.hasPendingResume() && beside.dropSuspendedIfUnavailable(addresses))
                            notifyBesideChanged();
                        else stopBeside();
                    } else if (hotspot != null && (!ok || !host.equals(address) || index != hotspotIndex)) {
                        pauseBeside();
                        hotspotIndex = index;
                        beside.hotspotChanged(address);
                        if (address != null) resumeBeside(address, current);
                        else retryBesideAt = SystemClock.elapsedRealtime() + BESIDE_CHECK_MS;
                    } else if (ok) resumeBeside(host, current);
                }
                scheduleBeside();
            });
        }, "beside-check").start();
    }

    private void pauseBeside() {
        if (beside.snapshot().phase == Beside.Phase.OFF) return;
        beside.suspendForSwitch();
        stopListener();
    }

    private void stopListener() {
        if (live != null && live.session != null)
            live.session.beside("{\"action\":\"stop\"}", TunnelService::onBesideEvent);
        notifyBesideChanged();
    }

    private void resumeBeside(String host, Beside.Hotspot link) {
        if (!beside.hasPendingResume() || !canShare() || live.session == null
                || link == null || SystemClock.elapsedRealtime() < retryBesideAt || !host.equals(beside.pendingHost())) return;
        String command = beside.resumeCommand(java.util.Collections.singletonList(host), link);
        if (command == null) return;
        if (!live.session.beside(command, TunnelService::onBesideEvent)) {
            beside.suspendForSwitch();
            retryBesideAt = SystemClock.elapsedRealtime() + BESIDE_CHECK_MS;
        }
        notifyBesideChanged();
    }

    private static void notifyBesideChanged() {
        TunnelService service = instance;
        if (service != null) {
            service.scheduleBeside();
            boolean now = sharing();
            if (!service.screenOn && service.sharingAwake != now && live != null && live.session != null) live.session.screen(now);
            service.sharingAwake = now;
        }
        if (service != null && service.foreground && active >= 0) {
            service.notifyStatus();
        }
        if (changed != null) changed.run();
    }

    static void enqueue(Context context, VpnRequest request) {
        if (starting() || active >= 0) throw new IllegalStateException();
        Intent command = new Intent(context, TunnelService.class).setAction(CONNECT)
            .putExtra("ticket", request.ticket);
        if (context.startForegroundService(command) == null) throw new IllegalStateException();
        queued = request;
    }
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable rotateTick = this::onRotateTick;
    private final Runnable besideTick = () -> { besideScheduled = false; checkBesideNow(); };
    private Runnable firstWait;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private ParcelFileDescriptor tun;
    private Connection connection;
    private volatile boolean revoked, screenOn = true, deviceIdle;
    private long darkSince; // elapsedRealtime, which goes on in a deep sleep. The clocks of the core and of the timers do not
    private long lastCoreTrimAt = -1L;
    private boolean besideScheduled;
    private long besideIntervalMs;
    private boolean foreground, watchingScreen;
    private String lastNotification;
    private String[] stopped = {IDLE};
    private final BroadcastReceiver screenState = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            String action = intent == null ? null : intent.getAction();
            // Some phones reuse even the interface index. Invalidate any in-flight address check.
            if (HOTSPOT_STATE.equals(action) && sharing() && !isInitialStickyBroadcast()) {
                sharingGeneration++;
                pauseBeside();
                beside.hotspotChanged(null);
                retryBesideAt = SystemClock.elapsedRealtime() + BESIDE_CHECK_MS;
                scheduleBeside();
                return;
            }
            if (PowerManager.ACTION_DEVICE_IDLE_MODE_CHANGED.equals(action)) {
                PowerManager power = context.getSystemService(PowerManager.class);
                boolean nowIdle = power != null && power.isDeviceIdleMode();
                deviceIdle = nowIdle;
                if (nowIdle && darkSince == 0) darkSince = SystemClock.elapsedRealtime();
                boolean awakeNow = PowerBudget.effectiveAwake(screenOn, deviceIdle, sharing());
                if (connection != null && connection.session != null) connection.session.screen(awakeNow);
                if (!nowIdle) {
                    if (connection != null) {
                        connection.recheck();
                        connection.selectDefault();
                    }
                    if (PowerBudget.shouldWakeRecover(darkSince, SystemClock.elapsedRealtime(), SLEPT_MS)) look();
                    if (screenOn) darkSince = 0;
                }
                return;
            }
            if (Intent.ACTION_DREAMING_STOPPED.equals(action)) {
                if (connection != null) {
                    connection.selectDefault();
                    if (connection.phase() == Recovery.Phase.FAILED) connection.checkNow();
                }
                return;
            }
            if (Intent.ACTION_SCREEN_OFF.equals(action)) {
                if (!screenOn) return;
                screenOn = false;
                UsageStore.look(TunnelService.this, true);
                darkSince = SystemClock.elapsedRealtime();
                sharingAwake = sharing();
                if (connection != null && connection.session != null) connection.session.screen(sharingAwake);
                scheduleBeside();
                updateRotate();
                AutoRun.screenOff();
            } else if (Intent.ACTION_SCREEN_ON.equals(action)) {
                if (screenOn) return;
                screenOn = true;
                deviceIdle = false;
                if (connection != null) connection.asleepRetries = 0;
                if (connection != null && connection.session != null) connection.session.screen(true);
                // The server or the way to it may have gone meanwhile, and a retry that was due has slept as well.
                if (connection != null) connection.recheck();
                // The default may have changed while network callbacks were queued.
                if (connection != null) connection.selectDefault();
                if (darkSince > 0 && SystemClock.elapsedRealtime() - darkSince >= SLEPT_MS) look();
                darkSince = 0;
                if (sharing()) checkBesideNow();
                updateRotate();
                AutoRun.screenOn();
            }
        }
    };

    @Override public void onCreate() {
        super.onCreate();
        instance = this;
        Crash.watch(this);
        Locales.load(this);
        PowerManager power = getSystemService(PowerManager.class);
        screenOn = power == null || power.isInteractive();
        deviceIdle = power != null && power.isDeviceIdleMode();
        if (!screenOn) darkSince = SystemClock.elapsedRealtime();
        else if (deviceIdle) darkSince = SystemClock.elapsedRealtime();
        IntentFilter filter = new IntentFilter(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        filter.addAction(PowerManager.ACTION_DEVICE_IDLE_MODE_CHANGED);
        filter.addAction(Intent.ACTION_DREAMING_STOPPED);
        filter.addAction(HOTSPOT_STATE);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(screenState, filter, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(screenState, filter);
        watchingScreen = true;
    }

    private void onRotateTick() {
        updateRotate();
    }

    private void updateRotate() {
        main.removeCallbacks(rotateTick);
        long nowMs = SystemClock.elapsedRealtime();
        boolean sessionOpen = connection != null && connection.request.open;
        boolean connected = sessionOpen && health.state == Health.State.CONNECTED && !alone();
        String serverKey = connected ? lastKey : null;
        boolean paused = QuickStore.timer(this).paused(System.currentTimeMillis());
        boolean userSearching = AutoRun.userSearching();
        boolean sharing = sharing();
        boolean pinnedOwn = sessionOpen && connection.nodes != null && AutoRun.pinnedByHand(this, connection.nodes);
        int minutes = RotateStore.minutes(this);
        boolean due = rotate.sync(minutes, sessionOpen, connected, serverKey, paused, userSearching, sharing, pinnedOwn, nowMs);
        if (due && !screenOn) return;
        if (due) {
            rotate.startAttempt(nowMs);
            if (!AutoRun.rotateBackground(getApplication(), this::onRotateOutcome)) {
                rotate.onOutcome(Rotate.Outcome.CANCELLED, nowMs);
            } else {
                return;
            }
        }
        if (PowerBudget.shouldScheduleRotate(rotate.counting(), screenOn)) {
            long rem = rotate.remainingMs(nowMs);
            long delay = Rotate.nextTickDelayMs(rem, changed != null);
            main.postDelayed(rotateTick, delay);
        }
    }

    private void onRotateOutcome(Rotate.Outcome outcome) {
        rotate.onOutcome(outcome, SystemClock.elapsedRealtime());
        updateRotate();
        if (changed != null) changed.run();
    }

    private void publish(int index, String... words) {
        active = index;
        notes = words;
        if (changed != null) changed.run();
        AutoRun.changed();
        QuickTile.changed();
        Widget.changed(this);
    }

    /** The white sign of the app. The build has no generated class with numbers of resources. */
    public static int icon(Context context) {
        String name = DiscreetStore.disguised(context) ? "ic_discreet" : "ic_sign";
        return context.getResources().getIdentifier(name, "drawable", context.getPackageName());
    }

    static void refreshDiscreet(Context context) {
        TunnelService service = instance;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) {
            boolean quiet = DiscreetStore.disguised(context);
            NotificationChannel channel = new NotificationChannel(CHANNEL,
                quiet ? Lang.t("discreet_channel") : "VPN",
                NotificationManager.IMPORTANCE_LOW);
            if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
            else channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);
            manager.createNotificationChannel(channel);
            String[][] others = {
                {LOST, "health_stopped"},
                {SEEN, "note_visible"},
                {"autonet", "autonet_channel"},
                {"safety", "safe_title"},
                {"data", "daily_use_title"},
                {"update", "menu_update"},
            };
            for (String[] entry : others) {
                NotificationChannel existing = manager.getNotificationChannel(entry[0]);
                if (existing == null) continue;
                channel = new NotificationChannel(entry[0],
                    quiet ? Lang.t("discreet_channel") : Lang.t(entry[1]), existing.getImportance());
                if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
                else channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);
                manager.createNotificationChannel(channel);
            }
        }
        if (service != null && service.foreground) {
            service.lastNotification = null;
            service.notifyStatus();
        }
    }

    static void eraseStop(Context context) {
        queued = null;
        memory(context).edit().putBoolean("on", false).apply();
        PauseAlarm.cancel(context);
        TunnelService service = instance;
        if (service != null) {
            service.stopped = new String[]{IDLE};
            service.closeTunnel();
            service.stopForeground(STOP_FOREGROUND_REMOVE);
            service.stopSelf();
        }
        try { context.stopService(new Intent(context, TunnelService.class)); }
        catch (RuntimeException ignored) { }
    }

    private static PendingIntent screen(Context context) {
        return PendingIntent.getActivity(context, 0, new Intent(context, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    /**
     * The VPN is off without the person. The permanent notification is gone too, so without this one nobody
     * would learn about it.
     */
    private static void warn(Context context, String title, String message, boolean button) {
        boolean quiet = DiscreetStore.disguised(context);
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(LOST,
            quiet ? Lang.t("discreet_channel") : Lang.t("health_stopped"), NotificationManager.IMPORTANCE_HIGH);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String shownTitle = quiet ? DiscreetStore.appLabel(context) : title;
        String shownMessage = quiet ? Lang.t("discreet_note_off") : message;
        Notification.Builder notice = new Notification.Builder(context, LOST).setSmallIcon(icon(context)).setAutoCancel(true)
            .setContentTitle(shownTitle).setContentText(shownMessage).setStyle(new Notification.BigTextStyle().bigText(shownMessage))
            .setContentIntent(screen(context));
        if (quiet) notice.setVisibility(Notification.VISIBILITY_SECRET);
        if (button) notice.addAction(new Notification.Action.Builder(null, Lang.t(quiet ? "discreet_act_start" : "connect"), PendingIntent.getForegroundService(context, 1,
            new Intent(context, TunnelService.class).setAction(AGAIN), PendingIntent.FLAG_IMMUTABLE)).build());
        manager.notify(2, notice.build());
    }

    /**
     * No server works any more, and the connection goes on without one. That happens by itself while the page is open, and
     * the page alone is easily overlooked.
     */
    public static void visible(Context context) { visible(context, "note_visible_more"); }

    /** WARP has taken the place of a server that hid the address, and it does not promise the same. */
    public static void warp(Context context) { visible(context, "note_warp", "note_warp_more"); }

    /** Sites see a country that the person has left out, and nobody else answers. The connection stays, so the person has to know. */
    public static void away(Context context) { visible(context, AWAY, "daily_away_kept", "trouble_avoided"); }
    public static void awayOver(Context context) { context.getSystemService(NotificationManager.class).cancel(AWAY); }
    /** A notice of its own: with "Always hide my address" every good message takes the third one away. */
    private static final int AWAY = 9;

    /** The core has moved to a server that shares the address of this phone, such as one at home. */
    public static void home(Context context) { visible(context, "note_visible_home"); }

    /** Whether Android would show these notices. A person who has refused notifications learns nothing from them. */
    public static boolean tells(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        for (String name : new String[]{CHANNEL, SEEN, LOST}) {
            NotificationChannel channel = manager.getNotificationChannel(name);
            if (channel != null && channel.getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        }
        return manager.areNotificationsEnabled();
    }

    /** What the settings of Android say about this app. Only a running session may ask, so without one both are false. */
    public static boolean alwaysOn() { return live != null && live.always(); }
    public static boolean lockdown() { return live != null && live.locked(); }
    /** Whether Android tells about them at all. On Android 8 and 9 the screen may not promise what lockdown() says. */
    public static boolean tellsLockdown() { return OldAndroid.tells(Build.VERSION.SDK_INT); }

    private boolean stays() { return tellsLockdown() ? isAlwaysOn() : OldAndroid.always(row(OldAndroid.VPN_ROW), getPackageName()); }

    private boolean locks() {
        return tellsLockdown() ? isLockdownEnabled()
            : OldAndroid.blocks(row(OldAndroid.VPN_ROW), row(OldAndroid.BLOCK_ROW), getPackageName());
    }

    /** Null where a maker keeps it elsewhere. */
    private String row(String name) {
        try { return Settings.Secure.getString(getContentResolver(), name); }
        catch (RuntimeException closed) { return null; }
    }

    private static void visible(Context context, String why) { visible(context, "note_visible", why); }

    private static void visible(Context context, String title, String why) { visible(context, 3, title, why); }

    private static void visible(Context context, int id, String title, String why) {
        boolean quiet = DiscreetStore.disguised(context);
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(SEEN,
            quiet ? Lang.t("discreet_channel") : Lang.t("note_visible"), NotificationManager.IMPORTANCE_HIGH);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String shownTitle = quiet ? DiscreetStore.appLabel(context) : Lang.t(title);
        String shownMessage = quiet ? Lang.t("discreet_note_check") : Lang.t(why);
        Notification.Builder notice = new Notification.Builder(context, SEEN).setSmallIcon(icon(context)).setAutoCancel(true)
            .setContentTitle(shownTitle).setContentText(shownMessage)
            .setStyle(new Notification.BigTextStyle().bigText(shownMessage)).setContentIntent(screen(context));
        if (quiet) notice.setVisibility(Notification.VISIBILITY_SECRET).addAction(action(context, "discreet_act_stop", STOP));
        else notice.addAction(action(context, "disconnect", STOP));
        manager.notify(id, notice.build());
    }

    /**
     * No server answers, and nobody looks at the page. The traffic stays closed until the person decides. `open`: a way without
     * a server may be offered. A search in vain comes again and again, so only the first notice makes a sound.
     */
    /** With "always hide my address": everything is closed now because of this server. The page says the same while somebody looks. */
    private static void refused(Context context, Health.State state, boolean own) {
        boolean quiet = DiscreetStore.disguised(context);
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(LOST,
            quiet ? Lang.t("discreet_channel") : Lang.t("health_stopped"), NotificationManager.IMPORTANCE_HIGH);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String more = quiet ? Lang.t("discreet_note_check")
            : (state == Health.State.VISIBLE ? Trouble.Reason.VISIBLE : own ? Trouble.Reason.UNPROVEN_OWN : Trouble.Reason.UNPROVEN).text();
        Notification.Builder notice = new Notification.Builder(context, LOST).setSmallIcon(icon(context)).setAutoCancel(true).setOnlyAlertOnce(true)
            .setContentTitle(quiet ? DiscreetStore.appLabel(context) : Lang.t("health_all_closed"))
            .setContentText(more).setStyle(new Notification.BigTextStyle().bigText(more)).setContentIntent(screen(context));
        if (quiet) notice.setVisibility(Notification.VISIBILITY_SECRET);
        if (own && !quiet) notice.addAction(action(context, "help_trust", TRUST));
        manager.notify(3, notice.addAction(action(context, quiet ? "discreet_act_stop" : "disconnect", STOP)).build());
    }

    public static void closed(Context context, boolean open) {
        boolean quiet = DiscreetStore.disguised(context);
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(LOST,
            quiet ? Lang.t("discreet_channel") : Lang.t("health_stopped"), NotificationManager.IMPORTANCE_HIGH);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String more = quiet ? Lang.t("discreet_note_check") : Lang.t(open ? "note_closed_more" : "note_closed_search");
        Notification.Builder notice = new Notification.Builder(context, LOST).setSmallIcon(icon(context)).setAutoCancel(true).setOnlyAlertOnce(true)
            .setContentTitle(quiet ? DiscreetStore.appLabel(context) : Lang.t("note_closed"))
            .setContentText(more).setStyle(new Notification.BigTextStyle().bigText(more))
            .setContentIntent(screen(context));
        if (quiet) {
            notice.setVisibility(Notification.VISIBILITY_SECRET);
            manager.notify(3, notice.addAction(action(context, "discreet_act_stop", STOP)).build());
            return;
        }
        if (open) notice.addAction(action(context, "note_open", BARE));
        manager.notify(3, notice.addAction(action(context, "disconnect", STOP)).build());
    }

    private static Notification.Action action(Context context, String words, String name) {
        Notification.Action.Builder button = new Notification.Action.Builder(null, Lang.t(words), PendingIntent.getService(context, 0,
            new Intent(context, TunnelService.class).setAction(name), PendingIntent.FLAG_IMMUTABLE));
        // As with the button of the quick settings: whoever finds the locked phone must not expose its owner. Another server does not.
        if (Build.VERSION.SDK_INT >= 31 && !OTHER.equals(name)) button.setAuthenticationRequired(true);
        return button.build();
    }

    /** A server hides the address again, or nothing runs, so visible() and closed() are no longer true. */
    public static void hidden(Context context) { context.getSystemService(NotificationManager.class).cancel(3); }

    // What the service needs to know after Android has ended the process: "on" while a session runs, and "last",
    // the kind of the last one: with a key, "alone" without a server, or "pool".
    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("service", MODE_PRIVATE); }

    private static String kind(OpenNodes nodes) { return nodes == null ? "pool" : nodes.mode == OpenNodes.Mode.ALONE ? "alone" : "key"; }

    /**
     * After a restart of the phone or an update of the app, and only when a session was on. Nobody has ended it, so the same
     * choice starts again: Android allows that in both cases to an app in the background. For the private pool, or when a
     * phone does not allow it, a notice tells once that the VPN is off.
     */
    static void clearSavedOn(Context context) {
        memory(context).edit().putBoolean("on", false).apply();
    }

    static void pauseMissed(Context context) {
        warn(context, Lang.t("note_off"), Lang.t("health_stopped_more"), true);
    }

    static void restarted(Context context) {
        if (PauseAlarm.boot(context)) return;
        SharedPreferences memory = memory(context);
        if (!memory.getBoolean("on", false) || active >= 0 || live != null || starting()) return; // always-on VPN was faster
        memory.edit().putBoolean("on", false).apply();
        Locales.load(context);
        boolean open = !"pool".equals(memory.getString("last", null)); // the pool needs a review for every start
        if (open && !"vpn".equals(Look.link(context))) {
            try {
                context.startForegroundService(new Intent(context, TunnelService.class).setAction(AGAIN)
                    .putExtra(AutoNetWatch.EXTRA_AUTO, AutoNetStore.autoStarted(context)));
                return;
            } catch (RuntimeException refused) { /* the notice below */ }
        }
        warn(context, Lang.t("note_off"), Lang.t("health_stopped_more"), open);
    }

    private Notification notification(String message) {
        boolean quiet = DiscreetStore.disguised(this);
        String shownTitle = quiet ? DiscreetStore.appLabel(this) : "Workbench VPN";
        String shownText = quiet ? Lang.t(Discreet.neutralNotificationKey(active >= 0, health.state)) : message;
        Notification.Builder builder = new Notification.Builder(this, CHANNEL)
            .setSmallIcon(icon(this))
            .setOngoing(true).setOnlyAlertOnce(true).setContentTitle(shownTitle)
            .setContentText(shownText).setStyle(new Notification.BigTextStyle().bigText(shownText))
            .setContentIntent(screen(this));
        if (quiet) {
            builder.setVisibility(Notification.VISIBILITY_SECRET)
                .addAction(action(this, "discreet_act_stop", STOP));
        } else {
            builder.addAction(action(this, "disconnect", STOP));
        }
        if (connection != null && connection.request.open && health.good()) {
            if (!alone()) {
                if (quiet) builder.addAction(action(this, "discreet_act_next", OTHER));
                else builder.addAction(action(this, "face_other", OTHER));
            }
            // A notification shows three buttons, so for two minutes this one has the place of the pause.
            if (!quiet && AutoRun.previousLeft(this) > 0) builder.addAction(action(this, "daily_back", BACK));
            else if (PauseTimer.canPause(true, true, locks())) {
                if (connection.nodes != null && (connection.nodes.hide || protectsSession(this))) {
                    PendingIntent ask = PendingIntent.getActivity(this, 3,
                        new Intent(this, MainActivity.class).setAction(PauseAlarm.ASK_PAUSE).putExtra(PAUSE_TOKEN, pauseNonce),
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                    builder.addAction(new Notification.Action.Builder(null, Lang.t("quick_pause"), ask).build());
                } else {
                    builder.addAction(action(this, "quick_pause", PAUSE));
                }
            }
        }
        return builder.build();
    }

    private String notificationKey(String message) {
        boolean good = connection != null && connection.request.open && health.good();
        boolean canOther = good && !alone();
        boolean canPause = good && PauseTimer.canPause(true, true, locks());
        boolean hide = connection != null && connection.nodes != null && (connection.nodes.hide || protectsSession(this));
        Discreet.Appearance appearance = DiscreetStore.appearance(this);
        String body = appearance.disguised() ? Discreet.neutralNotificationKey(active >= 0, health.state) : message;
        return appearance.id + "|" + body + "|" + canOther + "|" + canPause + "|" + hide + "|" + (good && AutoRun.previousLeft(this) > 0);
    }

    private void notifyStatus() {
        String message = TunnelService.status();
        String key = notificationKey(message);
        if (key.equals(lastNotification)) return;
        lastNotification = key;
        getSystemService(NotificationManager.class).notify(1, notification(message));
    }

    /** The buttons of the notification may be others now, although the state is the same. */
    public static void renotify() {
        TunnelService service = instance;
        if (service != null && service.foreground && active >= 0) service.notifyStatus();
    }

    private void enterForeground(String message) {
        if (foreground) return;
        boolean quiet = DiscreetStore.disguised(this);
        NotificationChannel channel = new NotificationChannel(CHANNEL, quiet ? Lang.t("discreet_channel") : "VPN",
            NotificationManager.IMPORTANCE_LOW);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
        lastNotification = notificationKey(message);
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notification(message), ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED);
        } else {
            startForeground(1, notification(message));
        }
        foreground = true;
    }

    private void stopCancelledStart() {
        // A revoked VPN may no longer be allowed to enter the foreground.
        try { enterForeground(Lang.t(stopped[0])); }
        catch (RuntimeException denied) { /* Stop immediately. */ }
    }

    /**
     * The saved choice of the open mode without the window of the app. `killed`: Android has stopped this app while a
     * session ran, as phones with little memory often do, and traffic goes out directly since then. Nobody has
     * disconnected, so the choice starts again, but a VPN of another app that is on by now stays: prepare() would take
     * its place. Otherwise the person asked for it: always-on VPN in the settings of Android, or the button of a notice.
     */
    private VpnRequest again(boolean killed) {
        if (killed && "vpn".equals(Look.link(this))) return null;
        try {
            OpenStore saved = OpenStore.load(this);
            // The consent to WARP or to Tor may be gone since the last session.
            if (saved.state.tor() && !Tor.on(this) || saved.state.warp() && !Warp.accepted(this) || Shield.sealed(this) && !Warp.accepted(this)) {
                stopped = new String[]{"note_not_started", "home_no_keys"};
                return null;
            }
            if (bare(this, saved.state)) {
                stopped = new String[]{"note_not_started", "home_no_keys"};
                return null;
            }
            VpnRequest request;
            try {
                request = VpnRequest.open(saved.identity(), saved.state.packages(), saved.state.only, getPackageName(),
                    android.os.Process.myUid(), new AndroidApps(this), SystemClock.elapsedRealtime()).passing(PassingStore.apps(this, saved.state));
            } catch (IllegalArgumentException invalid) {
                stopped = new String[]{"note_not_started", saved.state.only ? "apps_only_none" : "note_check_apps"};
                return null;
            }
            request.confirmOpen(saved.identity());
            if (Safety.continuing(this, saved.state)) Safety.resumed(saved.state);
            return request;
        } catch (Exception unreadable) {
            stopped = new String[]{"note_not_started", "note_check_keys"};
            return null;
        }
    }

    /** Without keys only a person who has already done so goes on without a server: sites see their address. */
    private static boolean bare(Context context, OpenNodes state) {
        return state.service == null && state.nodes.isEmpty() && (state.hide || !"alone".equals(memory(context).getString("last", null)));
    }

    /** Whether AGAIN has a choice to start with. */
    static boolean startable(Context context) {
        try { return !bare(context, OpenStore.load(context).state); }
        catch (Exception unreadable) { return false; }
    }

    /** Tile, widget and shortcut. Leave the saved search intact if Android refuses the start. */
    static boolean quickStart(Context context) {
        try {
            if (context.startForegroundService(new Intent(context, TunnelService.class).setAction(AGAIN)) == null)
                return false;
        } catch (RuntimeException refused) { return false; }
        AutoRun.searchNext(context);
        return true;
    }

    /** Only the open mode comes back by itself. The private pool needs a review for every start. */
    private int kept() { return connection != null && connection.request.open ? START_STICKY : START_NOT_STICKY; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        if (BARE.equals(action) && connection != null) {
            if (!protectsSession(this)) AutoRun.bare();
            return kept();
        }
        if (TRUST.equals(action) && connection != null) {
            AutoRun.trust(this);
            return kept();
        }
        if (OTHER.equals(action) && connection != null && connection.request.open && health.good() && !alone()) {
            AutoRun.otherBackground(getApplication());
            return kept();
        }
        if (BACK.equals(action) && connection != null && connection.request.open && health.good()) {
            AutoRun.goBack(this);
            return kept();
        }
        if (PAUSE.equals(action) && connection != null && connection.request.open && health.good()
                && !locks() && connection.nodes != null && !connection.nodes.hide && !protectsSession(this)) {
            PauseAlarm.pause(this, PauseTimer.FIFTEEN_MIN_MS);
            return kept();
        }
        if (STOP_PAUSED.equals(action) && (locks() || !QuickStore.timer(this).paused(System.currentTimeMillis()))) {
            if (connection == null && !starting()) stopSelf(startId);
            return kept();
        }
        if (PauseAlarm.AUTO_OFF.equals(action)) {
            // The alarm may already be queued when a rule change blocks the tunnel.
            if (connection == null || !connection.request.open || connection.phase() == Recovery.Phase.HALTED
                    || locks() || QuickStore.timer(this).kind != PauseTimer.Kind.NONE) {
                if (connection == null && !starting()) stopSelf(startId);
                return kept();
            }
            AutoRun.halt(false);
            action = STOP;
        }
        if (intent != null && intent.getBooleanExtra("tasker", false)) {
            if (!TaskerControl.consume(this, intent) || STOP.equals(action) && protectsSession(this)
                    || STOP.equals(action) && !health.good() || health.pair
                    || AGAIN.equals(action) && (connection != null || starting() || AutoRun.view().running()
                        || !AutoRun.asked(this) || "vpn".equals(Look.link(this)))) {
                if (connection == null && !starting()) {
                    if (AGAIN.equals(action)) stopCancelledStart();
                    stopSelf(startId);
                }
                return kept();
            }
            if (STOP.equals(action)) AutoRun.halt(false);
            else if (AGAIN.equals(action)) AutoRun.searchNext(this);
        }
        if (STOP.equals(action)) {
            if (intent.getBooleanExtra(AutoNetWatch.EXTRA_AUTO, false)) {
                if (!AutoNetWatch.stillAtHome(this)) {
                    if (connection == null && !starting()) stopSelf(startId);
                    return kept();
                }
                AutoRun.halt(false);
            }
            // Android can kill the process before onDestroy runs.
            clearSavedOn(this);
            PauseAlarm.cancel(this);
            if (!intent.getBooleanExtra(AutoNetWatch.EXTRA_AUTO, false)) AutoNetWatch.manualOff(this);
        }
        // Android itself starts an always-on VPN with the name of its interface.
        boolean saved = intent == null || SERVICE_INTERFACE.equals(action) || AGAIN.equals(action);
        if (saved && (connection != null || starting())) return kept(); // it runs already, whatever the mode
        // A system retry can arrive after Disconnect or while an alarm is due.
        if (intent == null && (!memory(this).getBoolean("on", false)
                || "pool".equals(memory(this).getString("last", null)) || PauseAlarm.boot(this))) {
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        // Stale notification actions (e.g. Next during recovery) must never act as Disconnect.
        if (!saved && !CONNECT.equals(action) && !STOP.equals(action) && !STOP_PAUSED.equals(action)) {
            if (connection == null && !starting()) stopSelf(startId);
            return kept();
        }
        if (saved) {
            // Restoring the encrypted store may take longer than the foreground start deadline.
            try { enterForeground(Lang.t("note_connecting")); }
            catch (RuntimeException denied) {
                end("note_not_started", "note_check_keys");
                return START_NOT_STICKY;
            }
        }
        if (saved) Shield.again(); // the consent to one server was for the connection before
        if (AGAIN.equals(action) && intent.getBooleanExtra(AutoNetWatch.EXTRA_AUTO, false)) AutoNetWatch.onAutoStart(this);
        else if (CONNECT.equals(action) || SERVICE_INTERFACE.equals(action) || AGAIN.equals(action)) AutoNetWatch.manualOn(this);
        VpnRequest resumed = saved ? again(intent == null) : null;
        if (resumed == null && !CONNECT.equals(action)) {
            boolean promised = queued != null || AGAIN.equals(action);
            queued = null;
            closeTunnel();
            if (promised) stopCancelledStart();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (resumed == null && (queued == null || !queued.ticket.equals(intent.getStringExtra("ticket")))) {
            if (connection == null) {
                stopCancelledStart();
                stopSelf(startId);
            }
            return kept();
        }
        VpnRequest request = resumed != null ? resumed : queued;
        queued = null;
        if (connection != null || active >= 0) return kept();
        sessionSummary.clear();
        try { establish(request, resumed != null); }
        catch (Exception failure) { failedStart(request); }
        return kept();
    }

    public static boolean protectsSession(Context context) {
        Connection current = live;
        return current == null || current.nodes == null || current.phase() == Recovery.Phase.HALTED
            || current.always() || current.locked() || current.nodes.hide || current.nodes.tor()
            || Pairs.chosen(current.nodes) || Shield.level(context) != Shield.Level.ONE;
    }

    static void reconnect(VpnRequest request) {
        if (live != null && live.request.open && request.open && !starting()) live.restart(request);
    }

    public static String reconnectRefusal() { return live == null ? null : live.refusal; }

    private Builder tunnelBuilder() {
        return new Builder().setSession("Workbench VPN").setMtu(1280)
            .addAddress("198.18.0.1", 30).addAddress("fdfe:dcba:9876::1", 126);
    }

    private void establish(VpnRequest request, boolean resumed) throws Exception {
        enterForeground(Lang.t("note_connecting"));
        if (revoked || prepare(this) != null) throw new IllegalStateException();
        OpenStore nodes = request.open ? OpenStore.load(this) : null;
        Vault account = request.open ? null : Vault.load(this);
        if (!request.open && account == null) throw new IllegalStateException();
        boolean useBackup = !request.open && request.backup && account.pool.nodes.size() > 1;
        // The core chooses among open nodes itself, so the service sees one entry.
        Pool.Selection selection = request.open ? new Pool.Selection(0, 1, false)
            : new Pool.Selection(request.index, account.pool.nodes.size(), useBackup);
        // The child shares our UID. A split list never includes it.
        Builder builder = tunnelBuilder().addDnsServer(request.open ? CORE_DNS : account.dns);
        // Devices of the same network, such as a TV, stay reachable past the open mode. Under "Block connections
        // without VPN" Android would close them, so there the core takes them, without UDP when all sites use a key.
        if (request.open && !locks()) TunnelRoutes.add(builder::addRoute);
        else builder.addRoute("0.0.0.0", 0).addRoute("::", 0);
        // Android calls every VPN metered, and then photos and updates wait for Wi-Fi that is there already.
        if (request.open && Build.VERSION.SDK_INT >= 29) builder.setMetered(false);
        if (locks()) request.keepInside();
        else if (request.open && !Phone.names(request.passing()).isEmpty())
            request.retainPassing(PassingStore.apps(this, nodes.state));
        Connection next = new Connection(account, nodes == null ? null : nodes.state, selection, request);
        // Subscribe before the final check. Callbacks are delivered on main.
        try {
            next.watch();
            request.configure(request.open ? nodes.identity() : account.identity(), SystemClock.elapsedRealtime(), next.apps,
                builder::addAllowedApplication, builder::addDisallowedApplication);
            tun = builder.establish();
            if (tun == null || revoked) throw new IllegalStateException();
        } catch (Exception error) {
            next.close();
            throw error;
        }
        live = connection = next;
        request.checkApps(next.apps); // from here on failure must keep the new descriptor
        if (!request.open) PauseAlarm.cancel(this);
        else PauseAlarm.clearPauseIfPaused(this);
        getSystemService(NotificationManager.class).cancel(2);
        hidden(this); // of a session before this one
        awayOver(this);
        memory(this).edit().putBoolean("on", true).putString("last", kind(next.nodes)).apply();
        usesBackup = useBackup;
        usesCellularOnly = next.cellularOnly;
        next.waiting();
        updateRotate();
        if (resumed) main.post(() -> { if (live == next) AutoRun.resume(getApplication(), nodes); });
        if (firstWait != null) main.removeCallbacks(firstWait);
        Runnable wait = () -> { if (live == next && next.phase() == Recovery.Phase.WAITING) next.waiting(); };
        firstWait = wait;
        main.postDelayed(wait, Health.FIRST_MS);
    }

    private void failedStart(VpnRequest request) {
        if (!revoked && tun != null && connection != null) connection.freeze();
        else end("note_not_started", request.split ? "note_check_apps" : request.open ? "note_check_keys" : "note_check_pool");
    }

    private static void close(ParcelFileDescriptor descriptor) {
        try { if (descriptor != null) descriptor.close(); }
        catch (IOException ignored) { }
    }

    private void closeTunnel() {
        if (connection == null || !connection.switching) resetBeside(); // another connection takes the sharing over at once
        if (live == connection) live = null;
        if (connection != null) connection.close();
        connection = null;
        main.removeCallbacks(rotateTick);
        main.removeCallbacks(besideTick);
        besideScheduled = false;
        besideIntervalMs = 0L;
        if (firstWait != null) {
            main.removeCallbacks(firstWait);
            firstWait = null;
        }
        rotate.stop();
        close(tun);
        tun = null;
    }

    /** The session ends without the person, who learns the reason from the page or from warn(). */
    private void end(String... reason) {
        stopped = reason;
        closeTunnel();
        stopSelf();
    }

    @Override public void onRevoke() {
        revoked = true;
        main.post(() -> {
            if (worker.isShutdown()) return;
            queued = null;
            clearSavedOn(this);
            end("note_revoked");
        });
    }

    @Override public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        boolean uiVisible = changed != null;
        if (!uiVisible && level >= TRIM_MEMORY_RUNNING_LOW) {
            org.proxyworkbench.vpn.state.Model.trimMemory();
        }
        if (PowerBudget.shouldDropHeavyCaches(level, uiVisible, AutoRun.view().running())) {
            Known.trimMemory(true);
        } else if (!uiVisible && level >= TRIM_MEMORY_RUNNING_LOW) {
            Known.trimMemory(false);
        }
        long now = SystemClock.elapsedRealtime();
        if (PowerBudget.shouldTrimCore(level, uiVisible, now, lastCoreTrimAt)
                && connection != null && connection.session != null) {
            lastCoreTrimAt = now;
            connection.session.trimMemory();
        }
    }

    @Override public void onLowMemory() {
        super.onLowMemory();
        onTrimMemory(TRIM_MEMORY_COMPLETE);
    }

    @Override public void onTaskRemoved(Intent rootIntent) {
        // Keep the foreground VPN running when the task card is dismissed on phones or Android TV.
        if (changed == null) {
            org.proxyworkbench.vpn.state.Model.trimMemory();
            Known.trimMemory(false);
        }
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        if (watchingScreen) {
            watchingScreen = false;
            try { unregisterReceiver(screenState); }
            catch (RuntimeException ignored) { }
        }
        closeTunnel();
        main.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        stopForeground(STOP_FOREGROUND_REMOVE);
        lastNotification = null;
        memory(this).edit().putBoolean("on", false).apply();
        hidden(this);
        awayOver(this);
        // "Block connections without VPN" goes on without this service.
        if (tellsLockdown() && locks()) {
            stopped = Arrays.copyOf(stopped, stopped.length + 1);
            stopped[stopped.length - 1] = "note_blocked";
        }
        usesBackup = usesCellularOnly = false;
        Safety.ended(this);
        UsageStore.look(this, true);
        boolean resting = QuickStore.timer(this).paused(System.currentTimeMillis());
        EventsStore.ended(this, !stopped[0].equals(IDLE) ? Events.What.ENDED : resting ? Events.What.PAUSED : Events.What.OFF);
        if (stopped[0].equals(IDLE) && !resting) {
            sessionSummary.disconnected(SystemClock.elapsedRealtime(), uidBytes());
        } else {
            sessionSummary.abort();
        }
        exit = null;
        if (QuickStore.timer(this).kind == PauseTimer.Kind.AUTO_OFF) PauseAlarm.cancel(this);
        AutoNetWatch.onStopped(this);
        health = stopped[0].equals(IDLE) ? Health.OFF : Health.stopped(SystemClock.elapsedRealtime());
        publish(-1, stopped);
        instance = null;
        if (changed == null && !stopped[0].equals(IDLE)) { // on the screen the main page says it
            boolean started = !stopped[0].equals("note_not_started");
            warn(this, Lang.t(started ? "health_stopped" : stopped[0]),
                started ? Lang.join(status(), Lang.t("health_stopped_more")) : words(stopped, 1), false);
        }
        super.onDestroy();
    }

    public static boolean usable(NetworkCapabilities caps) {
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
            && (Build.VERSION.SDK_INT < 28 || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED));
    }

    public static boolean cellular(NetworkCapabilities caps) {
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) return false;
        // Reject mixed transports, including Wi-Fi. API 35 has no public transport array.
        for (int type = NetworkCapabilities.TRANSPORT_WIFI; type <= NetworkCapabilities.TRANSPORT_SATELLITE; type++)
            if (caps.hasTransport(type)) return false;
        return true;
    }

    private final class Connection extends Recovery<Network> {
        final Vault account;    // null in the open mode
        private OpenNodes nodes; // null for the private pool
        final VpnRequest request;
        private OpenNodes.Report report; // of the current attempt
        private boolean worked; // since the last wait
        private Network asked;  // of the current attempt
        final AndroidApps apps = new AndroidApps(TunnelService.this);
        private boolean watchingApps;
        private boolean switching;
        private boolean sparing; // the core of now leaves banks and accounts of sellers out
        private boolean blocked; // the last look at "Block connections without VPN", see recheck()
        private String refusal;
        private int asleepRetries;
        private boolean checkBesidePending;
        private final java.util.Map<Network, String> linkProps = new java.util.HashMap<>();
        private final Set<Network> wifiLinks = new HashSet<>();
        private final BroadcastReceiver changedApp = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (live != Connection.this || intent.getData() == null
                        || !request.includes(intent.getData().getSchemeSpecificPart())) return;
                if (Intent.ACTION_PACKAGE_REMOVED.equals(intent.getAction())) invalidateApps();
                else appsCurrent();
            }
        };
        private CoreSession session;
        private final ConnectivityManager networks = getSystemService(ConnectivityManager.class);
        // A default notification is a wakeup, not an instruction to
        // bind the core to that network. Resolve the UID's actual default
        // outside the callback after Android's ordered events have run.
        private final Runnable reconcile = () -> {
            if (live != Connection.this || revoked) return;
            UsageStore.look(TunnelService.this, false); // what has gone through until now belongs to the network before
            boolean checkBeside = checkBesidePending;
            checkBesidePending = false;
            recheck();
            if (checkBeside) checkBesideNow();
            selectDefault();
            lookAgain();
        };
        private int looks; // since the last word about networks

        /**
         * Android tells that a network is lost before it has chosen the next one, and the question comes too early. When the next one
         * was there all the time, nobody says anything more about it: Android 9 calls our own VPN the default network of this app.
         * The wait would never end, so before Android 10 the same question comes again a few times.
         */
        private void lookAgain() {
            if (tellsLockdown() || phase() != Phase.WAITING || looks >= 6) return;
            main.postDelayed(reconcile, 500L << looks++);
        }

        private void selectDefault() {
            if (live != this || revoked) return;
            Network active;
            try { active = networks.getActiveNetwork(); }
            catch (RuntimeException unavailable) { active = null; }
            selectLink(active);
        }

        private void reconsider(boolean checkBeside) {
            if (checkBeside) checkBesidePending = true;
            looks = 0;
            main.removeCallbacks(reconcile);
            main.post(reconcile);
        }

        private String linkFingerprint(android.net.LinkProperties props) {
            if (props == null) return "";
            java.util.List<String> addrs = new java.util.ArrayList<>();
            for (android.net.LinkAddress addr : props.getLinkAddresses()) {
                java.net.InetAddress ip = addr.getAddress();
                if (ip != null && !ip.isLinkLocalAddress() && !ip.isLoopbackAddress())
                    addrs.add(ip.getHostAddress());
            }
            java.util.List<String> dns = new java.util.ArrayList<>();
            for (java.net.InetAddress server : props.getDnsServers()) {
                if (server != null && !server.isLinkLocalAddress() && !server.isLoopbackAddress())
                    dns.add(server.getHostAddress());
            }
            return PowerBudget.linkFingerprint(props.getInterfaceName(), addrs, dns);
        }

        private final ConnectivityManager.NetworkCallback defaults = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) { reconsider(true); }
            @Override public void onLost(Network network) { reconsider(true); }
            @Override public void onBlockedStatusChanged(Network network, boolean value) { reconsider(false); }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) { reconsider(false); }
        };

        private final ConnectivityManager.NetworkCallback links = new LinkCallback() {
            @Override public void onAvailable(Network network) {
                asleepRetries = 0;
                foundLink(network);
                reconsider(true);
            }
            @Override public void onLost(Network network) {
                asleepRetries = 0;
                linkProps.remove(network);
                if (wifiLinks.remove(network) && live == Connection.this && sharingHotspot == null) {
                    if (beside.snapshot().phase != Beside.Phase.OFF) stopBeside();
                    else if (beside.hasPendingResume()) resetBeside();
                }
                removedLink(network);
                reconsider(true);
            }
            @Override public void onBlockedStatusChanged(Network network, boolean value) {
                blockLink(network, value);
                reconsider(false);
            }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                if (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) wifiLinks.add(network);
                else wifiLinks.remove(network);
                changedLink(network, usable(caps),
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED), cellularOnly && cellular(caps));
                reconsider(false);
            }
            @Override public void onLinkPropertiesChanged(Network network, android.net.LinkProperties linkProperties) {
                String fp = linkFingerprint(linkProperties);
                String prev = linkProps.put(network, fp);
                if (PowerBudget.linkPropertiesChanged(prev, fp) && network.equals(asked)) {
                    asleepRetries = 0;
                    if (phase() == Phase.WORKS && session != null) session.look();
                    else if (phase() == Phase.FAILED) checkNow();
                }
                super.onLinkPropertiesChanged(network, linkProperties);
                reconsider(true);
            }
        };

        Connection(Vault account, OpenNodes nodes, Pool.Selection selection, VpnRequest request) {
            super(selection, request.cellularOnly);
            this.account = account;
            this.nodes = nodes;
            this.request = request;
            blocked = request.blocked();
        }

        // One turn of the main looper: AutoRun keeps its search or watch through the change of tunnel. The old interface stays
        // until Android has moved every app to the new one, see Builder.establish(). It leads nowhere meanwhile. Closed first, it
        // would let the apps and their questions about names out directly for a moment.
        void restart(VpnRequest next) {
            refusal = null;
            if (phase() == Phase.HALTED) {
                try {
                    OpenNodes saved = OpenStore.load(TunnelService.this).state;
                    if (saved.tor() && !Tor.on(TunnelService.this)) {
                        refusal = Lang.join(Lang.t("check_tor") + ":", Lang.t("note_not_started"), Lang.t("note_tor_off"));
                        return;
                    }
                    if (saved.warp() && !Warp.accepted(TunnelService.this)) {
                        refusal = Lang.join(Lang.t("help_warp") + ":", Lang.t("note_not_started"), Lang.t("note_warp_terms"));
                        return;
                    }
                    if (Shield.sealed(TunnelService.this) && !Warp.accepted(TunnelService.this)) {
                        refusal = Lang.t("seal_warp_consent");
                        return;
                    }
                    if (nodes.exposed(saved)) {
                        refusal = saved.nodes.isEmpty() ? Lang.join(Lang.t("keys_empty"), Lang.t("home_closed")) : Lang.t("home_closed");
                        return;
                    }
                    if (bare(TunnelService.this, saved)) {
                        refusal = Lang.join(Lang.t("keys_empty"), Lang.t("health_first_lists_none"));
                        return;
                    }
                } catch (Exception unreadable) {
                    refusal = Lang.join(Lang.t("trouble_damaged"), Lang.t("keys_unreadable_more"));
                    return;
                }
            }
            ParcelFileDescriptor before = tun;
            tun = null;
            // As with another server: the television keeps its permission, and the sharing goes on when the new connection works.
            switching = nodes != null && nodes.mode != OpenNodes.Mode.ALONE && !nodes.nodes.isEmpty();
            if (switching) beside.suspendForSwitch();
            closeTunnel();
            active = -1;
            exit = null;
            health = Health.OFF;
            try { establish(next, false); }
            catch (Exception failure) {
                // A rejected builder leaves the original interface active. Keep it with no reader.
                if (tun == null && !revoked) {
                    tun = before;
                    before = null;
                    live = connection = this;
                }
                boolean denied = revoked;
                if (!denied) {
                    try { denied = prepare(TunnelService.this) != null; }
                    catch (RuntimeException missing) { denied = true; }
                }
                refusal = Lang.t(denied ? "trouble_not_allowed" : "vpn_not_started");
                if (connection != null) connection.refusal = refusal;
                failedStart(next);
            }
            finally { TunnelService.close(before); }
            notifyBesideChanged();
        }

        // The retained descriptor still excludes road apps even with the core stopped.
        private void blockRoad() {
            if (revoked || tun == null || !request.open || Phone.names(request.passing()).isEmpty()) return;
            Set<String> keep = new HashSet<>(request.passing());
            keep.removeAll(Phone.ROAD.keySet());
            try {
                Builder builder = tunnelBuilder().addDnsServer(CORE_DNS).addRoute("0.0.0.0", 0).addRoute("::", 0)
                    .addDisallowedApplication(getPackageName());
                if (Build.VERSION.SDK_INT >= 29) builder.setMetered(false);
                for (String name : request.packageNames()) {
                    try { builder.addDisallowedApplication(name); }
                    catch (Exception gone) { /* removed since establish */ }
                }
                for (String name : keep) {
                    try { builder.addDisallowedApplication(name); }
                    catch (Exception gone) { /* removed since establish */ }
                }
                ParcelFileDescriptor blocked = builder.establish();
                if (blocked == null) return;
                ParcelFileDescriptor before = tun;
                tun = blocked;
                request.retainPassing(keep);
                TunnelService.close(before);
            } catch (Exception refused) { /* Keep the old interface and report its actual exceptions. */ }
        }

        private void freeze() {
            switching = false;
            report = null;
            exit = null;
            close();
            blockRoad();
            resetBeside();
            PauseAlarm.cancel(TunnelService.this);
            AutoRun.halt(false);
            halt("note_blocked", request.open ? "note_check_keys" : "note_apps_stale");
        }

        /**
         * Android fixes the apps outside when the interface opens. When another mode or answer changes what goes past the VPN by
         * itself, the interface opens again, so a stronger choice holds at once. False when nothing had to change.
         */
        private boolean reopened() {
            if (!moved()) return false;
            try {
                OpenStore saved = OpenStore.load(TunnelService.this);
                Set<String> past = PassingStore.apps(TunnelService.this, saved.state);
                // A pending allowlist must not keep road exceptions alive or move other apps outside early.
                if (saved.state.only && Phone.names(request.passing()).isEmpty()) return false;
                String excluded = saved.state.only ? String.join(",", request.packageNames())
                    : request.manualForReopen(saved.state.packages(), past);
                VpnRequest next = VpnRequest.open(saved.identity(), excluded, false, getPackageName(),
                    android.os.Process.myUid(), new AndroidApps(TunnelService.this), SystemClock.elapsedRealtime()).passing(past);
                next.confirmOpen(saved.identity());
                restart(next);
                return true;
            } catch (Exception unreadable) {
                freeze();
                return true;
            }
        }

        /** The interface was opened for other apps outside or for another "Block connections without VPN". */
        private boolean moved() {
            return (!nodes.only || !Phone.names(request.passing()).isEmpty())
                && request.outdated(PassingStore.apps(TunnelService.this, nodes), locks());
        }

        /**
         * Android tells nobody when the person turns "Block connections without VPN" on or off during a connection. So this looks at
         * it whenever something else happens, and once for every change: a second try would not go better than the first.
         */
        void recheck() {
            boolean now = locks();
            if (live != this || now == blocked) return;
            blocked = now;
            main.post(TunnelService::settle);
        }

        boolean unsettled() { return phase() != Phase.HALTED && (moved() || sparing != !PassingStore.sites(TunnelService.this, nodes).isEmpty()); }

        void watch() {
            if (request.split && !request.open) {
                IntentFilter filter = new IntentFilter(Intent.ACTION_PACKAGE_REMOVED);
                filter.addAction(Intent.ACTION_PACKAGE_REPLACED);
                filter.addAction(Intent.ACTION_PACKAGE_CHANGED);
                filter.addDataScheme("package");
                for (String name : request.packageNames())
                    filter.addDataSchemeSpecificPart(name, PatternMatcher.PATTERN_LITERAL);
                if (Build.VERSION.SDK_INT >= 33) registerReceiver(changedApp, filter, Context.RECEIVER_NOT_EXPORTED);
                else registerReceiver(changedApp, filter);
                watchingApps = true;
            }
            NetworkRequest physical = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build();
            networks.registerNetworkCallback(physical, links, main);
            networks.registerDefaultNetworkCallback(defaults, main);
        }

        boolean always() { return stays(); }
        boolean locked() { return locks(); }

        // Whoever removes one of the chosen apps still wants the VPN for the others. Android itself forgets the removed one.
        @Override public void checkApps() throws Exception { if (!request.open) request.checkApps(apps); }

        void close() {
            stop();
            if (watchingApps) {
                watchingApps = false;
                try { unregisterReceiver(changedApp); }
                catch (RuntimeException ignored) { }
            }
            main.removeCallbacks(reconcile);
            linkProps.clear();
            checkBesidePending = false;
            try { networks.unregisterNetworkCallback(links); }
            catch (RuntimeException ignored) { }
            try { networks.unregisterNetworkCallback(defaults); }
            catch (RuntimeException ignored) { }
        }

        @Override public long now() { return SystemClock.elapsedRealtime(); }
        @Override public void schedule(Runnable task, long delay) {
            // Another node or network may work at any moment, so the open mode does not wait 15 minutes.
            if (nodes != null && delay == RETRY_MS) {
                if (worked) {
                    asleepRetries = 0;
                    delay = OPEN_RESTART_MS;
                } else {
                    boolean awake = screenOn || sharing(); // somebody at the television waits, although this phone is dark
                    delay = PowerBudget.openRetryDelayMs(awake, asleepRetries);
                    if (!awake) asleepRetries = Math.min(asleepRetries + 1, 8);
                }
            }
            worked = false;
            main.postDelayed(task, delay);
        }
        @Override public void remove(Runnable task) { main.removeCallbacks(task); }
        @Override public long settleMs() { return nodes == null ? super.settleMs() : OPEN_SETTLE_MS; }
        @Override public boolean revalidated() {
            if (nodes == null || session == null || phase() != Phase.WORKS) return false;
            session.look();
            return true;
        }
        @Override public long resumeLimitMs() { return nodes == null ? super.resumeLimitMs() : OPEN_RESUME_MS; }

        @Override public void status(int index, String... words) {
            if (nodes != null) {
                worked |= phase() == Phase.WORKS;
                Health.State before = health.state;
                health = Health.of(nodes, phase(), report, health, now());
                boolean shut = health.state == Health.State.UNPROVEN || health.state == Health.State.VISIBLE;
                if (shut && before != health.state && changed == null) refused(TunnelService.this, health.state, !doubted().isEmpty());
                else if (health.good() && nodes.hide) hidden(TunnelService.this);
                if (health.state == Health.State.CONNECTED) {
                    if (exit != null && exit.country != null) QuickStore.recordCountry(TunnelService.this, exit.country);
                    String seenCountry = exit != null && exit.country != null ? exit.country
                        : (health.stranger || health.pair ? null : Flag.code(health.server));
                    sessionSummary.connected(seenCountry, now(), uidBytes());
                    OpenNodes.Node current = nodes.used().get(report.now);
                    if (!current.key.equals(lastKey) && nodes.strangers.contains(current.key)) {
                        String contact = Pairs.publicContact(nodes, current);
                        if (contact != null) {
                            Known.worked(TunnelService.this, contact);
                            ReserveKeeper.worked(TunnelService.this, contact);
                        }
                    }
                    Where.carried(TunnelService.this, asked, nodes, current);
                    Known.measured(lastKey = current.key, health.ms);
                }
            }
            if (sharing() && live == this) {
                if (nodes == null || alone() || phase() == Phase.HALTED || phase() == Phase.HELD) stopBeside();
                else if (!Beside.keepSharing(true, health, false)) pauseBeside();
                else if (beside.hasPendingResume() && health.state == Health.State.CONNECTED
                        && SystemClock.elapsedRealtime() >= retryBesideAt) checkBesideNow();
            }
            Safety.state(TunnelService.this, health, tellsLockdown() ? locks() : null);
            if (nodes != null) record();
            UsageStore.look(TunnelService.this, false);
            recheck();
            updateRotate();
            publish(index, words);
            if (nodes != null) {
                ReserveKeeper.consider(TunnelService.this);
                if (health.good()) {
                    Known.consider(TunnelService.this, nodes);
                    if (!AutoRun.view().running()) Known.warm(TunnelService.this, nodes);
                }
            }
            notifyStatus();
        }

        /** One moment for the list "What happened". Names and addresses are only compared there, see Events. */
        private void record() {
            Events.Facts facts = new Events.Facts();
            boolean server = health.state == Health.State.CONNECTED && report != null;
            facts.state = health.state;
            facts.ordinary = health.ordinary;
            if (server) {
                facts.key = nodes.used().get(report.now).key;
                facts.seen = exit != null && exit.country != null;
                facts.country = facts.seen ? exit.country : health.stranger || health.pair ? null : Flag.code(health.server);
                facts.hidden = nodes.everything && exit != null ? exit.hidden : null;
            }
            if (phase() != Phase.WAITING && asked != null) {
                facts.link = asked.toString();
                NetworkCapabilities caps = networks.getNetworkCapabilities(asked);
                if (caps != null) facts.kind = cellular(caps) ? Events.Why.MOBILE : caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ? Events.Why.WIFI : Events.Why.OTHER;
            }
            facts.cause = AutoRun.cause();
            EventsStore.step(TunnelService.this, facts);
            if (server) AutoRun.told();
        }

        boolean update(OpenNodes next) {
            if (nodes.exposed(next)) {
                freeze();
                return false;
            }
            if (phase() == Phase.HALTED) return false;
            nodes = next;
            if (reopened()) return live != null;
            memory(TunnelService.this).edit().putString("last", kind(next)).apply();
            worked = false;
            exit = null;
            health = Health.OFF; // the next words are about the new choice, not about a lost connection
            updateRotate();
            if (next.mode != OpenNodes.Mode.ALONE && !next.nodes.isEmpty()) {
                beside.suspendForSwitch();
                notifyBesideChanged();
            }
            switching = true;
            try { renew(); }
            finally { switching = false; }
            return true;
        }

        private void reported(OpenNodes.Report fresh) {
            report = fresh;
            exit = fresh.exit;
            if (fresh.form > 0) Where.form(TunnelService.this, false, fresh.form);
            if (exit != null && nodes.service == null && fresh.now >= 0 && fresh.now < nodes.nodes.size())
                Known.seen(TunnelService.this, nodes.nodes.get(fresh.now).key, exit.country);
            if (fresh.silentDns) silentDns = asked;
            else if (fresh.real > 0 && asked.equals(silentDns)) silentDns = null;
            if (Beside.hasDeadPhoneProxy(nodes, fresh)) {
                TestScreen.tested = nodes;
                TestScreen.keys = fresh;
            }
            Safety.heard(TunnelService.this, nodes, fresh);
            if (live == this && phase() == Phase.WORKS) {
                if (fresh.real > 0 && fresh.why.isEmpty() && !fresh.proving) wakeHealthy();
                status(0, "note_dns_works");
            }
        }

        @Override public void cancelWorker() {
            if (!switching && (beside.snapshot().phase != Beside.Phase.OFF || beside.hasPendingResume())) {
                if (live == this && !revoked && nodes != null && !alone()) {
                    beside.suspendForSwitch();
                    notifyBesideChanged();
                } else if (live == this) resetBeside();
            }
            if (session != null) session.cancel();
            session = null;
        }

        @Override public boolean current(Network network) {
            try {
                return !revoked && live == this && CoreSession.current(networks, network, cellularOnly);
            } catch (RuntimeException unavailable) {
                return false;
            }
        }

        @Override public void probe(Pool.Selection choice, Network network) {
            if (revoked) return;
            report = null; // it described another network or another choice
            Safety.begins();
            exit = null;
            asked = network;
            sparing = nodes != null && !PassingStore.sites(TunnelService.this, nodes).isEmpty();
            // One executor. CoreSession kills and waits for the previous
            // child before the next child can receive this same TUN.
            session = nodes != null
                ? new CoreSession(TunnelService.this, nodes, tun.getFileDescriptor(), network, Long.MAX_VALUE,
                    this::reported, () -> {
                        boolean awakeNow = PowerBudget.effectiveAwake(screenOn, deviceIdle, sharing());
                        if (!awakeNow && session != null) session.screen(false);
                        checked(choice);
                    }, result -> {
                        if (live == this && sharing()) {
                            beside.suspendForSwitch();
                            notifyBesideChanged();
                        }
                        failed(choice, result == Pool.Check.FAILED);
                    }).remember(Where.preferred(TunnelService.this, nodes, lastKey), network.equals(silentDns))
                : new CoreSession(TunnelService.this, account, choice.index, tun.getFileDescriptor(),
                    network, cellularOnly, () -> checked(choice), result -> failed(choice, result == Pool.Check.FAILED));
            status(choice.index, "note_checking_dns", "note_blocked");
            worker.execute(session);
        }
    }
}
