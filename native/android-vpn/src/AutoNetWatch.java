// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.VpnService;
import android.os.Build;
import android.os.PowerManager;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Where;
import org.proxyworkbench.vpn.state.AutoNet;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;

/** Watches network changes with PendingIntent callbacks and applies AutoNet decisions without polling or wake locks. */
public final class AutoNetWatch {
    static final String ACTION_NET = "vpn.autonet.net";
    static final String EXTRA_AUTO = "autonet";
    private static final String CHANNEL = "autonet";
    private static final int NOTE_ID = 12;
    private static final int REQ_WIFI = 30, REQ_WIFI_VALID = 31, REQ_MOBILE = 32, REQ_OPEN = 33, REQ_CONNECT = 34;
    private static int registeredMask = -1;

    private AutoNetWatch() { }

    public static final class Snapshot {
        public final AutoNet.NetKind kind;
        public final String netId;
        public final boolean portal;

        public Snapshot(AutoNet.NetKind kind, String netId, boolean portal) {
            this.kind = kind;
            this.netId = netId;
            this.portal = portal;
        }
    }

    @SuppressWarnings("deprecation")
    public static Snapshot inspect(Context context, Network hint) {
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        if (cm == null) return new Snapshot(AutoNet.NetKind.NONE, null, false);
        try {
            boolean ownVpn = TunnelService.active >= 0 || TunnelService.starting();
            Network active = cm.getActiveNetwork();
            NetworkCapabilities activeCaps = active == null ? null : cm.getNetworkCapabilities(active);
            if (!ownVpn && activeCaps != null && activeCaps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                return new Snapshot(AutoNet.NetKind.FOREIGN_VPN, null, false);
            }
            Network chosen = null;
            NetworkCapabilities chosenCaps = null;
            if (!ownVpn && active != null && TunnelService.usable(activeCaps)) {
                chosen = active;
                chosenCaps = activeCaps;
            } else {
                int bestRank = 0;
                Network[] all = cm.getAllNetworks();
                if (all != null) {
                    for (Network candidate : all) {
                        NetworkCapabilities caps = cm.getNetworkCapabilities(candidate);
                        int rank = rank(caps);
                        if (rank > bestRank || (rank > 0 && rank == bestRank && candidate.equals(hint))) {
                            bestRank = rank;
                            chosen = candidate;
                            chosenCaps = caps;
                        }
                    }
                }
                if (hint != null) {
                    NetworkCapabilities hintCaps = cm.getNetworkCapabilities(hint);
                    int hintRank = rank(hintCaps);
                    if (hintRank >= bestRank && hintRank > 0) {
                        chosen = hint;
                        chosenCaps = hintCaps;
                    }
                }
            }
            if (chosen == null || chosenCaps == null) {
                return new Snapshot(AutoNet.NetKind.NONE, null, false);
            }
            AutoNet.NetKind kind = TunnelService.cellular(chosenCaps)
                ? AutoNet.NetKind.MOBILE
                : chosenCaps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    ? AutoNet.NetKind.WIFI
                    : AutoNet.NetKind.OTHER;
            boolean portal = chosenCaps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)
                && !chosenCaps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            String netId = Where.print(context, chosen);
            return new Snapshot(kind, netId, portal);
        } catch (RuntimeException unavailable) {
            return new Snapshot(AutoNet.NetKind.NONE, null, false);
        }
    }

    private static int rank(NetworkCapabilities caps) {
        if (!TunnelService.usable(caps)) return 0;
        boolean validated = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        if (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return validated ? 5 : 4;
        if (!TunnelService.cellular(caps)) return 3;
        return validated ? 2 : 1;
    }

    private static PendingIntent callbackIntent(Context context, int requestCode) {
        int mutable = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
        Intent intent = new Intent(context, AutoNetReceiver.class)
            .setAction(ACTION_NET)
            .setPackage(context.getPackageName());
        if (Build.VERSION.SDK_INT >= 29) intent.setIdentifier("autonet:" + requestCode); // Android keeps one request for all intents that look the same, whatever their code
        else intent.setData(android.net.Uri.parse("autonet://request/" + requestCode));
        return PendingIntent.getBroadcast(context, requestCode, intent, PendingIntent.FLAG_UPDATE_CURRENT | mutable);
    }

    private static void unregister(ConnectivityManager cm, Context context, int requestCode) {
        try { cm.unregisterNetworkCallback(callbackIntent(context, requestCode)); }
        catch (RuntimeException ignored) { }
    }

    public static void sync(Context context) {
        sync(context, false);
    }

    public static void sync(Context context, boolean force) {
        AutoNet.Config config = AutoNetStore.load(context);
        int wantedMask = (config.wifiStrange ? 1 : 0) | (config.mobile ? 2 : 0);
        if (!force && wantedMask == registeredMask) return;
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        if (cm == null) return;
        Context app = context.getApplicationContext();

        unregister(cm, app, REQ_WIFI);
        unregister(cm, app, REQ_WIFI_VALID);
        unregister(cm, app, REQ_MOBILE);

        if (config.wifiStrange) {
            NetworkRequest wifi = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .build();
            NetworkRequest wifiValid = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .build();
            try { cm.registerNetworkCallback(wifi, callbackIntent(app, REQ_WIFI)); }
            catch (RuntimeException ignored) { }
            try { cm.registerNetworkCallback(wifiValid, callbackIntent(app, REQ_WIFI_VALID)); }
            catch (RuntimeException ignored) { }
        }
        if (config.mobile) {
            NetworkRequest mobile = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                .addTransportType(NetworkCapabilities.TRANSPORT_CELLULAR)
                .build();
            try { cm.registerNetworkCallback(mobile, callbackIntent(app, REQ_MOBILE)); }
            catch (RuntimeException ignored) { }
        }
        registeredMask = wantedMask;
        if (!config.enabled()) {
            cancelNotice(app);
            AutoNetStore.setManualOffNetId(app, null);
            AutoNetStore.setNotifiedNetId(app, null);
        }
    }

    public static void evaluate(Context context, Network hint, boolean inBackground) {
        Locales.load(context);
        AutoNet.Config config = AutoNetStore.load(context);
        Snapshot snap = inspect(context, hint);
        boolean vpnRunning = TunnelService.active >= 0 || TunnelService.starting();
        boolean poolActive = TunnelService.active >= 0 && !TunnelService.openSession();
        boolean alwaysOn = TunnelService.alwaysOn();
        boolean lockdown = TunnelService.lockdown();
        boolean paused = QuickStore.timer(context).paused(System.currentTimeMillis());

        boolean eligibleToConnect = !vpnRunning && snap.kind != AutoNet.NetKind.FOREIGN_VPN && !snap.portal
            && ((config.wifiStrange && snap.kind == AutoNet.NetKind.WIFI && snap.netId != null && !AutoNet.isHome(config.homes, snap.netId))
                || (config.mobile && snap.kind == AutoNet.NetKind.MOBILE));

        boolean vpnPrepared = false;
        boolean asked = false;
        boolean startable = false;
        if (eligibleToConnect && !"vpn".equals(Look.link(context))) {
            asked = AutoRun.asked(context);
            if (asked) {
                try { vpnPrepared = VpnService.prepare(context) == null; }
                catch (RuntimeException unavailable) { vpnPrepared = false; }
                if (vpnPrepared) startable = TunnelService.startable(context);
            }
        }

        AutoNet.Input input = new AutoNet.Input(
            snap.kind, snap.netId, snap.portal,
            vpnRunning, poolActive, alwaysOn, lockdown, paused,
            vpnPrepared, asked, startable,
            AutoNetStore.autoStarted(context),
            AutoNetStore.manualOffNetId(context),
            AutoNetStore.notifiedNetId(context)
        );
        AutoNet.Decision d = AutoNet.decide(config, input);

        AutoNetStore.setManualOffNetId(context, d.nextManualOffNetId);
        AutoNetStore.setNotifiedNetId(context, d.nextNotifiedNetId);
        // Keep the session's origin until the stop command is accepted.
        if (d.clearAutoStarted && d.action != AutoNet.Action.DISCONNECT_AUTO) AutoNetStore.setAutoStarted(context, false);
        if (d.nextNotifiedNetId == null) cancelNotice(context);

        switch (d.action) {
            case CONNECT: {
                AutoRun.searchNext(context);
                AutoNetStore.setAutoStarted(context, true);
                Intent start = new Intent(context, TunnelService.class)
                    .setAction(TunnelService.AGAIN)
                    .putExtra(EXTRA_AUTO, true);
                try {
                    if (context.startForegroundService(start) == null) {
                        AutoNetStore.setAutoStarted(context, false);
                        AutoNetStore.setNotifiedNetId(context, snap.netId);
                        notifyConnect(context, snap.kind, true);
                    } else {
                        cancelNotice(context);
                    }
                } catch (RuntimeException refused) {
                    AutoNetStore.setAutoStarted(context, false);
                    AutoNetStore.setNotifiedNetId(context, snap.netId);
                    notifyConnect(context, snap.kind, true);
                }
                break;
            }
            case NOTIFY_CONNECT:
                if (inBackground) notifyConnect(context, snap.kind, false);
                break;
            case DISCONNECT_AUTO:
                if (TunnelService.sharing()) return;
                if (TunnelService.protectsSession(context)) return;
                cancelNotice(context);
                if (TunnelService.active >= 0 || TunnelService.starting()) {
                    try {
                        context.startService(new Intent(context, TunnelService.class)
                            .setAction(TunnelService.STOP)
                            .putExtra(EXTRA_AUTO, true));
                    } catch (RuntimeException ignored) { }
                }
                break;
            default:
                break;
        }
    }

    /** Recheck the UID's actual default when the queued command arrives. */
    static boolean stillAtHome(Context context) {
        if (TunnelService.sharing()) return false;
        try {
            ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
            Network active = cm.getActiveNetwork();
            NetworkCapabilities caps = active == null ? null : cm.getNetworkCapabilities(active);
            if (!TunnelService.usable(caps) || !caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                    || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)) return false;
            return AutoNet.canStopAtHome(AutoNetStore.load(context), Where.print(context, active),
                AutoNetStore.autoStarted(context), TunnelService.protectsSession(context));
        } catch (RuntimeException unavailable) { return false; }
    }

    public static void manualOff(Context context) {
        AutoNetStore.setAutoStarted(context, false);
        Snapshot snap = inspect(context, null);
        if (snap.netId != null) AutoNetStore.setManualOffNetId(context, snap.netId);
        cancelNotice(context);
    }

    public static void manualOn(Context context) {
        AutoNetStore.setAutoStarted(context, false);
        AutoNetStore.setManualOffNetId(context, null);
        AutoNetStore.setNotifiedNetId(context, null);
        cancelNotice(context);
    }

    public static void onAutoStart(Context context) {
        AutoNetStore.setAutoStarted(context, true);
        AutoNetStore.setManualOffNetId(context, null);
        AutoNetStore.setNotifiedNetId(context, null);
        AutoRun.searchNext(context);
        cancelNotice(context);
    }

    public static void onStopped(Context context) {
        // A pause ends by itself, and then it is still the VPN that has turned on by itself.
        if (!QuickStore.timer(context).paused(System.currentTimeMillis())) AutoNetStore.setAutoStarted(context, false);
    }

    public static void cleared(Context context) {
        registeredMask = -1;
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        if (cm != null) {
            unregister(cm, context, REQ_WIFI);
            unregister(cm, context, REQ_WIFI_VALID);
            unregister(cm, context, REQ_MOBILE);
        }
        cancelNotice(context);
        AutoNetStore.cleared(context);
    }

    public static boolean canNotify(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null || !manager.areNotificationsEnabled()) return false;
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return channel == null || channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    public static boolean batteryExempt(Context context) {
        PowerManager power = context.getSystemService(PowerManager.class);
        return power != null && power.isIgnoringBatteryOptimizations(context.getPackageName());
    }

    private static void notifyConnect(Context context, AutoNet.NetKind kind, boolean directStart) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null) return;
        boolean quiet = DiscreetStore.disguised(context); // the name of the app and the word VPN stay away from the notice
        NotificationChannel channel = new NotificationChannel(CHANNEL, Lang.t(quiet ? "discreet_channel" : "autonet_channel"), NotificationManager.IMPORTANCE_HIGH);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String title = quiet ? DiscreetStore.appLabel(context) : Lang.t(kind == AutoNet.NetKind.MOBILE ? "autonet_note_title_mobile" : "autonet_note_title_wifi");
        String body = Lang.t(quiet ? "discreet_note_off" : directStart ? "autonet_note_blocked" : "autonet_note_open");
        PendingIntent openApp = PendingIntent.getActivity(context, REQ_OPEN,
            new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        PendingIntent actionIntent = directStart
            ? PendingIntent.getForegroundService(context, REQ_CONNECT,
                new Intent(context, TunnelService.class).setAction(TunnelService.AGAIN).putExtra(EXTRA_AUTO, true),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)
            : openApp;
        Notification.Builder builder = new Notification.Builder(context, CHANNEL)
            .setSmallIcon(TunnelService.icon(context))
            .setAutoCancel(true)
            .setOnlyAlertOnce(true)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(new Notification.BigTextStyle().bigText(body))
            .setContentIntent(openApp)
            .addAction(new Notification.Action.Builder(null, Lang.t(quiet ? "discreet_act_start" : "connect"), actionIntent).build());
        if (quiet) builder.setVisibility(Notification.VISIBILITY_SECRET);
        manager.notify(NOTE_ID, builder.build());
    }

    private static void cancelNotice(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) manager.cancel(NOTE_ID);
    }
}
