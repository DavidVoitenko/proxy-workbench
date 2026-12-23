package org.proxyworkbench.vpn;

import static org.junit.Assert.*;
import android.app.*;
import android.content.*;
import android.net.VpnService;
import android.os.Looper;
import java.lang.reflect.*;
import java.util.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.*;
import stand.StandRunner;

@RunWith(StandRunner.class)
@Config(sdk = 35)
public final class Real {
    static final Context app() { return RuntimeEnvironment.getApplication(); }

    @Test public void routesAreAcceptedByAndroid() throws Exception {
        TunnelService service = Robolectric.buildService(TunnelService.class).create().get();
        VpnService.Builder builder = service.new Builder();
        int[] count = {0};
        TunnelRoutes.add((address, bits) -> { try { builder.addRoute(java.net.InetAddress.getByName(address), bits); } catch (java.net.UnknownHostException e) { throw new AssertionError(e); } count[0]++; });
        System.out.println("REAL routes accepted: " + count[0]);
    }

    @Test public void theManifestDeliversTheRestart() throws Exception {
        app().getSharedPreferences("service", 0).edit().putBoolean("on", true).putString("last", "key").apply();
        for (String action : new String[]{Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED}) {
            List<android.content.pm.ResolveInfo> found = app().getPackageManager().queryBroadcastReceivers(new Intent(action).setPackage(app().getPackageName()), 0);
            assertEquals(1, found.size());
            System.out.println("REAL " + action + " -> " + found.get(0).activityInfo.name + " exported " + found.get(0).activityInfo.exported);
        }
        // A phone that does not allow the start: a notice with a button takes its place.
        new Restarted().onReceive(new android.content.ContextWrapper(app()) {
            @Override public android.content.ComponentName startForegroundService(Intent service) { throw new IllegalStateException(); }
        }, new Intent(Intent.ACTION_BOOT_COMPLETED));
        NotificationManager manager = app().getSystemService(NotificationManager.class);
        Notification note = Shadows.shadowOf(manager).getNotification(2);
        assertNotNull(note);
        System.out.println("REAL notice: " + note.extras.getString(Notification.EXTRA_TITLE) + " | " + note.extras.getString(Notification.EXTRA_TEXT) + " | " + note.actions[0].title);
        ShadowPendingIntent tap = Shadows.shadowOf(note.actions[0].actionIntent);
        assertTrue(tap.isForegroundService());
        assertEquals("vpn.again", tap.getSavedIntent().getAction());
        assertTrue(Shadows.shadowOf(note.contentIntent).isActivity());
    }

    @Test public void theSystemFindsAnAlwaysOnService() throws Exception {
        List<android.content.pm.ResolveInfo> found = app().getPackageManager().queryIntentServices(new Intent(VpnService.SERVICE_INTERFACE).setPackage(app().getPackageName()), 128);
        assertEquals(1, found.size());
        assertTrue(found.get(0).serviceInfo.metaData.getBoolean(VpnService.SERVICE_META_DATA_SUPPORTS_ALWAYS_ON, false));
        System.out.println("REAL always-on service: " + found.get(0).serviceInfo.name);
    }

    @Test public void alwaysOnNeverShowsAHiddenAddress() throws Exception {
        if (java.security.Security.getProvider("AndroidKeyStore") == null) java.security.Security.addProvider(new Auto.Fake());
        app().getSharedPreferences("service", 0).edit().putString("last", "alone").commit();
        Auto.save(OpenNodes.EMPTY.hide(true));
        var control = Robolectric.buildService(TunnelService.class, new Intent(VpnService.SERVICE_INTERFACE)).create();
        control.startCommand(0, 1);
        assertTrue(Shadows.shadowOf(control.get()).isStoppedBySelf());
        control.destroy();
        assertEquals(Lang.t("note_not_started"), Shadows.shadowOf(app().getSystemService(NotificationManager.class)).getNotification(2).extras.getString(Notification.EXTRA_TITLE));
        Auto.save(OpenNodes.EMPTY);
        System.out.println("REAL nothing starts without a server when the address stays hidden");
    }

    @Test public void alwaysOnWithoutKeysTells() throws Exception {
        android.content.Intent start = new Intent(VpnService.SERVICE_INTERFACE);
        var control = Robolectric.buildService(TunnelService.class, start).create();
        control.startCommand(0, 1);
        assertTrue(Shadows.shadowOf(control.get()).isStoppedBySelf());
        control.destroy();
        Notification note = Shadows.shadowOf(app().getSystemService(NotificationManager.class)).getNotification(2);
        System.out.println("REAL without keys: " + note.extras.getString(Notification.EXTRA_TITLE) + " | " + note.extras.getString(Notification.EXTRA_TEXT));
        assertEquals(Lang.t("note_not_started"), note.extras.getString(Notification.EXTRA_TITLE));
    }
}
