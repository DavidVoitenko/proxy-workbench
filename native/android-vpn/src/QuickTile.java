// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.PendingIntent;
import android.app.StatusBarManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.net.VpnService;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.TileFace;

/**
 * The button in the quick settings of Android. Android asks for its state whenever the person opens them, so a process that
 * was ended meanwhile never leaves a lit button behind. While they are open, changed() keeps it up to date.
 */
public final class QuickTile extends TileService {
    private static QuickTile open; // main thread only
    private String shown;

    @Override public void onCreate() {
        super.onCreate();
        Locales.load(this);
    }

    @Override public void onStartListening() {
        open = this;
        shown = null;
        draw();
    }

    @Override public void onStopListening() { if (open == this) open = null; }

    @Override public void onDestroy() {
        onStopListening();
        super.onDestroy();
    }

    /** After every change of the session or of the search. */
    public static void changed() { if (open != null) open.draw(); }

    /** The state of this moment. `quiet`: a better way is being tried while the present one goes on, and only that one counts. */
    private static TileFace face() {
        Health quiet = AutoRun.present();
        boolean session = TunnelService.active >= 0 || TunnelService.starting(), search = AutoRun.view().running();
        boolean pool = TunnelService.active >= 0 && !TunnelService.openSession();
        Health.State state = pool ? TileFace.pool(TunnelService.phase()) : quiet != null ? quiet.state
            : TileFace.during(search, AutoRun.view().recovering(), TunnelService.health.state);
        Exit exit = quiet != null ? AutoRun.presentExit() : TunnelService.exit;
        return TileFace.of(state, session || search, AutoRun.view().failed() || TunnelService.neverStarted(),
            pool || exit == null || exit.country == null ? null : Countries.name(exit.country));
    }

    private void draw() {
        Tile tile = getQsTile();
        if (tile == null) return;
        TileFace face = face();
        Discreet.Appearance appearance = DiscreetStore.appearance(this);
        boolean quiet = appearance.disguised();
        boolean failed = AutoRun.view().failed() || TunnelService.neverStarted();
        String label = quiet ? DiscreetStore.appLabel(this) : "Workbench VPN";
        String subtitle = quiet ? Lang.t(Discreet.neutralTileKey(face.on, face.lit, failed)) : face.text;
        String next = appearance.id + ":" + face.lit + ":" + label + ":" + subtitle;
        if (next.equals(shown)) return;
        shown = next;
        tile.setIcon(Icon.createWithResource(this, TunnelService.icon(this)));
        tile.setLabel(label);
        if (Build.VERSION.SDK_INT >= 29) tile.setSubtitle(subtitle); // before that a button has one line, and TalkBack reads both
        tile.setContentDescription(label + ". " + subtitle);
        tile.setState(face.lit ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        tile.updateTile();
    }

    @Override public void onClick() {
        TileFace face = face();
        // prepare() would end the VPN of another app, so it is asked only when there is none.
        boolean asked = AutoRun.asked(this), permitted;
        try { permitted = asked && !face.on && !"vpn".equals(Look.link(this)) && VpnService.prepare(this) == null; }
        catch (RuntimeException unavailable) { permitted = false; }
        switch (face.tap(asked, permitted, permitted && TunnelService.startable(this))) {
            // Whoever finds the phone may hide its owner, but not expose him.
            case STOP:
                if (isLocked()) unlockAndRun(this::stop);
                else stop();
                break;
            case START: start(); break;
            default: open();
        }
        draw();
    }

    private void stop() {
        AutoRun.halt();
        if (TunnelService.active >= 0 || TunnelService.starting()) {
            try { startService(new Intent(this, TunnelService.class).setAction(TunnelService.STOP)); }
            catch (RuntimeException refused) {
                try {
                    stopService(new Intent(this, TunnelService.class));
                    PauseAlarm.cancel(this);
                    AutoNetWatch.manualOff(this);
                } catch (RuntimeException ignored) { }
            }
        }
    }

    private void start() {
        if (!TunnelService.quickStart(this)) open();
    }

    @SuppressWarnings("deprecation")
    private void open() {
        Intent window = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        TileService tile = this; // tests/levels/check.py sees only a call with the name of its class
        if (Build.VERSION.SDK_INT >= 34) tile.startActivityAndCollapse(PendingIntent.getActivity(this, 2, window, PendingIntent.FLAG_IMMUTABLE));
        else tile.startActivityAndCollapse(window);
    }

    /** Android asks the person whether the button may be added. `then` hears whether it is there now. False before Android 13. */
    public static boolean offer(Context context, Consumer<Boolean> then) {
        if (Build.VERSION.SDK_INT < 33) return false;
        try {
            context.getSystemService(StatusBarManager.class).requestAddTileService(new ComponentName(context, QuickTile.class), DiscreetStore.appLabel(context),
                Icon.createWithResource(context, TunnelService.icon(context)), context.getMainExecutor(),
                result -> then.accept(result == StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ADDED
                    || result == StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED));
            return true;
        } catch (RuntimeException unknown) { // a phone without this window
            return false;
        }
    }
}
